#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""CType classes for C 'long' and 'nuitka_digit' (used in conjunction with 'PyLongObject *')."""

from nuitka.targets.Targets import isTargetValidCLongValue

from .CTypeBases import CTypeBase, CTypeNotReferenceCountedMixin


def getCLongConstantCode(constant):
    assert isTargetValidCLongValue(constant), constant

    if isTargetValidCLongValue(-constant):
        return "%dL" % constant
    else:
        return "LONG_MIN"


class CTypeCLongMixin(CTypeNotReferenceCountedMixin, CTypeBase):
    @classmethod
    def emitAssignmentCodeFromConstant(
        cls, to_name, constant, may_escape, emit, context
    ):
        # pylint: disable=unused-argument
        emit("%s = %s;" % (to_name, getCLongConstantCode(constant)))


class CTypeCLong(CTypeCLongMixin, CTypeBase):
    c_type = "long"

    helper_code = "CLONG"


class CTypeCLongDigit(CTypeCLongMixin, CTypeBase):
    c_type = "nuitka_digit"

    helper_code = "DIGIT"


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
