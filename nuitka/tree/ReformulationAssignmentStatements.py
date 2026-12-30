#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Reformulation of assignment statements."""

import ast
import opcode

from nuitka.nodes.AttributeNodes import (
    StatementAssignmentAttribute,
    StatementDelAttribute,
    makeExpressionAttributeLookup,
)
from nuitka.nodes.BuiltinIteratorNodes import (
    ExpressionBuiltinIter1,
    ExpressionBuiltinIterForUnpack,
    StatementSpecialUnpackCheck,
)
from nuitka.nodes.BuiltinLenNodes import ExpressionBuiltinLen
from nuitka.nodes.BuiltinNextNodes import ExpressionSpecialUnpack
from nuitka.nodes.BuiltinRefNodes import ExpressionBuiltinExceptionRef
from nuitka.nodes.BuiltinTypeNodes import ExpressionBuiltinList
from nuitka.nodes.CodeObjectSpecs import CodeObjectSpec
from nuitka.nodes.ComparisonNodes import (
    ExpressionComparisonGt,
    makeComparisonExpression,
)
from nuitka.nodes.ConditionalNodes import makeStatementConditional
from nuitka.nodes.ConstantRefNodes import (
    ExpressionConstantEllipsisRef,
    ExpressionConstantIntRef,
    makeConstantRefNode,
)
from nuitka.nodes.ContainerMakingNodes import makeExpressionMakeTupleOrConstant
from nuitka.nodes.ExceptionNodes import StatementRaiseException
from nuitka.nodes.FrameNodes import StatementsFrameFunction
from nuitka.nodes.FunctionNodes import (
    ExpressionFunctionBody,
    ExpressionFunctionRef,
    makeExpressionFunctionCreation,
)
from nuitka.nodes.ListOperationNodes import ExpressionListOperationPop1
from nuitka.nodes.NodeMakingHelpers import (
    makeRaiseExceptionExpressionFromTemplate,
)
from nuitka.nodes.OperatorNodes import (
    makeBinaryOperationNode,
    makeExpressionOperationBinaryInplace,
)
from nuitka.nodes.OutlineNodes import (
    ExpressionOutlineBody,
    ExpressionOutlineFunction,
)
from nuitka.nodes.ReturnNodes import StatementReturn
from nuitka.nodes.SliceNodes import (
    ExpressionSliceLookup,
    StatementAssignmentSlice,
    StatementDelSlice,
    makeExpressionBuiltinSlice,
)
from nuitka.nodes.StatementNodes import StatementExpressionOnly
from nuitka.nodes.SubscriptNodes import (
    ExpressionSubscriptLookup,
    StatementAssignmentSubscript,
    StatementDelSubscript,
)
from nuitka.nodes.TypeNodes import (
    ExpressionTypeAlias,
    makeExpressionParameterSpecification,
    makeExpressionTypeVariable,
    makeExpressionTypeVariableTuple,
)
from nuitka.nodes.VariableAssignNodes import makeStatementAssignmentVariable
from nuitka.nodes.VariableDelNodes import makeStatementDelVariable
from nuitka.nodes.VariableNameNodes import (
    ExpressionVariableLocalNameRef,
    ExpressionVariableNameRef,
    StatementAssignmentVariableName,
    StatementDelVariableName,
)
from nuitka.nodes.VariableRefNodes import (
    ExpressionTempVariableRef,
    ExpressionVariableRef,
)
from nuitka.options.Experimental import isExperimental
from nuitka.plugins.Hooks import decideNeedsFrameLocalsProxy
from nuitka.PythonVersions import python_version
from nuitka.specs.ParameterSpecs import ParameterSpec
from nuitka.utils.Utils import withWarningRemoved

from .FutureSpecState import getFutureSpec
from .ReformulationTryFinallyStatements import makeTryFinallyReleaseStatement
from .SyntaxErrors import (
    checkDebugNameAssignment,
    checkDebugNameTarget,
    raiseSyntaxError,
)
from .TreeHelpers import (
    buildAnnotationNode,
    buildNode,
    detectFunctionBodyKind,
    getClassBodyForDeferredScope,
    getKind,
    makeCallNode,
    makeStatementsSequenceFromStatement,
    makeStatementsSequenceFromStatements,
    makeStatementsSequenceOrStatement,
    makeStatementsSequenceWithNone,
    mangleName,
)


def buildExtSliceNode(provider, node, source_ref):
    elements = []

    for dim in node.slice.dims:
        dim_kind = getKind(dim)

        if dim_kind == "Slice":
            lower = buildNode(provider, dim.lower, source_ref, True)
            upper = buildNode(provider, dim.upper, source_ref, True)
            step = buildNode(provider, dim.step, source_ref, True)

            element = makeExpressionBuiltinSlice(
                start=lower, stop=upper, step=step, source_ref=source_ref
            )
        elif dim_kind == "Ellipsis":
            element = ExpressionConstantEllipsisRef(source_ref=source_ref)
        elif dim_kind == "Index":
            element = buildNode(
                provider=provider, node=dim.value, source_ref=source_ref
            )
        else:
            assert False, dim

        elements.append(element)

    return makeExpressionMakeTupleOrConstant(
        elements=tuple(elements), user_provided=True, source_ref=source_ref
    )


def buildAssignmentStatementsFromDecoded(provider, kind, detail, source, source_ref):
    # pylint: disable=too-many-branches,too-many-locals,too-many-statements

    if kind == "Name":
        return StatementAssignmentVariableName(
            provider=provider,
            variable_name=detail,
            source=source,
            source_ref=source_ref,
        )
    elif kind == "Attribute":
        lookup_source, attribute_name = detail

        # Handle "__static_attributes__" for Python 3.13+
        if (
            python_version >= 0x3D0
            and lookup_source.isExpressionVariableNameRef()
            and (lookup_source.variable_name == "self")
        ):
            class_creation = provider.getContainingClassDictCreation()
            if class_creation is not None:
                class_creation.addStaticAttribute(attribute_name)

        return StatementAssignmentAttribute(
            expression=lookup_source,
            attribute_name=mangleName(attribute_name, provider),
            source=source,
            source_ref=source_ref,
        )
    elif kind == "Subscript":
        subscribed, subscript = detail

        return StatementAssignmentSubscript(
            subscribed=subscribed,
            subscript=subscript,
            source=source,
            source_ref=source_ref,
        )
    elif kind == "Slice":
        lookup_source, lower, upper = detail

        # For Python3 there is no slicing operation, this is always done
        # with subscript using a slice object. For Python2, it is only done
        # if no "step" is provided.
        use_slice_object = python_version >= 0x300

        if use_slice_object:
            return StatementAssignmentSubscript(
                subscribed=lookup_source,
                source=source,
                subscript=makeExpressionBuiltinSlice(
                    start=lower, stop=upper, step=None, source_ref=source_ref
                ),
                source_ref=source_ref,
            )

        else:
            return StatementAssignmentSlice(
                expression=lookup_source,
                lower=lower,
                upper=upper,
                source=source,
                source_ref=source_ref,
            )
    elif kind == "Tuple":
        temp_scope = provider.allocateTempScope("tuple_unpack")

        source_iter_var = provider.allocateTempVariable(
            temp_scope=temp_scope, name="source_iter", temp_type="object"
        )

        element_vars = [
            provider.allocateTempVariable(
                temp_scope=temp_scope,
                name="element_%d" % (element_index + 1),
                temp_type="object",
            )
            for element_index in range(len(detail))
        ]

        starred_list_var = None
        starred_index = None

        statements = []

        for element_index, element in enumerate(detail):
            if element[0] == "Starred":
                if starred_index is not None:
                    raiseSyntaxError(
                        (
                            "two starred expressions in assignment"
                            if python_version < 0x390
                            else "multiple starred expressions in assignment"
                        ),
                        source_ref.atColumnNumber(0),
                    )

                starred_index = element_index

        for element_index, element in enumerate(detail):
            element_var = element_vars[element_index]

            if starred_list_var is not None:
                statements.insert(
                    starred_index + 1,
                    makeStatementAssignmentVariable(
                        variable=element_var,
                        source=ExpressionListOperationPop1(
                            list_arg=ExpressionTempVariableRef(
                                variable=starred_list_var, source_ref=source_ref
                            ),
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    ),
                )
            elif element[0] != "Starred":
                statements.append(
                    makeStatementAssignmentVariable(
                        variable=element_var,
                        source=ExpressionSpecialUnpack(
                            value=ExpressionTempVariableRef(
                                variable=source_iter_var, source_ref=source_ref
                            ),
                            count=element_index + 1,
                            expected=starred_index or len(detail),
                            starred=starred_index is not None,
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    )
                )
            else:
                assert starred_index == element_index
                starred_list_var = element_var

                statements.append(
                    makeStatementAssignmentVariable(
                        variable=element_var,
                        source=ExpressionBuiltinList(
                            value=ExpressionTempVariableRef(
                                variable=source_iter_var, source_ref=source_ref
                            ),
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    )
                )

        if starred_list_var is None:
            statements.append(
                StatementSpecialUnpackCheck(
                    iterator=ExpressionTempVariableRef(
                        variable=source_iter_var, source_ref=source_ref
                    ),
                    count=len(detail),
                    source_ref=source_ref,
                )
            )
        else:
            statements.insert(
                starred_index + 1,
                makeStatementConditional(
                    condition=makeComparisonExpression(
                        comparator="Lt",
                        left=ExpressionBuiltinLen(
                            value=ExpressionTempVariableRef(
                                variable=starred_list_var, source_ref=source_ref
                            ),
                            source_ref=source_ref,
                        ),
                        right=makeConstantRefNode(
                            constant=len(statements) - starred_index - 1,
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    ),
                    yes_branch=makeRaiseExceptionExpressionFromTemplate(
                        exception_type="ValueError",
                        template="""\
not enough values to unpack (expected at least %d, got %%d)""" % (len(statements) - 1),
                        template_args=makeBinaryOperationNode(
                            operator="Add",
                            left=ExpressionBuiltinLen(
                                value=ExpressionTempVariableRef(
                                    variable=starred_list_var, source_ref=source_ref
                                ),
                                source_ref=source_ref,
                            ),
                            right=makeConstantRefNode(
                                constant=starred_index, source_ref=source_ref
                            ),
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    ).asStatement(),
                    no_branch=None,
                    source_ref=source_ref,
                ),
            )

        if python_version >= 0x370:
            iter_creation_class = ExpressionBuiltinIterForUnpack
        else:
            iter_creation_class = ExpressionBuiltinIter1

        statements = [
            makeStatementAssignmentVariable(
                variable=source_iter_var,
                source=iter_creation_class(value=source, source_ref=source_ref),
                source_ref=source_ref,
            ),
            makeTryFinallyReleaseStatement(
                provider=provider,
                tried=statements,
                variables=(source_iter_var,),
                source_ref=source_ref,
            ),
        ]

        for element_index, element in enumerate(detail):
            if element[0] == "Starred":
                element = element[1]

            element_var = element_vars[element_index]

            statements.append(
                buildAssignmentStatementsFromDecoded(
                    provider=provider,
                    kind=element[0],
                    detail=element[1],
                    source=ExpressionTempVariableRef(
                        variable=element_var, source_ref=source_ref
                    ),
                    source_ref=source_ref,
                )
            )

            statements.append(
                makeStatementDelVariable(
                    variable=element_var, tolerant=True, source_ref=source_ref
                )
            )

        return makeTryFinallyReleaseStatement(
            provider=provider,
            tried=statements,
            variables=element_vars,
            source_ref=source_ref,
        )
    elif kind == "Starred":
        raiseSyntaxError(
            "starred assignment target must be in a list or tuple",
            source_ref.atColumnNumber(0),
        )
    else:
        assert False, (kind, source_ref, detail)


def buildAssignmentStatements(
    provider, node, source, source_ref, allow_none=False, temp_provider=None
):
    if node is None and allow_none:
        return None

    if temp_provider is None:
        temp_provider = provider

    kind, detail = decodeAssignTarget(
        provider=provider, node=node, source_ref=source_ref
    )

    return buildAssignmentStatementsFromDecoded(
        provider=provider,
        kind=kind,
        detail=detail,
        source=source,
        source_ref=source_ref,
    )


def decodeAssignTarget(provider, node, source_ref, allow_none=False):
    # pylint: disable=too-many-branches,too-many-return-statements

    if node is None and allow_none:
        return None

    checkDebugNameTarget(node=node, source_ref=source_ref)

    if type(node) is str:
        return "Name", mangleName(node, provider)

    kind = getKind(node)

    if hasattr(node, "ctx"):
        assert getKind(node.ctx) in ("Store", "Del")

    if kind == "Name":
        return kind, mangleName(node.id, provider)
    elif kind == "Attribute":
        return kind, (buildNode(provider, node.value, source_ref), node.attr)
    elif kind == "Subscript":
        slice_kind = getKind(node.slice)

        if slice_kind == "Index":
            return (
                "Subscript",
                (
                    buildNode(provider, node.value, source_ref),
                    buildNode(provider, node.slice.value, source_ref),
                ),
            )
        elif slice_kind == "Slice":
            lower = buildNode(provider, node.slice.lower, source_ref, True)
            upper = buildNode(provider, node.slice.upper, source_ref, True)

            if node.slice.step is not None:
                step = buildNode(provider, node.slice.step, source_ref)

                return (
                    "Subscript",
                    (
                        buildNode(provider, node.value, source_ref),
                        makeExpressionBuiltinSlice(
                            start=lower, stop=upper, step=step, source_ref=source_ref
                        ),
                    ),
                )
            else:
                return (
                    "Slice",
                    (buildNode(provider, node.value, source_ref), lower, upper),
                )
        elif slice_kind == "ExtSlice":
            return (
                "Subscript",
                (
                    buildNode(provider, node.value, source_ref),
                    buildExtSliceNode(provider, node, source_ref),
                ),
            )
        elif slice_kind == "Ellipsis":
            return (
                "Subscript",
                (
                    buildNode(provider, node.value, source_ref),
                    ExpressionConstantEllipsisRef(source_ref=source_ref),
                ),
            )
        elif python_version >= 0x390:
            return (
                "Subscript",
                (
                    buildNode(provider, node.value, source_ref),
                    buildNode(provider, node.slice, source_ref),
                ),
            )
        else:
            assert False, slice_kind
    elif kind in ("Tuple", "List"):
        # spell-checker: ignore elts
        return (
            "Tuple",
            tuple(
                decodeAssignTarget(
                    provider=provider,
                    node=sub_node,
                    source_ref=source_ref,
                    allow_none=False,
                )
                for sub_node in node.elts
            ),
        )
    elif kind == "Starred":
        return (
            "Starred",
            decodeAssignTarget(
                provider=provider,
                node=node.value,
                source_ref=source_ref,
                allow_none=False,
            ),
        )
    else:
        assert False, (source_ref, kind)


def buildAssignNode(provider, node, source_ref):
    assert len(node.targets) >= 1, source_ref

    source = buildNode(provider, node.value, source_ref)

    if len(node.targets) == 1:
        return buildAssignmentStatements(
            provider=provider,
            node=node.targets[0],
            source=source,
            source_ref=source_ref,
        )
    else:
        temp_scope = provider.allocateTempScope("assign_unpack")

        tmp_source = provider.allocateTempVariable(
            temp_scope=temp_scope, name="assign_source", temp_type="object"
        )

        statements = [
            makeStatementAssignmentVariable(
                variable=tmp_source, source=source, source_ref=source_ref
            )
        ]

        for target in node.targets:
            statements.append(
                buildAssignmentStatements(
                    provider=provider,
                    node=target,
                    source=ExpressionTempVariableRef(
                        variable=tmp_source, source_ref=source_ref
                    ),
                    source_ref=source_ref,
                )
            )

        return makeTryFinallyReleaseStatement(
            provider=provider,
            tried=statements,
            variables=(tmp_source,),
            source_ref=source_ref,
        )


def buildAnnAssignNode(provider, node, source_ref):
    # pylint: disable=too-many-branches

    use_annotations = getFutureSpec().shallUseAnnotations()

    if use_annotations:
        if provider.isCompiledPythonModule() or provider.isExpressionClassBodyBase():
            provider.markAsNeedsAnnotationsDictionary()

    statements = []

    if node.value is not None:
        source = buildNode(provider, node.value, source_ref)

        statements.append(
            buildAssignmentStatements(
                provider=provider,
                node=node.target,
                source=source,
                source_ref=source_ref,
            )
        )

        if statements[-1].isStatementAssignmentVariableName():
            variable_name = statements[-1].getVariableName()
        else:
            # Non-name targets do not store annotations. Nuitka intentionally
            # skips the annotation expression evaluation that CPython performs
            # for module and class targets.
            variable_name = None
    else:
        kind, detail = decodeAssignTarget(
            provider=provider, node=node.target, source_ref=source_ref
        )

        if kind == "Name":
            variable_name = detail
        else:
            # Non-name targets are intentionally ignored for annotations.
            # CPython evaluates the target base expressions for side effects,
            # but Nuitka accepts this divergence rather than generating extra
            # evaluation code for attribute and subscript targets.
            variable_name = None

    if variable_name is not None:
        if use_annotations and (
            provider.isExpressionClassBodyBase() or provider.isCompiledPythonModule()
        ):
            if (
                python_version >= 0x3E0
                and not isExperimental("no-deferred-annotation")
                and not getFutureSpec().isFutureAnnotations()
                and (
                    provider.isExpressionClassBodyBase()
                    or provider.isCompiledPythonModule()
                )
            ):
                conditional_annotation_index = None

                if provider.conditional_annotation_indices:
                    conditional_annotation_index = (
                        provider.conditional_annotation_indices.get(node)
                    )

                    if conditional_annotation_index is not None:
                        assert provider.conditional_annotations_variable is not None

                        statements.append(
                            StatementExpressionOnly(
                                expression=makeCallNode(
                                    makeExpressionAttributeLookup(
                                        expression=ExpressionVariableRef(
                                            variable=provider.conditional_annotations_variable,
                                            source_ref=source_ref,
                                        ),
                                        attribute_name="add",
                                        source_ref=source_ref,
                                    ),
                                    makeConstantRefNode(
                                        constant=conditional_annotation_index,
                                        source_ref=source_ref,
                                        user_provided=False,
                                    ),
                                    source_ref,
                                ),
                                source_ref=source_ref,
                            )
                        )

                provider.deferred_annotations.append(
                    (variable_name, node.annotation, conditional_annotation_index)
                )
            else:
                annotation = buildAnnotationNode(provider, node.annotation, source_ref)

                # TODO: As CPython core considers this implementation detail, and it seems
                # mostly useless to support having this as a closure taken name after a
                # __del__ on annotations, we might do this except in full compat mode. It
                # will produce only noise for all annotations in classes otherwise.
                if python_version < 0x370:
                    ref_class = ExpressionVariableLocalNameRef
                else:
                    ref_class = ExpressionVariableNameRef

                statements.append(
                    StatementAssignmentSubscript(
                        subscribed=ref_class(
                            provider=provider,
                            variable_name="__annotations__",
                            source_ref=source_ref,
                        ),
                        subscript=makeConstantRefNode(
                            constant=variable_name, source_ref=source_ref
                        ),
                        source=annotation,
                        source_ref=source_ref,
                    )
                )
        else:
            # PEP 526: simple annotations without a value still mark the name as local.
            if node.simple:
                provider.getVariableForAssignment(variable_name)

    return makeStatementsSequenceWithNone(statements=statements, source_ref=source_ref)


def buildDeleteStatementFromDecoded(provider, kind, detail, source_ref):
    # pylint: disable=too-many-return-statements

    if kind in ("Name", "Name_Exception"):
        # Note: Name_Exception is a "del" for exception handlers that doesn't
        # insist on the variable being defined, user code may do it too, and
        # that will be fine, so make that tolerant.
        return StatementDelVariableName(
            provider=provider,
            variable_name=detail,
            tolerant=kind == "Name_Exception",
            source_ref=source_ref,
        )
    elif kind == "Attribute":
        lookup_source, attribute_name = detail

        return StatementDelAttribute(
            expression=lookup_source,
            attribute_name=mangleName(attribute_name, provider),
            source_ref=source_ref,
        )
    elif kind == "Subscript":
        subscribed, subscript = detail

        return StatementDelSubscript(
            subscribed=subscribed, subscript=subscript, source_ref=source_ref
        )
    elif kind == "Slice":
        lookup_source, lower, upper = detail

        use_slice_object = python_version >= 0x300

        if use_slice_object:
            return StatementDelSubscript(
                subscribed=lookup_source,
                subscript=makeExpressionBuiltinSlice(
                    start=lower, stop=upper, step=None, source_ref=source_ref
                ),
                source_ref=source_ref,
            )
        else:
            return StatementDelSlice(
                expression=lookup_source,
                lower=lower,
                upper=upper,
                source_ref=source_ref,
            )
    elif kind == "Tuple":
        result = []

        for sub_node in detail:
            result.append(
                buildDeleteStatementFromDecoded(
                    provider=provider,
                    kind=sub_node[0],
                    detail=sub_node[1],
                    source_ref=source_ref,
                )
            )

        if result:
            return makeStatementsSequenceOrStatement(
                statements=result, source_ref=source_ref
            )
        else:
            return None
    else:
        assert False, (kind, detail, source_ref)


def buildDeleteNode(provider, node, source_ref):
    statements = []

    for target in node.targets:
        kind, detail = decodeAssignTarget(
            provider=provider, node=target, source_ref=source_ref
        )

        statements.append(
            buildDeleteStatementFromDecoded(
                provider=provider, kind=kind, detail=detail, source_ref=source_ref
            )
        )

    return makeStatementsSequenceOrStatement(
        statements=statements, source_ref=source_ref
    )


def _buildInplaceAssignVariableNode(
    provider, variable_name, operator, expression, source_ref
):
    inplace_node = makeExpressionOperationBinaryInplace(
        operator=operator,
        left=ExpressionVariableNameRef(
            provider=provider, variable_name=variable_name, source_ref=source_ref
        ),
        right=expression,
        source_ref=source_ref,
    )

    inplace_node.markAsInplaceSuspect()

    return (
        StatementAssignmentVariableName(
            provider=provider,
            variable_name=variable_name,
            source=inplace_node,
            source_ref=source_ref,
        ),
    )


def _buildInplaceAssignAttributeNode(
    provider, lookup_source, attribute_name, operator, expression, source_ref
):
    temp_scope = provider.allocateTempScope("inplace_assign")

    tmp_variable = provider.allocateTempVariable(
        temp_scope=temp_scope, name="value", temp_type="object"
    )
    tmp_lookup_source = provider.allocateTempVariable(
        temp_scope=temp_scope, name="lookup_source", temp_type="object"
    )

    preserve_lookup_source = makeStatementAssignmentVariable(
        variable=tmp_lookup_source, source=lookup_source, source_ref=source_ref
    )

    preserve_to_tmp = makeStatementAssignmentVariable(
        variable=tmp_variable,
        source=makeExpressionAttributeLookup(
            expression=ExpressionTempVariableRef(
                variable=tmp_lookup_source, source_ref=source_ref
            ),
            attribute_name=attribute_name,
            source_ref=source_ref,
        ),
        source_ref=source_ref,
    )

    inplace_to_tmp = makeStatementAssignmentVariable(
        variable=tmp_variable,
        source=makeExpressionOperationBinaryInplace(
            operator=operator,
            left=ExpressionTempVariableRef(
                variable=tmp_variable, source_ref=source_ref
            ),
            right=expression,
            source_ref=source_ref,
        ),
        source_ref=source_ref,
    )

    copy_back_from_tmp = StatementAssignmentAttribute(
        expression=ExpressionTempVariableRef(
            variable=tmp_lookup_source, source_ref=source_ref
        ),
        attribute_name=attribute_name,
        source=ExpressionTempVariableRef(variable=tmp_variable, source_ref=source_ref),
        source_ref=source_ref,
    )

    return (
        preserve_lookup_source,
        preserve_to_tmp,
        makeTryFinallyReleaseStatement(
            provider=provider,
            tried=(inplace_to_tmp, copy_back_from_tmp),
            variables=(tmp_variable, tmp_lookup_source),
            source_ref=source_ref,
        ),
    )


def _buildInplaceAssignSubscriptNode(
    provider,
    subscribed,
    subscript,
    tmp_variable1,
    tmp_variable2,
    tmp_variable3,
    operator,
    expression,
    source_ref,
):
    preserve_to_tmp1 = makeStatementAssignmentVariable(
        variable=tmp_variable1, source=subscribed, source_ref=source_ref
    )
    statements = (
        makeStatementAssignmentVariable(
            variable=tmp_variable2, source=subscript, source_ref=source_ref
        ),
        makeStatementAssignmentVariable(
            variable=tmp_variable3,
            source=ExpressionSubscriptLookup(
                expression=ExpressionTempVariableRef(
                    variable=tmp_variable1, source_ref=source_ref
                ),
                subscript=ExpressionTempVariableRef(
                    variable=tmp_variable2, source_ref=source_ref
                ),
                source_ref=source_ref,
            ),
            source_ref=source_ref,
        ),
        makeStatementAssignmentVariable(
            variable=tmp_variable3,
            source=makeExpressionOperationBinaryInplace(
                operator=operator,
                left=ExpressionTempVariableRef(
                    variable=tmp_variable3, source_ref=source_ref
                ),
                right=expression,
                source_ref=source_ref,
            ),
            source_ref=source_ref,
        ),
        StatementAssignmentSubscript(
            subscribed=ExpressionTempVariableRef(
                variable=tmp_variable1, source_ref=source_ref
            ),
            subscript=ExpressionTempVariableRef(
                variable=tmp_variable2, source_ref=source_ref
            ),
            source=ExpressionTempVariableRef(
                variable=tmp_variable3, source_ref=source_ref
            ),
            source_ref=source_ref,
        ),
    )

    return (
        preserve_to_tmp1,
        makeTryFinallyReleaseStatement(
            provider=provider,
            tried=statements,
            variables=(tmp_variable1, tmp_variable2, tmp_variable3),
            source_ref=source_ref,
        ),
    )


def _buildInplaceAssignSliceNode(
    provider,
    lookup_source,
    lower,
    upper,
    tmp_variable1,
    tmp_variable2,
    tmp_variable3,
    tmp_variable4,
    operator,
    expression,
    source_ref,
):
    # pylint: disable=too-many-locals

    copy_to_tmp = makeStatementAssignmentVariable(
        variable=tmp_variable1, source=lookup_source, source_ref=source_ref
    )

    release_variables = [tmp_variable1]
    statements = []

    if lower is not None:
        statements.append(
            makeStatementAssignmentVariable(
                variable=tmp_variable2, source=lower, source_ref=source_ref
            )
        )
        release_variables.append(tmp_variable2)

        lower_ref1 = ExpressionTempVariableRef(
            variable=tmp_variable2, source_ref=source_ref
        )
        lower_ref2 = ExpressionTempVariableRef(
            variable=tmp_variable2, source_ref=source_ref
        )
    else:
        assert tmp_variable2 is None

        lower_ref1 = lower_ref2 = None

    if upper is not None:
        statements.append(
            makeStatementAssignmentVariable(
                variable=tmp_variable3, source=upper, source_ref=source_ref
            )
        )
        release_variables.append(tmp_variable3)

        upper_ref1 = ExpressionTempVariableRef(
            variable=tmp_variable3, source_ref=source_ref
        )
        upper_ref2 = ExpressionTempVariableRef(
            variable=tmp_variable3, source_ref=source_ref
        )
    else:
        assert tmp_variable3 is None

        upper_ref1 = upper_ref2 = None

    use_slice_object = python_version >= 0x300

    if use_slice_object:
        statements += (
            makeStatementAssignmentVariable(
                variable=tmp_variable4,
                source=ExpressionSubscriptLookup(
                    expression=ExpressionTempVariableRef(
                        variable=tmp_variable1, source_ref=source_ref
                    ),
                    subscript=makeExpressionBuiltinSlice(
                        start=lower_ref2,
                        stop=upper_ref2,
                        step=None,
                        source_ref=source_ref,
                    ),
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            ),
            makeStatementAssignmentVariable(
                variable=tmp_variable4,
                source=makeExpressionOperationBinaryInplace(
                    operator=operator,
                    left=ExpressionTempVariableRef(
                        variable=tmp_variable4, source_ref=source_ref
                    ),
                    right=expression,
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            ),
            StatementAssignmentSubscript(
                subscribed=ExpressionTempVariableRef(
                    variable=tmp_variable1, source_ref=source_ref
                ),
                subscript=makeExpressionBuiltinSlice(
                    start=lower_ref1, stop=upper_ref1, step=None, source_ref=source_ref
                ),
                source=ExpressionTempVariableRef(
                    variable=tmp_variable4, source_ref=source_ref
                ),
                source_ref=source_ref,
            ),
        )
    else:
        statements += (
            makeStatementAssignmentVariable(
                variable=tmp_variable4,
                source=ExpressionSliceLookup(
                    expression=ExpressionTempVariableRef(
                        variable=tmp_variable1, source_ref=source_ref
                    ),
                    lower=lower_ref2,
                    upper=upper_ref2,
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            ),
            makeStatementAssignmentVariable(
                variable=tmp_variable4,
                source=makeExpressionOperationBinaryInplace(
                    operator=operator,
                    left=ExpressionTempVariableRef(
                        variable=tmp_variable4, source_ref=source_ref
                    ),
                    right=expression,
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            ),
            StatementAssignmentSlice(
                expression=ExpressionTempVariableRef(
                    variable=tmp_variable1, source_ref=source_ref
                ),
                lower=lower_ref1,
                upper=upper_ref1,
                source=ExpressionTempVariableRef(
                    variable=tmp_variable4, source_ref=source_ref
                ),
                source_ref=source_ref,
            ),
        )

    release_variables.append(tmp_variable4)

    return (
        copy_to_tmp,
        makeTryFinallyReleaseStatement(
            provider=provider,
            tried=statements,
            variables=release_variables,
            source_ref=source_ref,
        ),
    )


def buildInplaceAssignNode(provider, node, source_ref):
    # pylint: disable=too-many-locals

    operator = getKind(node.op)

    operator = "I" + operator
    if operator == "IDiv":
        operator = "ITrueDiv" if getFutureSpec().isFutureDivision() else "IOldDiv"

    expression = buildNode(provider, node.value, source_ref)

    kind, detail = decodeAssignTarget(
        provider=provider, node=node.target, source_ref=source_ref
    )

    if kind == "Name":
        statements = _buildInplaceAssignVariableNode(
            provider=provider,
            variable_name=detail,
            operator=operator,
            expression=expression,
            source_ref=source_ref,
        )
    elif kind == "Attribute":
        lookup_source, attribute_name = detail

        statements = _buildInplaceAssignAttributeNode(
            provider=provider,
            lookup_source=lookup_source,
            attribute_name=mangleName(attribute_name, provider),
            operator=operator,
            expression=expression,
            source_ref=source_ref,
        )
    elif kind == "Subscript":
        subscribed, subscript = detail

        temp_scope = provider.allocateTempScope("inplace_assign_subscript")

        tmp_variable1 = provider.allocateTempVariable(
            temp_scope=temp_scope, name="target", temp_type="object"
        )
        tmp_variable2 = provider.allocateTempVariable(
            temp_scope=temp_scope, name="subscript", temp_type="object"
        )
        tmp_variable3 = provider.allocateTempVariable(
            temp_scope=temp_scope, name="value", temp_type="object"
        )

        statements = _buildInplaceAssignSubscriptNode(
            provider=provider,
            subscribed=subscribed,
            subscript=subscript,
            tmp_variable1=tmp_variable1,
            tmp_variable2=tmp_variable2,
            tmp_variable3=tmp_variable3,
            operator=operator,
            expression=expression,
            source_ref=source_ref,
        )
    elif kind == "Slice":
        lookup_source, lower, upper = detail

        temp_scope = provider.allocateTempScope("inplace_assign_slice")

        tmp_variable1 = provider.allocateTempVariable(
            temp_scope=temp_scope, name="target", temp_type="object"
        )
        if lower is not None:
            tmp_variable2 = provider.allocateTempVariable(
                temp_scope=temp_scope, name="lower", temp_type="object"
            )
        else:
            tmp_variable2 = None

        if upper is not None:
            tmp_variable3 = provider.allocateTempVariable(
                temp_scope=temp_scope, name="upper", temp_type="object"
            )
        else:
            tmp_variable3 = None

        tmp_variable4 = provider.allocateTempVariable(
            temp_scope=temp_scope, name="value", temp_type="object"
        )

        statements = _buildInplaceAssignSliceNode(
            provider=provider,
            lookup_source=lookup_source,
            lower=lower,
            upper=upper,
            tmp_variable1=tmp_variable1,
            tmp_variable2=tmp_variable2,
            tmp_variable3=tmp_variable3,
            tmp_variable4=tmp_variable4,
            operator=operator,
            expression=expression,
            source_ref=source_ref,
        )
    else:
        assert False, kind

    return makeStatementsSequenceFromStatements(*statements)


def _isGeneratorExpressionBody(node):
    return (
        node.isExpressionGeneratorObjectBody() or node.isExpressionAsyncgenObjectBody()
    ) and node.name == "<genexpr>"


def buildNamedExprNode(provider, node, source_ref):
    outline_body = ExpressionOutlineBody(
        provider=provider, name="assignment_expr", source_ref=source_ref
    )

    tmp_value = outline_body.allocateTempVariable(
        temp_scope=None, name="value", temp_type="object"
    )

    value = buildNode(provider=provider, node=node.value, source_ref=source_ref)

    locals_owner = provider
    while locals_owner.isExpressionOutlineFunction():
        locals_owner = locals_owner.getParentVariableProvider()

    checkDebugNameTarget(node=node.target, source_ref=source_ref)

    variable_name = mangleName(node.target.id, provider)

    if _isGeneratorExpressionBody(locals_owner):
        locals_owner.addNonlocalsDeclaration(
            (variable_name,), user_provided=False, source_ref=source_ref
        )

        # The target belongs to the enclosing scope, which needs to have the
        # variable, or else the non-local look-up finds a module variable
        # instead.
        target_owner = locals_owner.getParentVariableProvider()
        while target_owner.isExpressionOutlineFunction() or _isGeneratorExpressionBody(
            target_owner
        ):
            target_owner = target_owner.getParentVariableProvider()

        target_owner.getVariableForAssignment(variable_name)

    statements = (
        makeStatementAssignmentVariable(
            variable=tmp_value, source=value, source_ref=source_ref
        ),
        StatementAssignmentVariableName(
            provider=locals_owner,
            variable_name=variable_name,
            source=ExpressionTempVariableRef(variable=tmp_value, source_ref=source_ref),
            source_ref=source_ref,
        ),
        StatementReturn(
            expression=ExpressionTempVariableRef(
                variable=tmp_value, source_ref=source_ref
            ),
            source_ref=source_ref,
        ),
    )

    outline_body.setChildBody(
        makeStatementsSequenceFromStatement(
            statement=makeTryFinallyReleaseStatement(
                provider=provider,
                tried=statements,
                variables=(tmp_value,),
                source_ref=source_ref,
            )
        )
    )

    return outline_body


def _isLiteralConstantTupleNode(node):
    if getKind(node) != "Tuple":
        return False

    return all(
        getKind(element) == "Constant" or _isLiteralConstantTupleNode(element)
        for element in node.elts
    )


def _isFoldableConstantExprNode(node):
    kind = getKind(node)

    if kind == "Constant":
        return True
    elif kind == "Tuple":
        return all(_isFoldableConstantExprNode(element) for element in node.elts)
    elif kind == "UnaryOp":
        return _isFoldableConstantExprNode(node.operand)
    elif kind == "BinOp":
        return _isFoldableConstantExprNode(node.left) and _isFoldableConstantExprNode(
            node.right
        )
    elif kind == "Subscript":
        return _isFoldableConstantExprNode(node.value) and _isFoldableConstantExprNode(
            node.slice
        )
    else:
        return False


def _isConstantTupleNode(node):
    """Check if a node is a tuple that CPython before 3.14 considers constant.

    Notes:
        Before Python 3.14, CPython's AST optimizer folds tuples whose elements
        all fold to constants (including unary, binary, and subscript ops) into
        a single constant tuple. For a type variable bound this means the tuple
        is a bound and not a constraints specification.
    """
    assert 0x3C0 <= python_version < 0x3E0

    if getKind(node) != "Tuple":
        return False

    if _isLiteralConstantTupleNode(node):
        return True

    if not _isFoldableConstantExprNode(node):
        return False

    # Delegate to CPython's AST optimizer so size limits (e.g. '"a" * 5000',
    # '1 << 1000') and failing ops (e.g. '1 / 0') match CPython 3.12-3.13.
    with withWarningRemoved(SyntaxWarning):
        code = compile(ast.Expression(body=node), "", "eval")

    return (
        len(code.co_code) == 4
        and code.co_code[0] == opcode.opmap["RESUME"]
        and code.co_code[2] == opcode.opmap["RETURN_CONST"]
        and len(code.co_consts) == 1
        and type(code.co_consts[0]) is tuple
    )


def _buildStarredTypeParamDefault(provider, value_node, source_ref):
    outline_body = ExpressionOutlineBody(
        provider=provider,
        name="unpack_typevar_tuple_default",
        source_ref=source_ref,
    )

    iter_var = outline_body.allocateTempVariable(
        temp_scope=None, name="iter", temp_type="object"
    )
    item_var = outline_body.allocateTempVariable(
        temp_scope=None, name="item", temp_type="object"
    )

    outline_body.setChildBody(
        makeStatementsSequenceFromStatements(
            makeStatementAssignmentVariable(
                variable=iter_var,
                source=ExpressionBuiltinIterForUnpack(
                    value=buildNode(provider, value_node, source_ref),
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            ),
            makeTryFinallyReleaseStatement(
                provider=outline_body,
                tried=makeStatementsSequenceFromStatements(
                    makeStatementAssignmentVariable(
                        variable=item_var,
                        source=ExpressionSpecialUnpack(
                            value=ExpressionTempVariableRef(
                                variable=iter_var, source_ref=source_ref
                            ),
                            count=1,
                            expected=1,
                            starred=False,
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    ),
                    makeTryFinallyReleaseStatement(
                        provider=outline_body,
                        tried=makeStatementsSequenceFromStatements(
                            StatementSpecialUnpackCheck(
                                iterator=ExpressionTempVariableRef(
                                    variable=iter_var, source_ref=source_ref
                                ),
                                count=1,
                                source_ref=source_ref,
                            ),
                            StatementReturn(
                                expression=ExpressionTempVariableRef(
                                    variable=item_var, source_ref=source_ref
                                ),
                                source_ref=source_ref,
                            ),
                        ),
                        variables=(item_var,),
                        source_ref=source_ref,
                    ),
                ),
                variables=(iter_var,),
                source_ref=source_ref,
            ),
        )
    )

    return outline_body


def _buildTypeParamDefaultFunction(provider, node, source_ref, allow_starred=False):
    if python_version < 0x3D0 or node.default_value is None:
        return None

    if allow_starred and getKind(node.default_value) == "Starred":

        def createExpression(inner_provider):
            return _buildStarredTypeParamDefault(
                provider=inner_provider,
                value_node=node.default_value.value,
                source_ref=source_ref,
            )

    else:

        def createExpression(inner_provider):
            return buildNode(inner_provider, node.default_value, source_ref)

    return _makeDeferredEvaluationFunction(
        provider=provider,
        function_name=node.name,
        ast_node=node.default_value,
        create_expression=createExpression,
        flags=_typevar_flags,
        source_ref=source_ref,
    )


def buildTypeVarNode(provider, node, source_ref):
    evaluate_bound = None
    evaluate_constraints = None

    if node.bound is not None:
        evaluate = _makeDeferredEvaluationFunction(
            provider=provider,
            function_name=node.name,
            ast_node=node.bound,
            create_expression=lambda inner_provider: buildNode(
                inner_provider, node.bound, source_ref
            ),
            flags=_typevar_flags,
            source_ref=source_ref,
        )

        # The parser puts constraints into the bound field too, i.e. a tuple is
        # a constraints specification, but evaluated lazily like a bound. Before
        # Python 3.14, CPython's AST optimizer folded constant tuples before
        # distinguishing constraints from bounds.
        if getKind(node.bound) == "Tuple" and (
            python_version >= 0x3E0 or not _isConstantTupleNode(node.bound)
        ):
            evaluate_constraints = evaluate
        else:
            evaluate_bound = evaluate

    evaluate_default = _buildTypeParamDefaultFunction(
        provider=provider,
        node=node,
        source_ref=source_ref,
    )

    return makeExpressionTypeVariable(
        name=node.name,
        bound=evaluate_bound,
        constraints=evaluate_constraints,
        default_value=evaluate_default,
        source_ref=source_ref,
    )


def buildTypeVarTupleNode(provider, node, source_ref):
    evaluate_default = _buildTypeParamDefaultFunction(
        provider=provider,
        node=node,
        source_ref=source_ref,
        allow_starred=True,
    )

    return makeExpressionTypeVariableTuple(
        name=node.name,
        default_value=evaluate_default,
        source_ref=source_ref,
    )


def buildTypeParamSpec(provider, node, source_ref):
    evaluate_default = _buildTypeParamDefaultFunction(
        provider=provider,
        node=node,
        source_ref=source_ref,
    )

    return makeExpressionParameterSpecification(
        name=node.name,
        default_value=evaluate_default,
        source_ref=source_ref,
    )


_typevar_flags = frozenset(("generic", "typevar"))
_type_alias_flags = frozenset(("generic", "type_alias"))
_deferred_eval_314_flags = frozenset(("python_source", "python_closure"))


def _makeDeferredEvaluationFunction(
    provider,
    function_name,
    ast_node,
    create_expression,
    flags,
    source_ref,
):
    class_body = getClassBodyForDeferredScope(provider, require_annotation_scope=False)

    if class_body is not None:
        # Ensure the enclosing class body captures its namespace for deferred lookups.
        class_body.getDeferredClassDictVariable()

    # PEP 749 (Python 3.14+) gives evaluate_* callables a single positional-only
    # format parameter defaulting to Format.VALUE (1) and raising
    # NotImplementedError for formats > 2 so annotationlib can re-wrap them.
    if python_version >= 0x3E0:
        defaults = (ExpressionConstantIntRef(1, source_ref=source_ref),)
        flags = flags | _deferred_eval_314_flags

        if "has_super" in detectFunctionBodyKind(nodes=(ast_node,))[1]:
            flags = flags | frozenset(("has_super",))
    else:
        defaults = ()

    parameters = ParameterSpec(
        ps_name=function_name,
        ps_normal_args=(),
        ps_list_star_arg=None,
        ps_dict_star_arg=None,
        ps_default_count=len(defaults),
        ps_kw_only_args=(),
        ps_pos_only_args=(".0",) if defaults else (),
    )
    parent_module = provider.getParentModule()
    code_object = CodeObjectSpec(
        co_name=function_name,
        co_qualname=provider.getChildQualname(function_name),
        co_kind="Function",
        co_varnames=parameters.getParameterNames(),
        co_freevars=(),
        co_argcount=parameters.getArgumentCount(),
        co_posonlyargcount=parameters.getPosOnlyParameterCount(),
        co_kwonlyargcount=parameters.getKwOnlyParameterCount(),
        co_has_starlist=parameters.getStarListArgumentName() is not None,
        co_has_stardict=parameters.getStarDictArgumentName() is not None,
        co_filename=parent_module.getRunTimeFilename(),
        co_lineno=source_ref.getLineNumber(),
        future_spec=parent_module.getFutureSpec(),
    )

    body = ExpressionFunctionBody(
        provider=provider,
        name=function_name,
        code_object=code_object,
        flags=flags,
        doc=None,
        parameters=parameters,
        auto_release=None,
        code_prefix="function",
        source_ref=source_ref,
    )

    inner_statement = StatementReturn(create_expression(body), source_ref)

    if defaults:
        inner_statement = makeStatementConditional(
            condition=ExpressionComparisonGt(
                ExpressionVariableNameRef(body, ".0", source_ref=source_ref),
                ExpressionConstantIntRef(2, source_ref=source_ref),
                source_ref,
            ),
            yes_branch=StatementRaiseException(
                exception_type=ExpressionBuiltinExceptionRef(
                    "NotImplementedError", source_ref=source_ref
                ),
                exception_value=None,
                exception_cause=None,
                exception_trace=None,
                source_ref=source_ref,
            ),
            no_branch=inner_statement,
            source_ref=source_ref,
        )

    body.setChildBody(
        makeStatementsSequenceFromStatement(
            StatementsFrameFunction(
                statements=(inner_statement,),
                code_object=code_object,
                owner_code_name=body.getCodeName(),
                needs_frame_locals=decideNeedsFrameLocalsProxy(
                    module_name=parent_module.getFullName(),
                    code_qualname=code_object.getCodeObjectQualname(),
                ),
                source_ref=source_ref,
            )
        )
    )

    return makeExpressionFunctionCreation(
        function_ref=ExpressionFunctionRef(
            function_body=body,
            source_ref=source_ref,
        ),
        defaults=defaults,
        kw_defaults=None,
        annotations=None,
        type_params=None,
        source_ref=source_ref,
    )


def _makeTypeExpressionFactory(provider, function_name, value_node, source_ref):
    return _makeDeferredEvaluationFunction(
        provider=provider,
        function_name=function_name,
        ast_node=value_node,
        create_expression=lambda inner_provider: buildNode(
            inner_provider, value_node, source_ref
        ),
        flags=_type_alias_flags,
        source_ref=source_ref,
    )


def buildTypeAliasNode(provider, node, source_ref):
    checkDebugNameAssignment(name=node.name.id, source_ref=source_ref)

    type_alias_name = mangleName(node.name.id, provider)

    if node.type_params:
        value_provider = ExpressionOutlineFunction(
            provider=provider,
            name="type_alias_params",
            flags=frozenset(("type_params",)),
            type_params_owner_name=node.name.id,
            source_ref=source_ref,
        )

        type_variables = tuple(
            (
                type_param,
                value_provider.getVariableForAssignment(
                    variable_name=mangleName(type_param.name, value_provider)
                ),
            )
            for type_param in node.type_params
        )

        type_params = tuple(
            ExpressionVariableRef(variable=type_param_var, source_ref=source_ref)
            for _, type_param_var in type_variables
        )
    else:
        value_provider = provider
        type_variables = None
        type_params = ()

    type_alias_node = ExpressionTypeAlias(
        # The variable name is mangled in class scopes, but the alias object
        # and its evaluation function use the unmangled source name.
        name=makeConstantRefNode(constant=node.name.id, source_ref=source_ref),
        type_params=type_params,
        value=_makeTypeExpressionFactory(
            provider=value_provider,
            function_name=node.name.id,
            value_node=node.value,
            source_ref=source_ref,
        ),
        source_ref=source_ref,
    )

    if type_variables:
        statements = [
            makeStatementAssignmentVariable(
                variable=type_param_var,
                source=buildNode(
                    provider=value_provider,
                    node=type_param,
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            )
            for type_param, type_param_var in type_variables
        ]
        statements.append(
            StatementReturn(expression=type_alias_node, source_ref=source_ref)
        )
        value_provider.setChildBody(makeStatementsSequenceFromStatements(statements))
        type_alias_node = value_provider

    return StatementAssignmentVariableName(
        provider=provider,
        variable_name=type_alias_name,
        source=type_alias_node,
        source_ref=source_ref,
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
