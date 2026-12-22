//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// Reconstruct minimal positional + keyword argument calls for built-ins with
// optional keyword-passable parameters.

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

PyObject *CALL_BUILTIN_KW_ARGS(PyThreadState *tstate, PyObject *callable, PyObject **args, char const **arg_names,
                               int max_args, int kw_only_args) {
    int i = 0;

    while (i < max_args - kw_only_args) {
        if (args[i] == NULL) {
            break;
        }

        CHECK_OBJECT(args[i]);

        i++;
    }

    int usable_args = i;

    PyObject *kw_dict = NULL;

    while (i < max_args) {
        if (args[i] != NULL) {
            CHECK_OBJECT(args[i]);

            if (kw_dict == NULL) {
                kw_dict = MAKE_DICT_EMPTY(tstate);
            }

            NUITKA_MAY_BE_UNUSED bool res = DICT_SET_ITEM_STRING(tstate, kw_dict, arg_names[i], args[i]);
            assert(res != false);
        }

        i++;
    }

    PyObject *args_tuple = MAKE_TUPLE_VAR(tstate, args, usable_args);

    PyObject *result = CALL_FUNCTION(tstate, callable, args_tuple, kw_dict);
    Py_XDECREF(kw_dict);
    Py_DECREF(args_tuple);

    return result;
}

NUITKA_DEFINE_BUILTIN(compile)

#if PYTHON_VERSION < 0x300
PyObject *COMPILE_CODE(PyThreadState *tstate, PyObject *source_code, PyObject *file_name, PyObject *mode,
                       PyObject *flags, PyObject *dont_inherit)
#else
PyObject *COMPILE_CODE(PyThreadState *tstate, PyObject *source_code, PyObject *file_name, PyObject *mode,
                       PyObject *flags, PyObject *dont_inherit, PyObject *optimize)
#endif
{
    // May be a source, but also could already be a compiled object, in which
    // case this should just return it.
    if (PyCode_Check(source_code)) {
        Py_INCREF(source_code);
        return source_code;
    }

    PyObject *pos_args = MAKE_TUPLE3(tstate, source_code, file_name, mode);

    PyObject *kw_values[] = {
        flags,
        dont_inherit,
#if PYTHON_VERSION >= 0x300
        optimize,
#endif
    };

    char const *kw_keys[] = {
        "flags",
        "dont_inherit",
#if PYTHON_VERSION >= 0x300
        "optimize",
#endif
    };

    PyObject *kw_args = MAKE_DICT_CSTR_X(tstate, kw_keys, kw_values, sizeof(kw_values) / sizeof(PyObject *));

    NUITKA_ASSIGN_BUILTIN(compile);

    PyObject *result = CALL_FUNCTION(tstate, NUITKA_ACCESS_BUILTIN(compile), pos_args, kw_args);

    Py_DECREF(pos_args);
    Py_XDECREF(kw_args);

    return result;
}

#if PYTHON_VERSION < 0x300
PyObject *COMPILE_CODE_EXEC(PyThreadState *tstate, PyObject *source_code, PyObject *file_name, PyObject *mode,
                            PyObject *flags, PyObject *dont_inherit)
#else
PyObject *COMPILE_CODE_EXEC(PyThreadState *tstate, PyObject *source_code, PyObject *file_name, PyObject *mode,
                            PyObject *flags, PyObject *dont_inherit, PyObject *optimize)
#endif
{
#if defined(Py_GIL_DISABLED) && PYTHON_VERSION < 0x3e0
    // The "compile" built-in suppresses constant immortalization for explicit
    // compile calls. Cancel that here, because "exec" and "eval" in CPython do
    // not suppress it. An active user suppression remains in effect, since it
    // makes the value negative both before and after the built-in call.
    PyInterpreterState *interp = _PyInterpreterState_GET();
    _Py_atomic_add_int(&interp->gc.immortalize, 2);
#elif defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3e0
    // Same as above, but Python3.14 uses a thread state counter for this.
    _PyThreadStateImpl *tstate_impl = (_PyThreadStateImpl *)tstate;
    tstate_impl->suppress_co_const_immortalization -= 1;
#endif

#if PYTHON_VERSION < 0x300
    PyObject *result = COMPILE_CODE(tstate, source_code, file_name, mode, flags, dont_inherit);
#else
    PyObject *result = COMPILE_CODE(tstate, source_code, file_name, mode, flags, dont_inherit, optimize);
#endif

#if defined(Py_GIL_DISABLED) && PYTHON_VERSION < 0x3e0
    _Py_atomic_add_int(&interp->gc.immortalize, -2);
#elif defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3e0
    tstate_impl->suppress_co_const_immortalization += 1;
#endif

    return result;
}

#if PYTHON_VERSION < 0x300

bool EXEC_FILE_ARG_HANDLING(PyThreadState *tstate, PyObject **prog, PyObject **name) {
    CHECK_OBJECT(*prog);
    CHECK_OBJECT(*name);

    if (PyFile_Check(*prog)) {
        PyObject *old = *name;
        *name = PyFile_Name(*prog);
        Py_INCREF(*name);
        Py_DECREF(old);

        if (unlikely(*name == NULL)) {
            return false;
        }

        old = *prog;
        *prog = CALL_METHOD_NO_ARGS(tstate, *prog, const_str_plain_read);
        Py_DECREF(old);

        if (unlikely(*prog == NULL)) {
            return false;
        }
    }

    return true;
}
#endif

// Shared by both "eval" and "exec".
PyObject *EVAL_CODE(PyThreadState *tstate, PyObject *code, PyObject *globals, PyObject *locals, PyObject *closure) {
    CHECK_OBJECT(code);
    CHECK_OBJECT(globals);
    CHECK_OBJECT(locals);

    if (PyDict_Check(globals) == 0) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "exec: arg 2 must be a dictionary or None");
        return NULL;
    }

    if (locals == Py_None) {
        locals = globals;
    }

    if (PyMapping_Check(locals) == 0) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "exec: arg 3 must be a mapping or None");
        return NULL;
    }

    // Set the "__builtins__" value in globals, it is expected to be present.
    assert(builtin_module != NULL);

    if (PyDict_Check(globals)) {
        const int res = DICT_HAS_ITEM(tstate, globals, const_str_plain___builtins__);

        if (unlikely(res == -1)) {
            return NULL;
        }

        if (res == 0) {
            DICT_SET_ITEM_INFALLIBLE(tstate, globals, const_str_plain___builtins__, (PyObject *)builtin_module);
        }
    }

    if (isFakeCodeObject((PyCodeObject *)code)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError,
                                        "compiled function code objects do not work with exec/eval");
        return NULL;
    }

#if PYTHON_VERSION < 0x300
    PyObject *result = PyEval_EvalCode((PyCodeObject *)code, globals, locals);
#elif PYTHON_VERSION < 0x3b0
    PyObject *result = PyEval_EvalCode(code, globals, locals);
#else
    PyObject *result = PyEval_EvalCodeEx(code, globals, locals, NULL, 0, NULL, 0, NULL, 0, NULL, closure);
#endif

    if (unlikely(result == NULL)) {
        return NULL;
    }

    return result;
}

NUITKA_DEFINE_BUILTIN(open);

#if PYTHON_VERSION < 0x300
PyObject *BUILTIN_OPEN(PyThreadState *tstate, PyObject *file_name, PyObject *mode, PyObject *buffering) {
    NUITKA_ASSIGN_BUILTIN(open);

    PyObject *result;

    if (TRACE_FILE_OPEN(tstate, file_name, mode, buffering, &result)) {
        return result;
    }

    PyObject *args[] = {file_name, mode, buffering};

    char const *arg_names[] = {"name", "mode", "buffering"};

    return CALL_BUILTIN_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(open), args, arg_names, 3, 0);
}
#else
PyObject *BUILTIN_OPEN(PyThreadState *tstate, PyObject *file_name, PyObject *mode, PyObject *buffering,
                       PyObject *encoding, PyObject *errors, PyObject *newline, PyObject *closefd, PyObject *opener) {
    NUITKA_ASSIGN_BUILTIN(open);

    PyObject *result;

    if (TRACE_FILE_OPEN(tstate, file_name, mode, buffering, encoding, errors, newline, closefd, opener, &result)) {
        return result;
    }

    PyObject *args[] = {file_name, mode, buffering, encoding, errors, newline, closefd, opener};

    char const *arg_names[] = {"file", "mode", "buffering", "encoding", "errors", "newline", "closefd", "opener"};

    return CALL_BUILTIN_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(open), args, arg_names, 8, 0);
}

#endif

#if defined(_WIN32) && (defined(_NUITKA_ATTACH_CONSOLE_WINDOW) || defined(_NUITKA_DISABLE_CONSOLE_WINDOW))
// TODO: Have an include file for these and the defines combination.
extern PyObject *Nuitka_Win32_InputDialog(PyThreadState *tstate, PyObject *prompt);
#endif

NUITKA_DEFINE_BUILTIN(input);

PyObject *BUILTIN_INPUT(PyThreadState *tstate, PyObject *prompt) {
#if defined(_WIN32) && (defined(_NUITKA_ATTACH_CONSOLE_WINDOW) || defined(_NUITKA_DISABLE_CONSOLE_WINDOW))
    // Check if stdin is None, which happens in "windows" mode (pythonw.exe behavior).
    PyObject *stdin_obj = PySys_GetObject("stdin"); // Borrows reference
    if (stdin_obj == Py_None) {
        return Nuitka_Win32_InputDialog(tstate, prompt);
    }
#endif

    NUITKA_ASSIGN_BUILTIN(input);

#if NUITKA_STDERR_NOT_VISIBLE && (PYTHON_VERSION >= 0x300 || !defined(_WIN32))
    if (prompt != NULL) {
        PRINT_ITEM(prompt);
        prompt = NULL;
    }
#endif

    if (prompt == NULL) {
        return CALL_FUNCTION_NO_ARGS(tstate, NUITKA_ACCESS_BUILTIN(input));
    } else {
        return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(input), prompt);
    }
}

NUITKA_DEFINE_BUILTIN(staticmethod)

PyObject *BUILTIN_STATICMETHOD(PyThreadState *tstate, PyObject *value) {
    NUITKA_ASSIGN_BUILTIN(staticmethod);

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(staticmethod), value);
}

NUITKA_DEFINE_BUILTIN(classmethod)

PyObject *BUILTIN_CLASSMETHOD(PyThreadState *tstate, PyObject *value) {
    NUITKA_ASSIGN_BUILTIN(classmethod);

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(classmethod), value);
}

#if PYTHON_VERSION >= 0x300

NUITKA_DEFINE_BUILTIN(bytes);

PyObject *BUILTIN_BYTES1(PyThreadState *tstate, PyObject *value) {
    // TODO: Have a dedicated implementation instead of delegating to the built-in.
    NUITKA_ASSIGN_BUILTIN(bytes);

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(bytes), value);
}

PyObject *BUILTIN_BYTES3(PyThreadState *tstate, PyObject *value, PyObject *encoding, PyObject *errors) {
    NUITKA_ASSIGN_BUILTIN(bytes);

    PyObject *args[] = {value, encoding, errors};

    char const *arg_names[] = {"value", "encoding", "errors"};

    return CALL_BUILTIN_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(bytes), args, arg_names, 3, 0);
}
#endif

PyObject *BUILTIN_BIN(PyObject *value) {
    PyObject *result = PyNumber_ToBase(value, 2);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    return result;
}

PyObject *BUILTIN_OCT(PyThreadState *tstate, PyObject *value) {
#if PYTHON_VERSION >= 0x300
    PyObject *result = PyNumber_ToBase(value, 8);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    return result;
#else
    if (unlikely(value == NULL)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "oct() argument can't be converted to oct");
        return NULL;
    }

    PyNumberMethods *nb = Py_TYPE(value)->tp_as_number;

    if (unlikely(nb == NULL || nb->nb_oct == NULL)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "oct() argument can't be converted to oct");
        return NULL;
    }

    PyObject *result = (*nb->nb_oct)(value);

    if (result) {
        if (unlikely(!PyString_Check(result))) {
            PyErr_Format(PyExc_TypeError, "__oct__ returned non-string (type %s)", Py_TYPE(result)->tp_name);

            Py_DECREF(result);
            return NULL;
        }
    }

    return result;
#endif
}

PyObject *BUILTIN_HEX(PyThreadState *tstate, PyObject *value) {
#if PYTHON_VERSION >= 0x300
    PyObject *result = PyNumber_ToBase(value, 16);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    return result;
#else
    if (unlikely(value == NULL)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "hex() argument can't be converted to hex");
        return NULL;
    }

    PyNumberMethods *nb = Py_TYPE(value)->tp_as_number;

    if (unlikely(nb == NULL || nb->nb_hex == NULL)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "hex() argument can't be converted to hex");
        return NULL;
    }

    PyObject *result = (*nb->nb_hex)(value);

    if (likely(result)) {
        if (unlikely(!PyString_Check(result))) {
            PyErr_Format(PyExc_TypeError, "__hex__ returned non-string (type %s)", Py_TYPE(result)->tp_name);

            Py_DECREF(result);
            return NULL;
        }
    }

    return result;
#endif
}

static void SET_HASH_NOT_IMPLEMENTED_ERROR(PyThreadState *tstate, PyObject *value) {
    // TODO: Use our own formatting code.
    // spell-checker: ignore unhashable

    PyErr_Format(PyExc_TypeError, "unhashable type: '%s'", Py_TYPE(value)->tp_name);
}

#if PYTHON_VERSION < 0x300
// Helper to make hash from pointer value, compatible with CPython.
static long Nuitka_HashFromPointer(void *p) {
    size_t y = (size_t)p;
    y = (y >> 4) | (y << (8 * SIZEOF_VOID_P - 4));
    long x = (long)y;
    if (unlikely(x == -1)) {
        x = -2;
    }
    return x;
}
#endif

PyObject *BUILTIN_HASH(PyThreadState *tstate, PyObject *value) {
    PyTypeObject *type = Py_TYPE(value);

    if (likely(type->tp_hash != NULL)) {
        Py_hash_t hash = (*type->tp_hash)(value);

        if (unlikely(hash == -1)) {
            return NULL;
        }

#if PYTHON_VERSION < 0x300
        return Nuitka_PyInt_FromLong(hash);
#else
        // TODO: Have a dedicated helper of ours for this as well.
        return PyLong_FromSsize_t(hash);
#endif
    }

#if PYTHON_VERSION < 0x300
    if (likely(type->tp_compare == NULL && TP_RICHCOMPARE(type) == NULL)) {
        Py_hash_t hash = Nuitka_HashFromPointer(value);
        return Nuitka_PyInt_FromLong(hash);
    }
#endif

    SET_HASH_NOT_IMPLEMENTED_ERROR(tstate, value);
    return NULL;
}

Py_hash_t HASH_VALUE_WITH_ERROR(PyThreadState *tstate, PyObject *value) {
    PyTypeObject *type = Py_TYPE(value);

    if (likely(type->tp_hash != NULL)) {
        Py_hash_t hash = (*type->tp_hash)(value);
        return hash;
    }

#if PYTHON_VERSION < 0x300
    if (likely(type->tp_compare == NULL && TP_RICHCOMPARE(type) == NULL)) {
        return Nuitka_HashFromPointer(value);
    }
#endif

    SET_HASH_NOT_IMPLEMENTED_ERROR(tstate, value);
    return -1;
}

Py_hash_t HASH_VALUE_WITHOUT_ERROR(PyThreadState *tstate, PyObject *value) {
    PyTypeObject *type = Py_TYPE(value);

    if (likely(type->tp_hash != NULL)) {
        Py_hash_t hash = (*type->tp_hash)(value);

        if (unlikely(hash == -1)) {
            CLEAR_ERROR_OCCURRED(tstate);
        }

        return hash;
    }

#if PYTHON_VERSION < 0x300
    if (likely(type->tp_compare == NULL && TP_RICHCOMPARE(type) == NULL)) {
        return Nuitka_HashFromPointer(value);
    }
#endif

    return -1;
}

PyObject *BUILTIN_BYTEARRAY1(PyObject *value) {
    PyObject *result = PyByteArray_FromObject(value);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    return result;
}

NUITKA_DEFINE_BUILTIN(bytearray)

PyObject *BUILTIN_BYTEARRAY3(PyThreadState *tstate, PyObject *string_arg, PyObject *encoding, PyObject *errors) {
    NUITKA_ASSIGN_BUILTIN(bytearray);

    PyObject *args[] = {string_arg, encoding, errors};
    char const *arg_names[] = {"source", "encoding", "errors"};

    return CALL_BUILTIN_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(bytearray), args, arg_names, 3, 0);
}

// Two-argument "iter(callable, sentinel)" allocates CPython's private
// "calliterobject"; single-argument "iter" is inlined in headers.
// spell-checker: ignore calliterobject
typedef struct {
    PyObject_HEAD

        PyObject *it_callable;
    PyObject *it_sentinel;
} calliterobject;

PyObject *BUILTIN_ITER2(PyObject *callable, PyObject *sentinel) {
    calliterobject *result = (calliterobject *)Nuitka_GC_New(&PyCallIter_Type);

    result->it_callable = callable;
    Py_INCREF(callable);
    result->it_sentinel = sentinel;
    Py_INCREF(sentinel);

    Nuitka_GC_Track(result);

    return (PyObject *)result;
}

NUITKA_DEFINE_BUILTIN(reversed);

PyObject *BUILTIN_REVERSED(PyThreadState *tstate, PyObject *value) {
    NUITKA_ASSIGN_BUILTIN(reversed);
    CHECK_OBJECT(value);

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(reversed), value);
}

NUITKA_DEFINE_BUILTIN(sorted);

#if PYTHON_VERSION < 0x300
PyObject *BUILTIN_SORTED(PyThreadState *tstate, PyObject *iterable, PyObject *cmp, PyObject *key, PyObject *reverse) {
    NUITKA_ASSIGN_BUILTIN(sorted);

    PyObject *args[] = {iterable, cmp, key, reverse};
    char const *arg_names[] = {"iterable", "cmp", "key", "reverse"};

    return CALL_BUILTIN_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(sorted), args, arg_names, 4, 3);
}
#else
PyObject *BUILTIN_SORTED(PyThreadState *tstate, PyObject *iterable, PyObject *key, PyObject *reverse) {
    NUITKA_ASSIGN_BUILTIN(sorted);

    PyObject *args[] = {iterable, key, reverse};
    char const *arg_names[] = {"iterable", "key", "reverse"};

    return CALL_BUILTIN_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(sorted), args, arg_names, 3, 2);
}

PyObject *BUILTIN_SORTED1(PyThreadState *tstate, PyObject *iterable) {
    return BUILTIN_SORTED(tstate, iterable, NULL, NULL);
}
#endif

NUITKA_DEFINE_BUILTIN(memoryview);

PyObject *BUILTIN_MEMORYVIEW(PyThreadState *tstate, PyObject *value) {
    NUITKA_ASSIGN_BUILTIN(memoryview);

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(memoryview), value);
}

NUITKA_DEFINE_BUILTIN(print);

#if PYTHON_VERSION >= 0x300
PyObject *BUILTIN_PRINT(PyThreadState *tstate, PyObject **values, int count, PyObject *sep, PyObject *end,
                        PyObject *file, PyObject *flush) {
    CHECK_OBJECTS(values, count);

    PyObject *args_tuple = MAKE_TUPLE_VAR(tstate, values, count);

    PyObject *kw_dict = NULL;

    if (sep != NULL || end != NULL || file != NULL || flush != NULL) {
        PyObject *kw_values[] = {sep, end, file, flush};
        char const *kw_keys[] = {"sep", "end", "file", "flush"};

        kw_dict = MAKE_DICT_CSTR_X(tstate, kw_keys, kw_values, 4);

        assert(kw_dict != NULL);
    }

    PyObject *print_func = LOOKUP_BUILTIN1(tstate, const_str_plain_print);
    PyObject *result = CALL_FUNCTION(tstate, print_func, args_tuple, kw_dict);
    Py_DECREF(print_func);
    Py_DECREF(args_tuple);
    Py_XDECREF(kw_dict);

    return result;
}
#else
PyObject *BUILTIN_PRINT(PyThreadState *tstate, PyObject **values, int count, PyObject *sep, PyObject *end,
                        PyObject *file) {
    CHECK_OBJECTS(values, count);

    PyObject *args_tuple = MAKE_TUPLE_VAR(tstate, values, count);

    PyObject *kw_dict = NULL;

    if (sep != NULL || end != NULL || file != NULL) {
        PyObject *kw_values[] = {sep, end, file};
        char const *kw_keys[] = {"sep", "end", "file"};

        kw_dict = MAKE_DICT_CSTR_X(tstate, kw_keys, kw_values, 3);

        assert(kw_dict != NULL);
    }

    PyObject *print_func = LOOKUP_BUILTIN1(tstate, const_str_plain_print);
    PyObject *result = CALL_FUNCTION(tstate, print_func, args_tuple, kw_dict);
    Py_DECREF(print_func);
    Py_DECREF(args_tuple);
    Py_XDECREF(kw_dict);

    return result;
}
#endif

PyObject *BUILTIN_TYPE1(PyObject *arg) {
    CHECK_OBJECT(arg);

    PyObject *result = (PyObject *)Py_TYPE(arg);
    CHECK_OBJECT(result);

    Py_INCREF(result);
    return result;
}

PyObject *BUILTIN_TYPE3(PyThreadState *tstate, PyObject *module_name, PyObject *name, PyObject *bases, PyObject *dict) {
    PyObject *pos_args = MAKE_TUPLE3(tstate, name, bases, dict);

    PyObject *result = PyType_Type.tp_new(&PyType_Type, pos_args, NULL);

    if (unlikely(result == NULL)) {
        Py_DECREF(pos_args);
        return NULL;
    }

    PyTypeObject *type = Py_TYPE(result);

    if (likely(Nuitka_Type_IsSubtype(type, &PyType_Type))) {
        if (NuitkaType_HasFeatureClass(type) && type->tp_init != NULL) {
            int res = type->tp_init(result, pos_args, NULL);

            if (unlikely(res < 0)) {
                Py_DECREF(pos_args);
                Py_DECREF(result);
                return NULL;
            }
        }
    }

    Py_DECREF(pos_args);

    bool has_frame_globals = _Nuitka_GetThreadStateFrameGlobals(tstate) != NULL;

    // When a frame is active, PyType_Type.tp_new already resolved "__module__"
    // from its globals (including intentionally leaving it unset when "__name__"
    // is absent). Only fall back to the compile-time module name if there were
    // no active frame globals and the metaclass returned a type object.
    if (unlikely(has_frame_globals == false) && likely(Nuitka_Type_IsSubtype(type, &PyType_Type))) {
#if PYTHON_VERSION < 0x300
        int has_module = HAS_ATTR_BOOL(tstate, result, const_str_plain___module__) ? 1 : 0;
#else
        int has_module = HAS_ATTR_BOOL2(tstate, result, const_str_plain___module__);

        if (unlikely(has_module == -1)) {
            Py_DECREF(result);
            return NULL;
        }
#endif

        if (has_module == 0) {
            bool b_res = SET_ATTRIBUTE(tstate, result, const_str_plain___module__, module_name);

            if (b_res == false) {
                Py_DECREF(result);
                return NULL;
            }
        }
    }

    return result;
}

#if PYTHON_VERSION >= 0x3f0
// CPython determines the module from the current frame's function object.
// Compiled frames do not have one, so the caller passes the module dictionary
// instead and the helper fills in the correct module name.
PyObject *BUILTIN_SENTINEL(PyThreadState *tstate, PyObject *name, PyObject *repr, PyDictObject *module_dict) {
    CHECK_OBJECT(name);
    CHECK_OBJECT(module_dict);

    PyObject *args[] = {name, repr};
    char const *arg_names[] = {"name", "repr"};

    PyObject *result = CALL_BUILTIN_KW_ARGS(tstate, (PyObject *)&PySentinel_Type, args, arg_names, 2, 1);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    if (unlikely(!PySentinel_CheckExact(result))) {
        // A patched constructor returned something unexpected. Do not touch
        // attributes on an object we do not understand.
        return result;
    }

    // Compiled frames always make CPython's sentinel constructor use None for
    // the module, so replace it with the module dictionary's name.
    PyObject *dict_module_name =
        GET_STRING_DICT_VALUE1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___name__);

    if (unlikely(dict_module_name == NULL)) {
        return result;
    }

    if (unlikely(SET_ATTRIBUTE(tstate, result, const_str_plain___module__, dict_module_name) == false)) {
        CLEAR_ERROR_OCCURRED(tstate);
    }

    Py_DECREF(dict_module_name);

    return result;
}
#endif

NUITKA_DEFINE_BUILTIN(super);

#if !_NUITKA_GIL_PROTECTED && defined(_NUITKA_FULL_COMPAT)
static PyObject *Nuitka_GetSuperValue1(PyThreadState *tstate, PyDictObject *module_dict) {
    // Only full compat mode observes a dynamically shadowed 'super'. Static
    // shadowing is already handled by variable resolution, and regular code
    // does not patch it at runtime.
    PyObject *super_value = GET_STRING_DICT_VALUE1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain_super);

    if (super_value != NULL) {
        return super_value;
    }

    NUITKA_ASSIGN_BUILTIN(super);

    PyObject *result = NUITKA_ACCESS_BUILTIN(super);
    Py_INCREF(result);
    return result;
}
#else
static PyObject *Nuitka_GetSuperValue(PyThreadState *tstate, PyDictObject *module_dict) {
#ifdef _NUITKA_FULL_COMPAT
    // Only full compat mode observes a dynamically shadowed 'super'. Static
    // shadowing is already handled by variable resolution, and regular code
    // does not patch it at runtime.
    PyObject *super_value = GET_STRING_DICT_VALUE(module_dict, (Nuitka_StringObject *)const_str_plain_super);

    if (super_value != NULL) {
        return super_value;
    }
#else
    NUITKA_UNREFERENCED_PARAMETER(module_dict);
#endif

    NUITKA_ASSIGN_BUILTIN(super);

    return NUITKA_ACCESS_BUILTIN(super);
}
#endif

PyObject *BUILTIN_SUPER2(PyThreadState *tstate, PyDictObject *module_dict, PyObject *type, PyObject *obj) {
    CHECK_OBJECT(type);
    CHECK_OBJECT_X(obj);

#if !_NUITKA_GIL_PROTECTED && defined(_NUITKA_FULL_COMPAT)
    PyObject *super_value = Nuitka_GetSuperValue1(tstate, module_dict);
#else
    PyObject *super_value = Nuitka_GetSuperValue(tstate, module_dict);
#endif
    PyObject *result;

    if (obj != NULL) {
        PyObject *args[] = {type, obj};

        result = CALL_FUNCTION_WITH_ARGS2(tstate, super_value, args);
    } else {
        result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, super_value, type);
    }

#if !_NUITKA_GIL_PROTECTED && defined(_NUITKA_FULL_COMPAT)
    Py_DECREF(super_value);
#endif
    return result;
}

PyObject *BUILTIN_SUPER0(PyThreadState *tstate, PyDictObject *module_dict, PyObject *type, PyObject *obj) {
    CHECK_OBJECT(type);
    CHECK_OBJECT_X(obj);

    if (obj == Py_None) {
        obj = NULL;
    }

#if !_NUITKA_GIL_PROTECTED && defined(_NUITKA_FULL_COMPAT)
    PyObject *super_value = Nuitka_GetSuperValue1(tstate, module_dict);
#else
    PyObject *super_value = Nuitka_GetSuperValue(tstate, module_dict);
#endif
    PyObject *result;

#ifdef _NUITKA_FULL_COMPAT
    // CPython only supplies the implicit arguments to the actual 'super'
    // built-in. If the name was shadowed dynamically, it is called without
    // arguments instead.
#if PYTHON_VERSION >= 0x300
    if (!Nuitka_IsSuperCallable(super_value)) {
#else
    if (super_value != (PyObject *)&PySuper_Type) {
#endif
        result = CALL_FUNCTION_NO_ARGS(tstate, super_value);
#if !_NUITKA_GIL_PROTECTED && defined(_NUITKA_FULL_COMPAT)
        Py_DECREF(super_value);
#endif
        return result;
    }
#endif

    if (obj != NULL) {
        PyObject *args[] = {type, obj};

        result = CALL_FUNCTION_WITH_ARGS2(tstate, super_value, args);
    } else {
        result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, super_value, type);
    }

#if !_NUITKA_GIL_PROTECTED && defined(_NUITKA_FULL_COMPAT)
    Py_DECREF(super_value);
#endif
    return result;
}

#if PYTHON_VERSION >= 0x300
bool Nuitka_IsSuperCallable(PyObject *value) {
    CHECK_OBJECT(value);

    if (!PyType_Check(value)) {
        return false;
    }

    PyTypeObject *type = (PyTypeObject *)value;

    if (type == &PySuper_Type) {
        return true;
    }

    if (Py_TYPE(type)->tp_call != PyType_Type.tp_call) {
        return false;
    }

    return Nuitka_Type_IsSubtype(type, &PySuper_Type) && type->tp_init == PySuper_Type.tp_init &&
           type->tp_new == PySuper_Type.tp_new;
}

// CPython's zero-argument 'super' reads the first argument and '__class__'
// cell from the caller frame. Compiled frames do not keep those in CPython's
// localsplus layout, so pass the implicit arguments explicitly for classes
// inheriting the actual 'super' initialization.
PyObject *CALL_SUPER0(PyThreadState *tstate, PyObject *called, PyObject *type, PyObject *obj) {
    CHECK_OBJECT(called);
    CHECK_OBJECT(type);
    CHECK_OBJECT_X(obj);

    if (obj == Py_None) {
        obj = NULL;
    }

    if (obj != NULL) {
        PyObject *args[] = {type, obj};

        return CALL_FUNCTION_WITH_ARGS2(tstate, called, args);
    }

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, called, type);
}

PyObject *CALL_SUPER0_ERROR(PyThreadState *tstate, PyObject *error_message) {
    CHECK_OBJECT(error_message);

    Py_INCREF(error_message);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_RuntimeError, error_message);
    return NULL;
}
#endif

PyObject *BUILTIN_CALLABLE(PyObject *value) {
    int res = Nuitka_PyCheckCallable(value);
    PyObject *result = BOOL_FROM(res != 0);
    Py_INCREF_IMMORTAL(result);
    return result;
}

// TODO: Split off a dedicated helper variant without default_value.
PyObject *BUILTIN_GETATTR(PyThreadState *tstate, PyObject *obj, PyObject *attribute, PyObject *default_value) {
    CHECK_OBJECT(obj);
    CHECK_OBJECT(attribute);
    CHECK_OBJECT_X(default_value);

#if PYTHON_VERSION < 0x300
    if (PyUnicode_Check(attribute)) {
        attribute = _PyUnicode_AsDefaultEncodedString(attribute, NULL);

        if (unlikely(attribute == NULL)) {
            return NULL;
        }
    }

    if (unlikely(!PyString_Check(attribute))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "getattr(): attribute name must be string");
        return NULL;
    }
#else
    if (!PyUnicode_Check(attribute)) {
#if PYTHON_VERSION >= 0x3b0
        SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, "attribute name must be string, not '%s'",
                                            Py_TYPE(attribute)->tp_name);
#else
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "getattr(): attribute name must be string");
#endif

        return NULL;
    }
#endif

    // TODO: Once we can easily generate a variant that avoids the creation of
    // the exception as best as it can, we can switch to our own code helper.
    PyObject *result = PyObject_GetAttr(obj, attribute);

    if (result == NULL) {
        if (default_value != NULL) {
            // Only an "AttributeError" gives the default, others are raised.
            if (unlikely(!CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate))) {
                return NULL;
            }

            Py_INCREF(default_value);
            return default_value;
        } else {
            assert(HAS_ERROR_OCCURRED(tstate));

            return NULL;
        }
    } else {
        return result;
    }
}

PyObject *BUILTIN_SETATTR(PyObject *obj, PyObject *attribute, PyObject *value) {
    int res = PyObject_SetAttr(obj, attribute, value);

    if (unlikely(res < 0)) {
        return NULL;
    }

    // No reference returned.
    return Py_None;
}

PyObject *BUILTIN_DELATTR(PyObject *obj, PyObject *attribute) {
    int res = PyObject_DelAttr(obj, attribute);

    if (unlikely(res < 0)) {
        return NULL;
    }

    // No reference returned.
    return Py_None;
}

PyObject *BUILTIN_INT2(PyThreadState *tstate, PyObject *value, PyObject *base) {
#if PYTHON_VERSION < 0x300
#if PYTHON_VERSION >= 0x270
    if (unlikely(PyFloat_Check(base))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "integer argument expected, got float");
        return NULL;
    }
#endif
    long base_int = PyInt_AsLong(base);
#else
    Py_ssize_t base_int = Nuitka_Number_AsSsize_t(base, NULL);
#endif

    if (unlikely(base_int == -1)) {
        PyObject *error = GET_ERROR_OCCURRED(tstate);

        if (likely(error != NULL)) {
            assert(HAS_ERROR_OCCURRED(tstate));

#if PYTHON_VERSION >= 0x300
            if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, error, PyExc_OverflowError)) {
                PyErr_Format(PyExc_ValueError,
#if PYTHON_VERSION < 0x324
                             "int() arg 2 must be >= 2 and <= 36"
#elif PYTHON_VERSION < 0x364
                             "int() base must be >= 2 and <= 36"
#else
                             "int() base must be >= 2 and <= 36, or 0"
#endif
                );
            }
#endif
            return NULL;
        }
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely((base_int != 0 && base_int < 2) || base_int > 36)) {
        PyErr_Format(PyExc_ValueError,
#if PYTHON_VERSION < 0x324
                     "int() arg 2 must be >= 2 and <= 36"
#elif PYTHON_VERSION < 0x364
                     "int() base must be >= 2 and <= 36"
#else
                     "int() base must be >= 2 and <= 36, or 0"
#endif
        );

        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x300
#if LONG_MAX > INT_MAX
    if (unlikely(base_int < INT_MIN || base_int > INT_MAX)) {
        PyObject *base_obj = Nuitka_PyLong_FromLong(base_int);
        PyObject *args[2] = {value, base_obj};
        PyObject *result = CALL_FUNCTION_WITH_ARGS2(tstate, (PyObject *)&PyInt_Type, args);
        Py_DECREF(base_obj);
        return result;
    }
#endif

    if (PyString_Check(value)) {
        char const *value_str = PyString_AS_STRING(value);
        Py_ssize_t size = PyString_GET_SIZE(value);

        if (size != 0 && strlen(value_str) == (size_t)size) {
            return PyInt_FromString((char *)value_str, NULL, (int)base_int);
        }

        PyObject *base_obj = Nuitka_PyInt_FromLong(base_int);
        PyObject *args[2] = {value, base_obj};
        PyObject *result = CALL_FUNCTION_WITH_ARGS2(tstate, (PyObject *)&PyInt_Type, args);
        Py_DECREF(base_obj);
        return result;
    } else if (PyUnicode_Check(value)) {
        return PyInt_FromUnicode(PyUnicode_AS_UNICODE(value), PyUnicode_GET_LENGTH(value), (int)base_int);
    } else {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "int() can't convert non-string with explicit base");
        return NULL;
    }
#else
    if (PyUnicode_Check(value)) {
        return PyLong_FromUnicodeObject(value, (int)base_int);
    } else if (PyBytes_Check(value) || PyByteArray_Check(value)) {
        // Check for "NUL" as PyLong_FromString has no length parameter.
        Py_ssize_t size = Py_SIZE(value);
        char const *value_str;

        if (PyByteArray_Check(value)) {
            value_str = PyByteArray_AS_STRING(value);
        } else {
            value_str = PyBytes_AS_STRING(value);
        }

        if (size != 0 && strlen(value_str) == (size_t)size) {
            PyObject *result = PyLong_FromString((char *)value_str, NULL, (int)base_int);

            if (likely(result != NULL)) {
                return result;
            }

            CLEAR_ERROR_OCCURRED(tstate);
        }

        PyObject *base_obj = Nuitka_PyLong_FromLong((long)base_int);
        PyObject *args[2] = {value, base_obj};
        PyObject *result = CALL_FUNCTION_WITH_ARGS2(tstate, (PyObject *)&PyLong_Type, args);
        Py_DECREF(base_obj);

        return result;
    } else {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "int() can't convert non-string with explicit base");
        return NULL;
    }
#endif
}

#if PYTHON_VERSION < 0x300
PyObject *BUILTIN_LONG2(PyThreadState *tstate, PyObject *value, PyObject *base) {
#if PYTHON_VERSION >= 0x270
    if (unlikely(PyFloat_Check(base))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "integer argument expected, got float");
        return NULL;
    }
#endif
    long base_int = PyInt_AsLong(base);

    if (unlikely(base_int == -1)) {
        if (likely(HAS_ERROR_OCCURRED(tstate))) {
            return NULL;
        }
    }

#if LONG_MAX > INT_MAX
    if (unlikely(base_int < INT_MIN || base_int > INT_MAX)) {
        PyObject *base_obj = Nuitka_PyLong_FromLong(base_int);
        PyObject *args[2] = {value, base_obj};
        PyObject *result = CALL_FUNCTION_WITH_ARGS2(tstate, (PyObject *)&PyLong_Type, args);
        Py_DECREF(base_obj);
        return result;
    }
#endif

    if (PyString_Check(value)) {
        char const *value_str = PyString_AS_STRING(value);
        Py_ssize_t size = PyString_GET_SIZE(value);

        if (size != 0 && strlen(value_str) == (size_t)size) {
            return PyLong_FromString((char *)value_str, NULL, (int)base_int);
        }

        PyObject *base_obj = Nuitka_PyInt_FromLong(base_int);
        PyObject *args[2] = {value, base_obj};
        PyObject *result = CALL_FUNCTION_WITH_ARGS2(tstate, (PyObject *)&PyLong_Type, args);
        Py_DECREF(base_obj);
        return result;
    } else if (PyUnicode_Check(value)) {
        return PyLong_FromUnicode(PyUnicode_AS_UNICODE(value), PyUnicode_GET_LENGTH(value), (int)base_int);
    } else {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "long() can't convert non-string with explicit base");
        return NULL;
    }
}
#endif

PyObject *BUILTIN_PRINT1(PyThreadState *tstate, PyObject **values, int count) {
    CHECK_OBJECTS(values, count);

    PyObject *print_func = LOOKUP_BUILTIN1(tstate, const_str_plain_print);
    PyObject *result = CALL_FUNCTION_WITH_ARGS(tstate, print_func, values, count);
    Py_DECREF(print_func);
    return result;
}

PyObject *BUILTIN_PRINT1_NO_ARGS(PyThreadState *tstate) { return BUILTIN_PRINT1(tstate, NULL, 0); }

PyObject *BUILTIN_PRINT1_SINGLE_ARG(PyThreadState *tstate, PyObject *arg) {
    PyObject *values[] = {arg};

    return BUILTIN_PRINT1(tstate, values, 1);
}

PyObject *BUILTIN_PRINT1_TWO_ARGS(PyThreadState *tstate, PyObject *arg1, PyObject *arg2) {
    PyObject *values[] = {arg1, arg2};

    return BUILTIN_PRINT1(tstate, values, 2);
}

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
