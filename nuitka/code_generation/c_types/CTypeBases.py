#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Base class for all C types.

Defines the interface to use by code generation on C types. Different
types then have to overload the class methods.
"""

_type_indicators = {
    "PyObject *": "o",
    "PyObject **": "O",
    "struct Nuitka_CellObject *": "c",
    "PyCellObject *": "c",
    "nuitka_bool": "b",
    "nuitka_ilong": "L",
}


class CTypeBase(object):
    c_type = None

    @classmethod
    def getTypeIndicator(cls):
        return _type_indicators[cls.c_type]

    @classmethod
    def getStructStorageCType(cls):
        """Return the C type to use when storing the value in the frame locals struct."""
        return cls.c_type

    @classmethod
    def getStructInitValueCode(cls, variable_code_name):
        """Return the C expression to initialize the frame locals struct member with."""
        return variable_code_name

    @classmethod
    def getInitValue(cls, init_from):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def getInitTestConditionCode(cls, value_name, inverted):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def emitValueAccessCode(cls, value_name, emit, context):
        """Return the value declaration and whether a bound result owns a reference.

        An unbound value has no reference to release. Register cleanup only
        after testing the returned declaration for initialization.
        """
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def emitVariableAssignCode(
        cls, value_name, needs_release, tmp_name, ref_count, inplace, emit, context
    ):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def getDeleteObjectCode(
        cls, to_name, value_name, needs_check, tolerant, emit, context
    ):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def getVariableArgReferencePassingCode(cls, variable_code_name):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def getVariableArgDeclarationCode(cls, variable_code_name):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def getCellObjectAssignmentCode(cls, target_cell_code, variable_code_name, emit):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def emitAssignmentCodeFromBoolCondition(cls, to_name, condition, emit):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def emitAssignmentCodeToNuitkaIntOrLong(
        cls, to_name, value_name, needs_check, emit, context
    ):
        # pylint: disable=unused-argument
        assert False, to_name

    @classmethod
    def hasReleaseCode(cls):
        return False

    @classmethod
    def getReleaseCode(cls, value_name, needs_check, emit):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def emitReInitCode(cls, value_name, emit):
        """Reset variable storage to unassigned state without releasing."""
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def getTakeReferenceCode(cls, value_name, emit):
        # pylint: disable=unused-argument
        assert False, (value_name, cls.c_type)

    @classmethod
    def emitTruthCheckCode(cls, to_name, value_name, emit):
        """Check the truth of a value and indicate exception to an int."""
        assert to_name.c_type == "int", to_name

        emit("%s = %s ? 1 : 0;" % (to_name, cls.getTruthCheckCode(value_name)))

    @classmethod
    def emitValueAssertionCode(cls, value_name, emit):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def emitReleaseAssertionCode(cls, value_name, emit):
        """Assert that the container of the value is not released already or unassigned."""
        cls.emitValueAssertionCode(value_name, emit)

    @classmethod
    def emitAssignConversionCode(cls, to_name, value_name, needs_check, emit, context):
        # pylint: disable=unused-argument
        assert False, cls.c_type

    @classmethod
    def isDualType(cls):
        return False

    @classmethod
    def holdsObjectReference(cls):
        """Does a value of this C type itself hold a Python object reference?

        This is about storage ownership, not about whether reading from this
        type can produce an object reference. Types that only provide a read
        path, e.g. module variable slots, do not hold the reference.
        """

        assert False, cls.c_type


class CTypeNotReferenceCountedMixin(object):
    """Mixin for C types that have no reference counting mechanism."""

    @classmethod
    def holdsObjectReference(cls):
        return False

    @classmethod
    def getReleaseCode(cls, value_name, needs_check, emit):
        if not needs_check:
            cls.emitValueAssertionCode(value_name, emit=emit)

    @classmethod
    def getTakeReferenceCode(cls, value_name, emit):
        pass

    @classmethod
    def emitReleaseAssertionCode(cls, value_name, emit):
        pass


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
