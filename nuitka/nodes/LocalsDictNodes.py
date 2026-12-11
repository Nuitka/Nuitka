#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nodes that deal with locals, as dict or mapping."""

from nuitka.optimizations.TraceCollections import TraceCollectionBranch
from nuitka.PythonVersions import python_version
from nuitka.tree.ReformulationTryFinallyStatements import (
    makeTryFinallyStatement,
)
from nuitka.tree.TreeHelpers import (
    makeStatementsSequence,
    makeStatementsSequenceFromStatement,
)

from .CallNodes import makeExpressionCall
from .ChildrenHavingMixins import (
    ChildrenExpressionLocalsVariableRefOrFallbackMixin,
)
from .ConditionalNodes import ExpressionConditional, makeStatementConditional
from .ContainerMakingNodes import makeExpressionMakeTuple
from .DictionaryNodes import makeExpressionMakeDict
from .ExpressionBases import ExpressionBase
from .ExpressionBasesGenerated import (
    ExpressionClassMappingVariableRefOrFallbackBase,
)
from .GlobalsLocalsNodes import ExpressionBuiltinLocalsRef
from .KeyValuePairNodes import (
    makeExpressionKeyValuePair,
    makeExpressionKeyValuePairConstantKey,
)
from .NodeBases import StatementBase
from .OutlineNodes import ExpressionOutlineBody
from .ReturnNodes import makeStatementReturn
from .StatementBasesGenerated import (
    StatementLocalsDictOperationSetBase,
    StatementSetLocalsBase,
    StatementSetLocalsDictionaryBase,
)
from .VariableAssignNodes import makeStatementAssignmentVariable
from .VariableDelNodes import makeStatementDelVariable
from .VariableRefNodes import ExpressionTempVariableRef
from .VariableReleaseNodes import (
    makeStatementReleaseVariable,
    makeStatementsReleaseVariables,
)


class ExpressionLocalsVariableRefOrFallback(
    ChildrenExpressionLocalsVariableRefOrFallbackMixin, ExpressionBase
):
    kind = "EXPRESSION_LOCALS_VARIABLE_REF_OR_FALLBACK"

    named_children = ("fallback",)

    __slots__ = ("locals_scope", "variable", "variable_trace")

    def __init__(self, locals_scope, variable_name, fallback, source_ref):
        assert locals_scope is not None

        ChildrenExpressionLocalsVariableRefOrFallbackMixin.__init__(
            self, fallback=fallback
        )

        ExpressionBase.__init__(self, source_ref)

        self.locals_scope = locals_scope
        self.variable = locals_scope.getLocalsDictVariable(variable_name)

        self.variable_trace = None

    def finalize(self):
        ChildrenExpressionLocalsVariableRefOrFallbackMixin.finalize(self)

        del self.locals_scope
        del self.variable
        del self.variable_trace

    def getDetails(self):
        return {
            "locals_scope": self.locals_scope,
            "variable_name": self.getVariableName(),
        }

    def getVariableName(self):
        return self.variable.getName()

    def getVariable(self):
        return self.variable

    def setVariable(self, variable):
        assert variable.isLocalsDictVariable(), variable
        assert self.variable_trace is None, self

        self.variable = variable

    def getLocalsDictScope(self):
        return self.locals_scope

    def computeExpressionRaw(self, trace_collection):
        variable_trace = self.variable_trace = trace_collection.getVariableCurrentTrace(
            variable=self.variable
        )

        replacement = variable_trace.getReplacementNode(self)

        if replacement is not None:
            trace_collection.signalChange(
                "new_expression",
                self.source_ref,
                "Value propagated for '%s' from '%s'."
                % (
                    self.variable.getName(),
                    replacement.getSourceReference().getAsString(),
                ),
            )

            return replacement.computeExpressionRaw(trace_collection)

        # TODO: Split exec locals variable references out to distinct node type.
        no_exec = (
            not self.locals_scope.isUnoptimizedFunctionScope()
            and not self.locals_scope.isPreventedPropagation()
        )

        if no_exec:
            if variable_trace.isUnknownTrace():
                if self.subnode_fallback.hasVeryTrustedValue():
                    return trace_collection.computedExpressionResultRaw(
                        expression=self.subnode_fallback,
                        change_tags="var_usage",
                        change_desc="Name '%s' with hard value referenced in class not considering class dictionary."
                        % self.variable.getName(),
                    )
                elif self.subnode_fallback.isExpressionVariableRef():
                    fallback_variable_trace = trace_collection.getVariableCurrentTrace(
                        variable=self.subnode_fallback.getVariable()
                    )

                    if fallback_variable_trace is not None:
                        trusted_node = (
                            fallback_variable_trace.getAttributeNodeVeryTrusted()
                        )

                        if trusted_node is not None:
                            return trace_collection.computedExpressionResultRaw(
                                expression=self.subnode_fallback,
                                change_tags="var_usage",
                                change_desc="Name '%s' with hard value referenced in class not considering class dictionary."
                                % self.variable.getName(),
                            )
            else:
                if no_exec and variable_trace.mustNotHaveValue():
                    return trace_collection.computedExpressionResultRaw(
                        expression=self.subnode_fallback,
                        change_tags="new_expression",
                        change_desc="Name '%s' cannot be in locals dict."
                        % self.variable.getName(),
                    )

                if no_exec and variable_trace.mustHaveValue():
                    trace_collection.signalChange(
                        "new_expression",
                        self.source_ref,
                        "Name '%s' must be in locals dict." % self.variable.getName(),
                    )

                    result = ExpressionLocalsVariableRef(
                        locals_scope=self.locals_scope,
                        variable_name=self.variable.getName(),
                        source_ref=self.source_ref,
                    )

                    return result.computeExpressionRaw(trace_collection)

        # This reference remains undecided and needs the class dictionary at
        # run time, so it cannot be replaced with a temporary variable during
        # forward propagation.
        self.locals_scope.preventLocalsDictPropagation()

        trace_collection.onExceptionRaiseExit(BaseException)

        branch_fallback = TraceCollectionBranch(
            parent=trace_collection, name="fallback node usage"
        )

        branch_fallback.onExpression(self.subnode_fallback)
        trace_collection.mergeBranches(branch_fallback, None)

        return self, None, None

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        trace_collection.onControlFlowEscape(self)

        variable_name = self.variable.getName()

        if variable_name in (
            "dir",
            "eval",
            "exec",
            "execfile",
            "locals",
            "vars",
        ):
            if (
                self.subnode_fallback.isExpressionVariableRef()
                and self.subnode_fallback.getVariable().isIncompleteModuleVariable()
            ):
                trace_collection.onLocalsUsage(self.getLocalsDictScope())
            elif (
                self.subnode_fallback.isExpressionBuiltinRef()
                or self.subnode_fallback.isExpressionConstantTypeRef()
            ):
                trace_collection.onLocalsUsage(self.getLocalsDictScope())

                if (call_args is None or call_args.isExpressionConstantRef()) and (
                    call_kw is None or call_kw.isExpressionConstantRef()
                ):
                    result = _makeUncertainLocalsDictCallConditional(call_node)

                    return (
                        result,
                        "new_expression",
                        "Moved call of uncertain dict variable '%s' to inside."
                        % variable_name,
                    )
                else:
                    trace_collection.onDelayedWork(
                        call_node,
                        _makeUncertainLocalsDictCallOutline,
                        "call of uncertain dict variable '%s'" % variable_name,
                        _describeUncertainLocalsDictCallOutline,
                    )

        return call_node, None, None

    def mayRaiseException(self, exception_type):
        if not self.locals_scope.hasShapeDictionaryExact():
            return True

        return self.subnode_fallback.mayRaiseException(exception_type)


def _bindCallExpr(name, expr, bind_temp):
    if expr.isExpressionConstantRef():
        return expr.makeClone(), expr

    tmp_var = bind_temp(name, expr)
    source_ref = expr.getSourceReference()

    return (
        ExpressionTempVariableRef(variable=tmp_var, source_ref=source_ref),
        ExpressionTempVariableRef(variable=tmp_var, source_ref=source_ref),
    )


def _bindCallArgs(call_args, bind_temp):
    if call_args is None:
        return None, None
    elif call_args.isExpressionConstantRef():
        return call_args.makeClone(), call_args
    elif call_args.isExpressionMakeTuple():
        yes_elements = []
        no_elements = []

        for count, element in enumerate(call_args.subnode_elements, 1):
            yes_el, no_el = _bindCallExpr("arg_%d" % count, element, bind_temp)
            yes_elements.append(yes_el)
            no_elements.append(no_el)

        return (
            makeExpressionMakeTuple(
                elements=tuple(yes_elements), source_ref=call_args.source_ref
            ),
            makeExpressionMakeTuple(
                elements=tuple(no_elements), source_ref=call_args.source_ref
            ),
        )
    else:
        return _bindCallExpr("args", call_args, bind_temp)


def _bindCallKw(call_kw, bind_temp):
    if call_kw is None:
        return None, None
    elif call_kw.isExpressionConstantRef():
        return call_kw.makeClone(), call_kw
    elif call_kw.isExpressionMakeDict():
        yes_pairs = []
        no_pairs = []

        for count, pair in enumerate(call_kw.subnode_pairs, 1):
            if pair.isExpressionKeyValuePairConstantKeyValue():
                yes_pairs.append(pair.makeClone())
                no_pairs.append(pair)
            elif pair.isExpressionKeyValuePairConstantKey():
                key = pair.getKeyCompileTimeConstant()
                yes_val, no_val = _bindCallExpr(
                    "kw_val_%d" % count, pair.subnode_value, bind_temp
                )
                yes_pairs.append(
                    makeExpressionKeyValuePairConstantKey(key=key, value=yes_val)
                )
                no_pairs.append(
                    makeExpressionKeyValuePairConstantKey(key=key, value=no_val)
                )
            else:
                if python_version < 0x350:
                    yes_val, no_val = _bindCallExpr(
                        "kw_val_%d" % count, pair.subnode_value, bind_temp
                    )
                    yes_key, no_key = _bindCallExpr(
                        "kw_key_%d" % count, pair.subnode_key, bind_temp
                    )
                else:
                    yes_key, no_key = _bindCallExpr(
                        "kw_key_%d" % count, pair.subnode_key, bind_temp
                    )
                    yes_val, no_val = _bindCallExpr(
                        "kw_val_%d" % count, pair.subnode_value, bind_temp
                    )

                yes_pairs.append(makeExpressionKeyValuePair(key=yes_key, value=yes_val))
                no_pairs.append(makeExpressionKeyValuePair(key=no_key, value=no_val))

        return (
            makeExpressionMakeDict(
                pairs=tuple(yes_pairs), source_ref=call_kw.source_ref
            ),
            makeExpressionMakeDict(
                pairs=tuple(no_pairs), source_ref=call_kw.source_ref
            ),
        )
    else:
        return _bindCallExpr("kw", call_kw, bind_temp)


def _makeUncertainLocalsDictCallConditional(call_node):
    called = call_node.subnode_called
    locals_scope = called.locals_scope
    variable_name = called.variable.getName()
    source_ref = called.source_ref

    call_args = call_node.subnode_args
    call_kw = call_node.subnode_kwargs

    yes_call = makeExpressionCall(
        called=ExpressionLocalsVariableRef(
            locals_scope=locals_scope,
            variable_name=variable_name,
            source_ref=source_ref,
        ),
        args=call_args.makeClone() if call_args is not None else None,
        kw=call_kw.makeClone() if call_kw is not None else None,
        source_ref=call_node.source_ref,
    )

    no_call = makeExpressionCall(
        called=called.subnode_fallback,
        args=call_args,
        kw=call_kw,
        source_ref=call_node.source_ref,
    )

    return ExpressionConditional(
        condition=ExpressionLocalsVariableCheck(
            locals_scope=locals_scope,
            variable_name=variable_name,
            source_ref=source_ref,
        ),
        expression_yes=yes_call,
        expression_no=no_call,
        source_ref=source_ref,
    )


def _makeUncertainLocalsDictCallOutline(call_node):
    called = call_node.subnode_called
    source_ref = called.source_ref

    outline_body = ExpressionOutlineBody(
        provider=call_node.getParentVariableProvider(),
        name="locals_dict_call",
        source_ref=call_node.source_ref,
    )
    temp_scope = outline_body.getOutlineTempScope()

    temp_variables = []
    statements = []

    def bindTemp(name, value_node):
        tmp_var = outline_body.allocateTempVariable(
            temp_scope=temp_scope,
            name=name,
            temp_type="object",
            late=True,
        )
        temp_variables.append(tmp_var)
        statements.append(
            makeStatementAssignmentVariable(
                variable=tmp_var,
                source=value_node,
                source_ref=value_node.getSourceReference(),
            )
        )
        return tmp_var

    tmp_is_local = bindTemp(
        "is_local",
        ExpressionLocalsVariableCheck(
            locals_scope=called.locals_scope,
            variable_name=called.variable.getName(),
            source_ref=source_ref,
        ),
    )

    tmp_called = outline_body.allocateTempVariable(
        temp_scope=temp_scope,
        name="called",
        temp_type="object",
        late=True,
    )
    temp_variables.append(tmp_called)

    statements.append(
        makeStatementConditional(
            condition=ExpressionTempVariableRef(
                variable=tmp_is_local, source_ref=source_ref
            ),
            yes_branch=makeStatementAssignmentVariable(
                variable=tmp_called,
                source=ExpressionLocalsVariableRef(
                    locals_scope=called.locals_scope,
                    variable_name=called.variable.getName(),
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            ),
            no_branch=None,
            source_ref=source_ref,
        )
    )

    yes_args, no_args = _bindCallArgs(call_node.subnode_args, bindTemp)
    yes_kw, no_kw = _bindCallKw(call_node.subnode_kwargs, bindTemp)

    statements.append(
        makeStatementConditional(
            condition=ExpressionTempVariableRef(
                variable=tmp_is_local, source_ref=source_ref
            ),
            yes_branch=makeStatementReturn(
                expression=makeExpressionCall(
                    called=ExpressionTempVariableRef(
                        variable=tmp_called, source_ref=source_ref
                    ),
                    args=yes_args,
                    kw=yes_kw,
                    source_ref=call_node.source_ref,
                ),
                source_ref=call_node.source_ref,
            ),
            no_branch=makeStatementReturn(
                expression=makeExpressionCall(
                    called=called.subnode_fallback,
                    args=no_args,
                    kw=no_kw,
                    source_ref=call_node.source_ref,
                ),
                source_ref=call_node.source_ref,
            ),
            source_ref=call_node.source_ref,
        )
    )

    outline_body.setChildBody(
        makeStatementsSequenceFromStatement(
            statement=makeTryFinallyStatement(
                provider=outline_body,
                tried=makeStatementsSequence(
                    statements=statements, source_ref=call_node.source_ref
                ),
                final=makeStatementsSequence(
                    statements=makeStatementsReleaseVariables(
                        variables=tuple(reversed(temp_variables)),
                        source_ref=call_node.source_ref,
                    ),
                    source_ref=call_node.source_ref,
                ),
                source_ref=call_node.source_ref,
            )
        )
    )

    return outline_body


def _describeUncertainLocalsDictCallOutline(new_node):
    assert new_node.isExpressionOutlineBody(), new_node
    return "changed_variable_usage", "outlined conditional call"


class ExpressionClassMappingVariableRefOrFallback(
    ExpressionClassMappingVariableRefOrFallbackBase, ExpressionBase
):
    """Lookup of a name in a class namespace with closure or global fallback.

    Mirrors CPython's 'LOAD_FROM_DICT_OR_GLOBALS' and 'LOAD_FROM_DICT_OR_DEREF'
    for annotation scopes nested inside a class body.

    Notes:
        The mapping child is the class namespace, and the fallback child is
        either a closure or module variable reference for the same name.
    """

    kind = "EXPRESSION_CLASS_MAPPING_VARIABLE_REF_OR_FALLBACK"

    named_children = ("mapping", "fallback")
    node_attributes = ("variable_name",)

    def getVariableName(self):
        return self.variable_name

    def computeExpressionRaw(self, trace_collection):
        mapping = trace_collection.onExpression(self.subnode_mapping)

        if mapping.willRaiseAnyException():
            return (
                mapping,
                "new_raise",
                "Class mapping lookup base raises exception.",
            )

        trace_collection.onExceptionRaiseExit(BaseException)

        branch_fallback = TraceCollectionBranch(
            parent=trace_collection, name="class mapping fallback"
        )

        branch_fallback.onExpression(self.subnode_fallback)
        trace_collection.mergeBranches(branch_fallback, None)

        return self, None, None

    def computeExpression(self, trace_collection):
        assert False, self

    def mayRaiseException(self, exception_type):
        # The mapping lookup can raise for custom mappings, and the fallback
        # can raise a name error.
        return True


# TODO: Why is this unused.
class ExpressionLocalsMappingVariableRefOrFallback(
    ExpressionLocalsVariableRefOrFallback
):
    kind = "EXPRESSION_LOCALS_MAPPING_VARIABLE_REF_OR_FALLBACK"


class ExpressionLocalsVariableRef(ExpressionBase):
    kind = "EXPRESSION_LOCALS_VARIABLE_REF"

    __slots__ = "variable", "locals_scope", "variable_trace"

    def __init__(self, locals_scope, variable_name, source_ref):
        ExpressionBase.__init__(self, source_ref)

        self.locals_scope = locals_scope
        self.variable = locals_scope.getLocalsDictVariable(variable_name)

        self.variable_trace = None

    def finalize(self):
        del self.parent
        del self.locals_scope
        del self.variable
        del self.variable_trace

    def getDetails(self):
        return {
            "variable_name": self.getVariableName(),
            "locals_scope": self.locals_scope,
        }

    def getDetailsForDisplay(self):
        return {
            "locals_scope": self.locals_scope.getCodeName(),
            "variable_name": self.getVariableName(),
        }

    def getVariableName(self):
        return self.variable.getName()

    def getVariable(self):
        return self.variable

    def setVariable(self, variable):
        assert variable.isLocalsDictVariable(), variable
        assert self.variable_trace is None, self

        self.variable = variable

    def getLocalsDictScope(self):
        return self.locals_scope

    def onForwardPropagation(self, propagated_scopes):
        if self.locals_scope in propagated_scopes:
            variable_name = self.getVariableName()

            variable = self.locals_scope.allocateTempReplacementVariable(variable_name)

            result = ExpressionTempVariableRef(
                variable=variable, source_ref=self.source_ref
            )

            return (
                result,
                "new_expression",
                "Replaced dictionary reference of '%s' with temporary variable."
                % variable_name,
            )

        return self, None, None

    def computeExpressionRaw(self, trace_collection):
        self.variable_trace = trace_collection.getVariableCurrentTrace(
            variable=self.variable
        )

        replacement = self.variable_trace.getReplacementNode(self)

        if replacement is not None:
            trace_collection.signalChange(
                "new_expression",
                self.source_ref,
                "Value propagated for '%s' from '%s'."
                % (
                    self.variable.getName(),
                    replacement.getSourceReference().getAsString(),
                ),
            )

            return replacement.computeExpressionRaw(trace_collection)

        if not self.variable_trace.mustHaveValue():
            trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        trace_collection.onControlFlowEscape(self)
        return call_node, None, None

    def mayRaiseException(self, exception_type):
        return self.variable_trace is None or not self.variable_trace.mustHaveValue()


class ExpressionLocalsVariableCheck(ExpressionBase):
    kind = "EXPRESSION_LOCALS_VARIABLE_CHECK"

    __slots__ = "variable_name", "locals_scope"

    def __init__(self, locals_scope, variable_name, source_ref):
        self.variable_name = variable_name

        ExpressionBase.__init__(self, source_ref)

        self.locals_scope = locals_scope

    def finalize(self):
        del self.parent
        del self.locals_scope

    def getDetails(self):
        return {"locals_scope": self.locals_scope, "variable_name": self.variable_name}

    def getVariableName(self):
        return self.variable_name

    def getLocalsDictScope(self):
        return self.locals_scope

    def computeExpressionRaw(self, trace_collection):
        # This check requires the locals dict at runtime, escaping it prevents
        # forward propagation for both dict and mapping based class scopes.
        trace_collection.onLocalsDictEscaped(self.locals_scope)
        trace_collection.onExceptionRaiseExit(BaseException)

        assert not self.locals_scope.isMarkedForPropagation()
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class StatementLocalsDictOperationSet(StatementLocalsDictOperationSetBase):
    kind = "STATEMENT_LOCALS_DICT_OPERATION_SET"

    named_children = ("source",)
    node_attributes = ("locals_scope", "variable_name")
    auto_compute_handling = "operation,post_init"

    __slots__ = ("variable", "variable_version", "variable_trace")

    def postInitNode(self):
        self.variable = self.locals_scope.getLocalsDictVariable(
            variable_name=self.variable_name
        )
        self.variable_version = self.variable.allocateTargetNumber()
        self.variable_trace = None

    def finalize(self):
        del self.parent
        del self.locals_scope
        del self.variable
        del self.variable_trace

        if self.subnode_source is not None:
            self.subnode_source.finalize()
        del self.subnode_source

    def getDetails(self):
        return {
            "locals_scope": self.locals_scope,
            "variable_name": self.getVariableName(),
        }

    def getDetailsForDisplay(self):
        return {
            "locals_scope": self.locals_scope.getCodeName(),
            "variable_name": self.getVariableName(),
        }

    def getVariableName(self):
        return self.variable.getName()

    def getVariable(self):
        return self.variable

    def setVariable(self, variable):
        assert variable.isLocalsDictVariable(), variable
        assert self.variable_trace is None, self

        self.variable = variable
        self.variable_name = variable.getName()
        self.variable_version = variable.allocateTargetNumber()

    def getLocalsDictScope(self):
        return self.locals_scope

    def getTypeShape(self):
        return self.locals_scope.getMappingValueShape(self.variable)

    def onForwardPropagation(self, propagated_scopes):
        if self.locals_scope in propagated_scopes:
            variable_name = self.getVariableName()

            variable = self.locals_scope.allocateTempReplacementVariable(variable_name)

            source = self.subnode_source
            self.subnode_source = None

            result = makeStatementAssignmentVariable(
                source=source,
                variable=variable,
                source_ref=self.source_ref,
            )

            return (
                result,
                "new_statements",
                "Replaced dictionary assignment of '%s' with temporary variable assignment."
                % variable_name,
            )

        return self, None, None

    # TODO: This is ugly to overload, to be sure we work on not-yet visited expressions.
    def computeStatement(self, trace_collection):
        return StatementLocalsDictOperationSetBase.computeStatement(
            self, trace_collection
        )

    def computeStatementOperation(self, trace_collection):
        self.variable_trace = trace_collection.onVariableSet(
            variable=self.variable, version=self.variable_version, assign_node=self
        )

        if not self.locals_scope.hasShapeDictionaryExact():
            trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    if python_version >= 0x300:

        def mayRaiseException(self, exception_type):
            return (
                not self.locals_scope.hasShapeDictionaryExact()
                or self.subnode_source.mayRaiseException(exception_type)
            )

        def mayRaiseExceptionOperation(self):
            return not self.locals_scope.hasShapeDictionaryExact()

    else:

        def mayRaiseException(self, exception_type):
            return self.subnode_source.mayRaiseException(exception_type)

        @staticmethod
        def mayRaiseExceptionOperation():
            return False

    @staticmethod
    def getStatementNiceName():
        return "locals dictionary value set statement"


class StatementLocalsDictOperationDel(StatementBase):
    kind = "STATEMENT_LOCALS_DICT_OPERATION_DEL"

    __slots__ = (
        "variable",
        "variable_version",
        "previous_trace",
        "locals_scope",
        "tolerant",
    )

    def __init__(self, locals_scope, variable_name, tolerant, source_ref):
        assert type(variable_name) is str

        StatementBase.__init__(self, source_ref=source_ref)

        assert locals_scope is not None

        self.locals_scope = locals_scope

        self.variable = locals_scope.getLocalsDictVariable(variable_name)
        self.variable_version = self.variable.allocateTargetNumber()

        self.tolerant = tolerant

        self.previous_trace = None

    def finalize(self):
        del self.parent
        del self.locals_scope
        del self.variable
        del self.previous_trace

    def getDetails(self):
        return {
            "locals_scope": self.locals_scope,
            "variable_name": self.getVariableName(),
            "tolerant": self.tolerant,
        }

    def getDetailsForDisplay(self):
        return {
            "locals_scope": self.locals_scope.getCodeName(),
            "variable_name": self.getVariableName(),
            "tolerant": self.tolerant,
        }

    def isTolerant(self):
        return self.tolerant

    def getVariableName(self):
        return self.variable.getName()

    def getVariable(self):
        return self.variable

    def setVariable(self, variable):
        assert variable.isLocalsDictVariable(), variable
        assert self.previous_trace is None, self

        self.variable = variable
        self.variable_version = variable.allocateTargetNumber()

    def getLocalsDictScope(self):
        return self.locals_scope

    def onForwardPropagation(self, propagated_scopes):
        if self.locals_scope in propagated_scopes:
            variable_name = self.getVariableName()

            variable = self.locals_scope.allocateTempReplacementVariable(variable_name)

            result = makeStatementDelVariable(
                variable=variable, tolerant=self.tolerant, source_ref=self.source_ref
            )

            return (
                result,
                "new_statements",
                "Replaced dictionary del of '%s' with temporary variable."
                % variable_name,
            )

        return self, None, None

    def computeStatement(self, trace_collection):
        self.previous_trace = trace_collection.getVariableCurrentTrace(self.variable)

        # Deleting is usage of the value, and may call code on it. This is to inhibit
        # just removing it.
        self.previous_trace.addUsage()

        # Mappings can raise from the deletion itself, while an exact dictionary
        # only raises NameError for a name that was never set. Exceptions from
        # the value destructor are ignored by CPython.
        if not self.tolerant and (
            not self.locals_scope.hasShapeDictionaryExact()
            or not self.previous_trace.mustHaveValue()
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

        _variable_trace = trace_collection.onVariableDel(
            variable=self.variable, version=self.variable_version, del_node=self
        )

        trace_collection.onControlFlowEscape(self)

        return self, None, None

    def mayRaiseException(self, exception_type):
        return not self.tolerant and (
            not self.locals_scope.hasShapeDictionaryExact()
            or self.previous_trace is None
            or not self.previous_trace.mustHaveValue()
        )

    @staticmethod
    def getStatementNiceName():
        return "locals dictionary value del statement"


class StatementSetLocalsMixin(object):
    __slots__ = ()

    def getDetailsForDisplay(self):
        return {"locals_scope": self.locals_scope.getCodeName()}

    def getLocalsScope(self):
        return self.locals_scope


class StatementSetLocals(StatementSetLocalsMixin, StatementSetLocalsBase):
    kind = "STATEMENT_SET_LOCALS"

    named_children = ("new_locals",)
    node_attributes = ("locals_scope",)
    auto_compute_handling = "operation"

    # TODO: Convert to StatementSetLocals if known to be constant dictionary.

    def getDetailsForDisplay(self):
        return {"locals_scope": self.locals_scope.getCodeName()}

    def getLocalsScope(self):
        return self.locals_scope

    def mayRaiseException(self, exception_type):
        return self.subnode_new_locals.mayRaiseException(exception_type)

    def onForwardPropagation(self, propagated_scopes):
        if self.locals_scope in propagated_scopes:
            return (
                None,
                "new_statements",
                "Forward propagating locals of %s."
                % self.locals_scope.owner.getCodeName(),
            )

        return self, None, None

    def computeStatementOperation(self, trace_collection):
        new_locals = self.subnode_new_locals

        self.locals_scope.setTypeShape(new_locals.getTypeShape())

        expected_available, expected_value = new_locals.getExpectedValue()

        if expected_available and type(expected_value) is dict:
            self.locals_scope.setStartValue(expected_value)

        if new_locals.mayRaiseException(BaseException):
            trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def getStatementNiceName():
        return "locals mapping init statement"


class StatementSetLocalsDictionary(
    StatementSetLocalsMixin, StatementSetLocalsDictionaryBase
):
    kind = "STATEMENT_SET_LOCALS_DICTIONARY"

    node_attributes = ("locals_scope",)

    def computeStatement(self, trace_collection):
        return self, None, None

    @staticmethod
    def mayRaiseException(exception_type):
        return False

    @staticmethod
    def getStatementNiceName():
        return "locals dictionary init statement"

    def onForwardPropagation(self, propagated_scopes):
        if self.locals_scope in propagated_scopes:
            return (
                None,
                "new_statements",
                "Forward propagating locals of %s."
                % self.locals_scope.owner.getCodeName(),
            )

        return self, None, None


class ExpressionLocalsDictRef(ExpressionBuiltinLocalsRef):
    kind = "EXPRESSION_LOCALS_DICT_REF"

    @staticmethod
    def isFinalUseOfLocals():
        return True


class ExpressionClassDictRef(ExpressionLocalsDictRef):
    """Reference to the class namespace mapping.

    Unlike 'ExpressionLocalsDictRef', this returns a new reference, and does
    not consider the locals dictionary as used up by the reference.
    """

    kind = "EXPRESSION_CLASS_DICT_REF"

    @staticmethod
    def isFinalUseOfLocals():
        return False

    def computeExpressionRaw(self, trace_collection):
        return self, None, None


class StatementReleaseLocals(StatementBase):
    kind = "STATEMENT_RELEASE_LOCALS"

    __slots__ = ("locals_scope",)

    def __init__(self, locals_scope, source_ref):
        StatementBase.__init__(self, source_ref=source_ref)

        self.locals_scope = locals_scope

    def finalize(self):
        del self.parent
        del self.locals_scope

    def onForwardPropagation(self, propagated_scopes):
        if self.locals_scope in propagated_scopes:
            statements = [
                makeStatementReleaseVariable(
                    variable=variable, source_ref=self.source_ref
                )
                for variable in self.locals_scope.getPropagationVariables().values()
            ]

            result = makeStatementsSequence(
                statements=statements, source_ref=self.source_ref
            )

            return (
                result,
                "new_statements",
                "Releasing temp variables instead of locals dict.",
            )

        return self, None, None

    def computeStatement(self, trace_collection):
        return self, None, None

    def getDetails(self):
        return {"locals_scope": self.locals_scope}

    def getDetailsForDisplay(self):
        return {
            "locals_scope": self.locals_scope.getCodeName(),
        }

    def getLocalsScope(self):
        return self.locals_scope

    @staticmethod
    def mayRaiseException(exception_type):
        return False

    @staticmethod
    def getStatementNiceName():
        return "locals dictionary release statement"


class LocalsScopePropagationVisitor(object):
    def __init__(self, trace_collection, propagated_scopes):
        self.trace_collection = trace_collection
        self.propagated_scopes = propagated_scopes

        assert propagated_scopes is not None

    def onNode(self, node):
        new_node, change_desc, reason = node.onForwardPropagation(
            self.propagated_scopes
        )

        if change_desc is not None:
            self.trace_collection.signalChange(
                change_desc,
                node.source_ref,
                reason,
            )

        if new_node is not node:
            if new_node is not None and new_node.isStatementsSequence():
                node.getParent().replaceStatement(node, new_node.subnode_statements)
            else:
                node.getParent().replaceChild(node, new_node)

            node.finalize()

            if new_node is None:
                return

            node = new_node

        for child in node.getVisitableNodes():
            self.onNode(child)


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
