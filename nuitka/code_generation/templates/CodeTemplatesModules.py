#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Templates for compiled Python modules and generated file headers."""

template_global_copyright = """\
/* Generated code for Python module '%(module_identifier)s'
 * created by Nuitka version %(version)s
 *
 * This code is in part copyright %(year)s Kay Hayen.
 *
 * Licensed under the GNU Affero General Public License, Version 3 (the "License");
 * you may not use this file except in compliance with the License.
 *
 * You may obtain a copy of the License in "LICENSE.txt" and the runtime
 * exception granted in "LICENSE-RUNTIME.txt" from Nuitka source code. For
 * deploying the generated code it is intended to not restrict distributing
 * created binaries.
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
"""

template_module_body_template = r"""
#include "nuitka/prelude.h"

#include "nuitka/unfreezing.h"

%(module_includes)s

extern struct Nuitka_MetaPathBasedLoaderEntry entry_%(module_identifier)s;

#if _NUITKA_MODULE_MODE && %(is_top)d
static void module_set_published_value_%(module_identifier)s(PyObject *module);
#endif

PyObject *module_%(module_identifier)s;
PyDictObject *moduledict_%(module_identifier)s;

static struct ModuleConstants {
%(module_constants_decl)s
} mod_consts;
#ifndef __NUITKA_NO_ASSERT__
static Py_hash_t mod_consts_hash[%(constants_count)d];
#endif

static PyObject *module_filename_obj = NULL;

static bool constants_created = false;

NUITKA_DECLARE_CONSTANT_BLOB(
    %(module_const_blob_symbol_name)s,
    %(module_const_blob_symbol_name)s,
    const
);

static void createModuleConstants(PyThreadState *tstate) {
    if (constants_created == false) {
#if %(use_direct_constant_blobs)d
        LOAD_MODULE_CONSTANTS_BLOB(tstate, (PyObject **)&mod_consts, %(module_const_blob_symbol_name)s);
#else
        loadConstantsBlob(tstate, &mod_consts, UN_TRANSLATE(%(module_const_blob_name)s));
#endif
        constants_created = true;

#ifndef __NUITKA_NO_ASSERT__
%(module_constants_check_hash)s
#endif
    }
}

#if %(is_dunder_main)s
void createMainModuleConstants(PyThreadState *tstate) {
    createModuleConstants(tstate);
}
#endif

#ifndef __NUITKA_NO_ASSERT__
void checkModuleConstants_%(module_identifier)s(PyThreadState *tstate) {
    if (constants_created == false) return;

%(module_constants_check_object)s
}
#endif

#if %(module_variable_accessors_count)d
#if PYTHON_VERSION >= 0x360 && PYTHON_VERSION < 0x3c0 && _NUITKA_GIL_PROTECTED
NUITKA_MAY_BE_UNUSED static bool _Nuitka_ModuleDictHasOnlyExactUnicodeKeys(void)
{
#if PYTHON_VERSION < 0x3b0
    static uint64_t checked_dict_version = 0;
    static bool checked_only_unicode_keys = false;

    uint64_t current_dict_version = moduledict_%(module_identifier)s->ma_version_tag;
    if (current_dict_version == 0 || current_dict_version != checked_dict_version) {
        checked_only_unicode_keys = Nuitka_DictHasOnlyExactUnicodeKeys(moduledict_%(module_identifier)s);
        checked_dict_version = current_dict_version;
    }

    return checked_only_unicode_keys;
#else
    return DK_IS_UNICODE(moduledict_%(module_identifier)s->ma_keys);
#endif
}
#elif PYTHON_VERSION >= 0x3c0 && _NUITKA_GIL_PROTECTED
NUITKA_MAY_BE_UNUSED static uint32_t _Nuitka_PyDictKeys_GetVersionForCurrentState(PyInterpreterState *interp, PyDictKeysObject *dk)
{
    if (dk->dk_version != 0) {
        return dk->dk_version;
    }

    struct _Py_dict_state *dict_state = Nuitka_PyInterpreterState_GetDictState(interp);
    if (dict_state->next_keys_version == 0) {
        return 0;
    }

    uint32_t result = dict_state->next_keys_version++;
    dk->dk_version = result;
    return result;
}
#endif
#endif

%(module_variable_accessors)s

%(module_functions_decl)s

%(module_functions_code)s

extern void _initCompiledCellType();
extern void _initCompiledGeneratorType(PyThreadState *tstate);
extern void _initCompiledFunctionType();
extern void _initCompiledMethodType();
extern void _initCompiledFrameType();

extern PyTypeObject Nuitka_Loader_Type;

#ifdef _NUITKA_PLUGIN_DILL_ENABLED
extern void registerDillPluginTables(PyThreadState *tstate, PyObject *module_name, PyMethodDef *reduce_compiled_function, PyMethodDef *create_compiled_function);

static struct Nuitka_FunctionTableEntry const function_table_%(module_identifier)s[] = {
%(module_function_table_entries)s
    {NULL, NULL}
};

static PyObject *_reduce_compiled_function(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *func;

    if (!PyArg_ParseTuple(args, "O:reduce_compiled_function", &func, NULL)) {
        return NULL;
    }

    if (Nuitka_Function_Check(func) == false) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "not a compiled function");
        return NULL;
    }

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)func;

    return Nuitka_Function_GetFunctionState(function, function_table_%(module_identifier)s);
}

static PyMethodDef _method_def_reduce_compiled_function = {"reduce_compiled_function", (PyCFunction)_reduce_compiled_function,
                                                           METH_VARARGS, NULL};


static PyObject *_create_compiled_function(PyObject *self, PyObject *args, PyObject *kwds) {
    CHECK_OBJECT_DEEP(args);

    PyObject *function_index;
    PyObject *code_object_desc;
    PyObject *defaults;
    PyObject *kw_defaults;
    PyObject *doc;
    PyObject *constant_return_value;
    PyObject *function_qualname;
    PyObject *closure;
    PyObject *annotations;
    PyObject *func_dict;
    PyObject *func_module_name = NULL;

    if (!PyArg_ParseTuple(args, "OOOOOOOOOO|O:create_compiled_function", &function_index, &code_object_desc, &defaults, &kw_defaults, &doc, &constant_return_value, &function_qualname, &closure, &annotations, &func_dict, &func_module_name, NULL)) {
        return NULL;
    }

    return (PyObject *)Nuitka_Function_CreateFunctionViaCodeIndex(
        module_%(module_identifier)s,
        function_qualname,
        function_index,
        code_object_desc,
        constant_return_value,
        defaults,
        kw_defaults,
        doc,
        closure,
        annotations,
        func_dict,
        func_module_name,
        function_table_%(module_identifier)s,
        sizeof(function_table_%(module_identifier)s) / sizeof(function_table_%(module_identifier)s[0]) - 1
    );
}

static PyMethodDef _method_def_create_compiled_function = {
    "create_compiled_function",
    (PyCFunction)_create_compiled_function,
    METH_VARARGS, NULL
};


#endif

// Actual name might be different when loaded as a package.
#if _NUITKA_MODULE_MODE && %(is_top)d
static char const *module_full_name = %(module_name_cstr)s;
#endif

static PyObject *module_code_%(module_identifier)s(PyThreadState *tstate, PyObject *module) {
    %(pgo_probe_module_enter_code)s

#if _NUITKA_MODULE_MODE && %(is_top)d
    // A first load through the interpreter's extension module loading does not
    // go through our loader, which otherwise sets the state before running the
    // module code. The state has to own a reference after a successful first
    // load, and it must not keep the failed module of a first load, which the
    // interpreter releases.
    bool module_state_was_set = module_%(module_identifier)s == module;

    if (module_state_was_set == false && module_%(module_identifier)s != NULL) {
        // The state of a previous successful load is replaced, release the
        // reference it owns.
        Py_DECREF(module_%(module_identifier)s);
    }
#endif

    module_%(module_identifier)s = module;
    moduledict_%(module_identifier)s = MODULE_DICT(module_%(module_identifier)s);

    // Modules can be loaded again in case of errors, avoid the init being done again.
    static bool init_done = false;

    if (init_done == false) {
#if _NUITKA_MODULE_MODE && %(is_top)d
        // Extension modules do not run Nuitka's main program, so runtime
        // initialization happens on first entry here.
#if PYTHON_VERSION >= 0x350 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_ALLOCATORS)
        initNuitkaAllocators();
#endif
        _initBuiltinModule(tstate);

        PyObject *real_module_name = PyObject_GetAttrString(module, "__name__");
        CHECK_OBJECT(real_module_name);
        module_full_name = strdup(Nuitka_String_AsString(real_module_name));

#if %(has_module_force_namespace)d
        if (strcmp(module_full_name, %(module_force_name)s) != 0) {
            RAISE_IMPORT_ERROR_FORMAT(
                tstate,
                "Module '%%s' must be loaded as '%%s', but was loaded as '%%s'",
                %(module_name_cstr)s,
                %(module_force_name)s,
                module_full_name
            );

#if _NUITKA_MODULE_MODE && %(is_top)d
            if (module_state_was_set == false) {
                module_%(module_identifier)s = NULL;
            }
#endif

            return NULL;
        }
#endif

        createGlobalConstants(tstate, real_module_name);

#if PYTHON_VERSION >= 0x3d0 && defined(_NUITKA_EXPERIMENTAL_MODULE_PATCH_FRAME_BUILTINS)
        /* Replace frame locals built-ins before module constants are created. */
        patchBuiltinFrameFunctions(tstate);
#endif

        _initCompiledCellType();
        _initCompiledGeneratorType(tstate);
        _initCompiledFunctionType();
        _initCompiledMethodType();
        _initCompiledFrameType();

        _initSlotCompare();
#if PYTHON_VERSION >= 0x270
        _initSlotIterNext();
#endif

        patchTypeComparison();

#if %(module_def_size)s >= 0
#ifdef _NUITKA_TRACE
        PRINT_STRING("%(module_identifier)s: Calling updateMetaPathBasedLoaderModuleRoot().\n");
#endif
        updateMetaPathBasedLoaderModuleRoot(module_full_name);
#endif

#ifdef _NUITKA_TRACE
        PRINT_STRING("%(module_identifier)s: Calling setupMetaPathBasedLoader().\n");
#endif
        setupMetaPathBasedLoader(tstate);


#if PYTHON_VERSION >= 0x300
        patchInspectModule(tstate);
#endif

#endif

        NUITKA_PRINT_TRACE("%(module_identifier)s: Calling createModuleConstants().\n");
        createModuleConstants(tstate);

        init_done = true;
    }

#if _NUITKA_MODULE_MODE && %(is_top)d
    // The interpreter publishes the extension module in "sys.modules" before
    // running its code, reflect that in the loader entry value.
    module_set_published_value_%(module_identifier)s(module);
#endif

#if _NUITKA_MODULE_MODE && %(is_top)d
    Nuitka_LoadTriggeredModule(tstate, entry_%(module_identifier)s.m_pre_load);
#endif

#ifdef _NUITKA_PLUGIN_DILL_ENABLED
    {
        PyObject *dill_module_name = GET_STRING_DICT_VALUE1(
            tstate,
            moduledict_%(module_identifier)s,
            (Nuitka_StringObject *)const_str_plain___name__
        );

        CHECK_OBJECT(dill_module_name);

        registerDillPluginTables(
            tstate,
            dill_module_name,
            &_method_def_reduce_compiled_function,
            &_method_def_create_compiled_function
        );

        Py_DECREF(dill_module_name);
    }
#endif

    // For Python 3.11 standalone modules, package "__path__" is inserted by the
    // loader before module code runs. Pre-seed "__compiled__" for non-packages
    // to keep their dangerous dict slots aligned with packages.
#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3c0 && _NUITKA_STANDALONE_MODE && !%(is_package)s
    UPDATE_STRING_DICT0(tstate,
        moduledict_%(module_identifier)s,
        (Nuitka_StringObject *)const_str_plain___compiled__,
        Nuitka_dunder_compiled_value
    );
#endif

    {
#if %(is_dunder_main)s
        UPDATE_STRING_DICT0(tstate,
            moduledict_%(module_identifier)s,
            (Nuitka_StringObject *)const_str_plain___package__,
            %(dunder_main_package)s
        );
#elif %(is_package)s
        {
            PyObject *module_name = GET_STRING_DICT_VALUE1(
                tstate,
                moduledict_%(module_identifier)s,
                (Nuitka_StringObject *)const_str_plain___name__
            );

            CHECK_OBJECT(module_name);

            UPDATE_STRING_DICT1(tstate,
                moduledict_%(module_identifier)s,
                (Nuitka_StringObject *)const_str_plain___package__,
                module_name
            );
        }
#else
        {
            PyObject *module_name = GET_STRING_DICT_VALUE1(
                tstate,
                moduledict_%(module_identifier)s,
                (Nuitka_StringObject *)const_str_plain___name__
            );

            CHECK_OBJECT(module_name);

            PyObject *parent_name = Nuitka_MakeModulePackageName(
                &entry_%(module_identifier)s,
                module_name
            );
            Py_DECREF(module_name);

            if (parent_name != NULL) {
                UPDATE_STRING_DICT1(tstate,
                    moduledict_%(module_identifier)s,
                    (Nuitka_StringObject *)const_str_plain___package__,
                    parent_name
                );
            }
        }
#endif
    }

    CHECK_OBJECT(module_%(module_identifier)s);

    // For deep importing of a module we need to have "__builtins__", so we set
    // it ourselves in the same way as CPython does. This must be done before
    // the frame object is allocated, or else it may fail.
    if (GET_STRING_DICT_VALUE(moduledict_%(module_identifier)s, (Nuitka_StringObject *)const_str_plain___builtins__) == NULL) {
        PyObject *value = (PyObject *)builtin_module;

        // Check if main module, not a dict then but the module itself.
#if _NUITKA_MODULE_MODE || !%(is_dunder_main)s
        value = PyModule_GetDict(value);
#endif

        UPDATE_STRING_DICT0(tstate, moduledict_%(module_identifier)s, (Nuitka_StringObject *)const_str_plain___builtins__, value);
    }

    PyObject *module_loader = Nuitka_Loader_New(&entry_%(module_identifier)s);
    UPDATE_STRING_DICT0(tstate, moduledict_%(module_identifier)s, (Nuitka_StringObject *)const_str_plain___loader__, module_loader);

#if PYTHON_VERSION >= 0x300
#if %(is_dunder_main)s && !%(has_main_package)s
    // Main modules just get "None" as spec.
    UPDATE_STRING_DICT0(tstate, moduledict_%(module_identifier)s, (Nuitka_StringObject *)const_str_plain___spec__, Py_None);
#else
    // Other modules, and main modules running as a package (-m flag),
    // get a "ModuleSpec" from the standard mechanism.
    {
        PyObject *bootstrap_module = getImportLibBootstrapModule();
        CHECK_OBJECT(bootstrap_module);

        PyObject *_spec_from_module = PyObject_GetAttrString(bootstrap_module, "_spec_from_module");
        CHECK_OBJECT(_spec_from_module);

        PyObject *spec_value = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, _spec_from_module, module_%(module_identifier)s);
        Py_DECREF(_spec_from_module);

        if (spec_value == NULL) {
            PyErr_PrintEx(0);
            abort();
        }

        SET_ATTRIBUTE(tstate, spec_value, const_str_plain__initializing, Py_True);

#if _NUITKA_MODULE_MODE && %(is_top)d && %(module_def_size)s >= 0
        SET_ATTRIBUTE(tstate, spec_value, const_str_plain_loader, module_loader);
#endif

        UPDATE_STRING_DICT1(tstate, moduledict_%(module_identifier)s, (Nuitka_StringObject *)const_str_plain___spec__, spec_value);
    }
#endif
#endif

    Py_DECREF(module_loader);

%(temps_decl)s

%(module_init_codes)s

%(module_codes)s

    %(pgo_probe_module_exit_code)s

#if _NUITKA_MODULE_MODE && %(is_top)d
    Nuitka_LoadTriggeredModule(tstate, entry_%(module_identifier)s.m_post_load);
#endif

#if _NUITKA_MODULE_MODE && %(is_top)d
    // A first load through the interpreter's extension module loading does not
    // go through our loader, so the load state does not own a reference yet.
    if (module_state_was_set == false) {
        Py_INCREF(module_%(module_identifier)s);
    }
#endif

    Py_INCREF(module_%(module_identifier)s);
    return module_%(module_identifier)s;
%(module_exit)s

%(module_loader_entry)s
"""

template_module_external_entry_point = r"""

/* Visibility definitions to make the DLL entry point exported */
#if defined(__GNUC__)

#if PYTHON_VERSION < 0x300

#if defined(_WIN32) || defined(__CYGWIN__) || defined(__MSYS__)
#define NUITKA_MODULE_INIT_FUNCTION __declspec(dllexport) PyMODINIT_FUNC
#else
#define NUITKA_MODULE_INIT_FUNCTION PyMODINIT_FUNC __attribute__((visibility("default")))
#endif

#else

#if defined(_WIN32) || defined(__CYGWIN__) || defined(__MSYS__)
#ifdef __cplusplus
#define NUITKA_MODULE_INIT_FUNCTION extern "C" __declspec(dllexport) PyObject *
#else
#define NUITKA_MODULE_INIT_FUNCTION __declspec(dllexport) PyObject *
#endif
#else

#ifdef __cplusplus
#define NUITKA_MODULE_INIT_FUNCTION extern "C" __attribute__((visibility("default"))) PyObject *
#else
#define NUITKA_MODULE_INIT_FUNCTION __attribute__((visibility("default"))) PyObject *
#endif

#endif
#endif

#else
#define NUITKA_MODULE_INIT_FUNCTION PyMODINIT_FUNC
#endif

static PyObject *orig_dunder_file_value;

#if PYTHON_VERSION >= 0x300
static setattrofunc orig_PyModule_Type_tp_setattro;

static int Nuitka_TopLevelModule_tp_setattro(PyObject *module, PyObject *name, PyObject *value) {
    PyThreadState *tstate = PyThreadState_GET();

    PyModule_Type.tp_setattro = orig_PyModule_Type_tp_setattro;

    if (orig_dunder_file_value != NULL) {
        UPDATE_STRING_DICT0(tstate,
            moduledict_%(module_identifier)s,
            (Nuitka_StringObject *)const_str_plain___file__,
            orig_dunder_file_value
        );
    }

    // Keep Nuitka's loader "__spec__" instead of CPython's ExtensionFileLoader spec.
#if PYTHON_VERSION >= 0x300
    if (PyUnicode_Check(name) && PyUnicode_Compare(name, const_str_plain___spec__) == 0) {
        return 0;
    }
#endif

    return orig_PyModule_Type_tp_setattro(module, name, value);
}
#endif

#if PYTHON_VERSION >= 0x300
static struct PyModuleDef mdef_%(module_identifier)s = {
    PyModuleDef_HEAD_INIT,
    NULL,                /* m_name, filled later */
    NULL,                /* m_doc */
    %(module_def_size)s, /* m_size */
    NULL,                /* m_methods */
    NULL,                /* m_slots */
    NULL,                /* m_traverse */
    NULL,                /* m_clear */
    NULL,                /* m_free */
};
#endif

#if PYTHON_VERSION < 0x300
static void onModuleFileValueRelease(void *v) {
    if (orig_dunder_file_value != NULL) {
        PyThreadState *tstate = PyThreadState_GET();

        UPDATE_STRING_DICT0(tstate,
            moduledict_%(module_identifier)s,
            (Nuitka_StringObject *)const_str_plain___file__,
            orig_dunder_file_value
        );
    }
}
#endif

static PyObject *%(module_dll_entry_point)s_phase2(PyObject *module) {
    PyThreadState *tstate = PyThreadState_GET();

    PyObject *result = module_code_%(module_identifier)s(tstate, module);

#if PYTHON_VERSION < 0x300
    // Our "__file__" value will not be respected by CPython and one
    // way we can avoid it, is by having a capsule type, that when
    // it gets released, we are called and repair the value.

    if (HAS_ERROR_OCCURRED(tstate) == false) {
        orig_dunder_file_value = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, (PyObject *)moduledict_%(module_identifier)s, const_str_plain___file__);

        PyObject *fake_file_value = PyCObject_FromVoidPtr(NULL, onModuleFileValueRelease);

        UPDATE_STRING_DICT1(tstate,
            moduledict_%(module_identifier)s,
            (Nuitka_StringObject *)const_str_plain___file__,
            fake_file_value
        );
    }
#else
    if (result != NULL) {
        // Restore "__file__" via tp_setattro when CPython's import machinery overwrites it.
        orig_PyModule_Type_tp_setattro = PyModule_Type.tp_setattro;
        PyModule_Type.tp_setattro = Nuitka_TopLevelModule_tp_setattro;

        orig_dunder_file_value = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, (PyObject *)moduledict_%(module_identifier)s, const_str_plain___file__);
    }
#endif

    return result;
}

#if %(module_def_size)s >= 0
static int %(module_dll_entry_point)s_slot(PyObject *module) {
    PyObject *result = %(module_dll_entry_point)s_phase2(module);

    if (unlikely(result == NULL)) {
        return 1;
    } else {
        // The module execution slot only reports success, the returned module
        // reference is not used by the interpreter.
        Py_DECREF(result);

        return 0;
    }
}
#endif

NUITKA_MODULE_INIT_FUNCTION (%(module_dll_entry_point)s)(void) {
#if PYTHON_VERSION < 0x3c0
    if (_Py_PackageContext != NULL) {
        if (strcmp(module_full_name, _Py_PackageContext) != 0) {
            module_full_name = strdup(_Py_PackageContext);
        }
    }
#endif

#if PYTHON_VERSION < 0x300
    PyObject *module = Py_InitModule4(
        module_full_name,        // Module Name
        NULL,                    // No methods initially, all are added
                                 // dynamically in actual module code only.
        NULL,                    // No "__doc__" is initially set, as it could
                                 // not contain NUL this way, added early in
                                 // actual code.
        NULL,                    // No self for modules, we don't use it.
        PYTHON_API_VERSION
    );
#else
    mdef_%(module_identifier)s.m_name = module_full_name;

#if %(module_def_size)s == -1
    PyThreadState *tstate = PyThreadState_GET();

    PyObject *module = PyModule_Create(&mdef_%(module_identifier)s);
    CHECK_OBJECT(module);

    if ((entry_%(module_identifier)s.flags & NUITKA_INTERNAL_MODULE_FLAG) == 0) {
        Nuitka_SetModuleString(tstate, module_full_name, module);
    }

#endif
#endif

#if %(module_def_size)s >= 0
    static PyModuleDef_Slot _module_slots[] = {
#if PYTHON_VERSION >= 0x3d0 && defined(Py_GIL_DISABLED)
        {Py_mod_gil, Py_MOD_GIL_NOT_USED},
#endif
        {Py_mod_exec, (void *)%(module_dll_entry_point)s_slot},
        {0, NULL}
    };

    mdef_%(module_identifier)s.m_slots = _module_slots;

    return PyModuleDef_Init(&mdef_%(module_identifier)s);
#elif PYTHON_VERSION >= 0x300
    return %(module_dll_entry_point)s_phase2(module);
#else
    %(module_dll_entry_point)s_phase2(module);
#endif
}
"""

template_module_exception_exit = """\
    module_exception_exit:

#if _NUITKA_MODULE_MODE && %(is_top)d
    if (module_state_was_set == false) {
        PyObject *module_name = GET_STRING_DICT_VALUE1(tstate, moduledict_%(module_identifier)s, (Nuitka_StringObject *)const_str_plain___name__);

        if (module_name != NULL) {
            Nuitka_DelModule(tstate, module_name);
            Py_DECREF(module_name);
        }

        // The failed module of a first load is not published and the
        // interpreter releases it, so the load state must not keep it.
        module_%(module_identifier)s = NULL;

        module_set_published_value_%(module_identifier)s(NULL);
    }
#endif
    %(pgo_probe_module_exit_code)s

    RESTORE_ERROR_OCCURRED_STATE(tstate, &exception_state);
    return NULL;
}"""

template_module_no_exception_exit = """\
}"""

template_module_set_value = """\
static void module_set_value_%(module_identifier)s(struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *value, uint64_t reserved) {
    NUITKA_UNREFERENCED_PARAMETER(entry);

    // NUITKA_MODULE_SET_VALUE_RESERVED(%(module_identifier)s, reserved);
    NUITKA_UNREFERENCED_PARAMETER(reserved);

    PyObject *old_value = module_value_%(module_identifier)s;

    Py_XINCREF(value);
    module_value_%(module_identifier)s = value;
    Py_XDECREF(old_value);
}"""

template_module_compiled_importer = """\
static PyThreadState *module_owner_%(module_identifier)s = NULL;
static PyObject *module_value_%(module_identifier)s = NULL;

#if _NUITKA_MODULE_MODE && %(is_top)d
static void module_set_published_value_%(module_identifier)s(PyObject *module) {
    PyObject *old_value = module_value_%(module_identifier)s;

    Py_XINCREF(module);
    module_value_%(module_identifier)s = module;
    Py_XDECREF(old_value);
}
#endif

static PyObject *module_get_value_%(module_identifier)s(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry, bool include_loaded) {
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    NUITKA_UNREFERENCED_PARAMETER(entry);

    PyObject *value = module_value_%(module_identifier)s;

    if (value == NULL && include_loaded) {
        value = module_%(module_identifier)s;
    }

    Py_XINCREF(value);
    return value;
}

%(module_set_value_code)s

static PyObject *module_import_%(module_identifier)s(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *module) {
    return IMPORT_COMPILED_MODULE(tstate, &entry_%(module_identifier)s, &module_%(module_identifier)s, &module_owner_%(module_identifier)s, &module_value_%(module_identifier)s, module);
}"""

template_module_loader_entry = """\
%(module_loader_entry_decls)s
%(module_loader_entry_body)s
%(module_importer_wrapper)s
struct Nuitka_MetaPathBasedLoaderEntry entry_%(module_identifier)s = {
    %(module_name)s, %(get_name_func)s, %(compare_name_func)s, %(get_display_name)s, %(pre_load)s, %(post_load)s, %(parent)s, module_code_%(module_identifier)s, module_import_%(module_identifier)s, &module_%(module_identifier)s, &module_owner_%(module_identifier)s, module_get_value_%(module_identifier)s, %(module_set_value_ref)s, 0, 0, %(flags)s
#if defined(_NUITKA_FREEZER_HAS_FILE_PATH)
    , %(file_path)s
#endif
};"""

template_helper_impl_decl = """\
// This file contains helper functions that are automatically created from
// templates.

#include "nuitka/prelude.h"

"""

template_header_guard = """\
#ifndef %(header_guard_name)s
#define %(header_guard_name)s

%(header_body)s
#endif
"""

from . import TemplateDebugWrapper  # isort:skip

TemplateDebugWrapper.checkDebug(globals())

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
