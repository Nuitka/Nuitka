#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Dedicated nodes used for the 3.10 matching

Not usable with older Python as it depends on type flags not present.
"""

from .ChildrenHavingMixins import ChildrenExpressionMatchTypeCheckBaseMixin
from .ExpressionBases import ExpressionBase
from .ExpressionShapeMixins import ExpressionBoolShapeExactMixin
from .NodeBases import SideEffectsFromChildrenMixin
from .NodeMakingHelpers import (
    makeConstantReplacementNode,
    wrapExpressionWithNodeSideEffects,
)


class ExpressionMatchTypeCheckBase(
    ExpressionBoolShapeExactMixin,
    SideEffectsFromChildrenMixin,
    ChildrenExpressionMatchTypeCheckBaseMixin,
    ExpressionBase,
):
    named_children = ("value",)

    match_type_name = None

    def __init__(self, value, source_ref):
        ChildrenExpressionMatchTypeCheckBaseMixin.__init__(self, value=value)

        ExpressionBase.__init__(self, source_ref)

    def mayRaiseException(self, exception_type):
        return self.subnode_value.mayRaiseException(exception_type)

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def getMatchTypeFlag(self):
        raise NotImplementedError

    def computeExpression(self, trace_collection):
        value = self.subnode_value
        has_match_flag = self.getMatchTypeFlag()

        if has_match_flag is None:
            return self, None, None

        return (
            wrapExpressionWithNodeSideEffects(
                new_node=makeConstantReplacementNode(
                    constant=has_match_flag, node=self, user_provided=False
                ),
                old_node=value,
            ),
            "new_constant",
            "Computed %s match type check." % self.match_type_name,
        )


class ExpressionMatchTypeCheckSequence(ExpressionMatchTypeCheckBase):
    kind = "EXPRESSION_MATCH_TYPE_CHECK_SEQUENCE"

    python_version_spec = ">= 0x3a0"

    match_type_name = "sequence"

    def getMatchTypeFlag(self):
        return self.subnode_value.getTypeShape().hasShapeFlagMatchSequence()


class ExpressionMatchTypeCheckMapping(ExpressionMatchTypeCheckBase):
    kind = "EXPRESSION_MATCH_TYPE_CHECK_MAPPING"

    python_version_spec = ">= 0x3a0"

    match_type_name = "mapping"

    def getMatchTypeFlag(self):
        return self.subnode_value.getTypeShape().hasShapeFlagMatchMapping()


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
