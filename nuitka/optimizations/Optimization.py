#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Control the flow of optimizations applied to node tree.

Applies abstract execution on all so far known modules until no more
optimization is possible. Every successful optimization to anything might
make others possible.
"""

import inspect

from nuitka import ModuleRegistry
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.importing.Importing import addExtraSysPaths
from nuitka.importing.Recursion import considerUsedModules
from nuitka.options.Experimental import isExperimental
from nuitka.options.Options import (
    isCompileTimeProfile,
    isShowMemory,
    isShowProgress,
)
from nuitka.plugins.Hooks import (
    considerImplicitImports,
    considerIncompleteModuleSet,
    getModuleSysPathAdditions,
)
from nuitka.Progress import (
    closeProgressBar,
    reportProgressBar,
    setupProgressBar,
)
from nuitka.States import states
from nuitka.Tracing import general, optimization_logger, progress_logger
from nuitka.utils.MemoryUsage import MemoryWatch, reportMemoryUsage
from nuitka.utils.Timing import TimerReport, withProfiling
from nuitka.Variables import removeVariablesFromCollection

from . import Graphs
from .BytecodeDemotion import demoteCompiledModuleToBytecode
from .Tags import TagSet
from .TraceCollections import fetchMergeCounts, withChangeIndicationsTo
from .WholeProgramState import WholeProgramState

tag_set = None


def signalChange(tags, source_ref, message):
    """Indicate a change to the optimization framework."""
    if message is not None:
        # Try hard to not call a delayed evaluation of node descriptions.
        if states.is_verbose:
            optimization_logger.info(
                "%s : %s : %s"
                % (
                    source_ref.getAsString(),
                    tags,
                    message() if inspect.isfunction(message) else message,
                )
            )

    tag_set.onSignal(tags)


def optimizeCompiledPythonModule(module):
    module_name = module.getFullName()

    optimization_logger.info_if_file(
        "Doing module local optimizations for '%s'." % module_name,
        other_logger=progress_logger,
    )

    touched = False

    # TODO: Make this an option for the user to control instead.
    if isShowProgress() and isShowMemory():
        memory_watch = MemoryWatch()

    # Temporary workaround, since we do some optimization based on the last pass results
    # that are then not yet fully seen in the traces yet until another time around, we
    # allow to continue the loop even without changes one more time.
    unchanged_count = 0
    micro_pass = 0

    while True:
        micro_pass += 1

        # Indicator that new variables or changed were added in the previous
        # pass, will require another pass to fully propagate.
        added_variables = "changed_variable_usage" in tag_set
        tag_set.clear()

        try:
            with withChangeIndicationsTo(signalChange):
                scopes_were_incomplete = module.computeModule()
        except SystemExit:
            raise
        except BaseException:
            general.info("Interrupted while working on '%s'." % module)
            raise

        if scopes_were_incomplete or added_variables:
            tag_set.add("var_usage")
        added_variables = False

        Graphs.onModuleOptimizationStep(module)

        if (
            unchanged_count == 1
            and tag_set
            and not isExperimental("ignore-extra-micro-pass")
        ):
            optimization_logger.sysexit(
                """\
Changes made after there were already no changes for module '%s' \
in the extra micro pass that checks for that to not happen \
that is done in debug mode: '%s'""" % (module_name, tag_set.asString()),
            )

        if not tag_set:
            unchanged_count += 1

            if unchanged_count == 1 and pass_count == 1 and states.is_debug:
                optimization_logger.info_if_file(
                    "Not changed, but retrying one more time.",
                    other_logger=progress_logger,
                )
                continue

            optimization_logger.info_if_file(
                "Finished with the module.",
                other_logger=progress_logger,
            )
            break

        unchanged_count = 0

        optimization_logger.info_if_file(
            "Not finished with the module due to following change kinds: %s"
            % tag_set.asString(),
            other_logger=progress_logger,
        )

        touched = True

    if isShowProgress() and isShowMemory():
        memory_watch.finish(
            "Memory usage changed during optimization of '%s'" % module_name
        )

    considerUsedModules(module=module, pass_count=pass_count)

    considerImplicitImports(module=module)

    return touched, micro_pass


def optimizeUncompiledPythonModule(module):
    module_name = module.getFullName()

    progress_logger.info(
        "Doing module dependency considerations for '%s':" % module_name
    )

    # Pick up parent package if any.
    module.attemptRecursion()

    considerUsedModules(module=module, pass_count=pass_count)

    considerImplicitImports(module=module)


def optimizeExtensionModule(module):
    # Pick up parent package if any.
    module.attemptRecursion()

    considerImplicitImports(module=module)


def optimizeModule(module):
    # pylint: disable=global-statement
    global tag_set
    tag_set = TagSet()

    addExtraSysPaths(getModuleSysPathAdditions(module.getFullName()))

    if module.isPythonExtensionModule():
        optimizeExtensionModule(module)
        return False, 0
    elif module.isCompiledPythonModule():
        return optimizeCompiledPythonModule(module)
    else:
        optimizeUncompiledPythonModule(module)
        return False, 0


pass_count = 0
last_total = 0


def _restartProgress():
    global pass_count  # pylint: disable=global-statement

    closeProgressBar()
    pass_count += 1

    optimization_logger.info_if_file(
        "PASS %d:" % pass_count, other_logger=progress_logger
    )

    if not states.is_verbose or optimization_logger.isFileOutput():
        setupProgressBar(
            stage="PASS %d" % pass_count,
            unit="module",
            total=ModuleRegistry.getRemainingModulesCount()
            + ModuleRegistry.getDoneModulesCount(),
            min_total=last_total,
        )


def _traceProgressModuleStart(current_module):
    optimization_logger.info_if_file(
        """\
Optimizing module '%s', %d more modules to go \
after that."""
        % (
            current_module.getFullName(),
            ModuleRegistry.getRemainingModulesCount(),
        ),
        other_logger=progress_logger,
    )

    reportProgressBar(
        item=current_module.getFullName(),
        total=ModuleRegistry.getRemainingModulesCount()
        + ModuleRegistry.getDoneModulesCount(),
        update=False,
    )

    if isShowProgress() and isShowMemory():
        reportMemoryUsage(
            "optimization/%d/%s" % (pass_count, current_module.getFullName()),
            (
                (
                    "Total memory usage before optimizing module '%s'"
                    % current_module.getFullName()
                )
                if isShowProgress() or isShowMemory()
                else None
            ),
        )


def _traceProgressModuleEnd(current_module):
    reportProgressBar(
        item=current_module.getFullName(),
        total=ModuleRegistry.getRemainingModulesCount()
        + ModuleRegistry.getDoneModulesCount(),
        update=True,
    )


def _endProgress():
    global last_total  # pylint: disable=global-statement
    last_total = closeProgressBar()


def restoreFromXML(text):
    from nuitka.nodes.NodeBases import fromXML
    from nuitka.TreeXML import convertStringToXML

    xml = convertStringToXML(text)

    module = fromXML(provider=None, xml=xml)

    return module


def _makeOptimizationPass(whole_program_optimization):
    """Optimize reachable modules and return those requesting another pass."""

    ModuleRegistry.startTraversal()

    _restartProgress()

    unfinished_modules = OrderedSet()
    main_module = None
    stdlib_phase_done = False

    while True:
        current_module = ModuleRegistry.nextModule()

        if current_module is None:
            if main_module is not None and pass_count == 1:
                considerUsedModules(module=main_module, pass_count=-1)

                stdlib_phase_done = True
                main_module = None
                continue

            # plugins might add items to the unresolved module set
            considerIncompleteModuleSet()

            current_module = ModuleRegistry.nextModule()

            if current_module is None:
                break

        if current_module.isMainModule() and not stdlib_phase_done:
            main_module = current_module

        _traceProgressModuleStart(current_module)

        module_name = current_module.getFullName()

        with TimerReport(
            message="Optimizing '%s'" % module_name,
            logger=optimization_logger,
            decider=False,
            include_sleep_time=False,
            use_perf_counters=current_module.isCompiledPythonModule()
            and not isCompileTimeProfile(),
        ) as module_timer:
            changed, micro_passes = optimizeModule(current_module)

        ModuleRegistry.addModuleOptimizationTimeInformation(
            module_name=module_name,
            pass_number=pass_count,
            time_used=module_timer.getDelta(),
            perf_counters=module_timer.getPerfCounters(),
            micro_passes=micro_passes,
            merge_counts=fetchMergeCounts(),
        )

        _traceProgressModuleEnd(current_module)

        if changed:
            unfinished_modules.add(current_module)

    # Unregister collection traces from now unused code, dropping the trace
    # collections of functions no longer used. This must be done after global
    # optimization due to cross module usages.
    for current_module in ModuleRegistry.getDoneModules():
        if current_module.isCompiledPythonModule():
            for unused_function in current_module.getUnusedFunctions():
                if (
                    whole_program_optimization
                    and unused_function.trace_collection is not None
                ):
                    unfinished_modules.add(current_module)

                removeVariablesFromCollection(unused_function.trace_collection)

                unused_function.trace_collection = None
                unused_function.finalize()

            current_module.subnode_functions = tuple(
                function
                for function in current_module.subnode_functions
                if function in current_module.getUsedFunctions()
            )

    _endProgress()

    return unfinished_modules


def _optimizeModules(output_filename):
    Graphs.startGraph()

    whole_program_state = (
        WholeProgramState() if isExperimental("whole-program-pass-control") else None
    )
    first_pass = True

    while True:
        unfinished_modules = _makeOptimizationPass(
            whole_program_optimization=whole_program_state is not None
        )

        if whole_program_state is None:
            needs_next_pass = bool(unfinished_modules)
        else:
            needs_next_pass = whole_program_state.needsNextPass(
                modules=ModuleRegistry.getDoneModules(),
                unfinished_modules=unfinished_modules,
            )

        if first_pass:
            for module in ModuleRegistry.getDoneModules():
                if (
                    module.isCompiledPythonModule()
                    and module.getCompilationMode() == "bytecode"
                ):
                    demoteCompiledModuleToBytecode(module)

            first_pass = False

        if not needs_next_pass:
            break

        if pass_count >= 2 and unfinished_modules:
            general.info(
                "Module(s) '%s' necessitate pass %d"
                % (
                    ",".join(
                        unfinished_module.getFullName()
                        for unfinished_module in unfinished_modules
                    ),
                    pass_count + 1,
                )
            )

    Graphs.endGraph(output_filename)


def optimizeModules(output_filename):
    with withProfiling(
        name="module-optimization",
        logger=general,
        enabled=isCompileTimeProfile(),
    ):
        _optimizeModules(output_filename)


#     Part of "Nuitka", an optimizing Python compiler that is compatible and
#     integrates with CPython, but also works on its own.
#
#     Licensed under the GNU Affero General Public License, Version 3 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        https://www.gnu.org/licenses/agpl-3.0.txt
#
#     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
#     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
