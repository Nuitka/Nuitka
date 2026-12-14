//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

NUITKA_DEFINE_BUILTIN(__import__);

PyObject *IMPORT_MODULE_KW(PyThreadState *tstate, PyObject *module_name, PyObject *globals, PyObject *locals,
                           PyObject *import_items, PyObject *level) {
    CHECK_OBJECT_X(module_name);
    CHECK_OBJECT_X(globals);
    CHECK_OBJECT_X(locals);
    CHECK_OBJECT_X(import_items);
    CHECK_OBJECT_X(level);

    PyObject *kw_pairs[5 * 2] = {const_str_plain_name,   module_name, const_str_plain_globals,  globals,
                                 const_str_plain_locals, locals,      const_str_plain_fromlist, import_items,
                                 const_str_plain_level,  level};
    PyObject *kw_args = MAKE_DICT_UNICODE_X(tstate, kw_pairs, 5);

    NUITKA_ASSIGN_BUILTIN(__import__);

    PyObject *import_result = CALL_FUNCTION_WITH_KW_ARGS(tstate, NUITKA_ACCESS_BUILTIN(__import__), kw_args);

    Py_DECREF(kw_args);

    return import_result;
}

PyObject *IMPORT_MODULE1(PyThreadState *tstate, PyObject *module_name) {
    CHECK_OBJECT(module_name);

    NUITKA_ASSIGN_BUILTIN(__import__);

    PyObject *import_result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, NUITKA_ACCESS_BUILTIN(__import__), module_name);

    return import_result;
}

PyObject *IMPORT_MODULE2(PyThreadState *tstate, PyObject *module_name, PyObject *globals) {
    CHECK_OBJECT(module_name);
    CHECK_OBJECT(globals);

    PyObject *pos_args[] = {module_name, globals};

    NUITKA_ASSIGN_BUILTIN(__import__);

    PyObject *import_result = CALL_FUNCTION_WITH_ARGS2(tstate, NUITKA_ACCESS_BUILTIN(__import__), pos_args);

    return import_result;
}

PyObject *IMPORT_MODULE3(PyThreadState *tstate, PyObject *module_name, PyObject *globals, PyObject *locals) {
    CHECK_OBJECT(module_name);
    CHECK_OBJECT(globals);
    CHECK_OBJECT(locals);

    PyObject *pos_args[] = {module_name, globals, locals};

    NUITKA_ASSIGN_BUILTIN(__import__);

    PyObject *import_result = CALL_FUNCTION_WITH_ARGS3(tstate, NUITKA_ACCESS_BUILTIN(__import__), pos_args);

    return import_result;
}

PyObject *IMPORT_MODULE4(PyThreadState *tstate, PyObject *module_name, PyObject *globals, PyObject *locals,
                         PyObject *import_items) {
    CHECK_OBJECT(module_name);
    CHECK_OBJECT(globals);
    CHECK_OBJECT(locals);
    CHECK_OBJECT(import_items);

    PyObject *pos_args[] = {module_name, globals, locals, import_items};

    NUITKA_ASSIGN_BUILTIN(__import__);

    PyObject *import_result = CALL_FUNCTION_WITH_ARGS4(tstate, NUITKA_ACCESS_BUILTIN(__import__), pos_args);

    return import_result;
}

PyObject *IMPORT_MODULE5(PyThreadState *tstate, PyObject *module_name, PyObject *globals, PyObject *locals,
                         PyObject *import_items, PyObject *level) {
    CHECK_OBJECT(module_name);
    CHECK_OBJECT(globals);
    CHECK_OBJECT(locals);
    CHECK_OBJECT(import_items);
    CHECK_OBJECT(level);

    PyObject *pos_args[] = {module_name, globals, locals, import_items, level};

    NUITKA_ASSIGN_BUILTIN(__import__);
    PyObject *import_function = NUITKA_ACCESS_BUILTIN(__import__);

    // TODO: This should be reserved for the import statements, but not for
    // the import built-in, we have to make a difference there with 3.10 to
    // be compatible.
#if PYTHON_VERSION >= 0x3a0 && 0
    // Fast path for default "__import__" avoids function call.
    if (import_function == tstate->interp->import_func) {
        int level_int = _PyLong_AsInt(level);

        if (level_int == -1 && HAS_ERROR_OCCURRED(tstate)) {
            return NULL;
        }

        return PyImport_ImportModuleLevelObject(module_name, globals, locals, import_items, level_int);
    }
#endif

    PyObject *import_result = CALL_FUNCTION_WITH_ARGS5(tstate, import_function, pos_args);

    return import_result;
}

bool IMPORT_MODULE_STAR(PyThreadState *tstate, PyObject *target, bool is_module, PyObject *module) {
    CHECK_OBJECT(module);
    CHECK_OBJECT(target);

    PyObject *iter;
    bool all_case;

    PyObject *all = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___all__);
    if (all != NULL) {
        iter = MAKE_ITERATOR(tstate, all);
        Py_DECREF(all);

        if (unlikely(iter == NULL)) {
            return false;
        }

        all_case = true;
    } else {
        assert(HAS_ERROR_OCCURRED(tstate));

        if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
            iter = MAKE_ITERATOR(tstate, PyModule_GetDict(module));
            CHECK_OBJECT(iter);

            all_case = false;
        } else {
            return false;
        }
    }

    for (;;) {
        PyObject *item = ITERATOR_NEXT_ITERATOR(iter);
        if (item == NULL) {
            break;
        }

#if PYTHON_VERSION < 0x300
        if (unlikely(Nuitka_String_Check(item) == false && PyUnicode_Check(item) == false))
#else
        if (unlikely(Nuitka_String_Check(item) == false))
#endif
        {
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("attribute name must be string, not '%s'", item);
            Py_DECREF(item);
            break;
        }

        // When we are not using the "__all__", we should skip private variables.
        if (all_case == false) {
            PyObject *startswith_value;
#if PYTHON_VERSION < 0x300
            if (Nuitka_String_Check(item)) {
                startswith_value = STR_STARTSWITH2(tstate, item, const_str_underscore);
            } else {
                startswith_value = UNICODE_STARTSWITH2(tstate, item, const_str_underscore);
            }
#else
            startswith_value = UNICODE_STARTSWITH2(tstate, item, const_str_underscore);
#endif

            if (unlikely(startswith_value == NULL)) {
                Py_DECREF(item);
                break;
            }

            bool is_private_name = (startswith_value == Py_True);
            Py_DECREF(startswith_value);

            if (is_private_name) {
                Py_DECREF(item);
                continue;
            }
        }

        PyObject *value = LOOKUP_ATTRIBUTE(tstate, module, item);

        // Might not exist, because of e.g. wrong "__all__" value.
        if (unlikely(value == NULL)) {
            Py_DECREF(item);
            break;
        }

        bool res;
        if (is_module) {
            res = SET_ATTRIBUTE(tstate, target, item, value);
        } else {
            res = SET_SUBSCRIPT(tstate, target, item, value);
        }

        Py_DECREF(value);
        Py_DECREF(item);

        if (unlikely(res == false)) {
            break;
        }
    }

    Py_DECREF(iter);

    return !HAS_ERROR_OCCURRED(tstate);
}

#if PYTHON_VERSION >= 0x330
void RAISE_IMPORT_ERROR_SUBCLASS(PyThreadState *tstate, PyObject *exception_type, PyObject *message, PyObject *name,
                                 PyObject *path, PyObject *name_from) {
    CHECK_OBJECT(exception_type);
    CHECK_OBJECT(message);

    PyObject *args = MAKE_TUPLE1(tstate, message);
    CHECK_OBJECT(args);

    PyImportErrorObject *exception =
        (PyImportErrorObject *)((PyTypeObject *)exception_type)->tp_alloc((PyTypeObject *)exception_type, 0);
    CHECK_OBJECT((PyObject *)exception);

    exception->dict = NULL;
    exception->args = args;
#if PYTHON_VERSION >= 0x3b0
    exception->notes = NULL;
#endif
    exception->traceback = NULL;
    exception->context = NULL;
    exception->cause = NULL;
    exception->suppress_context = 0;

    Py_INCREF(message);
    exception->msg = message;

    PyObject *exception_name = name != NULL ? name : Py_None;
    Py_INCREF(exception_name);
    exception->name = exception_name;

    PyObject *exception_path = path != NULL ? path : Py_None;
    Py_INCREF(exception_path);
    exception->path = exception_path;

#if PYTHON_VERSION >= 0x3c0
    PyObject *exception_name_from = name_from != NULL ? name_from : Py_None;
    Py_INCREF(exception_name_from);
    exception->name_from = exception_name_from;
#else
    NUITKA_UNREFERENCED_PARAMETER(name_from);
#endif

    SET_CURRENT_EXCEPTION_TYPE0_VALUE1(tstate, exception_type, (PyObject *)exception);
}
#endif

void RAISE_IMPORT_ERROR(PyThreadState *tstate, PyObject *message) {
#if PYTHON_VERSION >= 0x330
    RAISE_IMPORT_ERROR_SUBCLASS(tstate, PyExc_ImportError, message, NULL, NULL, NULL);
#else
    CHECK_OBJECT(message);

    SET_CURRENT_EXCEPTION_TYPE0_VALUE0(tstate, PyExc_ImportError, message);
#endif
}

void RAISE_IMPORT_ERROR_STR(PyThreadState *tstate, char const *message_str) {
    PyObject *message = Nuitka_String_FromString(message_str);

    if (likely(message != NULL)) {
        RAISE_IMPORT_ERROR(tstate, message);
        Py_DECREF(message);
    }
}

void RAISE_IMPORT_ERROR_FORMAT(PyThreadState *tstate, char const *format, ...) {
    va_list args;
    va_start(args, format);
    PyObject *message = Nuitka_String_FromFormatV(format, args);
    va_end(args);

    if (likely(message != NULL)) {
        RAISE_IMPORT_ERROR(tstate, message);
        Py_DECREF(message);
    }
}

PyObject *IMPORT_NAME_FROM_MODULE(PyThreadState *tstate, PyObject *module, PyObject *import_name) {
    CHECK_OBJECT(module);
    CHECK_OBJECT(import_name);

    PyObject *result = LOOKUP_ATTRIBUTE(tstate, module, import_name);

    if (unlikely(result == NULL)) {
        if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
#if PYTHON_VERSION >= 0x350
            PyObject *module_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___name__);

            if (module_name == NULL) {
                if (HAS_ERROR_OCCURRED(tstate)) {
#if PYTHON_VERSION >= 0x3d0
                    // Since Python 3.13, non-AttributeError from "__name__" lookups are
                    // not swallowed for an import from failure.
                    if (!CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
                        return NULL;
                    }
#else
                    CLEAR_ERROR_OCCURRED(tstate);
#endif
                }
            } else if (!Nuitka_String_Check(module_name)) {
                Py_CLEAR(module_name);
            }

            if (module_name != NULL) {
                PyObject *full_name = Nuitka_String_FromFormat("%U.%U", module_name, import_name);

                if (unlikely(full_name == NULL)) {
                    Py_DECREF(module_name);
                    return NULL;
                }

                // bpo-17636: For a circular import, the submodule can be in "sys.modules"
                // without the attribute being set on the parent module yet.
                result = Nuitka_GetModule(tstate, full_name);
                Py_DECREF(full_name);

                if (result != NULL) {
                    Py_DECREF(module_name);
                    return result;
                }

                if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                    Py_DECREF(module_name);
                    return NULL;
                }
            }
#else
            PyObject *module_name = NULL;
#endif

#if PYTHON_VERSION >= 0x370
            PyObject *error_name = module_name;

            if (error_name == NULL) {
                error_name = Nuitka_String_FromString("<unknown module name>");

                if (unlikely(error_name == NULL)) {
                    return NULL;
                }
            }

            PyObject *path = PyModule_GetFilenameObject(module);

            if (path == NULL) {
                CLEAR_ERROR_OCCURRED(tstate);
            } else if (!Nuitka_String_Check(path)) {
                Py_CLEAR(path);
            }

            PyObject *filename;

            if (path != NULL) {
                filename = path;
            } else {
                filename = Nuitka_String_FromString("unknown location");

                if (unlikely(filename == NULL)) {
                    if (error_name != module_name) {
                        Py_DECREF(error_name);
                    }

                    Py_XDECREF(module_name);

                    return NULL;
                }
            }

            PyObject *message =
                Nuitka_String_FromFormat("cannot import name %R from %R (%S)", import_name, error_name, filename);

            if (unlikely(message == NULL)) {
                Py_DECREF(filename);

                if (error_name != module_name) {
                    Py_DECREF(error_name);
                }

                Py_XDECREF(module_name);

                return NULL;
            }

            RAISE_IMPORT_ERROR_SUBCLASS(tstate, PyExc_ImportError, message, module_name, path, import_name);

            Py_DECREF(message);
            Py_DECREF(filename);

            if (error_name != module_name) {
                Py_DECREF(error_name);
            }
#elif PYTHON_VERSION >= 0x300
            RAISE_IMPORT_ERROR_FORMAT(tstate, "cannot import name '%U'", import_name);
#elif !defined(_NUITKA_FULL_COMPAT)
            char const *import_name_str = Nuitka_String_AsString(import_name);
            if (likely(import_name_str != NULL)) {
                RAISE_IMPORT_ERROR_FORMAT(tstate, "cannot import name '%s'", import_name_str);
            }
#else
            char const *import_name_str = Nuitka_String_AsString(import_name);
            if (likely(import_name_str != NULL)) {
                RAISE_IMPORT_ERROR_FORMAT(tstate, "cannot import name %s", import_name_str);
            }
#endif
            Py_XDECREF(module_name);
        }

        return NULL;
    }

    return result;
}

PyObject *makeParentModuleName(PyObject *module_name) {
#if PYTHON_VERSION < 0x300
    if (PyString_Check(module_name)) {
        char const *name = PyString_AS_STRING(module_name);
        char const *last_dot = strrchr(name, '.');

        if (last_dot == NULL) {
            return NULL;
        }

        return Nuitka_String_FromStringAndSize(name, last_dot - name);
    }
#endif
    Py_ssize_t dot_index = Nuitka_Unicode_FindChar(module_name, '.', 0, PY_SSIZE_T_MAX, -1);
    assert(dot_index != -2);

    if (dot_index < 0) {
        return NULL;
    }

    return Nuitka_Unicode_Substring(module_name, 0, dot_index);
}

PyObject *IMPORT_MODULE_FIXED(PyThreadState *tstate, PyObject *module_name, PyObject *value_name) {
    PyObject *import_result = IMPORT_MODULE1(tstate, module_name);

    if (unlikely(import_result == NULL)) {
        return import_result;
    }

    PyObject *result = Nuitka_GetModule(tstate, value_name);

    Py_DECREF(import_result);

    return result;
}

// Check if the current exception is a missing sub-module from a fromlist
// import, which is ignorable.
static bool isFromlistModuleNotFoundError(PyThreadState *tstate, PyObject *module_name) {
#if PYTHON_VERSION < 0x300
    // Python2 does not ignore the fromlist sub-module import errors.
    return false;
#else
    if (HAS_ERROR_OCCURRED(tstate) == false) {
        return false;
    }

#if PYTHON_VERSION >= 0x360
    if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, GET_ERROR_OCCURRED(tstate), PyExc_ModuleNotFoundError) == false) {
        return false;
    }
#else
    if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, GET_ERROR_OCCURRED(tstate), PyExc_ImportError) == false) {
        return false;
    }
#endif

    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

#if PYTHON_VERSION < 0x3c0
    NORMALIZE_EXCEPTION_STATE(tstate, &saved_exception);
#endif

    bool result = false;

    PyObject *exception_value = saved_exception.exception_value;

    if (exception_value != NULL) {
        PyObject *failed_import_name = LOOKUP_ATTRIBUTE(tstate, exception_value, const_str_plain_name);

        if (failed_import_name == NULL) {
            CLEAR_ERROR_OCCURRED(tstate);
        } else {
            if (PyUnicode_CheckExact(failed_import_name) &&
                RICH_COMPARE_EQ_CBOOL_UNICODE_UNICODE(failed_import_name, module_name)) {
                // Ignore blocked modules, i.e. "sys.modules[module_name] is None".
                PyObject *module = Nuitka_GetModule(tstate, module_name);

                if (module == NULL) {
                    if (HAS_ERROR_OCCURRED(tstate)) {
                        CLEAR_ERROR_OCCURRED(tstate);
                    }

                    result = true;
                } else {
                    if (module != Py_None) {
                        result = true;
                    }

                    Py_DECREF(module);
                }
            }

            Py_DECREF(failed_import_name);
        }
    }

    if (result) {
        RELEASE_ERROR_OCCURRED_STATE(&saved_exception);
    } else {
        RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
    }

    return result;
#endif
}

bool IMPORT_FIXED_MODULE_FROMLIST_ELEMENT(PyThreadState *tstate, PyObject *module, PyObject *import_name,
                                          PyObject *module_name) {
    CHECK_OBJECT(module);
    CHECK_OBJECT(import_name);
    CHECK_OBJECT(module_name);

#if PYTHON_VERSION < 0x300
    if (HAS_ATTR_BOOL(tstate, module, import_name)) {
        return true;
    }
#else
    int has_attr = HAS_ATTR_BOOL2(tstate, module, import_name);

    if (unlikely(has_attr == -1)) {
        return false;
    }

    if (has_attr == 1) {
        return true;
    }
#endif

    PyObject *result = IMPORT_MODULE_FIXED(tstate, module_name, module_name);

    if (result == NULL) {
        // Missing sub-modules are ignorable, the name lookup will raise the
        // "ImportError" for the missing attribute instead.
        if (isFromlistModuleNotFoundError(tstate, module_name)) {
            return true;
        }

        return false;
    }

    Py_DECREF(result);

    return true;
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
