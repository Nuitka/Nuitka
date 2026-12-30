#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Standard plug-in to avoid bloat at compile time.

Nuitka hard codes stupid monkey patching normally not needed here and avoids
that to be done and causing massive degradations.

"""

import ast
import re

from nuitka.__past__ import re_sub
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.Errors import NuitkaForbiddenImportEncounter
from nuitka.importing.Importing import getExtraSysPaths
from nuitka.ModuleRegistry import getModuleByName
from nuitka.options.Experimental import isExperimental
from nuitka.plugins.YamlPluginBase import NuitkaYamlPluginBase
from nuitka.utils.Importing import withTemporarySysPathExtension
from nuitka.utils.ModuleNames import (
    ModuleName,
    QualifiedName,
    checkAbsoluteModuleName,
)

# spell-checker: ignore dask,ipykernel,matplotlib,numba,pyximport,sqlalchemy,statsmodels

_mode_choices = ("error", "warning", "nofollow", "allow")
_other_choices = ("bytecode",)


class NuitkaPluginAntiBloat(NuitkaYamlPluginBase):
    # Lots of details, a bunch of state is cached and tracked across functions
    # pylint: disable=too-many-instance-attributes

    plugin_name = "anti-bloat"
    plugin_desc = (
        "Patch stupid imports out of widely used library modules source codes."
    )
    plugin_category = "core,feature,package-support"

    @staticmethod
    def isAlwaysEnabled():
        return True

    def __init__(
        self,
        noinclude_setuptools_mode,
        noinclude_pytest_mode,
        noinclude_unittest_mode,
        noinclude_pydoc_mode,
        noinclude_ipython_mode,
        noinclude_dask_mode,
        noinclude_numba_mode,
        noinclude_default_mode,
        custom_choices,
        show_changes,
    ):
        # Many details, due to many repetitive arguments,
        # pylint: disable=too-many-branches,too-many-locals,too-many-statements

        NuitkaYamlPluginBase.__init__(self)

        self.show_changes = show_changes

        # Default manually to default argument value:
        if noinclude_setuptools_mode is None:
            noinclude_setuptools_mode = noinclude_default_mode
        if noinclude_pytest_mode is None:
            noinclude_pytest_mode = noinclude_default_mode
        if noinclude_unittest_mode is None:
            noinclude_unittest_mode = noinclude_default_mode
        if noinclude_pydoc_mode is None:
            noinclude_pydoc_mode = noinclude_default_mode
        if noinclude_ipython_mode is None:
            noinclude_ipython_mode = noinclude_default_mode
        if noinclude_dask_mode is None:
            noinclude_dask_mode = noinclude_default_mode
        if noinclude_numba_mode is None:
            noinclude_numba_mode = noinclude_default_mode

        self.handled_modules = OrderedDict()

        # These should be checked, to allow disabling anti-bloat contents.
        self.control_tags = OrderedDict()

        if noinclude_setuptools_mode != "allow":
            self.handled_modules["setuptools"] = noinclude_setuptools_mode, "setuptools"
            self.handled_modules["setuptools_scm"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["triton"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["xformers.ops._triton.tiled_matmul_kernels"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["xformers.ops._triton.matmul_perf_model"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["Cython"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["cython"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["pyximport"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["paddle.utils.cpp_extension"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["torch.utils.cpp_extension"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["numpy.distutils"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
            self.handled_modules["wheel.util"] = (
                noinclude_setuptools_mode,
                "setuptools",
            )
        else:
            self.control_tags["use_setuptools"] = True

        if noinclude_pytest_mode != "allow":
            self.handled_modules["_pytest"] = noinclude_pytest_mode, "pytest"
            self.handled_modules["pytest"] = noinclude_pytest_mode, "pytest"
            self.handled_modules["py"] = noinclude_pytest_mode, "pytest"
            self.handled_modules["nose2"] = noinclude_pytest_mode, "pytest"
            self.handled_modules["nose"] = noinclude_pytest_mode, "pytest"
            self.handled_modules["statsmodels.tools._testing"] = (
                noinclude_pytest_mode,
                "pytest",
            )
            self.handled_modules["sqlalchemy.testing"] = (
                noinclude_pytest_mode,
                "pytest",
            )
            self.handled_modules["distributed.utils_test"] = (
                noinclude_pytest_mode,
                "pytest",
            )
        else:
            self.control_tags["use_pytest"] = True

        if noinclude_unittest_mode != "allow":
            self.handled_modules["unittest"] = noinclude_unittest_mode, "unittest"
            self.handled_modules["doctest"] = noinclude_unittest_mode, "unittest"
            self.handled_modules["test.support"] = noinclude_unittest_mode, "unittest"
            self.handled_modules["test.test_support"] = (
                noinclude_unittest_mode,
                "unittest",
            )
            self.handled_modules["future.moves.test.support"] = (
                noinclude_unittest_mode,
                "unittest",
            )
            self.handled_modules["keras.src.testing_infra"] = (
                noinclude_unittest_mode,
                "unittest",
            )
            self.handled_modules["tf_keras.src.testing_infra"] = (
                noinclude_unittest_mode,
                "unittest",
            )
        else:
            self.control_tags["use_unittest"] = True

        if noinclude_ipython_mode != "allow":
            self.handled_modules["IPython"] = noinclude_ipython_mode, "IPython"
            self.handled_modules["ipykernel"] = noinclude_ipython_mode, "IPython"
            self.handled_modules["ipywidgets"] = noinclude_ipython_mode, "IPython"
            self.handled_modules["jupyter_client"] = (
                noinclude_ipython_mode,
                "IPython",
            )
            self.handled_modules["matplotlib_inline.backend_inline"] = (
                noinclude_ipython_mode,
                "IPython",
            )
            self.handled_modules["altair._magics"] = (
                noinclude_ipython_mode,
                "IPython",
            )
        else:
            self.control_tags["use_ipython"] = True

        if noinclude_dask_mode != "allow":
            self.handled_modules["dask"] = noinclude_dask_mode, "dask"
            self.handled_modules["distributed"] = noinclude_dask_mode, "dask"
        else:
            self.control_tags["use_dask"] = True

        if noinclude_pydoc_mode != "allow":
            self.handled_modules["pydoc"] = noinclude_pydoc_mode, "pydoc"
        else:
            self.control_tags["use_pydoc"] = True

        if noinclude_numba_mode != "allow":
            self.handled_modules["numba"] = noinclude_numba_mode, "numba"
            self.handled_modules["sparse"] = noinclude_numba_mode, "numba"
            self.handled_modules["stumpy"] = noinclude_numba_mode, "numba"
            self.handled_modules["pandas.core._numba.kernels"] = (
                noinclude_numba_mode,
                "numba",
            )
        else:
            self.control_tags["use_numba"] = True

        for custom_choice in custom_choices:
            if custom_choice.count(":") != 1:
                self.sysexit("""\
Error, argument value '%s' for '--noinclude-custom-mode' used. It has to be of \
form 'module_name:[%s]'.""" % (custom_choice, "|".join(_mode_choices + _other_choices)))

            module_name, mode = custom_choice.rsplit(":", 1)

            if mode not in _mode_choices and mode not in _other_choices:
                self.sysexit(
                    "Error, illegal mode value given '%s' in '--noinclude-custom-mode=%s'"
                    % (mode, custom_choice)
                )

            if mode == "nofollow":
                self.sysexit("""\
Error, cannot use 'follow' as a custom mode, use '--nofollow-import-to=%s' option \
instead of '--noinclude-custom-mode=%s'""" % (module_name, custom_choice))

            self.handled_modules[ModuleName(module_name)] = mode, module_name

            if mode == "allow":
                self.control_tags["use_%s" % module_name] = True

        self.handled_module_namespaces = {}

        for handled_module_name, (
            mode,
            intended_module_name,
        ) in self.handled_modules.items():
            if mode == "warning":
                if intended_module_name not in self.handled_module_namespaces:
                    self.handled_module_namespaces[intended_module_name] = set()
                self.handled_module_namespaces[intended_module_name].add(
                    handled_module_name
                )

        self.warnings_given = set()

        # Keep track of modules prevented from automatically following and the
        # information given for that.
        self.no_auto_follows = {}

        # Keep track of modules that limit what might be followed.
        self.limit_auto_follows = OrderedDict()

        # Keep track of modules prevented from being followed at all.
        self.no_follows = OrderedDict()

        # Keep track of modules that are suppressed, they get a second
        # change through "conditional-auto-follow" potentially.
        self.suppressed_modules = OrderedSet()

        # Cache execution context for anti-bloat package configs, keyed by code and
        # the sys.path additions used for imports.
        self.context_codes = {}
        self.context_code_errors = {}
        self.context_warnings = set()

        # Modules where context code failed must not be bytecode cached, since
        # their transforms may be missing.
        self.modules_with_context_errors = set()

        # Precompute this for getCacheContributionValues to avoid sorting each time
        self.handled_modules_hash = str(tuple(sorted(self.handled_modules.items())))

    def getEvaluationConditionControlTags(self):
        return self.control_tags

    def getCacheContributionValues(self, module_name):
        config = self.config.get(module_name, section="anti-bloat")

        if config:
            yield str(config)

            # TODO: Until we can change the evaluation to tell us exactly what
            # control tag values were used, we have to make this one. We sort
            # the values, to try and have order changes in code not matter.
            yield self.handled_modules_hash

    @classmethod
    def addPluginCommandLineOptions(cls, group):
        group.add_option(
            "--show-anti-bloat-changes",
            action="store_true",
            dest="show_changes",
            default=False,
            github_action=False,
            help="""\
Annotate what changes are done by the plugin.""",
        )

        group.add_option(
            "--noinclude-setuptools-mode",
            action="store",
            dest="noinclude_setuptools_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a 'setuptools' or import is encountered. This package can be big with
dependencies, and should definitely be avoided. Also handles 'setuptools_scm'.""",
        )

        group.add_option(
            "--noinclude-pytest-mode",
            action="store",
            dest="noinclude_pytest_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a 'pytest' import is encountered. This package can be big with
dependencies, and should definitely be avoided. Also handles 'nose' imports.""",
        )

        group.add_option(
            "--noinclude-unittest-mode",
            action="store",
            dest="noinclude_unittest_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a unittest import is encountered. This package can be big with
dependencies, and should definitely be avoided.""",
        )

        group.add_option(
            "--noinclude-pydoc-mode",
            action="store",
            dest="noinclude_pydoc_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a pydoc import is encountered. This package use is mark of useless
code for deployments and should be avoided.""",
        )

        group.add_option(
            "--noinclude-IPython-mode",
            action="store",
            dest="noinclude_ipython_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a IPython import is encountered. This package can be big with
dependencies, and should definitely be avoided.""",
        )

        group.add_option(
            "--noinclude-dask-mode",
            action="store",
            dest="noinclude_dask_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a 'dask' import is encountered. This package can be big with
dependencies, and should definitely be avoided.""",
        )

        group.add_option(
            "--noinclude-numba-mode",
            action="store",
            dest="noinclude_numba_mode",
            metavar="MODE",
            choices=_mode_choices,
            default=None,
            help="""\
What to do if a 'numba' import is encountered. This package can be big with
dependencies, and should definitely be avoided.""",
        )

        group.add_option(
            "--noinclude-default-mode",
            action="store",
            dest="noinclude_default_mode",
            metavar="MODE",
            choices=_mode_choices,
            default="warning",
            help="""\
This actually provides the default "warning" value for above options, and
can be used to turn all of these on.""",
        )

        group.add_option(
            "--noinclude-custom-mode",
            action="append",
            dest="custom_choices",
            metavar="MODULE_MODE",
            default=[],
            help="""\
What to do if a specific import is encountered. Format is module name,
which can and should be a top level package and then one choice, "error",
"warning", e.g. PyQt5:error.""",
        )

    def _getContextCode(self, module_name, anti_bloat_config):
        """Get the evaluation context for an anti-bloat package config.

        Notes:
            Context code imports packages from the compilation environment. A broken package
            installation must not abort compilation, so failures are reported and cached, with
            'None' indicating that the package config cannot be used.

        Returns:
            Dict of context values, or 'None' if the context code failed.
        """
        context_code = anti_bloat_config.get("context", "")
        if type(context_code) in (tuple, list):
            context_code = "\n".join(context_code)

        if not context_code:
            return {}

        extra_paths = tuple(getExtraSysPaths())
        context_key = (context_code, extra_paths)

        if context_key not in self.context_codes:
            context = {}

            with withTemporarySysPathExtension(extra_paths):
                try:
                    # We trust the yaml files, pylint: disable=exec-used
                    exec(context_code, context)
                except Exception as e:  # pylint: disable=broad-except
                    context = None
                    self.context_code_errors[context_key] = repr(e)
                else:
                    self.context_code_errors[context_key] = None

            self.context_codes[context_key] = context

        context = self.context_codes[context_key]

        if context is None:
            warning_key = (module_name, context_code)

            if warning_key not in self.context_warnings:
                self.warning(
                    "Cannot exec context code %r for module '%s' due to: %s. Disabling package config for it."
                    % (
                        context_code,
                        module_name,
                        self.context_code_errors[context_key],
                    )
                )

                self.context_warnings.add(warning_key)

            return None

        return dict(context)

    def _noteContextError(self, module_name):
        self.modules_with_context_errors.add(module_name)

    def _getSourceCodeContext(self, module_name, config_module_name, anti_bloat_config):
        extra_context = self._getContextCode(
            module_name=config_module_name, anti_bloat_config=anti_bloat_config
        )

        if extra_context is None:
            self._noteContextError(module_name)

        return extra_context

    def decideBytecodeCache(self, module_name):
        if module_name in self.modules_with_context_errors:
            return False

        return None

    def _onModuleSourceCodeReplacement(
        self,
        config_module_name,
        module_name,
        source_code,
        config_name,
        extra_context,
        replace_code,
        replace_src,
    ):
        if replace_code:
            replace_dst = self.evaluateExpression(
                config_module_name=config_module_name,
                module_name=module_name,
                expression=replace_code,
                config_name="module '%s' config '%s'"
                % (config_module_name, config_name),
                extra_context=extra_context,
                single_value=True,
            )
        else:
            replace_dst = ""

        return source_code, source_code.replace(replace_src, replace_dst)

    @staticmethod
    def _needsContextForSourceCode(anti_bloat_config, config_prefix, source_code):
        replacements = anti_bloat_config.get(config_prefix + "replacements") or {}

        if config_prefix == "":
            append_code = anti_bloat_config.get("append_result", "")
            if type(append_code) in (tuple, list):
                append_code = "\n".join(append_code)
            if append_code:
                return True

        if not (
            anti_bloat_config.get("change_function")
            or anti_bloat_config.get("global_change_function")
            or anti_bloat_config.get("change_class")
        ):
            return False

        # Applying source code changes without the context would half apply a
        # package config that also changes function or class bodies.
        has_replacement = any(
            replace_src in source_code for replace_src in replacements
        )

        has_plain_replacement = any(
            replace_src in source_code
            for replace_src in (
                anti_bloat_config.get(config_prefix + "replacements_plain") or ()
            )
        )

        has_regex_replacement = any(
            re.search(replace_src, source_code, flags=re.DOTALL)
            for replace_src in (
                anti_bloat_config.get(config_prefix + "replacements_re") or ()
            )
        )

        if config_prefix != "":
            return has_replacement or has_plain_replacement or has_regex_replacement

        append_plain = anti_bloat_config.get("append_plain", "")
        if type(append_plain) in (tuple, list):
            append_plain = "\n".join(append_plain)

        return bool(
            has_replacement
            or has_plain_replacement
            or has_regex_replacement
            or append_plain
            or anti_bloat_config.get("module_code") is not None
        )

    def _onModuleSourceCode(
        self,
        config_module_name,
        module_name,
        config_prefix,
        anti_bloat_config,
        source_code,
    ):
        # Complex dealing with many cases, pylint: disable=too-many-branches,too-many-locals
        description = anti_bloat_config.get("description", "description not given")

        source_code_original = source_code
        extra_context = None

        if self._needsContextForSourceCode(
            anti_bloat_config=anti_bloat_config,
            config_prefix=config_prefix,
            source_code=source_code,
        ):
            extra_context = self._getSourceCodeContext(
                module_name=module_name,
                config_module_name=config_module_name,
                anti_bloat_config=anti_bloat_config,
            )

            if extra_context is None:
                return source_code_original

        # To allow detection if it did anything.
        change_count = 0

        for replace_src, replace_code in (
            anti_bloat_config.get(config_prefix + "replacements") or {}
        ).items():
            # Avoid the eval, if the replace doesn't hit.
            if replace_src not in source_code:
                continue

            if replace_code and extra_context is None:
                extra_context = self._getSourceCodeContext(
                    module_name=module_name,
                    config_module_name=config_module_name,
                    anti_bloat_config=anti_bloat_config,
                )

                if extra_context is None:
                    return source_code_original

            old, source_code = self._onModuleSourceCodeReplacement(
                config_module_name=config_module_name,
                module_name=module_name,
                source_code=source_code,
                config_name=config_prefix + "replacements",
                extra_context=extra_context,
                replace_src=replace_src,
                replace_code=replace_code,
            )

            if old != source_code:
                change_count += 1

        for replace_src, replace_dst in (
            anti_bloat_config.get(config_prefix + "replacements_plain") or {}
        ).items():
            old = source_code
            source_code = source_code.replace(replace_src, replace_dst)

            if old != source_code:
                change_count += 1

        for replace_src, replace_dst in (
            anti_bloat_config.get(config_prefix + "replacements_re") or {}
        ).items():
            old = source_code
            source_code = re_sub(replace_src, replace_dst, source_code, flags=re.DOTALL)

            if old != source_code:
                change_count += 1
            elif isExperimental("display-anti-bloat-mismatches"):
                self.info("No match in %s no match %r" % (module_name, replace_src))

        # These have no global variants.
        if config_prefix == "":
            append_code = anti_bloat_config.get("append_result", "")
            if type(append_code) in (tuple, list):
                append_code = "\n".join(append_code)

            if append_code:
                append_result = self.evaluateExpression(
                    config_module_name=module_name,
                    module_name=module_name,
                    expression=append_code,
                    config_name="module '%s' config 'append_code'" % module_name,
                    extra_context=extra_context,
                    single_value=True,
                )

                source_code += "\n" + append_result
                change_count += 1

            append_plain = anti_bloat_config.get("append_plain", "")
            if type(append_plain) in (tuple, list):
                append_plain = "\n".join(append_plain)

            if append_plain:
                source_code += "\n" + append_plain
                change_count += 1

            module_code = anti_bloat_config.get("module_code", None)

            if module_code is not None:
                # Cannot be mixed.
                assert not change_count

                if self.show_changes:
                    self.info(
                        "Handling module '%s' with full replacement : %s."
                        % (module_name.asString(), description)
                    )

                source_code = module_code
                change_count = 1

        if change_count > 0 and self.show_changes:
            self.info(
                "Handling module '%s' with %d change(s) for: %s."
                % (module_name.asString(), change_count, description)
            )

        return source_code

    @staticmethod
    def _hasModuleSourceCodeConfiguration(
        anti_bloat_config, config_prefix, source_code
    ):
        for replace_src in anti_bloat_config.get(config_prefix + "replacements") or ():
            if replace_src in source_code:
                return True

        for replace_src in (
            anti_bloat_config.get(config_prefix + "replacements_plain") or ()
        ):
            if replace_src in source_code:
                return True

        # Intentionally not pre-matching regexes so "display-anti-bloat-mismatches"
        # can still report non-matching regex replacements.
        if anti_bloat_config.get(config_prefix + "replacements_re"):
            return True

        if config_prefix == "":
            return bool(
                anti_bloat_config.get("append_result")
                or anti_bloat_config.get("append_plain")
                or anti_bloat_config.get("module_code") is not None
            )

        return False

    def onModuleSourceCode(self, module_name, source_filename, source_code):
        config_module_name = module_name

        while True:
            for anti_bloat_config in self.config.get(
                config_module_name, section="anti-bloat"
            ):
                has_local = (
                    config_module_name == module_name
                    and self._hasModuleSourceCodeConfiguration(
                        anti_bloat_config=anti_bloat_config,
                        config_prefix="",
                        source_code=source_code,
                    )
                )
                has_global = self._hasModuleSourceCodeConfiguration(
                    anti_bloat_config=anti_bloat_config,
                    config_prefix="global_",
                    source_code=source_code,
                )

                if (has_local or has_global) and self.evaluateCondition(
                    full_name=module_name,
                    condition=anti_bloat_config.get("when", "True"),
                    config_module_name=config_module_name,
                ):
                    if has_local:
                        source_code = self._onModuleSourceCode(
                            config_module_name=config_module_name,
                            module_name=module_name,
                            anti_bloat_config=anti_bloat_config,
                            config_prefix="",
                            source_code=source_code,
                        )

                    # Re-check in case local replacements changed source_code.
                    if self._hasModuleSourceCodeConfiguration(
                        anti_bloat_config=anti_bloat_config,
                        config_prefix="global_",
                        source_code=source_code,
                    ):
                        source_code = self._onModuleSourceCode(
                            config_module_name=config_module_name,
                            module_name=module_name,
                            anti_bloat_config=anti_bloat_config,
                            config_prefix="global_",
                            source_code=source_code,
                        )

            config_module_name = config_module_name.getPackageName()

            if not config_module_name:
                break

        return source_code

    def _onFunctionBodyParsing(
        self,
        config_module_name,
        module_name,
        config_prefix,
        anti_bloat_config,
        function_qualname,
        function_name,
        body,
    ):
        # Can be "change_function" or "global_change_function"
        config_item_name = config_prefix + "change_function"

        # TODO: Ought to always use "function_qualname", but for now we cannot
        # make the switch easily for "change_function" as it we would have to
        # correct all their uses.
        if config_prefix == "":
            replace_code = anti_bloat_config.get(config_item_name, {}).get(
                function_name
            )
        else:
            replace_code = anti_bloat_config.get(config_item_name, {}).get(
                function_qualname
            )

        if replace_code is None:
            return False

        if not self.evaluateCondition(
            full_name=module_name,
            condition=anti_bloat_config.get("when", "True"),
            config_module_name=config_module_name,
        ):
            return False

        if replace_code == "un-callable":
            replace_code = """'raise RuntimeError("Must not call %s.%s")'""" % (
                module_name,
                function_qualname,
            )

        extra_context = self._getSourceCodeContext(
            module_name=module_name,
            config_module_name=config_module_name,
            anti_bloat_config=anti_bloat_config,
        )

        if extra_context is None:
            return False

        replacement = self.evaluateExpression(
            config_module_name=config_module_name,
            module_name=module_name,
            expression=replace_code,
            config_name="module '%s' config '%s' of '%s'"
            % (config_module_name, config_item_name, function_name),
            extra_context=extra_context,
            single_value=True,
        )

        # Single node is required, extract the generated module body with
        # single expression only statement value or a function body.
        replacement = ast.parse(replacement).body[0]

        if type(replacement) is ast.Expr:
            if type(replacement.value) is ast.Lambda:
                body[:] = [ast.Return(replacement.value.body)]
            else:
                body[:] = [ast.Return(replacement.value)]
        elif type(replacement) is ast.Raise:
            body[:] = [replacement]
        else:
            body[:] = replacement.body

        if self.show_changes:
            self.info(
                "Updated module '%s' function '%s'."
                % (module_name.asString(), function_name)
            )

        return True

    def onFunctionBodyParsing(
        self, module_name, function_qualname, function_name, body
    ):
        result = False

        config_module_name = module_name

        while True:
            for anti_bloat_config in self.config.get(
                config_module_name, section="anti-bloat"
            ):
                if config_module_name == module_name and self._onFunctionBodyParsing(
                    config_module_name=config_module_name,
                    module_name=module_name,
                    anti_bloat_config=anti_bloat_config,
                    config_prefix="",
                    function_qualname=function_qualname,
                    function_name=function_name,
                    body=body,
                ):
                    result = True

                if self._onFunctionBodyParsing(
                    config_module_name=config_module_name,
                    module_name=module_name,
                    anti_bloat_config=anti_bloat_config,
                    config_prefix="global_",
                    function_qualname=function_qualname,
                    function_name=function_name,
                    body=body,
                ):
                    result = True

            config_module_name = config_module_name.getPackageName()

            if not config_module_name:
                break

        return result

    def _onClassBodyParsing(self, module_name, anti_bloat_config, class_name, node):
        replace_code = anti_bloat_config.get("change_class", {}).get(class_name)

        if replace_code is None:
            return False

        if not self.evaluateCondition(
            full_name=module_name, condition=anti_bloat_config.get("when", "True")
        ):
            return False

        if replace_code == "un-usable":
            replace_code = """
'''
class %(class_name)s:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Must not call %(module_name)s.%(class_name)s")
'''
""" % {
                "module_name": module_name,
                "class_name": class_name,
            }

        extra_context = self._getSourceCodeContext(
            module_name=module_name,
            config_module_name=module_name,
            anti_bloat_config=anti_bloat_config,
        )

        if extra_context is None:
            return False

        replacement = self.evaluateExpression(
            config_module_name=module_name,
            module_name=module_name,
            expression=replace_code,
            config_name="module '%s' config 'change_class' of '%s'"
            % (module_name, class_name),
            extra_context=extra_context,
            single_value=True,
        )

        replacement = ast.parse(replacement).body[0]

        node.body[:] = replacement.body
        node.bases[:] = replacement.bases

        if self.show_changes:
            self.info(
                "Updated module '%s' class '%s'." % (module_name.asString(), class_name)
            )

        return True

    def onClassBodyParsing(self, module_name, class_name, node):
        result = False

        for anti_bloat_config in self.config.get(module_name, section="anti-bloat"):
            if self._onClassBodyParsing(
                module_name=module_name,
                anti_bloat_config=anti_bloat_config,
                class_name=class_name,
                node=node,
            ):
                result = True

        return result

    def _getModuleBloatModeOverrides(self, using_module_name, intended_module_name):
        # Finding a matching configuration aborts the search, not finding one
        # means default behavior should apply.
        for config_item in self.getYamlConfigItem(
            module_name=using_module_name,
            section="anti-bloat",
            item_name="bloat-mode-overrides",
            decide_relevant=(lambda config_item: intended_module_name in config_item),
            recursive=True,
        ):
            return config_item.value[intended_module_name]

        return None

    def decideAnnotations(self, module_name):
        # Finding a matching configuration aborts the search, not finding one
        # means default behavior should apply.
        for config_item in self.getYamlConfigItem(
            module_name=module_name,
            section="anti-bloat",
            item_name="annotations",
            decide_relevant=None,
            recursive=True,
        ):
            return config_item.value == "yes"

        return None

    def decideDocStrings(self, module_name):
        # Finding a matching configuration aborts the search, not finding one
        # means default behavior should apply.
        for config_item in self.getYamlConfigItem(
            module_name=module_name,
            section="anti-bloat",
            item_name="doc_strings",
            decide_relevant=None,
            recursive=True,
        ):
            return config_item.value == "yes"

        return None

    def decideAssertions(self, module_name):
        # Finding a matching configuration aborts the search, not finding one
        # means default behavior should apply.
        for config_item in self.getYamlConfigItem(
            module_name=module_name,
            section="anti-bloat",
            item_name="asserts",
            decide_relevant=None,
            recursive=True,
        ):
            return config_item.value == "yes"

        return None

    def decideNeedsFrameLocalsProxy(self, module_name, code_qualname):
        if isExperimental("force-locals-frame-proxy"):
            return True

        qualified_name = QualifiedName(code_qualname)

        for _config_item in self.getYamlConfigItemSet(
            module_name=module_name,
            section="anti-bloat",
            item_name="frame_locals",
            decide_relevant=(
                lambda pattern: qualified_name.matchesToShellPattern(pattern).is_match
            ),
            recursive=True,
        ):
            return True

        return None

    def _applyNoFollowConfiguration(self, module_name):
        for config_item in self.getYamlConfigItemItems(
            module_name=module_name,
            section="anti-bloat",
            item_name="no-follow",
            decide_relevant=None,
            recursive=True,
        ):
            self.no_follows[config_item.key] = (
                config_item.config_module_name,
                config_item.value,
            )

    def _needsWarning(self, key):
        if key in self.warnings_given:
            return False

        (
            module_name,
            using_module_name,
            line_number,
        ) = key

        for parent_package in module_name.getParentPackageNames():
            if (parent_package, using_module_name, line_number) in self.warnings_given:
                return False

        return True

    def onModuleRecursion(
        self,
        module_name,
        module_filename,
        module_kind,
        using_module_name,
        source_ref,
        reason,
    ):
        # pylint: disable=too-many-branches

        # First off, activate "no-follow" configurations of this module.
        self._applyNoFollowConfiguration(module_name=module_name)

        # Do not even look at these. It's either included by a module that is in standard
        # library, or included for a module in standard library.
        if reason == "stdlib" or (
            using_module_name is not None
            and getModuleByName(using_module_name).reason == "stdlib"
        ):
            return

        # This will allow "unittest.mock" to pass "unittest". It's kind of a hack and
        # hopefully unusual.
        if module_name == "unittest" and reason == "import path parent":
            return
        if module_name == "unittest.mock" and module_name not in self.handled_modules:
            return

        for handled_module_name, (
            mode,
            intended_module_name,
        ) in self.handled_modules.items():
            # This will ignore internal usages. In case of error, e.g. above unittest
            # could cause them to happen.
            if using_module_name is not None and using_module_name.hasNamespace(
                handled_module_name
            ):
                return

            if module_name.hasNamespace(handled_module_name):
                if using_module_name is not None:
                    override_mode = self._getModuleBloatModeOverrides(
                        using_module_name=using_module_name,
                        intended_module_name=intended_module_name,
                    )

                    if override_mode is not None:
                        mode = override_mode

                # Make sure the compilation aborts or warns if asked to
                if mode == "error":
                    raise NuitkaForbiddenImportEncounter(
                        module_name, intended_module_name
                    )
                if mode == "warning" and source_ref is not None:
                    if using_module_name.hasOneOfNamespaces(
                        self.handled_module_namespaces[intended_module_name]
                    ):
                        continue

                    key = (
                        module_name,
                        using_module_name,
                        source_ref.getLineNumber(),
                    )

                    if self._needsWarning(key):
                        if handled_module_name == intended_module_name:
                            handled_module_name_desc = "'%s'" % handled_module_name
                        else:
                            handled_module_name_desc = (
                                "'%s' (intending to avoid '%s')"
                                % (handled_module_name, intended_module_name)
                            )

                        self.warning(
                            """\
Undesirable import of %s in '%s' (at '%s') encountered. It may \
slow down compilation."""
                            % (
                                handled_module_name_desc,
                                using_module_name,
                                self.getReportSourceReference(source_ref),
                            ),
                            mnemonic="unwanted-module",
                        )

                        self.warnings_given.add(key)

    def getLazyImportTargets(self, module_name):
        result = OrderedSet()

        for item_config in self.getYamlConfigItem(
            module_name=module_name,
            section="anti-bloat",
            item_name="lazy-imports",
            decide_relevant=None,
            recursive=False,
        ):
            lazy_imports = item_config.value

            if type(lazy_imports) not in (list, tuple):
                return self.sysexit("""\
Error, invalid 'lazy-imports' configuration for module '%s': expected a list \
of module names, not %r.""" % (item_config.config_module_name, lazy_imports))

            for target in lazy_imports:
                if not checkAbsoluteModuleName(target):
                    return self.sysexit(
                        """\
Error, invalid 'lazy-imports' module name %r in configuration for module '%s'."""
                        % (target, item_config.config_module_name)
                    )

                result.add(ModuleName(target))

        return tuple(result)

    def _decideNoAutoFollow(self, using_module_name, module_name):
        """Decide about YAML 'no-auto-follow' for an import.

        Notes:
            User configuration overrides standard configuration. The most specific target namespace
            wins, then the most specific using module namespace, otherwise the first matching entry
            wins. An 'allow' value only overrides decisions with lower precedence.

        Returns:
            None if the import is allowed, otherwise a tuple with 'False' and a reason.
        """

        def decideRelevant(key, value):
            # Only checking keys of configs, pylint: disable=unused-argument

            # Do not suppress a module's own submodules.
            is_own_submodule = using_module_name.hasNamespace(key)

            return module_name.hasNamespace(key) and not is_own_submodule

        best_config_item = None
        best_rank = None

        for config_item in self.getYamlConfigItemItems(
            module_name=using_module_name,
            section="anti-bloat",
            item_name="no-auto-follow",
            decide_relevant=decideRelevant,
            recursive=True,
        ):
            assert module_name.hasNamespace(config_item.key), config_item.key

            rank = (
                config_item.priority,
                len(config_item.key),
                len(config_item.config_module_name),
            )

            if best_rank is None or rank > best_rank:
                best_rank = rank
                best_config_item = config_item

        if best_config_item is None or best_config_item.value == "allow":
            return None

        self.no_auto_follows[best_config_item.key] = best_config_item.value

        return (
            False,
            "According to yaml 'no-auto-follow' configuration of '%s' for '%s'."
            % (best_config_item.config_module_name, best_config_item.key),
        )

    def onModuleEncounter(
        self, using_module_name, module_name, module_filename, module_kind
    ):
        for handled_module_name, (
            mode,
            intended_module_name,
        ) in self.handled_modules.items():
            if module_name.hasNamespace(handled_module_name) and mode == "nofollow":
                # Either issue a warning, or pretend the module doesn't exist for standalone or
                # at least will not be included.
                if self.show_changes:
                    self.info(
                        "Forcing import of '%s' (intending to avoid '%s') to not be followed."
                        % (module_name, intended_module_name)
                    )
                return (
                    False,
                    "User requested to not follow '%s' (intending to avoid '%s') import."
                    % (module_name, intended_module_name),
                )

        if using_module_name is not None:
            no_auto_follow_decision = self._decideNoAutoFollow(
                using_module_name=using_module_name,
                module_name=module_name,
            )

            if no_auto_follow_decision is not None:
                return no_auto_follow_decision

            # Do checking of "limit-auto-follow"
            limit_auto_follows = self.getYamlConfigItemSet(
                module_name=using_module_name,
                section="anti-bloat",
                item_name="limit-auto-follow",
                decide_relevant=None,
                recursive=True,
            )

            config_item = None
            for config_item in limit_auto_follows:
                if module_name.matchesToShellPattern(config_item.value).is_match:
                    break
            else:
                if config_item is not None:
                    self.suppressed_modules.add(module_name)
                    return (
                        False,
                        "According to yaml 'limit-auto-follow' configuration of '%s'."
                        % config_item.config_module_name,
                    )

        for no_follow_pattern, (
            config_of_module_name,
            _description,
        ) in self.no_follows.items():
            if module_name.matchesToShellPattern(no_follow_pattern).is_match:
                self.suppressed_modules.add(module_name)
                return (
                    False,
                    "According to yaml 'no-follow' configuration of '%s' for '%s'."
                    % (config_of_module_name, no_follow_pattern),
                )

        # Do not provide an opinion about it.
        return None

    def decideCompilation(self, module_name):
        for handled_module_name, (
            mode,
            _intended_module_name,
        ) in self.handled_modules.items():
            if mode != "bytecode":
                continue

            if module_name.hasNamespace(handled_module_name):
                return "bytecode"

        # TODO: Detect effective "change_class" and "change_function"
        # configuration for standard library modules, but often enough we are
        # happy to let the bytecode not have the effect, but for these ones it's
        # required. TODO: Make the compilation mode part of the config.
        if module_name == "xmlrpc.server":
            return "compiled"

        if self.getLazyImportTargets(module_name=module_name):
            return "compiled"

    def onIncompleteModuleSet(self, module_names):
        if not self.suppressed_modules:
            return

        def decideRelevant(module_to_check, module_namespace_to_add):
            if ModuleName(module_to_check) not in module_names:
                return False

            module_namespace_to_add = ModuleName(module_namespace_to_add)

            return any(
                suppressed_module == module_namespace_to_add
                or suppressed_module.hasNamespace(module_namespace_to_add)
                for suppressed_module in self.suppressed_modules
            )

        for module_name in module_names:
            for config_item in self.getYamlConfigItemItems(
                module_name=module_name,
                section="anti-bloat",
                item_name="conditional-auto-follow",
                decide_relevant=decideRelevant,
                recursive=True,
            ):
                module_namespace_to_add = ModuleName(config_item.value)
                for suppressed_module in self.suppressed_modules:
                    if (
                        suppressed_module == module_namespace_to_add
                        or suppressed_module.hasNamespace(module_namespace_to_add)
                    ):
                        yield config_item.config_module_name, suppressed_module

    def onModuleCompleteSet(self, module_set):
        # TODO: Maybe have an entry point that works on the set of names
        # instead, we are not looking at the modules, and most plugins probably
        # do not care.
        module_names = set(module.getFullName() for module in module_set)

        for module_name, description in self.no_auto_follows.items():
            # Some are irrelevant, e.g. when registering to a module that would have to
            # be used elsewhere.
            if description == "ignore":
                continue

            if module_name not in module_names:
                self.info(
                    """\
Not including '%s' automatically in order to avoid bloat, but this may cause: %s."""
                    % (module_name, description)
                )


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
