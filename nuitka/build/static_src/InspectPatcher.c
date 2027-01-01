//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

/**
 * This is responsible for updating parts of CPython to better work with Nuitka
 * by replacing CPython implementations with enhanced versions.
 */

/* This file is included from another C file, help IDEs to still parse it on its own. */
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"

#if PYTHON_VERSION >= 0x3d0 && _NUITKA_FRAME_LOCALS_PROXY
static PyTypeObject Nuitka_FrameLocalsProxy_Type;
#endif

#if PYTHON_VERSION >= 0x3d0
static PyObject *_Nuitka_Frame_GetLocalsDict(struct Nuitka_FrameObject *nuitka_frame);
static PyObject *_Nuitka_Frame_get_locals(PyObject *self, void *data);
#endif
#endif

#if 0x300 <= PYTHON_VERSION && PYTHON_VERSION < 0x3f0
// From 3.15 inspect reads the state descriptors directly.
static PyObject *module_inspect;

static char *kw_list_object[] = {(char *)"object", NULL};

// spell-checker: ignore getcoroutinestate,getgeneratorstate

static PyObject *old_getgeneratorstate = NULL;

static PyObject *_inspect_getgeneratorstate_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *obj;

    if (!PyArg_ParseTupleAndKeywords(args, kwds, "O:getgeneratorstate", kw_list_object, &obj, NULL)) {
        return NULL;
    }

    CHECK_OBJECT(obj);

    if (Nuitka_Generator_Check(obj)) {
        struct Nuitka_GeneratorObject *generator = (struct Nuitka_GeneratorObject *)obj;

        uint8_t status = Nuitka_Generator_GetState(generator);
        if (status == status_Executing) {
            return PyObject_GetAttrString(module_inspect, "GEN_RUNNING");
        } else if (status == status_Finished) {
#if PYTHON_VERSION == 0x3c0
            // CPython 3.12.0 fails to clear the frame of a generator that is
            // closed before it started, and therefore reports it as created.
            if (generator->m_closed_before_start) {
                return PyObject_GetAttrString(module_inspect, "GEN_CREATED");
            }
#endif
            return PyObject_GetAttrString(module_inspect, "GEN_CLOSED");
        } else if (status == status_Unused) {
            return PyObject_GetAttrString(module_inspect, "GEN_CREATED");
        } else {
            return PyObject_GetAttrString(module_inspect, "GEN_SUSPENDED");
        }
    } else {
        return old_getgeneratorstate->ob_type->tp_call(old_getgeneratorstate, args, kwds);
    }
}

static PyMethodDef _method_def_inspect_getgeneratorstate_replacement = {
    "getgeneratorstate", CAST_METHOD_KW(_inspect_getgeneratorstate_replacement), METH_VARARGS | METH_KEYWORDS, NULL};

#if PYTHON_VERSION >= 0x350
static PyObject *old_getcoroutinestate = NULL;

static PyObject *_inspect_getcoroutinestate_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *obj;

    if (!PyArg_ParseTupleAndKeywords(args, kwds, "O:getcoroutinestate", kw_list_object, &obj, NULL)) {
        return NULL;
    }

    if (Nuitka_Coroutine_Check(obj)) {
        struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)obj;

        uint8_t status = Nuitka_Coroutine_GetState(coroutine);
        if (status == status_Executing) {
            return PyObject_GetAttrString(module_inspect, "CORO_RUNNING");
        } else if (status == status_Finished) {
#if PYTHON_VERSION == 0x3c0
            // CPython 3.12.0 fails to clear the frame of a coroutine that is
            // closed before it started, and therefore reports it as created.
            if (coroutine->m_closed_before_start) {
                return PyObject_GetAttrString(module_inspect, "CORO_CREATED");
            }
#endif
            return PyObject_GetAttrString(module_inspect, "CORO_CLOSED");
        } else if (status == status_Unused) {
            return PyObject_GetAttrString(module_inspect, "CORO_CREATED");
        } else {
            return PyObject_GetAttrString(module_inspect, "CORO_SUSPENDED");
        }
    } else {
        return old_getcoroutinestate->ob_type->tp_call(old_getcoroutinestate, args, kwds);
    }
}

#if PYTHON_VERSION >= 0x3c0
static PyObject *old_getasyncgenstate = NULL;

static PyObject *_inspect_getasyncgenstate_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    static char *kw_list_agen[] = {(char *)"agen", NULL};
    PyObject *obj;
    if (!PyArg_ParseTupleAndKeywords(args, kwds, "O:getasyncgenstate", kw_list_agen, &obj)) {
        return NULL;
    }

    if (!Nuitka_Asyncgen_Check(obj)) {
        return old_getasyncgenstate->ob_type->tp_call(old_getasyncgenstate, args, kwds);
    }

    // Through 3.14 inspect uses ag_running even when PyIter_Send
    // executes the frame directly without starting an asend.
    struct Nuitka_AsyncgenObject *asyncgen = (struct Nuitka_AsyncgenObject *)obj;
    if (Nuitka_Asyncgen_IsRunning(asyncgen)) {
        return LOOKUP_ATTRIBUTE(PyThreadState_GET(), module_inspect, const_str_plain_AGEN_RUNNING);
    }

    uint8_t state = Nuitka_Asyncgen_GetState(asyncgen);
    if (state == status_Finished) {
        return LOOKUP_ATTRIBUTE(PyThreadState_GET(), module_inspect, const_str_plain_AGEN_CLOSED);
    } else if (state == status_Suspended) {
        return LOOKUP_ATTRIBUTE(PyThreadState_GET(), module_inspect, const_str_plain_AGEN_SUSPENDED);
    } else {
        return LOOKUP_ATTRIBUTE(PyThreadState_GET(), module_inspect, const_str_plain_AGEN_CREATED);
    }
}

static PyMethodDef _method_def_inspect_getasyncgenstate_replacement = {
    "getasyncgenstate", CAST_METHOD_KW(_inspect_getasyncgenstate_replacement), METH_VARARGS | METH_KEYWORDS, NULL};
#endif

static PyMethodDef _method_def_inspect_getcoroutinestate_replacement = {
    "getcoroutinestate", CAST_METHOD_KW(_inspect_getcoroutinestate_replacement), METH_VARARGS | METH_KEYWORDS, NULL};
#endif
#endif

#if PYTHON_VERSION >= 0x350
static PyObject *module_types;
static PyObject *old_types_coroutine = NULL;
static PyObject *types_coroutine_wrapped = NULL;

static char *kw_list_coroutine[] = {(char *)"func", NULL};

static PyObject *_types_coroutine_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *func;

    if (!PyArg_ParseTupleAndKeywords(args, kwds, "O:coroutine", kw_list_coroutine, &func, NULL)) {
        return NULL;
    }

    if (Nuitka_Function_Check(func)) {
        struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)func;

        // CO_COROUTINE | CO_ITERABLE_COROUTINE (0x180)
        if (function->m_code_object->co_flags & 0x180) {
            return Py_NewRef(func);
        }

        if (function->m_code_object->co_flags & CO_GENERATOR) {
            // CO_ITERABLE_COROUTINE (0x100)
            function->m_code_object->co_flags |= 0x100;

            return Py_NewRef(func);
        }
    }

    // Use a replacement that also handles compiled coroutine and generator
    // objects, which the original "types.coroutine" will not recognize.
    if (types_coroutine_wrapped != NULL) {
        return CALL_FUNCTION_WITH_SINGLE_ARG(PyThreadState_GET(), types_coroutine_wrapped, func);
    }

    return old_types_coroutine->ob_type->tp_call(old_types_coroutine, args, kwds);
}

static PyMethodDef _method_def_types_coroutine_replacement = {"coroutine", CAST_METHOD_KW(_types_coroutine_replacement),
                                                              METH_VARARGS | METH_KEYWORDS, NULL};

#endif

#if PYTHON_VERSION >= 0x300
#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3d0

// CPython 3.11 and 3.12 "BaseExceptionGroup.split()" and ".subgroup()" check
// "PyFunction_Check()" for predicate functions, which rejects compiled
// functions. Patch both method descriptors to handle compiled functions.

static PyCFunction orig_base_exception_group_split = NULL;
static PyCFunction orig_base_exception_group_subgroup = NULL;

static PyMethodDef base_exception_group_split_method_def;
static PyMethodDef base_exception_group_subgroup_method_def;

static int _splitExceptionGroupByPredicate(PyThreadState *tstate, PyObject *exc, PyObject *predicate,
                                           bool construct_rest, PyObject **match, PyObject **rest) {
    *match = NULL;
    *rest = NULL;

    PyObject *exc_matches = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, predicate, exc);

    if (unlikely(exc_matches == NULL)) {
        return -1;
    }

    int is_match = CHECK_IF_TRUE(exc_matches);
    Py_DECREF(exc_matches);

    if (unlikely(is_match < 0)) {
        return -1;
    }

    if (is_match) {
        *match = Py_NewRef(exc);
        return 0;
    }

    if (!_PyBaseExceptionGroup_Check(exc)) {
        if (construct_rest) {
            *rest = Py_NewRef(exc);
        }

        return 0;
    }

    PyBaseExceptionGroupObject *eg = (PyBaseExceptionGroupObject *)exc;
    assert(PyTuple_CheckExact(eg->excs));

    Py_ssize_t num_excs = PyTuple_GET_SIZE(eg->excs);
    assert(num_excs > 0);

    PyObject *match_list = MAKE_LIST_EMPTY(tstate, 0);
    if (unlikely(match_list == NULL)) {
        return -1;
    }

    PyObject *rest_list = NULL;
    if (construct_rest) {
        rest_list = MAKE_LIST_EMPTY(tstate, 0);
        if (unlikely(rest_list == NULL)) {
            Py_DECREF(match_list);
            return -1;
        }
    }

    int retval = -1;

    for (Py_ssize_t i = 0; i < num_excs; i++) {
        PyObject *element = PyTuple_GET_ITEM(eg->excs, i);
        PyObject *rec_match = NULL;
        PyObject *rec_rest = NULL;

        if (unlikely(Py_EnterRecursiveCall((char *)" in exceptiongroup_split_recursive"))) {
            goto done;
        }

        int res = _splitExceptionGroupByPredicate(tstate, element, predicate, construct_rest, &rec_match, &rec_rest);

        Py_LeaveRecursiveCall();

        if (unlikely(res < 0)) {
            assert(rec_match == NULL);
            assert(rec_rest == NULL);
            goto done;
        }

        if (rec_match != NULL) {
            if (unlikely(LIST_APPEND1(match_list, rec_match) == false)) {
                Py_XDECREF(rec_rest);
                goto done;
            }
        }

        if (rec_rest != NULL) {
            assert(construct_rest);
            if (unlikely(LIST_APPEND1(rest_list, rec_rest) == false)) {
                goto done;
            }
        }
    }

    if (unlikely(_makeExceptionGroupSubset(tstate, exc, match_list, match) < 0)) {
        goto done;
    }

    if (construct_rest) {
        if (unlikely(_makeExceptionGroupSubset(tstate, exc, rest_list, rest) < 0)) {
            Py_CLEAR(*match);
            goto done;
        }
    }

    retval = 0;

done:
    Py_DECREF(match_list);
    Py_XDECREF(rest_list);

    return retval;
}

static PyObject *Nuitka_BaseExceptionGroup_split(PyObject *self, PyObject *args) {
    CHECK_OBJECT(args);
    assert(PyTuple_Check(args));

    if (PyTuple_GET_SIZE(args) == 1) {
        PyObject *matcher_value = PyTuple_GET_ITEM(args, 0);

        if (Nuitka_Function_Check(matcher_value)) {
            assert(_PyBaseExceptionGroup_Check(self));

            PyThreadState *tstate = PyThreadState_GET();
            PyObject *match = NULL;
            PyObject *rest = NULL;

            if (unlikely(_splitExceptionGroupByPredicate(tstate, self, matcher_value, true, &match, &rest) < 0)) {
                return NULL;
            }

            if (match == NULL) {
                Py_INCREF_IMMORTAL(Py_None);
                match = Py_None;
            }

            if (rest == NULL) {
                Py_INCREF_IMMORTAL(Py_None);
                rest = Py_None;
            }

            return MAKE_TUPLE2_0(tstate, match, rest);
        }
    }

    return orig_base_exception_group_split(self, args);
}

static PyObject *Nuitka_BaseExceptionGroup_subgroup(PyObject *self, PyObject *args) {
    CHECK_OBJECT(args);
    assert(PyTuple_Check(args));

    if (PyTuple_GET_SIZE(args) == 1) {
        PyObject *matcher_value = PyTuple_GET_ITEM(args, 0);

        if (Nuitka_Function_Check(matcher_value)) {
            assert(_PyBaseExceptionGroup_Check(self));

            PyThreadState *tstate = PyThreadState_GET();
            PyObject *match = NULL;
            PyObject *rest = NULL;

            if (unlikely(_splitExceptionGroupByPredicate(tstate, self, matcher_value, false, &match, &rest) < 0)) {
                return NULL;
            }

            assert(rest == NULL);

            if (match == NULL) {
                Py_INCREF_IMMORTAL(Py_None);
                return Py_None;
            }

            return match;
        }
    }

    return orig_base_exception_group_subgroup(self, args);
}

static void patchExceptionGroupMethod(char const *attribute_name, PyCFunction replacement, PyCFunction *original,
                                      PyMethodDef *method_def) {
    PyObject *descr = PyObject_GetAttrString(PyExc_BaseExceptionGroup, attribute_name);

    CHECK_OBJECT(descr);
    assert(Py_TYPE(descr) == &PyMethodDescr_Type);

    PyMethodDescrObject *method_descr = (PyMethodDescrObject *)descr;
    PyMethodDef *original_def = method_descr->d_method;

    assert(original_def != NULL);
    assert(original_def->ml_flags == METH_VARARGS);
    assert(original_def->ml_meth != replacement);

    *original = original_def->ml_meth;
    *method_def = *original_def;
    method_def->ml_meth = replacement;

    method_descr->d_method = method_def;

    Py_DECREF(descr);
}

static void patchExceptionGroupMethods(void) {
    patchExceptionGroupMethod("split", Nuitka_BaseExceptionGroup_split, &orig_base_exception_group_split,
                              &base_exception_group_split_method_def);
    patchExceptionGroupMethod("subgroup", Nuitka_BaseExceptionGroup_subgroup, &orig_base_exception_group_subgroup,
                              &base_exception_group_subgroup_method_def);

    PyType_Modified((PyTypeObject *)PyExc_BaseExceptionGroup);
}

#endif

#if PYTHON_VERSION >= 0x3c0

static char *kw_list_depth[] = {(char *)"depth", NULL};

static bool Nuitka_FrameIsCompiled(_PyInterpreterFrame *frame) {
    return ((frame->frame_obj != NULL) && Nuitka_Frame_Check((PyObject *)frame->frame_obj));
}

static bool Nuitka_FrameIsIncomplete(_PyInterpreterFrame *frame) {
    bool r = _PyFrame_IsIncomplete(frame);

    return r;
}

static PyObject *orig_sys_getframemodulename = NULL;

static PyObject *_sys_getframemodulename_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *depth_arg = NULL;

    if (!PyArg_ParseTupleAndKeywords(args, kwds, "|O:_getframemodulename", kw_list_depth, &depth_arg)) {
        return NULL;
    }

    PyObject *index_value = Nuitka_Number_Index(depth_arg ? depth_arg : const_int_0);

    if (unlikely(index_value == NULL)) {
        return NULL;
    }

    int overflow;
    long depth_long = Nuitka_PyLong_AsLongAndOverflow(index_value, &overflow);

    PyThreadState *tstate = PyThreadState_GET();

    if (unlikely(depth_long == -1 && HAS_ERROR_OCCURRED(tstate))) {
        Py_DECREF(index_value);
        return NULL;
    }

    if (unlikely(overflow != 0 || depth_long > INT_MAX || depth_long < INT_MIN)) {
        Py_DECREF(index_value);

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "Python int too large to convert to C int");

        return NULL;
    }

    Py_ssize_t depth_ssize = (Py_ssize_t)depth_long;

    _PyInterpreterFrame *frame = CURRENT_TSTATE_INTERPRETER_FRAME(tstate);
    while ((frame != NULL) && ((Nuitka_FrameIsIncomplete(frame)) || depth_ssize-- > 0)) {
        frame = frame->previous;
    }

    if ((frame != NULL) && (Nuitka_FrameIsCompiled(frame))) {
        Py_DECREF(index_value);

        PyObject *result = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, frame->f_globals, const_str_plain___name__);

        if (result == NULL) {
            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }

            Py_INCREF_IMMORTAL(Py_None);
            return Py_None;
        }

        return result;
    }

    PyObject *result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, orig_sys_getframemodulename, index_value);
    Py_DECREF(index_value);

    return result;
}

// spell-checker: ignore getframemodulename
static PyMethodDef _method_def_sys_getframemodulename_replacement = {
    "_getframemodulename", CAST_METHOD_KW(_sys_getframemodulename_replacement), METH_VARARGS | METH_KEYWORDS, NULL};

// CPython 3.12 through 3.14 "_typing" types take the module from the function
// object of the calling frame, which compiled frames lack, and
// "TypeAliasType.__module__" is read-only until Python 3.15. The 3.15
// "sentinel" built-in does the same when called through a variable.
#define MAX_TYPING_TYPES 5

static PyTypeObject *typing_types[MAX_TYPING_TYPES];
static newfunc typing_types_original_new[MAX_TYPING_TYPES];
static int typing_types_count = 0;

static _PyInterpreterFrame *getCompiledCallerFrame(PyThreadState *tstate) {
    _PyInterpreterFrame *frame = CURRENT_TSTATE_INTERPRETER_FRAME(tstate);

    while ((frame != NULL) && Nuitka_FrameIsIncomplete(frame)) {
        frame = frame->previous;
    }

    if ((frame != NULL) && Nuitka_FrameIsCompiled(frame)) {
        return frame;
    }

    return NULL;
}

static PyObject *Nuitka_typing_type_new(PyTypeObject *type, PyObject *args, PyObject *kwds) {
    newfunc original_new = NULL;

    for (int i = 0; i < typing_types_count; i++) {
        if (typing_types[i] == type) {
            original_new = typing_types_original_new[i];
            break;
        }
    }

    assert(original_new != NULL);

    PyThreadState *tstate = PyThreadState_GET();
    _PyInterpreterFrame *caller_frame = getCompiledCallerFrame(tstate);

    PyObject *caller_function = NULL;

    if (caller_frame != NULL) {
#if PYTHON_VERSION >= 0x3e0
        if (PyStackRef_IsNull(caller_frame->f_funcobj)) {
#else
        if (caller_frame->f_funcobj == NULL) {
#endif
            caller_function = PyFunction_New((PyObject *)Nuitka_InterpreterFrame_GetCodeObject(caller_frame),
                                             caller_frame->f_globals);

            if (unlikely(caller_function == NULL)) {
                return NULL;
            }

#if PYTHON_VERSION >= 0x3e0
            caller_frame->f_funcobj = PyStackRef_FromPyObjectSteal(caller_function);
#else
            caller_frame->f_funcobj = caller_function;
#endif
        }
    }

    PyObject *result = original_new(type, args, kwds);

    if (caller_function != NULL) {
#if PYTHON_VERSION >= 0x3e0
        PyStackRef_CLEAR(caller_frame->f_funcobj);
#else
        caller_frame->f_funcobj = NULL;
        Py_DECREF(caller_function);
#endif
    }

    return result;
}

static void patchTypingTypeObject(PyTypeObject *type_object) {
    assert(typing_types_count < MAX_TYPING_TYPES);
    assert(type_object->tp_new != NULL);
    assert(type_object->tp_new != (newfunc)Nuitka_typing_type_new);

    typing_types[typing_types_count] = type_object;
    typing_types_original_new[typing_types_count] = type_object->tp_new;
    typing_types_count += 1;

    type_object->tp_new = (newfunc)Nuitka_typing_type_new;
}

static void patchTypingType(char const *attribute_name) {
    PyObject *typing_module = IMPORT_HARD_TYPING();

    PyObject *typing_type = PyObject_GetAttrString(typing_module, attribute_name);

    CHECK_OBJECT(typing_type);
    assert(PyType_Check(typing_type));

    patchTypingTypeObject((PyTypeObject *)typing_type);

    Py_DECREF(typing_type);
}

static void patchTypingModule(void) {
    patchTypingType("TypeVar");
    patchTypingType("ParamSpec");
    patchTypingType("TypeVarTuple");
    patchTypingType("TypeAliasType");

#if PYTHON_VERSION >= 0x3f0
    patchTypingTypeObject(&PySentinel_Type);
#endif
}

#endif

#if PYTHON_VERSION >= 0x3d0 && (defined(_NUITKA_EXPERIMENTAL_MODULE_PATCH_FRAME_BUILTINS) || !_NUITKA_MODULE_MODE)

#define NUITKA_FRAME_BUILTINS_PATCHED_MARKER "__nuitka_frame_builtins_patched__"

static PyObject *orig_builtin_eval = NULL;
static PyObject *orig_builtin_exec = NULL;
static PyObject *orig_builtin_locals = NULL;
static PyObject *orig_builtin_vars = NULL;
static PyObject *orig_builtin_dir = NULL;

static PyMethodDef builtin_eval_replacement_def;
static PyMethodDef builtin_exec_replacement_def;
static PyMethodDef builtin_locals_replacement_def;
static PyMethodDef builtin_vars_replacement_def;
static PyMethodDef builtin_dir_replacement_def;

// Find the current complete frame, if it is a compiled frame. CPython's
// "PyEval_GetFrame" walks over incomplete frames, and so do we.
static _PyInterpreterFrame *getCurrentCompiledFrame(PyThreadState *tstate) {
    _PyInterpreterFrame *frame = CURRENT_TSTATE_INTERPRETER_FRAME(tstate);

    while ((frame != NULL) && _PyFrame_IsIncomplete(frame)) {
        frame = frame->previous;
    }

    if ((frame != NULL) && Nuitka_FrameIsCompiled(frame)) {
        return frame;
    }

    return NULL;
}

// Parse the arguments of "eval" and "exec" without applying their defaults.
// The defaults are applied by the caller, because for compiled frames they
// must come from the compiled frame rather than CPython's frame locals proxy.
static bool parseEvalExecArgs(PyObject *args, PyObject *kwds, char const *function_name, bool allow_closure,
                              PyObject **source, PyObject **globals_arg, PyObject **locals_arg,
                              PyObject **closure_arg) {
    Py_ssize_t nargs = PyTuple_GET_SIZE(args);

    if (nargs < 1) {
        PyErr_Format(PyExc_TypeError, "%s() takes at least 1 positional argument (%zd given)", function_name, nargs);
        return false;
    }

    if (nargs > 3) {
        if (allow_closure) {
            PyErr_Format(PyExc_TypeError, "%s() takes at most 3 positional arguments (%zd given)", function_name,
                         nargs);
        } else {
            PyErr_Format(PyExc_TypeError, "%s() takes at most 3 arguments (%zd given)", function_name, nargs);
        }

        return false;
    }

    *source = PyTuple_GET_ITEM(args, 0);
    *globals_arg = nargs >= 2 ? PyTuple_GET_ITEM(args, 1) : NULL;
    *locals_arg = nargs >= 3 ? PyTuple_GET_ITEM(args, 2) : NULL;

    if (closure_arg != NULL) {
        *closure_arg = NULL;
    }

    if (kwds != NULL) {
        PyObject *key;
        PyObject *value;
        Py_ssize_t pos = 0;

        while (Nuitka_DictNext(kwds, &pos, &key, &value)) {
            if (PyUnicode_Compare(key, const_str_plain_globals) == 0) {
                if (*globals_arg != NULL) {
                    PyErr_Format(PyExc_TypeError, "argument for %s() given by name ('globals') and position (2)",
                                 function_name);
                    return false;
                }

                *globals_arg = value;
            } else if (PyUnicode_Compare(key, const_str_plain_locals) == 0) {
                if (*locals_arg != NULL) {
                    PyErr_Format(PyExc_TypeError, "argument for %s() given by name ('locals') and position (3)",
                                 function_name);
                    return false;
                }

                *locals_arg = value;
            } else if (allow_closure && PyUnicode_Compare(key, const_str_plain_closure) == 0) {
                if (*closure_arg != NULL) {
                    PyErr_Format(PyExc_TypeError, "%s() got multiple values for argument 'closure'", function_name);
                    return false;
                }

                *closure_arg = value;
            } else {
                PyErr_Format(PyExc_TypeError, "%s() got an unexpected keyword argument %R", function_name, key);
                return false;
            }
        }
    }

    return true;
}

static PyObject *getCompiledFrameLocals(PyThreadState *tstate, _PyInterpreterFrame *compiled_frame) {
    struct Nuitka_FrameObject *nuitka_frame = (struct Nuitka_FrameObject *)compiled_frame->frame_obj;

    if (nuitka_frame->m_type_description == NULL) {
        // Mapping-style frame, the "f_locals" dict is authoritative.
        return _Nuitka_Frame_get_locals((PyObject *)nuitka_frame, NULL);
    }

    // Optimized frame. CPython's "_PyEval_GetFrameLocals" turns a
    // FrameLocalsProxy into a snapshot dict, so that writes by "exec" do not
    // affect the frame. Build that snapshot directly from the frame storage.
    PyObject *result = _Nuitka_Frame_GetLocalsDict(nuitka_frame);
    if (unlikely(result == NULL)) {
        return NULL;
    }

    if (nuitka_frame->m_frame.f_extra_locals != NULL) {
        if (unlikely(DICT_UPDATE_FROM(tstate, result, nuitka_frame->m_frame.f_extra_locals) < 0)) {
            Py_DECREF(result);
            return NULL;
        }
    }

    return result;
}

static PyObject *_builtin_eval_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *source;
    PyObject *globals_arg;
    PyObject *locals_arg;

    if (!parseEvalExecArgs(args, kwds, "eval", false, &source, &globals_arg, &locals_arg, NULL)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    // Only intervene, if the defaults would be taken from a compiled frame,
    // where CPython cannot create its FrameLocalsProxy.
    if (globals_arg == NULL || globals_arg == Py_None) {
        _PyInterpreterFrame *compiled_frame = getCurrentCompiledFrame(tstate);

        if (compiled_frame != NULL) {
            PyObject *locals_use;
            bool locals_owned = false;

            if (locals_arg == NULL || locals_arg == Py_None) {
                locals_use = getCompiledFrameLocals(tstate, compiled_frame);
                if (unlikely(locals_use == NULL)) {
                    return NULL;
                }

                locals_owned = true;
            } else {
                locals_use = locals_arg;
            }

            PyObject *new_args = MAKE_TUPLE3(tstate, source, compiled_frame->f_globals, locals_use);

            if (locals_owned) {
                Py_DECREF(locals_use);
            }

            if (unlikely(new_args == NULL)) {
                return NULL;
            }

            PyObject *result = CALL_FUNCTION(tstate, orig_builtin_eval, new_args, NULL);
            Py_DECREF(new_args);

            return result;
        }
    }

    return CALL_FUNCTION(tstate, orig_builtin_eval, args, kwds);
}

static PyObject *_builtin_exec_replacement(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *source;
    PyObject *globals_arg;
    PyObject *locals_arg;
    PyObject *closure_arg;

    if (!parseEvalExecArgs(args, kwds, "exec", true, &source, &globals_arg, &locals_arg, &closure_arg)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    // Only intervene, if the defaults would be taken from a compiled frame,
    // where CPython cannot create its FrameLocalsProxy.
    if (globals_arg == NULL || globals_arg == Py_None) {
        _PyInterpreterFrame *compiled_frame = getCurrentCompiledFrame(tstate);

        if (compiled_frame != NULL) {
            PyObject *locals_use;
            bool locals_owned = false;

            if (locals_arg == NULL || locals_arg == Py_None) {
                locals_use = getCompiledFrameLocals(tstate, compiled_frame);
                if (unlikely(locals_use == NULL)) {
                    return NULL;
                }

                locals_owned = true;
            } else {
                locals_use = locals_arg;
            }

            PyObject *new_args = MAKE_TUPLE3(tstate, source, compiled_frame->f_globals, locals_use);

            if (locals_owned) {
                Py_DECREF(locals_use);
            }

            if (unlikely(new_args == NULL)) {
                return NULL;
            }

            PyObject *result;

            if (closure_arg != NULL) {
                PyObject *new_kwds = MAKE_DICT_EMPTY(tstate);

                if (unlikely(new_kwds == NULL)) {
                    Py_DECREF(new_args);
                    return NULL;
                }

                if (unlikely(DICT_SET_ITEM(tstate, new_kwds, const_str_plain_closure, closure_arg) == false)) {
                    Py_DECREF(new_kwds);
                    Py_DECREF(new_args);
                    return NULL;
                }

                result = CALL_FUNCTION(tstate, orig_builtin_exec, new_args, new_kwds);
                Py_DECREF(new_kwds);
            } else {
                result = CALL_FUNCTION(tstate, orig_builtin_exec, new_args, NULL);
            }

            Py_DECREF(new_args);

            return result;
        }
    }

    return CALL_FUNCTION(tstate, orig_builtin_exec, args, kwds);
}

static PyObject *_builtin_locals_replacement(PyObject *self, PyObject *Py_UNUSED(ignored)) {
    PyThreadState *tstate = PyThreadState_GET();
    _PyInterpreterFrame *compiled_frame = getCurrentCompiledFrame(tstate);

    if (compiled_frame != NULL) {
        return getCompiledFrameLocals(tstate, compiled_frame);
    }

    return CALL_FUNCTION_NO_ARGS(tstate, orig_builtin_locals);
}

static PyObject *_builtin_vars_replacement(PyObject *self, PyObject *args) {
    PyThreadState *tstate = PyThreadState_GET();

    if (PyTuple_GET_SIZE(args) == 0) {
        _PyInterpreterFrame *compiled_frame = getCurrentCompiledFrame(tstate);

        if (compiled_frame != NULL) {
            return getCompiledFrameLocals(tstate, compiled_frame);
        }
    }

    return CALL_FUNCTION(tstate, orig_builtin_vars, args, NULL);
}

static PyObject *_builtin_dir_replacement(PyObject *self, PyObject *args) {
    PyThreadState *tstate = PyThreadState_GET();

    if (PyTuple_GET_SIZE(args) == 0) {
        _PyInterpreterFrame *compiled_frame = getCurrentCompiledFrame(tstate);

        if (compiled_frame != NULL) {
            PyObject *locals_mapping = getCompiledFrameLocals(tstate, compiled_frame);
            if (unlikely(locals_mapping == NULL)) {
                return NULL;
            }

            PyObject *result = Nuitka_Mapping_Keys(tstate, locals_mapping);
            Py_DECREF(locals_mapping);

            if (unlikely(result == NULL)) {
                return NULL;
            }

            if (unlikely(PyList_Sort(result) < 0)) {
                Py_DECREF(result);
                return NULL;
            }

            return result;
        }
    }

    return CALL_FUNCTION(tstate, orig_builtin_dir, args, NULL);
}

static PyObject *makeBuiltinFunctionReplacement(PyMethodDef *replacement_def, PyObject *original, PyCFunction method,
                                                int flags) {
    assert(PyCFunction_Check(original));

    PyMethodDef *original_def = ((PyCFunctionObject *)original)->m_ml;

    *replacement_def = *original_def;
    replacement_def->ml_meth = method;
    replacement_def->ml_flags = flags;

    // Use the builtins module as "self", like CPython's builtins, so that
    // "inspect.signature" strips the "$module" parameter.
    return PyCFunction_NewEx(replacement_def, (PyObject *)builtin_module, ((PyCFunctionObject *)original)->m_module);
}

static void installBuiltinFrameFunction(PyThreadState *tstate, PyObject **original, PyObject *name,
                                        PyMethodDef *replacement_def, PyCFunction method, int flags) {
    *original = LOOKUP_BUILTIN1(tstate, name);
    CHECK_OBJECT(*original);

    PyObject *replacement = makeBuiltinFunctionReplacement(replacement_def, *original, method, flags);
    CHECK_OBJECT(replacement);

    DICT_SET_ITEM_INFALLIBLE(tstate, (PyObject *)dict_builtin, name, replacement);
    Py_DECREF(replacement);
}

void patchBuiltinFrameFunctions(PyThreadState *tstate) {
    NUITKA_ONCE("called twice");

    // Do not wrap wrappers installed by another compiled module.
    if (Nuitka_SysGetObject(NUITKA_FRAME_BUILTINS_PATCHED_MARKER) != NULL) {
        return;
    }

    CHECK_OBJECT(dict_builtin);

    // On Python 3.13+, these built-ins default their locals from the current
    // frame, which fails for compiled frames, because CPython's
    // FrameLocalsProxy requires an exact PyFrameObject. Replace them with
    // versions that supply the globals and locals of compiled frames instead.
    // This must run before module constants are created, since those may
    // contain the original builtins.
    installBuiltinFrameFunction(tstate, &orig_builtin_eval, const_str_plain_eval, &builtin_eval_replacement_def,
                                CAST_METHOD_KW(_builtin_eval_replacement), METH_VARARGS | METH_KEYWORDS);
    installBuiltinFrameFunction(tstate, &orig_builtin_exec, const_str_plain_exec, &builtin_exec_replacement_def,
                                CAST_METHOD_KW(_builtin_exec_replacement), METH_VARARGS | METH_KEYWORDS);
    installBuiltinFrameFunction(tstate, &orig_builtin_locals, const_str_plain_locals, &builtin_locals_replacement_def,
                                _builtin_locals_replacement, METH_NOARGS);
    installBuiltinFrameFunction(tstate, &orig_builtin_vars, const_str_plain_vars, &builtin_vars_replacement_def,
                                _builtin_vars_replacement, METH_VARARGS);
    installBuiltinFrameFunction(tstate, &orig_builtin_dir, const_str_plain_dir, &builtin_dir_replacement_def,
                                _builtin_dir_replacement, METH_VARARGS);

    Nuitka_SysSetObject(NUITKA_FRAME_BUILTINS_PATCHED_MARKER, Py_True);
}
#endif

/* Replace inspect functions with ones that handle compiles types too. */
void patchInspectModule(PyThreadState *tstate) {
    static bool is_done = false;
    if (is_done) {
        return;
    }

    CHECK_OBJECT(dict_builtin);

#if PYTHON_VERSION >= 0x300
#if _NUITKA_EXE_MODE && !_NUITKA_STANDALONE_MODE
    // May need to import the "site" module, because otherwise the patching can
    // fail with it being unable to load it (yet)
#if PYTHON_VERSION < 0x400
    bool needs_site_import = Py_NoSiteFlag == 0;
#elif defined(_NUITKA_SYSFLAG_NO_SITE)
    bool needs_site_import = false;
#else
    bool needs_site_import = true;
#endif

    if (needs_site_import) {
        PyObject *site_module =
            IMPORT_MODULE5(tstate, const_str_plain_site, Py_None, Py_None, const_tuple_empty, const_int_0);

        if (site_module == NULL) {
            // Ignore "ImportError", having a "site" module is not a must.
            CLEAR_ERROR_OCCURRED(tstate);
        }
    }
#endif

#if PYTHON_VERSION < 0x3f0
    // TODO: Change this into an import hook that is executed after it is imported.
    module_inspect = IMPORT_MODULE5(tstate, const_str_plain_inspect, Py_None, Py_None, const_tuple_empty, const_int_0);

    if (module_inspect == NULL) {
        PyErr_PrintEx(0);
        Py_Exit(1);
    }
    CHECK_OBJECT(module_inspect);

    old_getgeneratorstate = PyObject_GetAttrString(module_inspect, "getgeneratorstate");
    CHECK_OBJECT(old_getgeneratorstate);

    PyObject *inspect_getgeneratorstate_replacement =
        PyCFunction_New(&_method_def_inspect_getgeneratorstate_replacement, NULL);
    CHECK_OBJECT(inspect_getgeneratorstate_replacement);

    PyObject_SetAttrString(module_inspect, "getgeneratorstate", inspect_getgeneratorstate_replacement);

#if PYTHON_VERSION >= 0x350
    // Patch "inspect.getcoroutinestate" unless it is already patched.
    old_getcoroutinestate = PyObject_GetAttrString(module_inspect, "getcoroutinestate");
    CHECK_OBJECT(old_getcoroutinestate);

    if (PyFunction_Check(old_getcoroutinestate)) {
        PyObject *inspect_getcoroutinestate_replacement =
            PyCFunction_New(&_method_def_inspect_getcoroutinestate_replacement, NULL);
        CHECK_OBJECT(inspect_getcoroutinestate_replacement);

        PyObject_SetAttrString(module_inspect, "getcoroutinestate", inspect_getcoroutinestate_replacement);
    }
#endif

#if PYTHON_VERSION >= 0x3c0
    old_getasyncgenstate = LOOKUP_ATTRIBUTE(tstate, module_inspect, const_str_plain_getasyncgenstate);
    CHECK_OBJECT(old_getasyncgenstate);

    // Each compiled extension has its own type, so chain earlier replacements.
    PyObject *inspect_getasyncgenstate_replacement =
        PyCFunction_New(&_method_def_inspect_getasyncgenstate_replacement, NULL);
    CHECK_OBJECT(inspect_getasyncgenstate_replacement);
    SET_ATTRIBUTE(tstate, module_inspect, const_str_plain_getasyncgenstate, inspect_getasyncgenstate_replacement);
    Py_DECREF(inspect_getasyncgenstate_replacement);
#endif
#endif

#if PYTHON_VERSION >= 0x350
    module_types = IMPORT_MODULE5(tstate, const_str_plain_types, Py_None, Py_None, const_tuple_empty, const_int_0);

    if (module_types == NULL) {
        PyErr_PrintEx(0);
        Py_Exit(1);
    }
    CHECK_OBJECT(module_types);

    // Patch "types.coroutine" unless it is already patched.
    old_types_coroutine = PyObject_GetAttrString(module_types, "coroutine");
    CHECK_OBJECT(old_types_coroutine);

    if (PyFunction_Check(old_types_coroutine)) {
        PyObject *types_coroutine_replacement = PyCFunction_New(&_method_def_types_coroutine_replacement, NULL);
        CHECK_OBJECT(types_coroutine_replacement);

        PyObject_SetAttrString(module_types, "coroutine", types_coroutine_replacement);
    }

    static char const *wrapper_enhancement_code = "\n\
import types\n\
_old_GeneratorWrapper = types._GeneratorWrapper\n\
class GeneratorWrapperEnhanced(_old_GeneratorWrapper):\n\
    def __init__(self, gen):\n\
        _old_GeneratorWrapper.__init__(self, gen)\n\
\n\
        if hasattr(gen, 'gi_code'):\n\
            if gen.gi_code.co_flags & 0x0020:\n\
                self._GeneratorWrapper__isgen = True\n\
\n\
types._GeneratorWrapper = GeneratorWrapperEnhanced\n\
\n\
def _coroutine_wrapped(func):\n\
    import functools\n\
    import _collections_abc\n\
\n\
    @functools.wraps(func)\n\
    def wrapped(*args, **kwargs):\n\
        coro = func(*args, **kwargs)\n\
        if isinstance(coro, types.CoroutineType):\n\
            return coro\n\
        if isinstance(coro, types.GeneratorType):\n\
            if coro.gi_code.co_flags & 0x100:\n\
                return coro\n\
            return types._GeneratorWrapper(coro)\n\
        if (isinstance(coro, _collections_abc.Generator) and\n\
            not isinstance(coro, _collections_abc.Coroutine)):\n\
            return types._GeneratorWrapper(coro)\n\
        return coro\n\
\n\
    return wrapped\n\
\n\
def _types_coroutine(func):\n\
    if not callable(func):\n\
        raise TypeError('types.coroutine() expects a callable')\n\
\n\
    if type(func) is types.FunctionType:\n\
        co_flags = func.__code__.co_flags\n\
        if co_flags & 0x180:\n\
            return func\n\
        if co_flags & 0x20:\n\
            return _old_types_coroutine(func)\n\
\n\
    return _coroutine_wrapped(func)\n"
#if PYTHON_VERSION >= 0x3b0
                                                  "\
import inspect\n\
_old_get_code_position = inspect._get_code_position\n\
def _get_code_position(code, instruction_index):\n\
    try:\n\
        return _old_get_code_position(code, instruction_index)\n\
    except StopIteration:\n\
        return None, None, None, None\n\
inspect._get_code_position=_get_code_position\n\
"
#endif
        ;

    PyObject *wrapper_enhancement_code_object = Py_CompileString(wrapper_enhancement_code, "<exec>", Py_file_input);
    CHECK_OBJECT(wrapper_enhancement_code_object);

    {
        NUITKA_MAY_BE_UNUSED PyObject *module =
            PyImport_ExecCodeModule("nuitka_types_patch", wrapper_enhancement_code_object);
        CHECK_OBJECT(module);

#if PYTHON_VERSION >= 0x350
        types_coroutine_wrapped = PyObject_GetAttrString(module, "_types_coroutine");
        CHECK_OBJECT(types_coroutine_wrapped);

        NUITKA_MAY_BE_UNUSED int res = PyObject_SetAttrString(module, "_old_types_coroutine", old_types_coroutine);
        assert(res == 0);
#endif

        NUITKA_MAY_BE_UNUSED bool bool_res = Nuitka_DelModuleString(tstate, "nuitka_types_patch");
        assert(bool_res != false);
    }

#endif

#endif

#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3d0
    patchExceptionGroupMethods();
#endif

#if PYTHON_VERSION >= 0x3c0
    orig_sys_getframemodulename = Nuitka_SysGetObject("_getframemodulename");

    PyObject *sys_getframemodulename_replacement =
        PyCFunction_New(&_method_def_sys_getframemodulename_replacement, NULL);
    CHECK_OBJECT(sys_getframemodulename_replacement);

    Nuitka_SysSetObject("_getframemodulename", sys_getframemodulename_replacement);

    patchTypingModule();
#endif

#if PYTHON_VERSION >= 0x3d0 && _NUITKA_FRAME_LOCALS_PROXY
    // Register the FrameLocalsProxy with collections.abc.Mapping, so that
    // isinstance(frame.f_locals, collections.abc.Mapping) is True, matching
    // CPython which does Mapping.register(framelocalsproxy).
    PyObject *module_collections_abc = PyImport_ImportModule("collections.abc");
    if (unlikely(module_collections_abc == NULL)) {
        PyErr_PrintEx(0);
        Py_Exit(1);
    }
    CHECK_OBJECT(module_collections_abc);

    PyObject *mapping = LOOKUP_ATTRIBUTE(tstate, module_collections_abc, const_str_plain_Mapping);
    CHECK_OBJECT(mapping);

    PyObject *register_func = LOOKUP_ATTRIBUTE(tstate, mapping, const_str_plain_register);
    CHECK_OBJECT(register_func);

    PyObject *register_result =
        CALL_FUNCTION_WITH_SINGLE_ARG(tstate, register_func, (PyObject *)&Nuitka_FrameLocalsProxy_Type);
    CHECK_OBJECT(register_result);

    Py_DECREF(register_result);
    Py_DECREF(register_func);
    Py_DECREF(mapping);
    Py_DECREF(module_collections_abc);
#endif

    is_done = true;
}
#endif

static richcmpfunc original_PyType_tp_richcompare = NULL;

static PyObject *Nuitka_type_tp_richcompare(PyObject *a, PyObject *b, int op) {
    if (likely(op == Py_EQ || op == Py_NE)) {
        if (a == (PyObject *)&Nuitka_Function_Type) {
            a = (PyObject *)&PyFunction_Type;
        } else if (a == (PyObject *)&Nuitka_Method_Type) {
            a = (PyObject *)&PyMethod_Type;
        } else if (a == (PyObject *)&Nuitka_Generator_Type) {
            a = (PyObject *)&PyGen_Type;
#if PYTHON_VERSION >= 0x350
        } else if (a == (PyObject *)&Nuitka_Coroutine_Type) {
            a = (PyObject *)&PyCoro_Type;
#endif
#if PYTHON_VERSION >= 0x360
        } else if (a == (PyObject *)&Nuitka_Asyncgen_Type) {
            a = (PyObject *)&PyAsyncGen_Type;
#endif
        }

        if (b == (PyObject *)&Nuitka_Function_Type) {
            b = (PyObject *)&PyFunction_Type;
        } else if (b == (PyObject *)&Nuitka_Method_Type) {
            b = (PyObject *)&PyMethod_Type;
        } else if (b == (PyObject *)&Nuitka_Generator_Type) {
            b = (PyObject *)&PyGen_Type;
#if PYTHON_VERSION >= 0x350
        } else if (b == (PyObject *)&Nuitka_Coroutine_Type) {
            b = (PyObject *)&PyCoro_Type;
#endif
#if PYTHON_VERSION >= 0x360
        } else if (b == (PyObject *)&Nuitka_Asyncgen_Type) {
            b = (PyObject *)&PyAsyncGen_Type;
#endif
        }
    }

    CHECK_OBJECT(a);
    CHECK_OBJECT(b);

    assert(original_PyType_tp_richcompare);

    return original_PyType_tp_richcompare(a, b, op);
}

void patchTypeComparison(void) {
    if (original_PyType_tp_richcompare == NULL) {
        original_PyType_tp_richcompare = PyType_Type.tp_richcompare;
        PyType_Type.tp_richcompare = Nuitka_type_tp_richcompare;
    }
}

#include "nuitka/freelists.h"

#define MAX_TRACEBACK_FREE_LIST_COUNT 1000
static PyTracebackObject *free_list_tracebacks = NULL;
static int free_list_tracebacks_count = 0;
NUITKA_FREELIST_DECLARE_LOCK(free_list_tracebacks)

#ifdef _NUITKA_EXPERIMENTAL_SUBINTERPRETERS
static bool useTracebackFreeList(void) {
#if PYTHON_VERSION >= 0x3c0
    // Since Python3.12 object allocation is per-interpreter. A process global
    // free list would allow tracebacks allocated with one interpreter's
    // allocator to be freed with another interpreter's allocator. In
    // subinterpreters we therefore do not use the free list at all. This is
    // only done when subinterpreters are explicitly enabled, so that normal
    // programs do not pay for the interpreter check.
    return use_freelists && PyInterpreterState_GetID(_PyInterpreterState_GET()) == 0;
#else
    return use_freelists;
#endif
}
#endif

// Create a traceback for a given frame, using a free list hacked into the
// existing type.
PyTracebackObject *MAKE_TRACEBACK(struct Nuitka_FrameObject *frame, int lineno) {
    CHECK_OBJECT(frame);
    if (lineno == 0) {
        lineno = frame->m_frame.f_lineno;
    }
    assert(lineno != 0);

    PyTracebackObject *result;

#ifdef _NUITKA_EXPERIMENTAL_SUBINTERPRETERS
    if (useTracebackFreeList()) {
        NUITKA_FREELIST_LOCK(free_list_tracebacks);
        if (free_list_tracebacks != NULL) {
            result = free_list_tracebacks;
            free_list_tracebacks = *((PyTracebackObject **)free_list_tracebacks);
            free_list_tracebacks_count -= 1;
            assert(free_list_tracebacks_count >= 0);
            NUITKA_FREELIST_UNLOCK(free_list_tracebacks);

            Nuitka_Py_NewReference((PyObject *)result);
        } else {
            NUITKA_FREELIST_UNLOCK(free_list_tracebacks);
            result = (PyTracebackObject *)Nuitka_GC_New(&PyTraceBack_Type);
        }
    } else {
        result = (PyTracebackObject *)Nuitka_GC_New(&PyTraceBack_Type);
    }
#else
    allocateFromFreeListFixed(free_list_tracebacks, PyTracebackObject, PyTraceBack_Type);
#endif

    CHECK_OBJECT(result);

    result->tb_next = NULL;
    result->tb_frame = (PyFrameObject *)frame;
    Py_INCREF(frame);

    result->tb_lasti = -1;
    result->tb_lineno = lineno;

    Nuitka_GC_Track(result);

    return result;
}

static void Nuitka_tb_dealloc(PyObject *self) {
    PyTracebackObject *tb = (PyTracebackObject *)self;

    // Need to use official method as it checks for recursion.
    Nuitka_GC_UnTrack(tb);

#if 0
#if PYTHON_VERSION >= 0x380
    Py_TRASHCAN_BEGIN(tb, Nuitka_tb_dealloc);
#else
    Py_TRASHCAN_SAFE_BEGIN(tb);
#endif
#endif

    Py_XDECREF(tb->tb_next);
    Py_XDECREF(tb->tb_frame);

#ifdef _NUITKA_EXPERIMENTAL_SUBINTERPRETERS
    if (useTracebackFreeList()) {
        releaseToFreeList(free_list_tracebacks, tb, MAX_TRACEBACK_FREE_LIST_COUNT);
    } else {
        PyObject_GC_Del(tb);
    }
#else
    releaseToFreeList(free_list_tracebacks, tb, MAX_TRACEBACK_FREE_LIST_COUNT);
#endif

#if 0
#if PYTHON_VERSION >= 0x380
    Py_TRASHCAN_END;
#else
    Py_TRASHCAN_SAFE_END(tb);
#endif
#endif
}

void patchTracebackDealloc(void) { PyTraceBack_Type.tp_dealloc = (destructor)Nuitka_tb_dealloc; }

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
