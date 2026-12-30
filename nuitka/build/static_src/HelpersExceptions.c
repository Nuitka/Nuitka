//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// Non-inline helpers for formatting and normalizing exceptions to avoid code bloat.

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

void SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyObject *exception_type, char const *format, char const *value) {
    PyErr_Format(exception_type, format, value);
}

void SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyObject *exception_type, char const *format, char const *value1,
                                         char const *value2) {
    PyErr_Format(exception_type, format, value1, value2);
}

void SET_CURRENT_EXCEPTION_TYPE0_FORMAT3(PyObject *exception_type, char const *format, char const *value1,
                                         char const *value2, char const *value3) {
    PyErr_Format(exception_type, format, value1, value2, value3);
}

void SET_CURRENT_EXCEPTION_TYPE_COMPLAINT(char const *format, PyObject *mistyped) {
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, format, Py_TYPE(mistyped)->tp_name);
}

void SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED(char const *format, PyObject *mistyped) {
#if PYTHON_VERSION >= 0x3e0
    PyThreadState *tstate = PyThreadState_GET();
    PyObject *qualified_name = Nuitka_PyType_GetFullyQualifiedName(Py_TYPE(mistyped));

    if (qualified_name != NULL && PyUnicode_Check(qualified_name)) {
        char const *name = PyUnicode_AsUTF8(qualified_name);

        if (name != NULL) {
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, format, name);
            Py_DECREF(qualified_name);
            return;
        }
    }

    Py_XDECREF(qualified_name);
    CLEAR_ERROR_OCCURRED(tstate);
#endif

    SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, format, Py_TYPE(mistyped)->tp_name);
}

void SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED2(char const *format, PyObject *mistyped1, PyObject *mistyped2) {
#if PYTHON_VERSION >= 0x3e0
    PyThreadState *tstate = PyThreadState_GET();

    PyObject *qualified_name1 = Nuitka_PyType_GetFullyQualifiedName(Py_TYPE(mistyped1));

    if (qualified_name1 != NULL && PyUnicode_Check(qualified_name1)) {
        char const *name1 = PyUnicode_AsUTF8(qualified_name1);

        if (name1 != NULL) {
            PyObject *qualified_name2 = Nuitka_PyType_GetFullyQualifiedName(Py_TYPE(mistyped2));

            if (qualified_name2 != NULL && PyUnicode_Check(qualified_name2)) {
                char const *name2 = PyUnicode_AsUTF8(qualified_name2);

                if (name2 != NULL) {
                    SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError, format, name1, name2);

                    Py_DECREF(qualified_name1);
                    Py_DECREF(qualified_name2);
                    return;
                }
            }

            Py_XDECREF(qualified_name2);
        }
    }

    Py_XDECREF(qualified_name1);
    CLEAR_ERROR_OCCURRED(tstate);
#endif

    SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError, format, Py_TYPE(mistyped1)->tp_name,
                                        Py_TYPE(mistyped2)->tp_name);
}

static char const *TYPE_NAME_DESC(PyObject *type) {
    if (type == Py_None) {
        return "None";
    } else {
        return Py_TYPE(type)->tp_name;
    }
}

void SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_NICE(char const *format, PyObject *mistyped) {
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, format, TYPE_NAME_DESC(mistyped));
}

#if PYTHON_VERSION >= 0x300
static PyObject *Nuitka_Exception_NextContext(PyObject *current, PyObject *exception) {
    PyBaseExceptionObject *base = _Nuitka_PyBaseExceptionObject_cast(current);
    PyObject *next;

    Py_BEGIN_CRITICAL_SECTION(current);
    next = base->context;
    if (next == exception) {
        base->context = NULL;
    } else {
        Py_XINCREF(next);
    }
    Py_END_CRITICAL_SECTION();

    if (next == exception) {
        Py_DECREF(next);
        return NULL;
    }

    return next;
}

void Nuitka_Exception_ChainContext(PyObject *exception, PyObject *handled) {
    if (exception == handled) {
        return;
    }

    // User-assigned __context__ links can already form a cycle. Brent's
    // algorithm visits every link without allocating a set of exceptions.
    PyObject *current = Nuitka_Exception_NextContext(handled, exception);
    if (current != NULL) {
        PyObject *checkpoint = Py_NewRef(handled);
        size_t span = 1;
        size_t remaining = 1;

        while (current != NULL && current != checkpoint) {
            if (--remaining == 0) {
                Py_SETREF(checkpoint, Py_NewRef(current));
                span *= 2;
                remaining = span;
            }

            PyObject *next = Nuitka_Exception_NextContext(current, exception);
            Py_DECREF(current);
            current = next;
        }

        Py_XDECREF(current);
        Py_DECREF(checkpoint);
    }

    Nuitka_Exception_SetContext(exception, handled);
}
#endif

static PyObject *_Nuitka_Err_CreateException(PyThreadState *tstate, PyObject *exception_type, PyObject *value) {
    PyObject *exc;

    if (value == NULL || value == Py_None) {
        exc = CALL_FUNCTION_NO_ARGS(tstate, exception_type);
    } else if (PyTuple_Check(value)) {
        exc = CALL_FUNCTION_WITH_POS_ARGS(tstate, exception_type, value);
    } else {
        exc = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, exception_type, value);
    }

    if (exc != NULL && !PyExceptionInstance_Check(exc)) {
#if PYTHON_VERSION < 0x300
        SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError,
                                            "calling %s should have returned an instance of BaseException, not %s",
                                            Py_TYPE(exception_type)->tp_name, Py_TYPE(exc)->tp_name);
#else
        PyObject *type_repr = PyObject_Repr(exception_type);
        if (likely(type_repr != NULL)) {
            PyObject *message =
                Nuitka_String_FromFormat("calling %U should have returned an instance of BaseException, not %s",
                                         type_repr, Py_TYPE(exc)->tp_name);
            Py_DECREF(type_repr);
            SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
        }
#endif
        Py_DECREF(exc);

        return NULL;
    }

    return exc;
}

PyObject *MAKE_EXCEPTION_WITH_VALUE(PyThreadState *tstate, PyObject *exception_type, PyObject *value) {
    return _Nuitka_Err_CreateException(tstate, exception_type, value);
}

#if PYTHON_VERSION >= 0x3d0
// TODO: Merge with old branch for enhancements.
void Nuitka_Err_NormalizeException(PyThreadState *tstate, PyObject **exc, PyObject **val, PyTracebackObject **tb) {
    int recursion_depth = 0;
    tstate->recursion_headroom++;

    PyObject *type, *value;
    PyTracebackObject *initial_tb;

restart:
    type = *exc;

    if (type == NULL) {
        tstate->recursion_headroom--;
        return;
    }

    value = *val;

    if (!value) {
        Py_INCREF_IMMORTAL(Py_None);
        value = Py_None;
    }

    if (PyExceptionClass_Check(type)) {
        PyObject *instance_class = NULL;

        int is_subclass = 0;

        if (PyExceptionInstance_Check(value)) {
            instance_class = PyExceptionInstance_Class(value);

            is_subclass = Nuitka_Object_IsSubclass(tstate, instance_class, type);
            if (is_subclass < 0) {
                goto error;
            }
        }

        if (!is_subclass) {
            PyObject *fixed_value = _Nuitka_Err_CreateException(tstate, type, value);

            if (fixed_value == NULL) {
                goto error;
            }

            Py_SETREF(value, fixed_value);
        } else if (instance_class != type) {
            Py_SETREF(type, Py_NewRef(instance_class));
        }
    }
    *exc = type;
    *val = value;
    tstate->recursion_headroom--;
    return;

error:
    Py_DECREF(type);
    Py_DECREF(value);
    recursion_depth++;
    if (recursion_depth == 32) {
        _PyErr_SetString(tstate, PyExc_RecursionError,
                         "maximum recursion depth exceeded "
                         "while normalizing an exception");
    }

    PyTracebackObject *dummy_tb = NULL;
    PyTracebackObject **tb_ptr = tb != NULL ? tb : &dummy_tb;
    initial_tb = *tb_ptr;

    struct Nuitka_ExceptionPreservationItem exception_state;
    FETCH_ERROR_OCCURRED_STATE(tstate, &exception_state);

    ASSIGN_ARGS_FROM_EXCEPTION_PRESERVATION_STATE(&exception_state, exc, val, tb_ptr);
    RELEASE_ERROR_OCCURRED_STATE(&exception_state);

    assert(*exc != NULL);
    if (initial_tb != NULL) {
        if (*tb_ptr == NULL) {
            *tb_ptr = initial_tb;
        } else {
            Py_DECREF(initial_tb);
        }
    }
    Py_XDECREF(dummy_tb);
    if (recursion_depth >= 32 + 2) {
        if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, *exc, PyExc_MemoryError)) {
            Py_FatalError("Cannot recover from MemoryErrors while normalizing exceptions.");
        } else {
            Py_FatalError("Cannot recover from the recursive normalization of an exception.");
        }
    }
    goto restart;
}
#else
// Replacement for PyErr_NormalizeException that avoids the C API call overhead
// in the normal case and delegates recursive normalization errors to CPython.
void Nuitka_Err_NormalizeException(PyThreadState *tstate, PyObject **exc, PyObject **val, PyTracebackObject **tb) {
    PyObject *type = *exc;

    assert(type != NULL && type != Py_None);

    PyObject *value = *val;

    // Allow setting the value to NULL for time savings with quick type only errors.
    if (value == NULL) {
        value = Py_None;
        Py_INCREF_IMMORTAL(value);
    }

    if (PyExceptionClass_Check(type)) {
        PyObject *instance_class = NULL;

        int is_subclass = 0;

        if (PyExceptionInstance_Check(value)) {
            instance_class = PyExceptionInstance_Class(value);

            is_subclass = Nuitka_Object_IsSubclass(tstate, instance_class, type);

            if (is_subclass < 0) {
                goto error;
            }
        }

        if (!is_subclass) {
            PyObject *fixed_value = _Nuitka_Err_CreateException(tstate, type, value);

            if (unlikely(fixed_value == NULL)) {
                goto error;
            }

            Py_DECREF(value);
            value = fixed_value;
        } else if (instance_class != type) {
            Py_INCREF(instance_class);
            Py_DECREF(type);

            type = instance_class;
        }
    }

    *exc = type;
    *val = value;

    return;

error:

    Py_DECREF(type);
    Py_DECREF(value);
    PyTracebackObject *dummy_tb = NULL;
    PyTracebackObject **tb_ptr = tb != NULL ? tb : &dummy_tb;
    PyTracebackObject *initial_tb = *tb_ptr;

    struct Nuitka_ExceptionPreservationItem exception_state;
    FETCH_ERROR_OCCURRED_STATE(tstate, &exception_state);

    ASSIGN_ARGS_FROM_EXCEPTION_PRESERVATION_STATE(&exception_state, exc, val, tb_ptr);
    RELEASE_ERROR_OCCURRED_STATE(&exception_state);

    if (initial_tb != NULL) {
        if (*tb_ptr == NULL) {
            *tb_ptr = initial_tb;
        } else {
            Py_DECREF(initial_tb);
        }
    }

#if PYTHON_VERSION >= 0x380
    _PyErr_NormalizeException(tstate, exc, val, (PyObject **)tb_ptr);
#else
    PyErr_NormalizeException(exc, val, (PyObject **)tb_ptr);
#endif

    Py_XDECREF(dummy_tb);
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
