//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

#if PYTHON_VERSION >= 0x300
PyObject *SELECT_METACLASS(PyThreadState *tstate, PyObject *metaclass, PyObject *bases) {
    CHECK_OBJECT(metaclass);
    CHECK_OBJECT(bases);

    if (likely(PyType_Check(metaclass))) {
        Py_ssize_t nbases = PyTuple_GET_SIZE(bases);
        PyTypeObject *winner = (PyTypeObject *)metaclass;

#if _DEBUG_CLASSES
        PRINT_STRING("Bases:");
        PRINT_ITEM((PyObject *)bases);
        PRINT_NEW_LINE();
#endif

        for (int i = 0; i < nbases; i++) {
            PyObject *base = PyTuple_GET_ITEM(bases, i);

            PyTypeObject *base_type = Py_TYPE(base);

            if (Nuitka_Type_IsSubtype(winner, base_type)) {
                continue;
            } else if (Nuitka_Type_IsSubtype(base_type, winner)) {
                winner = base_type;
                continue;
            } else {
                SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError,
                                                "metaclass conflict: the metaclass of a derived class must be a "
                                                "(non-strict) subclass of the metaclasses of all its bases");

                return NULL;
            }
        }

        if (unlikely(winner == NULL)) {
            return NULL;
        }

#if _DEBUG_CLASSES
        PRINT_STRING("Metaclass winner:");
        PRINT_ITEM((PyObject *)winner);
        PRINT_NEW_LINE();
#endif

        Py_INCREF(winner);
        return (PyObject *)winner;
    } else {
#if _DEBUG_CLASSES
        PRINT_STRING("Metaclass not a type is used:");
        PRINT_ITEM((PyObject *)metaclass);
        PRINT_NEW_LINE();
#endif

        Py_INCREF(metaclass);
        return metaclass;
    }
}
#endif

#if PYTHON_VERSION >= 0x360
PyObject *CALL_METACLASS_WITH_CLASS_CELL(PyThreadState *tstate, PyObject *metaclass, PyObject *args, PyObject *kw,
                                         PyObject *cell) {
    PyObject *result = CALL_FUNCTION(tstate, metaclass, args, kw);
    if (unlikely(result == NULL) || !PyType_Check(result)) {
        return result;
    }

    PyObject *value = Nuitka_CellOrPyCell_GetRef(cell);
    if (likely(value == result)) {
        Py_DECREF(value);
        return result;
    }

    PyObject *name = PyTuple_GET_ITEM(args, 0);
    PyObject *exception_type;
    PyObject *message;

    if (value == NULL) {
#if PYTHON_VERSION < 0x380
        Nuitka_CellOrPyCell_SetTakeRef(cell, Py_NewRef(result));
        return result;
#else
        exception_type = PyExc_RuntimeError;
        message = Nuitka_String_FromFormat(
            "__class__ not set defining %R as %R. Was __classcell__ propagated to type.__new__?", name, result);
#endif
    } else {
        exception_type = PyExc_TypeError;
        message = Nuitka_String_FromFormat("__class__ set to %R defining %R as %R", value, name, result);
    }

    Py_XDECREF(value);
    Py_DECREF(result);

    struct Nuitka_ExceptionPreservationItem exception_state;
    if (unlikely(message == NULL)) {
#if PYTHON_VERSION < 0x3b5
        // Before Python 3.11.5 (gh-107915) a failing __repr__ replaced the error with one lacking a message.
        CLEAR_ERROR_OCCURRED(tstate);
        SET_EXCEPTION_PRESERVATION_STATE_FROM_TYPE0(tstate, &exception_state, exception_type);
#else
        return NULL;
#endif
    } else {
        SET_EXCEPTION_PRESERVATION_STATE_FROM_TYPE0_VALUE1(tstate, &exception_state, exception_type, message);
    }

    ADD_EXCEPTION_CONTEXT(tstate, &exception_state);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &exception_state);
    return NULL;
}
#endif

//     Part of "Nuitka", an optimizing Python compiler that is compatible and
//     integrates with CPython, but also works on its own.
//
//     Licensed under the GNU Affero General Public License, Version 3 (the "License");
//     you may not use this file except in compliance with the License.
//     You may obtain a copy of the License at
//
//        https://www.gnu.org/licenses/agpl-3.0.txt
//
//     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
//     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
//
//     Unless required by applicable law or agreed to in writing, software
//     distributed under the License is distributed on an "AS IS" BASIS,
//     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//     See the License for the specific language governing permissions and
//     limitations under the License.
