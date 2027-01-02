#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Trace collection (also often still referred to as constraint collection).

At the core of value propagation there is the collection of constraints that
allow to propagate knowledge forward or not.

This is about collecting these constraints and to manage them.
"""

import contextlib
from collections import defaultdict
from contextlib import contextmanager

from nuitka.__past__ import iterItems
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.ModuleRegistry import addUsedModule
from nuitka.nodes.NodeMakingHelpers import getComputationResult
from nuitka.nodes.shapes.StandardShapes import tshape_uninitialized
from nuitka.States import states
from nuitka.Tracing import (
    inclusion_logger,
    printError,
    printLine,
    printSeparator,
)
from nuitka.tree.SourceHandling import readSourceLine
from nuitka.utils.InstanceCounters import (
    counted_del,
    counted_init,
    isCountingInstances,
)

from .ExceptionStateTraces import ExceptionState, mergeExceptionStates
from .value_traces.ValueTraces import makeMergeTrace
from .value_traces.ValueTracesGenerated import ValueTraceMerge2
from .value_traces.ValueTracesStatic import (
    ValueTraceAssign,
    ValueTraceAssignStartVeryTrusted,
    ValueTraceAssignTracked,
    ValueTraceAssignUnescapable,
    ValueTraceAssignUnescapablePropagated,
    ValueTraceAssignVeryTrusted,
    ValueTraceDeleted,
    ValueTraceEscaped,
    ValueTraceEscapedDefined,
    ValueTraceLoop,
    ValueTraceStartInit,
    ValueTraceStartInitStarArgs,
    ValueTraceStartInitStarDict,
    ValueTraceStartUninitialized,
    ValueTraceStartUnknown,
    ValueTraceUnknown,
)

# Keeping trace of how often branches are merged between calls
_merge_counts = defaultdict(int)


def fetchMergeCounts():
    result = dict(_merge_counts)
    _merge_counts.clear()
    return result


signalChange = None

_change_epoch = 0


@contextmanager
def withChangeIndicationsTo(signal_change):
    """Decide where change indications should go to."""

    global signalChange  # pylint: disable=global-statement

    def change_indication(tags, source_ref, message):
        global _change_epoch  # pylint: disable=global-statement

        _change_epoch += 1

        signal_change(tags, source_ref, message)

    old = signalChange
    signalChange = change_indication
    yield
    signalChange = old


class CollectionUpdateMixin(object):
    """Mixin to use in every collection to add traces."""

    __slots__ = ()

    def onLocalsDictEscaped(self, locals_scope):
        locals_scope.preventLocalsDictPropagation()

        for variable in locals_scope.variables.values():
            self.markActiveVariableAsEscaped(variable)

        for variable in locals_scope.getLocalsRelevantVariables():
            if variable.isLocalVariable() and variable in self.variable_actives:
                self.markActiveVariableAsEscaped(variable)

    def getVariableTracesAll(self):
        return self.variable_traces

    def addVariableMergeTrace2(self, variable, trace1, trace2):
        if trace1.isPlainMergeTrace():
            flattened = []
            seen = set()
            trace1.extendPreviousTraces(flattened, seen)

            if trace2.isPlainMergeTrace():
                trace2.extendPreviousTraces(flattened, seen)
            else:
                if trace2 not in seen:
                    seen.add(trace2)
                    flattened.append(trace2)

            trace_merge = makeMergeTrace(flattened)
        else:
            if trace2.isPlainMergeTrace():
                flattened = [trace1]
                seen = set()
                seen.add(trace1)
                trace2.extendPreviousTraces(flattened, seen)

                trace_merge = makeMergeTrace(flattened)
            else:
                trace_merge = ValueTraceMerge2(trace1, trace2)

        version = variable.allocateTargetNumber()

        self.variable_traces[variable][version] = trace_merge

        return version

    def addVariableMergeMultipleTrace(self, variable, traces):
        # Merge traces have already flattened previous tuples, so this is a
        # single level expansion that also removes duplicate traces.
        first_merge_index = None

        for index, trace in enumerate(traces):
            if trace.isPlainMergeTrace():
                first_merge_index = index
                break

        if first_merge_index is None:
            trace_merge = makeMergeTrace(traces)
        else:
            flattened = traces[:first_merge_index]
            seen = set(flattened)

            for trace in traces[first_merge_index:]:
                if trace.isPlainMergeTrace():
                    trace.extendPreviousTraces(flattened, seen)
                else:
                    if trace not in seen:
                        seen.add(trace)
                        flattened.append(trace)

            trace_merge = makeMergeTrace(flattened)

        version = variable.allocateTargetNumber()

        self.variable_traces[variable][version] = trace_merge

        return version


class CollectionStartPointMixin(CollectionUpdateMixin):
    """Mixin to use in start points of collections.

    These are modules, functions, etc. typically entry points.
    """

    # Many things are traced, pylint: disable=too-many-instance-attributes

    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self):
        # The full trace of a variable with a version for the function or module
        # this is.
        self.variable_traces = defaultdict(dict)

        self.break_collections = None
        self.continue_collections = None
        self.return_collections = None
        self.exception_collections = None

        self.outline_functions = None

        # What loop nodes a variable was part of, them going away is something
        # we want to know.
        self.loop_variables = defaultdict(set)

        self.delayed_work = []

    def getLoopBreakCollections(self):
        return self.break_collections

    def onLoopBreak(self, collection):
        self.break_collections.append(
            TraceCollectionSnapshot(parent=collection, name="loop break")
        )

    def getLoopContinueCollections(self):
        return self.continue_collections

    def onLoopContinue(self, collection):
        self.continue_collections.append(
            TraceCollectionSnapshot(parent=collection, name="loop continue")
        )

    def onFunctionReturn(self, collection):
        if self.return_collections is not None:
            self.return_collections.append(
                TraceCollectionSnapshot(parent=collection, name="return")
            )

    def onExceptionRaiseExit(self, raisable_exceptions, collection=None):
        """Indicate to the trace collection what exceptions may have occurred.

        Args:
            raisable_exceptions: Currently ignored, one exception class or a
            tuple of exception classes that could occur, e.g. "BaseException"
            or "(TypeError, OverflowError)".
            collection: To pass the collection that will be the parent
        Notes:
            Currently this is unused. Passing "collection" as an argument, so
            we know the original collection to attach the branch to, is maybe
            not the most clever way to do this

            We also might want to specialize functions for specific exceptions,
            there is little point in providing BaseException as an argument in
            so many places.

            The actual storage of the exceptions that can occur is currently
            missing entirely. We just use this to detect "any exception" by
            not being empty.
        """

        # TODO: We might want to track per exception, pylint: disable=unused-argument

        if collection is None:
            collection = self

        if collection.exception_state.published:
            collection.onExceptionStateAccess()

        self.onExceptionReraiseExit(collection)

    def onExceptionReraiseExit(self, collection=None):
        if collection is None:
            collection = self

        if self.exception_collections is not None:
            if not self.exception_collections or (
                self.exception_collections[-1].variable_actives
                is not collection.variable_actives
                or not self.exception_collections[-1].hasSameExceptionState(collection)
            ):
                self.exception_collections.append(
                    TraceCollectionSnapshot(parent=collection, name="exception")
                )

    def getFunctionReturnCollections(self):
        return self.return_collections

    def getExceptionRaiseCollections(self):
        return self.exception_collections

    @contextlib.contextmanager
    def makeAbortStackContext(
        self, catch_breaks, catch_continues, catch_returns, catch_exceptions
    ):
        if catch_breaks:
            old_break_collections = self.break_collections
            self.break_collections = []
        if catch_continues:
            old_continue_collections = self.continue_collections
            self.continue_collections = []
        if catch_returns:
            old_return_collections = self.return_collections
            self.return_collections = []
        if catch_exceptions:
            old_exception_collections = self.exception_collections
            self.exception_collections = []

        yield

        if catch_breaks:
            self.break_collections = old_break_collections
        if catch_continues:
            self.continue_collections = old_continue_collections
        if catch_returns:
            self.return_collections = old_return_collections
        if catch_exceptions:
            self.exception_collections = old_exception_collections

    def addOutlineFunction(self, outline):
        if self.outline_functions is None:
            self.outline_functions = [outline]
        else:
            self.outline_functions.append(outline)

    def getOutlineFunctions(self):
        return self.outline_functions

    def onUsedFunction(self, function_body):
        owning_module = function_body.getParentModule()

        # Make sure the owning module is added to the used set. This is most
        # important for helper functions, or modules, which otherwise have
        # become unused.
        addUsedModule(
            module=owning_module,
            using_module=None,
            usage_tag="function",
            reason="Function %s" % self.name,
            source_ref=owning_module.source_ref,
        )

        needs_visit = owning_module.addUsedFunction(function_body=function_body)

        if needs_visit or function_body.isExpressionFunctionPureBody():
            function_body.computeFunctionRaw(self)

    def onDelayedWork(self, node, function, old_desc, describe_new_node):
        self.delayed_work.append((node, function, old_desc, describe_new_node))

    def performDelayedWork(self):
        for node, delayed_function, old_desc, describe_new_node in self.delayed_work:
            # We might point to a node that has been removed.
            if not node.isConnected():
                if states.is_debug:
                    # Might be normal though, but we will aim at avoiding the
                    # necessity of encountering this where possible.
                    assert False, "Node %s is not connected" % node
                continue

            new_node = delayed_function(node)
            if new_node is not node:
                node.getParent().replaceChild(node, new_node)

                tags, new_node_description = describe_new_node(new_node)
                self.signalChange(
                    tags=tags,
                    message="Replaced %s with %s." % (old_desc, new_node_description),
                    source_ref=node.getSourceReference(),
                )

        self.exception_state.analysis.finish(self)

        del self.delayed_work

    def updateVeryTrustedModuleVariable(self, variable, old_node, new_node):
        """Update a very trusted module variable assignment if necessary."""
        if self.very_trusted_module_variables.get(variable, None) is old_node:
            self.very_trusted_module_variables[variable] = new_node


class TraceCollectionBase(object):
    """Maintain active variable traces and versions."""

    # Branch counts and version remainders are interned small integers, so
    # identity comparisons are intentional.
    # pylint: disable=literal-comparison,too-many-instance-attributes

    __slots__ = (
        "owner",
        "parent",
        "name",
        "variable_actives",
        "variable_actives_needs_copy",
        "has_unescaped_variables",
        "variable_escapable",
        "needs_frame_locals_proxy",
        "exception_state",
    )

    if isCountingInstances():
        __del__ = counted_del()

    @counted_init
    def __init__(self, owner, name, parent, exception_state):
        self.owner = owner
        self.parent = parent
        self.name = name

        # Currently active values in the tracing.
        self.variable_actives = {}
        self.variable_actives_needs_copy = True

        # Even though it's empty, we set it, because init of variables won't do it.
        self.has_unescaped_variables = True

        self.variable_escapable = OrderedSet()

        self.needs_frame_locals_proxy = False
        self.exception_state = exception_state

    def setNeedsFrameLocalsProxy(self, value):
        self.needs_frame_locals_proxy = value

    def needsFrameLocalsProxy(self):
        return self.needs_frame_locals_proxy

    def __repr__(self):
        return "<%s for %s at 0x%x>" % (self.__class__.__name__, self.name, id(self))

    @staticmethod
    def getChangeEpoch():
        """Number of changes signalled so far during optimization."""
        return _change_epoch

    def getOwner(self):
        return self.owner

    def dumpActiveTraces(self, indent=""):
        printSeparator()
        printLine("Active are:")
        for variable, version in sorted(
            self.variable_actives.items(), key=lambda var: var[0].variable_name
        ):
            printLine("%s %s:" % (variable, version))
            self.getVariableCurrentTrace(variable).dump(indent)

        printSeparator()

    def getVariableCurrentTrace(self, variable):
        """Get the current value trace associated with this variable."""

        return self.variable_traces[variable][self.variable_actives[variable]]

    def getVariableTraceForRead(self, variable):
        # Without the GIL, another thread can rebind or empty a closure or a
        # module variable between bytecodes even in the absence of a Python
        # callback.
        if (
            variable.shared_users
            and variable.isLocalVariable()
            and not states.has_guaranteed_runtime_gil
            and variable.hasAccessesOutsideOf(self.owner) is not False
        ):
            self.markClosureVariableAsUnknown(variable)
        elif variable.isModuleVariable() and not states.has_guaranteed_runtime_gil:
            self.markActiveVariableAsUnknown(variable)

        return self.getVariableCurrentTrace(variable)

    def hasVariableCurrentTrace(self, variable):
        return variable in self.variable_actives

    def markCurrentVariableTrace(self, variable, version):
        if self.variable_actives_needs_copy:
            self.variable_actives = self.variable_actives.copy()
            self.variable_actives_needs_copy = False

        self.variable_actives[variable] = version
        self.has_unescaped_variables = True

    def removeCurrentVariableTrace(self, variable):
        if self.variable_actives_needs_copy:
            self.variable_actives = self.variable_actives.copy()
            self.variable_actives_needs_copy = False

        del self.variable_actives[variable]

    def initVariableLate(self, variable):
        if self.variable_actives_needs_copy:
            self.variable_actives = self.variable_actives.copy()
            self.variable_actives_needs_copy = False

        variable.initVariableLate(self)

    def markActiveVariableAsEscaped(self, variable):
        version = self.variable_actives[variable]
        variable_traces = self.variable_traces[variable]
        current = variable_traces[version]

        if current.isTraceThatNeedsEscape():
            # Escape traces are div 3 rem 1.
            version = version // 3 * 3 + 1

            if version not in variable_traces:
                variable_traces[version] = ValueTraceEscaped(self.owner, current)

            self.markCurrentVariableTrace(variable, version)

    def markActiveModuleVariableAsEscaped(self, variable):
        version = self.variable_actives[variable]
        variable_traces = self.variable_traces[variable]
        current = variable_traces[version]

        if current.isTraceThatNeedsEscape():
            # Escape traces are div 3 rem 1.
            version = version // 3 * 3 + 1

            if version not in variable_traces:
                variable_traces[version] = ValueTraceEscapedDefined(self.owner, current)

            self.markCurrentVariableTrace(variable, version)

    def markClosureVariableAsUnknown(self, variable):
        version = self.variable_actives[variable]
        variable_traces = self.variable_traces[variable]
        current = variable_traces[version]

        if not current.isUnknownTrace():
            # Unknown traces are div 3 rem 2.
            version = version // 3 * 3 + 2

            if version not in variable_traces:
                variable_traces[version] = ValueTraceUnknown(self.owner, current)

            self.markCurrentVariableTrace(variable, version)

    def markActiveVariableAsUnknown(self, variable):
        version = self.variable_actives[variable]

        if version % 3 is not 2:
            variable_traces = self.variable_traces[variable]
            current = variable_traces[version]

            if not current.isUnknownOrVeryTrustedTrace():
                # Unknown traces are div 3 rem 2.
                version = version // 3 * 3 + 2

                if version not in variable_traces:
                    variable_traces[version] = ValueTraceUnknown(self.owner, current)

                self.markCurrentVariableTrace(variable, version)

    def markActiveVariableAsLoopMerge(
        self,
        loop_node,
        current,
        variable,
        shapes,
        incomplete,
        value_identity_stable,
        must_have_value,
    ):
        if incomplete:
            result = ValueTraceLoop(
                loop_node,
                current,
                shapes,
                shapes_incomplete=True,
                value_identity_stable=value_identity_stable,
                must_have_value=must_have_value,
            )
        else:
            # TODO: Empty is a missing optimization somewhere, but it also happens that
            # a variable is getting released in a loop.
            if not shapes:
                shapes.add(tshape_uninitialized)

            result = ValueTraceLoop(
                loop_node,
                current,
                shapes,
                shapes_incomplete=False,
                value_identity_stable=value_identity_stable,
                must_have_value=must_have_value,
            )

        version = variable.allocateTargetNumber()
        self.variable_traces[variable][version] = result

        self.markCurrentVariableTrace(variable, version)

        self.loop_variables[variable].add(loop_node)

        return result

    @staticmethod
    def signalChange(tags, source_ref, message):
        # This is monkey patched from another module. pylint: disable=I0021,not-callable
        signalChange(tags, source_ref, message)

    @staticmethod
    def mustAlias(a, b):
        if a.isExpressionVariableRef() and b.isExpressionVariableRef():
            return a.getVariable() is b.getVariable()

        return False

    @staticmethod
    def mustNotAlias(a, b):
        # TODO: Handle non-constant expressions that definitely do not alias.
        if a.isExpressionConstantRef() and b.isExpressionConstantRef():
            return a.isMutable() or b.isMutable()

        return False

    def onExceptionStateAccess(self):
        self.exception_state.addUsage()

    def onExceptionStatePublish(self, node):
        self.exception_state, trace = self.exception_state.onPublish(node)
        return trace

    def onExceptionStatePreserve(self, node):
        self.exception_state, trace = self.exception_state.onPreserve(node)
        return trace

    def onExceptionStateRestore(self, node):
        self.exception_state, trace = self.exception_state.onRestore(node)
        return trace

    def mergeExceptionStateBranches2(self, collection1, collection2):
        state = collection1.exception_state
        other = collection2.exception_state

        if state is other:
            self.exception_state = state
        else:
            self.exception_state = mergeExceptionStates((collection1, collection2))

    def mergeExceptionStateBranches(self, collections):
        state = collections[0].exception_state

        for collection in collections:
            if collection.exception_state is not state:
                self.exception_state = mergeExceptionStates(collections)
                return

        self.exception_state = state

    def hasSameExceptionState(self, other):
        return (
            self.exception_state is other.exception_state
            or self.exception_state.isEqual(other.exception_state)
        )

    def onControlFlowEscape(self, node):
        # TODO: One day, we should trace which nodes exactly cause a variable
        # to be considered escaped, pylint: disable=unused-argument
        if self.exception_state.published:
            self.onExceptionStateAccess()

        if self.has_unescaped_variables:
            for variable in self.variable_escapable:
                if variable in self.variable_actives:
                    variable.onControlFlowEscape(self)

            self.has_unescaped_variables = False

    def removeKnowledge(self, node):
        if node.isExpressionVariableRef():
            node.variable.removeKnowledge(self)
        elif node.isExpressionConditional():
            self.removeKnowledge(node.subnode_expression_yes)
            self.removeKnowledge(node.subnode_expression_no)
        elif node.isExpressionConditionalBool():
            self.removeKnowledge(node.subnode_left)
            self.removeKnowledge(node.subnode_right)

    def onValueEscapeStr(self, node):
        # TODO: We can ignore these for now.
        pass

    def removeAllKnowledge(self):
        for variable in self.variable_actives:
            variable.removeAllKnowledge(self)

    def _onVariableSetPreviousRelease(self, variable_trace):
        # The previous value is released after the new value is stored, and
        # its "__del__" may run code that assigns variables, this one too.
        if variable_trace.previous.getReleaseEscape().isControlFlowEscape():
            self.onControlFlowEscape(variable_trace.getAssignNode())

    def onVariableSet(self, variable, version, assign_node):
        variable_trace = ValueTraceAssign(
            self.owner,
            assign_node,
            self.getVariableCurrentTrace(variable),
        )

        self.variable_traces[variable][version] = variable_trace
        self.markCurrentVariableTrace(variable, version)
        self._onVariableSetPreviousRelease(variable_trace)

        return variable_trace

    def onVariableSetAliasing(self, variable, version, assign_node, source):
        other_variable_trace = source.variable_trace

        if other_variable_trace.isAssignTraceVeryTrusted():
            return self.onVariableSetToVeryTrustedValue(
                variable=variable, version=version, assign_node=assign_node
            )
        elif isinstance(other_variable_trace, ValueTraceAssignUnescapable):
            return self.onVariableSetToUnescapableValue(
                variable=variable, version=version, assign_node=assign_node
            )
        else:
            result = self.onVariableSet(
                variable=variable, version=version, assign_node=assign_node
            )

            self.removeKnowledge(source)

            return result

    def onVariableSetToUnescapableValue(self, variable, version, assign_node):
        variable_trace = ValueTraceAssignUnescapable(
            self.owner,
            assign_node,
            self.getVariableCurrentTrace(variable),
        )

        self.variable_traces[variable][version] = variable_trace
        self.markCurrentVariableTrace(variable, version)
        self._onVariableSetPreviousRelease(variable_trace)

        return variable_trace

    def onVariableSetToVeryTrustedValue(self, variable, version, assign_node):
        variable_trace = ValueTraceAssignVeryTrusted(
            self.owner,
            assign_node,
            self.getVariableCurrentTrace(variable),
        )

        self.variable_traces[variable][version] = variable_trace
        self.markCurrentVariableTrace(variable, version)
        self._onVariableSetPreviousRelease(variable_trace)

        return variable_trace

    def onVariableSetToUnescapablePropagatedValue(
        self, variable, version, assign_node, replacement
    ):
        variable_trace = ValueTraceAssignUnescapablePropagated(
            self.owner,
            assign_node,
            self.getVariableCurrentTrace(variable),
            replacement,
        )

        self.variable_traces[variable][version] = variable_trace
        self.markCurrentVariableTrace(variable, version)
        self._onVariableSetPreviousRelease(variable_trace)

        return variable_trace

    def onVariableSetTracked(self, variable, version, assign_node):
        variable_trace = ValueTraceAssignTracked(
            self.owner,
            assign_node,
            self.getVariableCurrentTrace(variable),
        )

        self.variable_traces[variable][version] = variable_trace
        self.markCurrentVariableTrace(variable, version)
        self._onVariableSetPreviousRelease(variable_trace)

        return variable_trace

    def onVariableDel(self, variable, version, del_node):
        old_trace = self.getVariableCurrentTrace(variable)

        old_trace.onDelUsage(del_node)

        # TODO: Annotate value content as escaped.
        variable_trace = ValueTraceDeleted(
            self.owner,
            old_trace,
            del_node,
        )

        self.variable_traces[variable][version] = variable_trace
        self.markCurrentVariableTrace(variable, version)

        return variable_trace

    def onLocalsUsage(self, locals_scope):
        self.onLocalsDictEscaped(locals_scope)

        result = []

        for variable in locals_scope.getLocalsRelevantVariables():
            if variable.isLocalVariable() and variable in self.variable_actives:
                variable_trace = self.getVariableTraceForRead(variable)

                variable_trace.addNameUsage()
                result.append((variable, variable_trace))

        return result

    def onVariableContentEscapes(self, variable):
        self.markActiveVariableAsEscaped(variable)

    def onExpression(self, expression, allow_none=False):
        if expression is None and allow_none:
            return None

        parent = expression.parent

        # Now compute this expression, allowing it to replace itself with
        # something else as part of a local peep hole optimization.
        new_node, change_tags, change_desc = expression.computeExpressionRaw(self)

        if change_tags is not None:
            # This is mostly for tracing and indication that a change occurred
            # and it may be interesting to look again.
            self.signalChange(change_tags, expression.getSourceReference(), change_desc)

        if new_node is not expression:
            parent.replaceChild(expression, new_node)

        return new_node

    def onStatement(self, statement):
        try:
            new_statement, change_tags, change_desc = statement.computeStatement(self)

            if new_statement is not statement:
                self.signalChange(
                    change_tags, statement.getSourceReference(), change_desc
                )

            return new_statement
        except Exception:
            printError(
                "Problem with statement at %s:\n-> %s"
                % (
                    statement.source_ref.getAsString(),
                    readSourceLine(statement.source_ref),
                )
            )
            raise

    def computedStatementResult(self, statement, change_tags, change_desc):
        """Make sure the replacement statement is computed.

        Use this when a replacement statement needs to be seen by the trace
        collection and be computed, without causing any duplication, but where
        otherwise there would be loss of annotated effects.
        """
        new_statement = statement.computeStatement(self)

        if new_statement[0] is not statement:
            self.signalChange(change_tags, statement.getSourceReference(), change_desc)

            return new_statement
        else:
            return statement, change_tags, change_desc

    def computedExpressionResult(self, expression, change_tags, change_desc):
        """Make sure the replacement expression is computed.

        Use this when a replacement expression needs to be seen by the trace
        collection and be computed, without causing any duplication, but where
        otherwise there would be loss of annotated effects.

        This may e.g. be true for nodes that need an initial run to know their
        exception result and type shape.
        """
        new_expression = expression.computeExpression(self)

        if new_expression[0] is not expression:
            self.signalChange(change_tags, expression.getSourceReference(), change_desc)

            return new_expression
        else:
            return expression, change_tags, change_desc

    def computedExpressionResultRaw(self, expression, change_tags, change_desc):
        """Make sure the replacement expression is computed without auto-computing subnodes."""
        new_expression = expression.computeExpressionRaw(self)

        if new_expression[0] is not expression:
            self.signalChange(change_tags, expression.getSourceReference(), change_desc)

            return new_expression
        else:
            return expression, change_tags, change_desc

    def mergeBranches(self, collection_yes, collection_no):
        """Merge two alternative branches into this trace."""

        # pylint: disable=too-many-branches

        if collection_yes is None:
            if collection_no is not None:
                collection1 = self
                collection2 = collection_no

                if collection1.variable_actives is collection2.variable_actives:
                    self.mergeExceptionStateBranches2(collection1, collection2)
                    return
            else:
                return
        elif collection_no is None:
            collection1 = self
            collection2 = collection_yes

            if collection1.variable_actives is collection2.variable_actives:
                self.mergeExceptionStateBranches2(collection1, collection2)
                return
        else:
            collection1 = collection_yes
            collection2 = collection_no

            if collection1.variable_actives == collection2.variable_actives:
                self.replaceBranch(collection1)
                self.mergeExceptionStateBranches2(collection1, collection2)

                return

        _merge_counts[2] += 1

        # They must have the same content only or else some bug occurred.
        if states.is_debug and len(collection1.variable_actives) != len(
            collection2.variable_actives
        ):
            for variable, version in iterItems(collection1.variable_actives):
                if variable not in collection2.variable_actives:
                    print("Only in collection1", variable, version)

            for variable, version in iterItems(collection2.variable_actives):
                if variable not in collection1.variable_actives:
                    print("Only in collection2", variable, version)

            assert False

        has_unescaped_variables = (
            collection1.has_unescaped_variables or collection2.has_unescaped_variables
        )
        new_actives = collection1.variable_actives.copy()

        for variable, version in iterItems(collection1.variable_actives):
            other_version = collection2.variable_actives[variable]

            if version != other_version:
                variable_traces = self.variable_traces[variable]

                trace1 = variable_traces[version]
                trace2 = variable_traces[other_version]

                if version % 3 is 1 and trace1.previous is trace2:
                    pass
                elif other_version % 3 is 1 and trace2.previous is trace1:
                    version = other_version
                else:
                    version = self.addVariableMergeTrace2(variable, trace1, trace2)

                    has_unescaped_variables = True

                new_actives[variable] = version

        self.variable_actives = new_actives
        self.variable_actives_needs_copy = False

        # TODO: This could be avoided, if we detect no actual changes being present, but it might
        # be more costly.
        self.has_unescaped_variables = has_unescaped_variables
        self.mergeExceptionStateBranches2(collection1, collection2)

    def mergeMultipleBranches(self, collections):
        # pylint: disable=too-many-branches,too-many-locals

        merge_size = len(collections)

        if merge_size is 1:
            self.replaceBranch(collections[0])
            return
        elif merge_size is 2:
            return self.mergeBranches(*collections)

        _merge_counts[merge_size] += 1

        has_unescaped_variables = any(
            collection.has_unescaped_variables for collection in collections
        )

        first_actives = collections[0].variable_actives
        new_actives = first_actives.copy()
        other_actives = [collection.variable_actives for collection in collections[1:]]

        for variable, first_collection_version in first_actives.items():
            # Attempt optimistically that a variable is not influenced at
            # all by any of the branches we merge.
            for actives in other_actives:
                if actives[variable] != first_collection_version:
                    break
            else:
                continue

            versions = [first_collection_version]

            for actives in other_actives:
                version = actives[variable]

                if version not in versions:
                    versions.append(version)

            versions.sort()

            traces = []
            escaped = []
            winner_version = None

            variable_traces = self.variable_traces[variable]

            for version in versions:
                trace = variable_traces[version]

                if version % 3 is 1:
                    winner_version = version
                    escaped_trace = trace.previous

                    if escaped_trace in traces:
                        traces.remove(escaped_trace)

                    escaped.append(escaped_trace)
                    traces.append(trace)
                else:
                    if trace not in escaped:
                        traces.append(trace)

            trace_count = len(traces)

            if trace_count is 1:
                version = winner_version
                assert winner_version is not None
            elif trace_count is 2:
                version = self.addVariableMergeTrace2(variable, traces[0], traces[1])

                has_unescaped_variables = True
            else:
                version = self.addVariableMergeMultipleTrace(
                    variable,
                    traces,
                )

                has_unescaped_variables = True

            new_actives[variable] = version

        self.variable_actives = new_actives
        self.variable_actives_needs_copy = False

        # TODO: This could be avoided, if we detect no actual changes being present, but it might
        # be more costly.
        self.has_unescaped_variables = has_unescaped_variables
        self.mergeExceptionStateBranches(collections)

    def replaceBranch(self, collection_replace):
        self.variable_actives = collection_replace.variable_actives
        self.variable_actives_needs_copy = (
            collection_replace.variable_actives_needs_copy
        )
        self.has_unescaped_variables = collection_replace.has_unescaped_variables
        self.exception_state = collection_replace.exception_state

        # Make the old one unusable.
        collection_replace.variable_actives = None

        _merge_counts[1] += 1

    def onLoopBreak(self, collection):
        return self.parent.onLoopBreak(collection)

    def onLoopContinue(self, collection):
        return self.parent.onLoopContinue(collection)

    def onFunctionReturn(self, collection):
        return self.parent.onFunctionReturn(collection)

    def onExceptionRaiseExit(self, raisable_exceptions, collection=None):
        if collection is None:
            collection = self

        return self.parent.onExceptionRaiseExit(raisable_exceptions, collection)

    def onExceptionReraiseExit(self, collection=None):
        if collection is None:
            collection = self

        return self.parent.onExceptionReraiseExit(collection)

    def getLoopBreakCollections(self):
        return self.parent.getLoopBreakCollections()

    def getLoopContinueCollections(self):
        return self.parent.getLoopContinueCollections()

    def getFunctionReturnCollections(self):
        return self.parent.getFunctionReturnCollections()

    def getExceptionRaiseCollections(self):
        return self.parent.getExceptionRaiseCollections()

    def makeAbortStackContext(
        self, catch_breaks, catch_continues, catch_returns, catch_exceptions
    ):
        return self.parent.makeAbortStackContext(
            catch_breaks=catch_breaks,
            catch_continues=catch_continues,
            catch_returns=catch_returns,
            catch_exceptions=catch_exceptions,
        )

    def getCompileTimeComputationResult(
        self, node, computation, description, user_provided=False
    ):
        new_node, change_tags, message = getComputationResult(
            node=node,
            computation=computation,
            description=description,
            user_provided=user_provided,
        )

        if change_tags == "new_raise":
            self.onExceptionRaiseExit(BaseException)
        elif new_node is node and node.mayRaiseException(BaseException):
            self.onExceptionRaiseExit(BaseException)

        return new_node, change_tags, message

    def addOutlineFunction(self, outline):
        self.parent.addOutlineFunction(outline)

    def getVeryTrustedModuleVariables(self):
        return self.parent.getVeryTrustedModuleVariables()

    def updateVeryTrustedModuleVariable(self, variable, old_node, new_node):
        return self.parent.updateVeryTrustedModuleVariable(variable, old_node, new_node)

    def onUsedFunction(self, function_body):
        return self.parent.onUsedFunction(function_body)

    def onModuleUsageAttempts(self, module_usage_attempts):
        self.parent.onModuleUsageAttempts(module_usage_attempts)

    def onModuleUsageAttempt(self, module_usage_attempt):
        self.parent.onModuleUsageAttempt(module_usage_attempt)

    def onDistributionUsed(self, distribution_name, node, success):
        self.parent.onDistributionUsed(
            distribution_name=distribution_name, node=node, success=success
        )

    # TODO: Reuse start traces across passes from "old_collection" by resetting their state.
    def initVariableUnknown(self, variable, old_collection):
        # pylint: disable=unused-argument
        trace = ValueTraceStartUnknown(self.owner)

        # Unknown traces are div 3 rem 2.
        self.variable_traces[variable][-1] = trace
        self.variable_actives[variable] = -1

        return trace

    def initVariableModule(self, variable, old_collection):
        # pylint: disable=unused-argument
        trace = ValueTraceStartUnknown(self.owner)

        # Unknown traces are div 3 rem 2.
        self.variable_traces[variable][-1] = trace
        self.variable_actives[variable] = -1

        return trace

    def initVariableInit(self, variable, old_collection):
        # pylint: disable=unused-argument
        trace = ValueTraceStartInit(self.owner)

        self.variable_traces[variable][0] = trace
        self.variable_actives[variable] = 0

        return trace

    def initVariableInitStarArgs(self, variable, old_collection):
        # pylint: disable=unused-argument
        trace = ValueTraceStartInitStarArgs(self.owner)

        self.variable_traces[variable][0] = trace
        self.variable_actives[variable] = 0

        return trace

    def initVariableInitStarDict(self, variable, old_collection):
        # pylint: disable=unused-argument
        trace = ValueTraceStartInitStarDict(self.owner)

        self.variable_traces[variable][0] = trace
        self.variable_actives[variable] = 0

        return trace

    def initVariableUninitialized(self, variable, old_collection):
        # pylint: disable=unused-argument
        trace = ValueTraceStartUninitialized(self.owner)

        self.variable_traces[variable][0] = trace
        self.variable_actives[variable] = 0

        return trace

    def initVariableUninitializedLate(self, variable):
        trace = ValueTraceStartUninitialized(self.owner)

        self.variable_traces[variable][0] = trace
        variable.setTracesForUserFirst(self.owner, self.variable_traces[variable])

        return trace

    def onDelayedWork(self, node, function, old_desc, describe_new_node):
        self.parent.onDelayedWork(node, function, old_desc, describe_new_node)


class TraceCollectionBranch(CollectionUpdateMixin, TraceCollectionBase):
    __slots__ = (
        "variable_traces",
        "loop_variables",
    )

    def __init__(self, name, parent):
        TraceCollectionBase.__init__(
            self,
            owner=parent.owner,
            name=name,
            parent=parent,
            exception_state=parent.exception_state,
        )

        # If it gets modified, it will copy the snapshot state for us, so this
        # stays in tact.
        self.variable_actives = parent.variable_actives
        parent.variable_actives_needs_copy = True

        self.variable_escapable = parent.variable_escapable
        self.has_unescaped_variables = parent.has_unescaped_variables
        self.needs_frame_locals_proxy = parent.needs_frame_locals_proxy

        # For quick access without going to parent.
        self.variable_traces = parent.variable_traces
        self.loop_variables = parent.loop_variables

    def computeBranch(self, branch):
        result = branch.computeStatementsSequence(self)

        if result is not branch:
            branch.parent.replaceChild(branch, result)

        return result


class TraceCollectionSnapshot(CollectionUpdateMixin, TraceCollectionBase):
    __slots__ = (
        "variable_traces",
        "loop_variables",
    )

    def __init__(self, name, parent):
        TraceCollectionBase.__init__(
            self,
            owner=parent.owner,
            name=name,
            parent=parent,
            exception_state=parent.exception_state,
        )

        # If it gets modified, it will copy the snapshot state for us, so this
        # stays in tact.
        self.variable_actives = parent.variable_actives
        parent.variable_actives_needs_copy = True

        self.variable_escapable = parent.variable_escapable
        self.has_unescaped_variables = parent.has_unescaped_variables
        self.needs_frame_locals_proxy = parent.needs_frame_locals_proxy

        # For quick access without going to parent.
        self.variable_traces = parent.variable_traces
        self.loop_variables = parent.loop_variables


class TraceCollectionFunction(CollectionStartPointMixin, TraceCollectionBase):
    __slots__ = (
        "variable_traces",
        "loop_variables",
        "break_collections",
        "continue_collections",
        "return_collections",
        "exception_collections",
        "outline_functions",
        "very_trusted_module_variables",
        "delayed_work",
    )

    def __init__(self, parent, old_collection, function_body):
        # pylint: disable=too-many-branches

        CollectionStartPointMixin.__init__(self)

        TraceCollectionBase.__init__(
            self,
            owner=function_body,
            name=function_body.getCodeName(),
            parent=parent,
            exception_state=ExceptionState(),
        )

        if parent is not None:
            self.very_trusted_module_variables = parent.getVeryTrustedModuleVariables()
        else:
            self.very_trusted_module_variables = ()

        if function_body.isExpressionFunctionBody():
            parameters = function_body.getParameters()

            for parameter_variable in parameters.getTopLevelVariables():
                self.initVariableInit(parameter_variable, old_collection)
                self.variable_escapable.add(parameter_variable)

            list_star_variable = parameters.getListStarArgVariable()
            if list_star_variable is not None:
                self.initVariableInitStarArgs(list_star_variable, old_collection)
                self.variable_escapable.add(list_star_variable)

            dict_star_variable = parameters.getDictStarArgVariable()
            if dict_star_variable is not None:
                self.initVariableInitStarDict(dict_star_variable, old_collection)
                self.variable_escapable.add(dict_star_variable)

        for closure_variable in function_body.getClosureVariables():
            if closure_variable not in self.variable_actives:
                self.initVariableUnknown(closure_variable, old_collection)

                if closure_variable.isLocalVariable():
                    self.variable_escapable.add(closure_variable)

        for local_variable in function_body.getLocalVariables():
            if local_variable not in self.variable_actives:
                self.initVariableUninitialized(local_variable, old_collection)
                self.variable_escapable.add(local_variable)

        for module_variable in function_body.getModuleVariables():
            self.initVariableModule(module_variable, old_collection)
            self.variable_escapable.add(module_variable)

        for temp_variable in function_body.getTempVariablesInline():
            self.initVariableUninitialized(temp_variable, old_collection)

        # TODO: Have special function type for exec functions stuff.
        locals_scope = function_body.getLocalsScope()

        if locals_scope is not None:
            if not locals_scope.isMarkedForPropagation():
                for locals_dict_variable in locals_scope.variables.values():
                    self.initVariableUninitialized(locals_dict_variable, old_collection)
            else:
                function_body.locals_scope = None

        self.has_unescaped_variables = True

    def initVariableModule(self, variable, old_collection):
        trusted_node = self.very_trusted_module_variables.get(variable)

        if trusted_node is None:
            return TraceCollectionBase.initVariableModule(
                self, variable, old_collection
            )

        assign_trace = ValueTraceAssignStartVeryTrusted(
            self.owner,
            trusted_node.getParent(),
        )

        # TODO: Make very trusted assign traces also div recognized by expanding
        # to div 4.
        self.variable_traces[variable][0] = assign_trace
        self.variable_actives[variable] = 0

        return assign_trace


class TraceCollectionPureFunction(TraceCollectionFunction):
    """Pure functions don't feed their parent."""

    __slots__ = ("used_functions",)

    def __init__(self, old_collection, function_body):
        TraceCollectionFunction.__init__(
            self,
            parent=None,
            old_collection=old_collection,
            function_body=function_body,
        )

        self.used_functions = OrderedSet()

    def getUsedFunctions(self):
        return self.used_functions

    def onUsedFunction(self, function_body):
        self.used_functions.add(function_body)

        TraceCollectionFunction.onUsedFunction(self, function_body=function_body)


class TraceCollectionModule(CollectionStartPointMixin, TraceCollectionBase):
    __slots__ = (
        "variable_traces",
        "loop_variables",
        "break_collections",
        "continue_collections",
        "return_collections",
        "exception_collections",
        "outline_functions",
        "very_trusted_module_variables",
        "module_usage_attempts",
        "distribution_names",
        "delayed_work",
    )

    def __init__(self, module, very_trusted_module_variables, old_collection):
        assert module.isCompiledPythonModule(), module

        CollectionStartPointMixin.__init__(self)

        TraceCollectionBase.__init__(
            self,
            owner=module,
            name=module.getFullName(),
            parent=None,
            exception_state=ExceptionState(),
        )

        self.very_trusted_module_variables = very_trusted_module_variables

        # Attempts to use a module in this module.
        self.module_usage_attempts = OrderedSet()

        # Attempts to use a distribution in this module.
        self.distribution_names = OrderedDict()

        for module_variable in module.locals_scope.getLocalsRelevantVariables():
            self.initVariableModule(module_variable, old_collection)
            self.variable_escapable.add(module_variable)

        for temp_variable in module.getTempVariablesInline():
            self.initVariableUninitialized(temp_variable, old_collection)

        self.has_unescaped_variables = True

    def getVeryTrustedModuleVariables(self):
        return self.very_trusted_module_variables

    def updateVeryTrustedModuleVariables(self, very_trusted_module_variables):
        result = self.very_trusted_module_variables != very_trusted_module_variables

        self.very_trusted_module_variables = very_trusted_module_variables

        return result

    def getModuleUsageAttempts(self):
        return self.module_usage_attempts

    def onModuleUsageAttempts(self, module_usage_attempts):
        self.module_usage_attempts.update(module_usage_attempts)

    def onModuleUsageAttempt(self, module_usage_attempt):
        self.module_usage_attempts.add(module_usage_attempt)

    def getUsedDistributions(self):
        return self.distribution_names

    def onDistributionUsed(self, distribution_name, node, success):
        if not success:
            inclusion_logger.info_to_file_only(
                "Cannot find distribution '%s' at '%s', expect potential run time problem, unless this is unused code."
                % (distribution_name, node.source_ref.getAsString())
            )

        self.distribution_names[distribution_name] = success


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
