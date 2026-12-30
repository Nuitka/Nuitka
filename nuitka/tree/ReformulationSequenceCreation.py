#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Reformulation of sequence creations."""

from nuitka.nodes.BuiltinIteratorNodes import ExpressionBuiltinIter1
from nuitka.nodes.BuiltinNextNodes import ExpressionBuiltinNext1
from nuitka.nodes.BuiltinTypeNodes import ExpressionBuiltinTuple
from nuitka.nodes.ConstantRefNodes import makeConstantRefNode
from nuitka.nodes.ContainerMakingNodes import (
    makeExpressionMakeListOrConstant,
    makeExpressionMakeSetLiteralOrConstant,
    makeExpressionMakeTuple,
    makeExpressionMakeTupleOrConstant,
)
from nuitka.nodes.ContainerOperationNodes import (
    ExpressionSetOperationUpdate,
    StatementListOperationAppend,
    StatementSetOperationAdd,
)
from nuitka.nodes.FunctionNodes import (
    ExpressionFunctionRef,
    makeExpressionFunctionCall,
    makeExpressionFunctionCreation,
)
from nuitka.nodes.ListOperationNodes import (
    ExpressionListOperationExtend,
    ExpressionListOperationExtendForUnpack,
)
from nuitka.nodes.LoopNodes import StatementLoop, StatementLoopBreak
from nuitka.nodes.OutlineNodes import ExpressionOutlineBody
from nuitka.nodes.ReturnNodes import StatementReturn
from nuitka.nodes.StatementNodes import StatementExpressionOnly
from nuitka.nodes.VariableAssignNodes import makeStatementAssignmentVariable
from nuitka.nodes.VariableRefNodes import (
    ExpressionTempVariableRef,
    ExpressionVariableRef,
)
from nuitka.PythonVersions import python_version
from nuitka.specs.ParameterSpecs import ParameterSpec

from . import SyntaxErrors
from .InternalModule import (
    internal_source_ref,
    makeInternalHelperFunctionBody,
    onceDecorator,
)
from .ReformulationTryExceptStatements import makeTryExceptSingleHandlerNode
from .ReformulationTryFinallyStatements import makeTryFinallyReleaseStatement
from .TreeHelpers import (
    buildNode,
    buildNodeTuple,
    getKind,
    makeStatementsSequenceFromStatement,
    makeStatementsSequenceFromStatements,
)


def _raiseStarredSyntaxError(element, source_ref):
    SyntaxErrors.raiseSyntaxError(
        "can use starred expression only as assignment target",
        source_ref.atColumnNumber(element.col_offset),
    )


def _buildSequenceCreationNode(
    provider, node, unpacking_builder, literal_builder, source_ref
):
    if python_version >= 0x300:
        for element in node.elts:
            if getKind(element) == "Starred":
                if python_version < 0x350:
                    _raiseStarredSyntaxError(element, source_ref)
                else:
                    return unpacking_builder(
                        provider=provider, elements=node.elts, source_ref=source_ref
                    )

    return literal_builder(
        elements=buildNodeTuple(provider, node.elts, source_ref),
        user_provided=True,
        source_ref=source_ref,
    )


def buildTupleCreationNode(provider, node, source_ref):
    return _buildSequenceCreationNode(
        provider=provider,
        node=node,
        unpacking_builder=buildTupleUnpacking,
        literal_builder=makeExpressionMakeTupleOrConstant,
        source_ref=source_ref,
    )


def buildListCreationNode(provider, node, source_ref):
    return _buildSequenceCreationNode(
        provider=provider,
        node=node,
        unpacking_builder=buildListUnpacking,
        literal_builder=makeExpressionMakeListOrConstant,
        source_ref=source_ref,
    )


def buildSetCreationNode(provider, node, source_ref):
    return _buildSequenceCreationNode(
        provider=provider,
        node=node,
        unpacking_builder=_buildSetUnpacking,
        literal_builder=makeExpressionMakeSetLiteralOrConstant,
        source_ref=source_ref,
    )


def makeContainerUnpackingHelper(
    helper_name, result_var_name, empty_constant, make_update_statement
):
    result = makeInternalHelperFunctionBody(
        name=helper_name,
        parameters=ParameterSpec(
            ps_name=helper_name,
            ps_normal_args=(),
            ps_list_star_arg="args",
            ps_dict_star_arg=None,
            ps_default_count=0,
            ps_kw_only_args=(),
            ps_pos_only_args=(),
        ),
    )

    temp_scope = None

    tmp_result_variable = result.allocateTempVariable(
        temp_scope, result_var_name, temp_type="object"
    )
    tmp_iter_variable = result.allocateTempVariable(
        temp_scope, "iter", temp_type="object"
    )
    tmp_item_variable = result.allocateTempVariable(
        temp_scope, "item", temp_type="object"
    )

    loop_body = makeStatementsSequenceFromStatements(
        makeTryExceptSingleHandlerNode(
            tried=makeStatementAssignmentVariable(
                variable=tmp_item_variable,
                source=ExpressionBuiltinNext1(
                    value=ExpressionTempVariableRef(
                        variable=tmp_iter_variable, source_ref=internal_source_ref
                    ),
                    source_ref=internal_source_ref,
                ),
                source_ref=internal_source_ref,
            ),
            exception_name="StopIteration",
            handler_body=StatementLoopBreak(source_ref=internal_source_ref),
            source_ref=internal_source_ref,
        ),
        make_update_statement(
            result_ref=ExpressionTempVariableRef(
                variable=tmp_result_variable, source_ref=internal_source_ref
            ),
            item_ref=ExpressionTempVariableRef(
                variable=tmp_item_variable, source_ref=internal_source_ref
            ),
        ),
    )

    args_variable = result.getVariableForAssignment(variable_name="args")

    tried = makeStatementsSequenceFromStatements(
        makeStatementAssignmentVariable(
            variable=tmp_iter_variable,
            source=ExpressionBuiltinIter1(
                value=ExpressionVariableRef(
                    variable=args_variable, source_ref=internal_source_ref
                ),
                source_ref=internal_source_ref,
            ),
            source_ref=internal_source_ref,
        ),
        makeStatementAssignmentVariable(
            variable=tmp_result_variable,
            source=makeConstantRefNode(
                constant=empty_constant, source_ref=internal_source_ref
            ),
            source_ref=internal_source_ref,
        ),
        StatementLoop(loop_body=loop_body, source_ref=internal_source_ref),
        StatementReturn(
            expression=ExpressionTempVariableRef(
                variable=tmp_result_variable, source_ref=internal_source_ref
            ),
            source_ref=internal_source_ref,
        ),
    )

    result.setChildBody(
        makeStatementsSequenceFromStatement(
            makeTryFinallyReleaseStatement(
                provider=result,
                tried=tried,
                variables=(
                    tmp_result_variable,
                    tmp_iter_variable,
                    tmp_item_variable,
                ),
                source_ref=internal_source_ref,
            )
        )
    )

    return result


def makeContainerUnpackingCall(helper_function, helper_args, source_ref):
    result = makeExpressionFunctionCall(
        function=makeExpressionFunctionCreation(
            function_ref=ExpressionFunctionRef(
                function_body=helper_function, source_ref=source_ref
            ),
            defaults=(),
            kw_defaults=None,
            annotations=None,
            type_params=None,
            source_ref=source_ref,
        ),
        values=(makeExpressionMakeTuple(tuple(helper_args), source_ref),),
        source_ref=source_ref,
    )

    result.setCompatibleSourceReference(helper_args[-1].getCompatibleSourceReference())

    return result


@onceDecorator
def getListUnpackingHelper():
    if python_version < 0x390:
        list_operation_extend = ExpressionListOperationExtend
    else:
        list_operation_extend = ExpressionListOperationExtendForUnpack

    return makeContainerUnpackingHelper(
        helper_name="_unpack_list",
        result_var_name="list",
        empty_constant=[],
        make_update_statement=lambda result_ref, item_ref: StatementExpressionOnly(
            expression=list_operation_extend(
                list_arg=result_ref,
                value=item_ref,
                source_ref=internal_source_ref,
            ),
            source_ref=internal_source_ref,
        ),
    )


@onceDecorator
def getSetUnpackingHelper():
    return makeContainerUnpackingHelper(
        helper_name="_unpack_set",
        result_var_name="set",
        empty_constant=set(),
        make_update_statement=lambda result_ref, item_ref: StatementExpressionOnly(
            expression=ExpressionSetOperationUpdate(
                set_arg=result_ref,
                value=item_ref,
                source_ref=internal_source_ref,
            ),
            source_ref=internal_source_ref,
        ),
    )


def _buildSequenceUnpacking(provider, elements, helper_function, source_ref):
    helper_args = []

    for element in elements:
        if getKind(element) == "Starred":
            helper_args.append(buildNode(provider, element.value, source_ref))
        else:
            helper_args.append(
                makeExpressionMakeTupleOrConstant(
                    elements=(buildNode(provider, element, source_ref),),
                    user_provided=True,
                    source_ref=source_ref,
                )
            )

    return makeContainerUnpackingCall(
        helper_function=helper_function,
        helper_args=helper_args,
        source_ref=source_ref,
    )


def makeIncrementalUnpackingOutline(provider, name, initial, make_updates, source_ref):
    """Update an unexposed temporary container between operand evaluations."""

    outline_body = ExpressionOutlineBody(
        provider=provider, name=name, source_ref=source_ref
    )

    tmp_result = outline_body.allocateTempVariable(
        temp_scope=None, name="result", temp_type="object"
    )

    def makeResultRef():
        return ExpressionTempVariableRef(variable=tmp_result, source_ref=source_ref)

    statements = [
        makeStatementAssignmentVariable(
            variable=tmp_result, source=initial, source_ref=source_ref
        )
    ]
    statements.extend(make_updates(makeResultRef))
    statements.append(
        StatementReturn(expression=makeResultRef(), source_ref=source_ref)
    )

    outline_body.setChildBody(
        makeStatementsSequenceFromStatement(
            makeTryFinallyReleaseStatement(
                provider=outline_body,
                tried=statements,
                variables=(tmp_result,),
                source_ref=source_ref,
            )
        )
    )

    return outline_body


def _buildIncrementalSequenceUnpacking(
    provider,
    elements,
    literal_builder,
    make_append_statement,
    make_update_statement,
    source_ref,
):
    # Starting with Python 3.9, CPython builds the initial non-starred
    # elements, then extends/adds one operand at a time.
    index = next(
        index for index, element in enumerate(elements) if getKind(element) == "Starred"
    )

    initial = literal_builder(
        elements=buildNodeTuple(provider, elements[:index], source_ref),
        user_provided=True,
        source_ref=source_ref,
    )

    def makeUpdates(makeResultRef):
        for element in elements[index:]:
            if getKind(element) == "Starred":
                value = buildNode(provider, element.value, source_ref)
                yield make_update_statement(
                    makeResultRef(), value, value.getSourceReference()
                )
            else:
                value = buildNode(provider, element, source_ref)
                yield make_append_statement(
                    makeResultRef(), value, value.getSourceReference()
                )

    return makeIncrementalUnpackingOutline(
        provider=provider,
        name="sequence_unpacking",
        initial=initial,
        make_updates=makeUpdates,
        source_ref=source_ref,
    )


def buildListUnpacking(provider, elements, source_ref):
    if python_version >= 0x390:
        return _buildIncrementalSequenceUnpacking(
            provider=provider,
            elements=elements,
            literal_builder=makeExpressionMakeListOrConstant,
            make_append_statement=lambda target, value, ref: StatementListOperationAppend(
                list_arg=target, value=value, source_ref=ref
            ),
            make_update_statement=lambda target, value, ref: StatementExpressionOnly(
                expression=ExpressionListOperationExtendForUnpack(
                    list_arg=target, value=value, source_ref=ref
                ),
                source_ref=ref,
            ),
            source_ref=source_ref,
        )
    else:
        return _buildSequenceUnpacking(
            provider=provider,
            elements=elements,
            helper_function=getListUnpackingHelper(),
            source_ref=source_ref,
        )


def buildTupleUnpacking(provider, elements, source_ref):
    return ExpressionBuiltinTuple(
        value=buildListUnpacking(provider, elements, source_ref), source_ref=source_ref
    )


def _buildSetUnpacking(provider, elements, source_ref):
    if python_version >= 0x390:
        return _buildIncrementalSequenceUnpacking(
            provider=provider,
            elements=elements,
            literal_builder=makeExpressionMakeSetLiteralOrConstant,
            make_append_statement=lambda target, value, ref: StatementSetOperationAdd(
                set_arg=target, value=value, source_ref=ref
            ),
            make_update_statement=lambda target, value, ref: StatementExpressionOnly(
                expression=ExpressionSetOperationUpdate(
                    set_arg=target, value=value, source_ref=ref
                ),
                source_ref=ref,
            ),
            source_ref=source_ref,
        )
    else:
        return _buildSequenceUnpacking(
            provider=provider,
            elements=elements,
            helper_function=getSetUnpackingHelper(),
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
