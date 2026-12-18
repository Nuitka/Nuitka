//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/compiled_types_common.h"
#include "nuitka/prelude.h"
#endif

#if PYTHON_VERSION < 0x380 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_UNCOMPILED_FUNCTION_CALL_OPT)
PyObject *callPythonFunction(PyObject *func, PyObject *const *args, int count) {
    PyCodeObject *co = (PyCodeObject *)PyFunction_GET_CODE(func);
    PyObject *globals = PyFunction_GET_GLOBALS(func);
    PyObject *argdefs = PyFunction_GET_DEFAULTS(func);

#if PYTHON_VERSION >= 0x300
    PyObject *kwdefs = PyFunction_GET_KW_DEFAULTS(func);

    // TODO: Verify this actually matches current Python versions.
    if (kwdefs == NULL && argdefs == NULL && co->co_argcount == count &&
        co->co_flags == (CO_OPTIMIZED | CO_NEWLOCALS | CO_NOFREE))
#else
    if (argdefs == NULL && co->co_argcount == count && co->co_flags == (CO_OPTIMIZED | CO_NEWLOCALS | CO_NOFREE))
#endif
    {
        PyThreadState *tstate = PyThreadState_GET();
        CHECK_OBJECT(globals);

        PyFrameObject *frame = PyFrame_New(tstate, co, globals, NULL);

        if (unlikely(frame == NULL)) {
            return NULL;
        };

        for (int i = 0; i < count; i++) {
            frame->f_localsplus[i] = args[i];
            Py_INCREF(frame->f_localsplus[i]);
        }

        PyObject *result = PyEval_EvalFrameEx(frame, 0);

        // Frame release protects against recursion as it may lead to variable
        // destruction.
        tstate->recursion_depth++;
        Py_DECREF(frame);
        tstate->recursion_depth--;

        return result;
    }

    PyObject **defaults = NULL;
    int num_defaults = 0;

    if (argdefs != NULL) {
        defaults = &PyTuple_GET_ITEM(argdefs, 0);
        num_defaults = (int)(Py_SIZE(argdefs));
    }

    PyObject *result = PyEval_EvalCodeEx(
#if PYTHON_VERSION >= 0x300
        (PyObject *)co,
#else
        co, // code object
#endif
        globals,           // globals
        NULL,              // no locals
        (PyObject **)args, // args
        count,             // argcount
        NULL,              // kwds
        0,                 // kwcount
        defaults,          // defaults
        num_defaults,      // defcount
#if PYTHON_VERSION >= 0x300
        kwdefs,
#endif
        PyFunction_GET_CLOSURE(func));

    return result;
}

static PyObject *callPythonFunctionNoArgs(PyObject *func) {
    PyCodeObject *co = (PyCodeObject *)PyFunction_GET_CODE(func);
    PyObject *globals = PyFunction_GET_GLOBALS(func);
    PyObject *argdefs = PyFunction_GET_DEFAULTS(func);

#if PYTHON_VERSION >= 0x300
    PyObject *kwdefs = PyFunction_GET_KW_DEFAULTS(func);

    if (kwdefs == NULL && argdefs == NULL && co->co_argcount == 0 &&
        co->co_flags == (CO_OPTIMIZED | CO_NEWLOCALS | CO_NOFREE))
#else
    if (argdefs == NULL && co->co_argcount == 0 && co->co_flags == (CO_OPTIMIZED | CO_NEWLOCALS | CO_NOFREE))
#endif
    {
        PyThreadState *tstate = PyThreadState_GET();
        CHECK_OBJECT(globals);

        PyFrameObject *frame = PyFrame_New(tstate, co, globals, NULL);

        if (unlikely(frame == NULL)) {
            return NULL;
        };

        PyObject *result = PyEval_EvalFrameEx(frame, 0);

        // Frame release protects against recursion as it may lead to variable
        // destruction.
        tstate->recursion_depth++;
        Py_DECREF(frame);
        tstate->recursion_depth--;

        return result;
    }

    PyObject **defaults = NULL;
    int num_defaults = 0;

    if (argdefs != NULL) {
        defaults = &PyTuple_GET_ITEM(argdefs, 0);
        num_defaults = (int)(Py_SIZE(argdefs));
    }

    PyObject *result = PyEval_EvalCodeEx(
#if PYTHON_VERSION >= 0x300
        (PyObject *)co,
#else
        co, // code object
#endif
        globals,      // globals
        NULL,         // no locals
        NULL,         // args
        0,            // argcount
        NULL,         // kwds
        0,            // kwcount
        defaults,     // defaults
        num_defaults, // defcount
#if PYTHON_VERSION >= 0x300
        kwdefs,
#endif
        PyFunction_GET_CLOSURE(func));

    return result;
}
#endif

PyObject *CALL_METHOD_WITH_POS_ARGS(PyThreadState *tstate, PyObject *source, PyObject *attr_name,
                                    PyObject *positional_args) {
    CHECK_OBJECT(source);
    CHECK_OBJECT(attr_name);
    CHECK_OBJECT(positional_args);

#if PYTHON_VERSION < 0x300
    if (PyInstance_Check(source)) {
        PyInstanceObject *source_instance = (PyInstanceObject *)source;

        assert(attr_name != const_str_plain___dict__);
        assert(attr_name != const_str_plain___class__);

        PyObject *called_object =
            GET_STRING_DICT_VALUE((PyDictObject *)source_instance->in_dict, (PyStringObject *)attr_name);

        // Note: The "called_object" was found without taking a reference,
        // so we need not release it in this branch.
        if (called_object != NULL) {
            return CALL_FUNCTION_WITH_POS_ARGS(tstate, called_object, positional_args);
        }

        called_object = FIND_ATTRIBUTE_IN_CLASS(source_instance->in_class, attr_name);

        // Note: The "called_object" was found without taking a reference,
        // so we need not release it in this branch.
        if (called_object != NULL) {
            descrgetfunc descr_get = Py_TYPE(called_object)->tp_descr_get;

            if (descr_get == Nuitka_Function_Type.tp_descr_get) {
                if (unlikely(Py_EnterRecursiveCall((char *)" while calling a Python object"))) {
                    return NULL;
                }

                PyObject *result = Nuitka_CallMethodFunctionPosArgs(
                    tstate, (struct Nuitka_FunctionObject const *)called_object, source,
                    &PyTuple_GET_ITEM(positional_args, 0), PyTuple_GET_SIZE(positional_args));

                Py_LeaveRecursiveCall();

                return result;
            } else if (descr_get != NULL) {
                PyObject *method = descr_get(called_object, source, (PyObject *)source_instance->in_class);

                if (unlikely(method == NULL)) {
                    return NULL;
                }

                PyObject *result = CALL_FUNCTION_WITH_POS_ARGS(tstate, method, positional_args);
                Py_DECREF(method);
                return result;
            } else {
                return CALL_FUNCTION_WITH_POS_ARGS(tstate, called_object, positional_args);
            }
        } else if (unlikely(source_instance->in_class->cl_getattr == NULL)) {
            PyErr_Format(PyExc_AttributeError, "%s instance has no attribute '%s'",
                         PyString_AS_STRING(source_instance->in_class->cl_name), PyString_AS_STRING(attr_name));

            return NULL;
        } else {
            PyObject *args[] = {source, attr_name};

            called_object = CALL_FUNCTION_WITH_ARGS2(tstate, source_instance->in_class->cl_getattr, args);

            if (unlikely(called_object == NULL)) {
                return NULL;
            }

            PyObject *result = CALL_FUNCTION_WITH_POS_ARGS(tstate, called_object, positional_args);
            Py_DECREF(called_object);
            return result;
        }
    } else
#endif
    {
        PyObject *called_object;

        PyTypeObject *type = Py_TYPE(source);

        if (type->tp_getattro != NULL) {
            called_object = (*type->tp_getattro)(source, attr_name);
        } else if (type->tp_getattr != NULL) {
            called_object = (*type->tp_getattr)(source, (char *)Nuitka_String_AsString_Unchecked(attr_name));
        } else {
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_AttributeError, "'%s' object has no attribute '%s'",
                                                type->tp_name, Nuitka_String_AsString_Unchecked(attr_name));

            return NULL;
        }

        if (unlikely(called_object == NULL)) {
            return NULL;
        }

        PyObject *result = CALL_FUNCTION_WITH_POS_ARGS(tstate, called_object, positional_args);
        Py_DECREF(called_object);
        return result;
    }
}

void Nuitka_SetCallResultSystemError(PyThreadState *tstate, PyObject *callable, PyObject *result) {
#if PYTHON_VERSION < 0x350
    NUITKA_UNREFERENCED_PARAMETER(callable);

    if (result != NULL) {
        CLEAR_ERROR_OCCURRED(tstate);
        Py_DECREF(result);
        SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_SystemError, "result with error set from call");
    } else {
        SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_SystemError, "NULL result without error from call");
    }
#else
    struct Nuitka_ExceptionPreservationItem cause = Empty_Nuitka_ExceptionPreservationItem;
    char const *error;

    if (result != NULL) {
        FETCH_ERROR_OCCURRED_STATE(tstate, &cause);
        Py_DECREF(result);

#if PYTHON_VERSION < 0x3c0
        NORMALIZE_EXCEPTION_STATE(tstate, &cause);
        if (cause.exception_tb != NULL) {
            ATTACH_TRACEBACK_TO_EXCEPTION_VALUE(cause.exception_value, cause.exception_tb);
        }
#endif

#if PYTHON_VERSION < 0x3a0
        error = "returned a result with an error set";
#else
        error = "returned a result with an exception set";
#endif
    } else {
#if PYTHON_VERSION < 0x3a0
        error = "returned NULL without setting an error";
#else
        error = "returned NULL without setting an exception";
#endif
    }

    PyObject *message;
#if defined(Py_GIL_DISABLED) && PYTHON_VERSION < 0x3e0
    // CPython 3.13t can replace a native function's name while its repr or a bound method's repr reads it.
    if (PyFunction_Check(callable) || PyMethod_Check(callable)) {
        message = Nuitka_String_FromFormat("%s %s", Py_TYPE(callable)->tp_name, error);
    } else
#endif
    {
        message = Nuitka_String_FromFormat("%R %s", callable, error);
    }

    if (likely(message != NULL)) {
        SET_CURRENT_EXCEPTION_TYPE0_VALUE1(tstate, PyExc_SystemError, message);
        if (cause.exception_value == NULL) {
            ADD_CURRENT_EXCEPTION_CONTEXT(tstate);
        }
    }

    // CPython also chains the original error if the callable's repr raises.
    if (cause.exception_value != NULL) {
        struct Nuitka_ExceptionPreservationItem exception_state;
        FETCH_ERROR_OCCURRED_STATE(tstate, &exception_state);
#if PYTHON_VERSION < 0x3c0
        NORMALIZE_EXCEPTION_STATE(tstate, &exception_state);
#endif
#if PYTHON_VERSION >= 0x360
        Nuitka_Exception_SetCause(exception_state.exception_value, Py_NewRef(cause.exception_value));
#endif
        Nuitka_Exception_SetContext(exception_state.exception_value, cause.exception_value);
        RELEASE_ERROR_OCCURRED_STATE(&cause);
        RESTORE_ERROR_OCCURRED_STATE(tstate, &exception_state);
    }
#endif
}

#if PYTHON_VERSION < 0x300
static char const *_getStringAsCstrOrFallback(PyObject *name_obj, char const *fallback) {
    if (likely(name_obj != NULL)) {
        PyThreadState *tstate = PyThreadState_GET();

        struct Nuitka_ExceptionPreservationItem saved_exception_state;
        FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception_state);

        char const *result = Nuitka_String_AsString(name_obj);

        if (unlikely(result == NULL)) {
            CLEAR_ERROR_OCCURRED(tstate);
            result = fallback;
        }

        RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception_state);

        return result;
    }

    return fallback;
}
#endif

char const *GET_CLASS_NAME(PyObject *class_object) {
    if (class_object == NULL) {
        return "?";
    } else {
#if PYTHON_VERSION < 0x300
        if (PyClass_Check(class_object)) {
            return _getStringAsCstrOrFallback(((PyClassObject *)class_object)->cl_name, "?");
        }
#endif

        if (!PyType_Check(class_object)) {
            class_object = (PyObject *)Py_TYPE(class_object);
        }

        return ((PyTypeObject *)class_object)->tp_name;
    }
}

void Nuitka_Method_SetUnboundError(PyThreadState *tstate, struct Nuitka_MethodObject *method, PyObject *instance) {
    PyObject *instance_class = NULL;
    if (instance != NULL) {
        instance_class = LOOKUP_ATTRIBUTE(tstate, instance, const_str_plain___class__);
        if (instance_class == NULL) {
            CLEAR_ERROR_OCCURRED(tstate);
            instance_class = Py_NewRef((PyObject *)Py_TYPE(instance));
        }
    }

    PyObject *name = Nuitka_CompiledObject_GetNameRef((PyObject *)method->m_function, &method->m_function->m_name);
    char const *class_name = GET_CLASS_NAME(method->m_class);
    char const *actual_name;
    char const *suffix;

    if (instance_class == NULL) {
        actual_name = "nothing";
        suffix = "";
    } else {
        actual_name = GET_CLASS_NAME(instance_class);
        suffix = " instance";
    }

    PyObject *message = Nuitka_String_FromFormat(
#if PYTHON_VERSION < 0x300
        "unbound compiled_method %s() must be called with %s instance as first argument (got %s%s instead)",
        Nuitka_String_AsString(name),
#else
        "unbound compiled_method %U() must be called with %s instance as first argument (got %s%s instead)", name,
#endif
        class_name, actual_name, suffix);
    Py_DECREF(name);
    Py_XDECREF(instance_class);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
}

static PyObject *_getTypeAbstractMethods(PyThreadState *tstate, PyTypeObject *type) {
    PyObject *result = DICT_GET_ITEM1(tstate, type->tp_dict, const_str_plain___abstractmethods__);

    if (unlikely(result == NULL)) {
        if (!HAS_ERROR_OCCURRED(tstate)) {
            SET_CURRENT_EXCEPTION_TYPE0_VALUE0(tstate, PyExc_AttributeError, const_str_plain___abstractmethods__);
        }
        return NULL;
    }

    return result;
}

void formatCannotInstantiateAbstractClass(PyThreadState *tstate, PyTypeObject *type) {
    PyObject *abstract_methods = _getTypeAbstractMethods(tstate, type);
    if (unlikely(abstract_methods == NULL)) {
        return;
    }

    PyObject *sorted_methods = PySequence_List(abstract_methods);
    Py_DECREF(abstract_methods);
    if (unlikely(sorted_methods == NULL)) {
        return;
    }
    if (unlikely(PyList_Sort(sorted_methods))) {
        Py_DECREF(sorted_methods);
        return;
    }

#if PYTHON_VERSION < 0x3c0
    PyObject *comma = Nuitka_String_FromString(", ");
#else
    PyObject *comma = Nuitka_String_FromString("', '");
#endif
    CHECK_OBJECT(comma);
#if PYTHON_VERSION < 0x300
    PyObject *joined = CALL_METHOD_WITH_SINGLE_ARG(tstate, comma, const_str_plain_join, sorted_methods);
#else
    PyObject *joined = PyUnicode_Join(comma, sorted_methods);
#endif
    Py_DECREF(comma);
#if PYTHON_VERSION >= 0x390
    Py_ssize_t method_count = PyList_GET_SIZE(sorted_methods);
#endif
    Py_DECREF(sorted_methods);
    if (unlikely(joined == NULL)) {
        return;
    }

#if PYTHON_VERSION < 0x300
    char const *joined_str = Nuitka_String_AsString(joined);
    if (unlikely(joined_str == NULL)) {
        Py_DECREF(joined);
        return;
    }

    SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError, "Can't instantiate abstract class %s with abstract methods %s",
                                        type->tp_name, joined_str);
#elif PYTHON_VERSION < 0x390
    PyErr_Format(PyExc_TypeError, "Can't instantiate abstract class %s with abstract methods %U", type->tp_name,
                 joined);
#elif PYTHON_VERSION < 0x3c0
    PyErr_Format(PyExc_TypeError, "Can't instantiate abstract class %s with abstract method%s %U", type->tp_name,
                 method_count > 1 ? "s" : "", joined);
#else
    PyErr_Format(PyExc_TypeError,
                 "Can't instantiate abstract class %s without an implementation for abstract method%s '%U'",
                 type->tp_name, method_count > 1 ? "s" : "", joined);
#endif

    Py_DECREF(joined);
}

#include "HelpersCallingGenerated.c"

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
