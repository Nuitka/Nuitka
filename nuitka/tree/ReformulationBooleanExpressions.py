#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Reformulation of boolean and None-coalescing expressions."""

from nuitka.nodes.BuiltinTypeNodes import ExpressionBuiltinBool
from nuitka.nodes.ComparisonNodes import makeComparisonExpression
from nuitka.nodes.ConditionalNodes import (
    ExpressionConditionalAnd,
    ExpressionConditionalOr,
    makeStatementConditional,
)
from nuitka.nodes.ConstantRefNodes import makeConstantRefNode
from nuitka.nodes.OperatorNodesUnary import makeExpressionOperationUnary
from nuitka.nodes.OutlineNodes import ExpressionOutlineBody
from nuitka.nodes.ReturnNodes import makeStatementReturn
from nuitka.nodes.VariableAssignNodes import makeStatementAssignmentVariable
from nuitka.nodes.VariableRefNodes import ExpressionTempVariableRef
from nuitka.PythonVersions import python_version
from nuitka.States import states

from .ReformulationTryFinallyStatements import makeTryFinallyReleaseStatement
from .TreeHelpers import (
    buildNode,
    buildNodeList,
    getKind,
    makeStatementsSequenceFromStatement,
)


def buildBranchCondition(provider, node, source_ref):
    if python_version < 0x370:
        return buildNode(provider, node, source_ref)

    kind = getKind(node)

    # Since Python 3.7, "not" in a condition reverses the jump. Testing
    # the short-circuit result again can invoke __bool__ a second time.
    if kind == "UnaryOp" and getKind(node.op) == "Not":
        operand = buildBranchCondition(
            provider=provider, node=node.operand, source_ref=source_ref
        )
        return makeExpressionOperationUnary(
            operator="Not", operand=operand, source_ref=operand.getSourceReference()
        )

    # CPython 3.8 through 3.11 attributes branch truth tests to the
    # enclosing statement or expression. Operand calls keep their own lines.
    use_branch_line = 0x380 <= python_version < 0x3C0 and states.is_full_compat

    if kind == "BoolOp" and getKind(node.op) in ("And", "Or"):
        return _makeBoolOpNode(
            provider=provider,
            bool_op=getKind(node.op),
            values=[
                buildBranchCondition(
                    provider=provider, node=value, source_ref=source_ref
                )
                for value in node.values
            ],
            source_ref=(
                source_ref if use_branch_line else source_ref.atLineNumber(node.lineno)
            ),
        )

    value = buildNode(provider, node, source_ref)

    if use_branch_line and value.getSourceReference() != source_ref:
        return ExpressionBuiltinBool(value=value, source_ref=source_ref)

    return value


def buildBoolOpNode(provider, node, source_ref):
    return _makeBoolOpNode(
        provider=provider,
        bool_op=getKind(node.op),
        values=buildNodeList(provider, node.values, source_ref),
        source_ref=source_ref,
    )


def _makeBoolOpNode(provider, bool_op, values, source_ref):
    if bool_op == "Or":
        return makeOrNode(values=values, source_ref=source_ref)
    elif bool_op == "And":
        return makeAndNode(values=values, source_ref=source_ref)
    elif bool_op == "Coalesce":
        return _makeCoalesceNode(
            provider=provider, values=values, source_ref=source_ref
        )
    else:
        assert False, bool_op


def _makeBooleanChain(values, source_ref, node_class):
    values = list(values)
    result = values.pop()

    if node_class is ExpressionConditionalOr:
        assert values

    while values:
        left = values.pop()

        # CPython 3.8 moved the truth test in value-producing chains
        # from the operand line to the start of the expression.
        result = node_class(
            left=left,
            right=result,
            source_ref=(
                left.getCompatibleSourceReference()
                if python_version < 0x380
                else source_ref
            ),
        )

    return result


def makeOrNode(values, source_ref):
    return _makeBooleanChain(
        values=values, source_ref=source_ref, node_class=ExpressionConditionalOr
    )


def makeAndNode(values, source_ref):
    return _makeBooleanChain(
        values=values, source_ref=source_ref, node_class=ExpressionConditionalAnd
    )


def _makeCoalesceNode(provider, values, source_ref):
    outline_body = ExpressionOutlineBody(
        provider=provider, name="coalesce", source_ref=source_ref
    )
    tmp_value = outline_body.allocateTempVariable(
        temp_scope=None, name="value", temp_type="object"
    )

    statements = []

    for value in values[:-1]:
        value_ref = value.getSourceReference()

        statements.append(
            makeStatementAssignmentVariable(
                variable=tmp_value, source=value, source_ref=value_ref
            )
        )
        statements.append(
            makeStatementConditional(
                condition=makeComparisonExpression(
                    left=ExpressionTempVariableRef(
                        variable=tmp_value, source_ref=value_ref
                    ),
                    right=makeConstantRefNode(constant=None, source_ref=value_ref),
                    comparator="IsNot",
                    source_ref=value_ref,
                ),
                yes_branch=makeStatementReturn(
                    expression=ExpressionTempVariableRef(
                        variable=tmp_value, source_ref=value_ref
                    ),
                    source_ref=value_ref,
                ),
                no_branch=None,
                source_ref=value_ref,
            )
        )

    statements.append(makeStatementReturn(expression=values[-1], source_ref=source_ref))

    outline_body.setChildBody(
        makeStatementsSequenceFromStatement(
            statement=makeTryFinallyReleaseStatement(
                provider=outline_body,
                tried=statements,
                variables=(tmp_value,),
                source_ref=source_ref,
            )
        )
    )

    return outline_body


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
