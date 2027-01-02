//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This implements the loading of C compiled modules and shared library
// extension modules bundled for standalone mode.

// This is achieved mainly by registered a "sys.meta_path" loader, that then
// gets asked for module names, and responds if knows about one. It's fed by
// a table created at compile time.

// The nature and use of these 2 loaded module kinds is very different, but
// having them as distinct loaders would only require to duplicate the search
// and registering of stuff.

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#if !defined(_WIN32)
#include <libgen.h>
#endif
static PyObject *getPathSeparatorStringObject(void);
#endif

#include "nuitka/unfreezing.h"

static PyObject *IMPORT_HARD_OS_PATH(PyThreadState *tstate);

#if _NUITKA_MODULE_MODE
static char const *module_root_prefix = NULL;
static char const *module_root_leaf = NULL;

// Compiled-unit paths are relative to the unit directory even when the unit is
// imported under a parent package (e.g. "ns.pkg" -> "pkg/sub"). Strip only
// when the remainder starts at the root leaf boundary so unrelated bundled
// modules under the same parent package keep their full path.
static char const *stripModuleRootPrefix(char const *name) {
    char const *prefix = (char const *)FT_ATOMIC_LOAD_PTR_ACQUIRE(module_root_prefix);

    if (prefix != NULL) {
        char const *leaf = (char const *)FT_ATOMIC_LOAD_PTR_RELAXED(module_root_leaf);
        assert(leaf != NULL);

        size_t prefix_len = strlen(prefix);
        size_t leaf_len = strlen(leaf);

        if (strncmp(name, prefix, prefix_len) == 0) {
            char const *remainder = name + prefix_len;

            if (strncmp(remainder, leaf, leaf_len) == 0 && (remainder[leaf_len] == '.' || remainder[leaf_len] == 0)) {
                return remainder;
            }
        }
    }

    return name;
}
#endif

#ifdef _WIN32
#include <windows.h>
#endif

// The filename suffix used for extension modules in the standalone
// distribution. This has to match what the freezer uses.
#if defined(_WIN32) && defined(Py_DEBUG)
#define _NUITKA_EXTENSION_MODULE_SUFFIX "_d.pyd"
#elif defined(_WIN32)
#define _NUITKA_EXTENSION_MODULE_SUFFIX ".pyd"
#elif defined(__CYGWIN__) || defined(__MSYS__)
#define _NUITKA_EXTENSION_MODULE_SUFFIX ".dll"
#else
#define _NUITKA_EXTENSION_MODULE_SUFFIX ".so"
#endif

// Toggle to control the extension module preservation hack.
//
// This handles cases where Nuitka is unable to set the loading package context properly
// (via `_Py_PackageContext`), causing an extension module (e.g. `duckdb`) to load into
// the parent package namespace instead of its intended nested location (e.g. `duckdb.duckdb`).
//
// This results in conflicts where the extension overwrites existing Nuitka-compiled submodules
// (e.g. `duckdb.functional`) or creates new modules in the wrong place (e.g. `duckdb.typing`).
//
// The algorithm resolves these conflicts:
// 1. Identification: We scan for existing submodules that would be obscured.
// 2. Preservation: These submodules are saved before the extension module loads.
// 3. Relocation: After extension load, we identify modules (both preserved and newly created
//    by the extension) that are wrongly located at the top level. We move (alias) them to
//    the nested name the extension expects (e.g. `duckdb.functional` -> `duckdb.duckdb.functional`).
// 4. Restoration: We restore the preserved module object to its original location so
//    that standard imports continue to work.
// spell-checker: ignore duckdb
#if PYTHON_VERSION >= 0x3c0 && !defined(_NUITKA_USE_UNEXPOSED_API)
#define _NUITKA_EXTENSION_MODULE_PRESERVATION_HACK 1
#endif

extern PyTypeObject Nuitka_Loader_Type;
PyObject *Nuitka_Loader_New(struct Nuitka_MetaPathBasedLoaderEntry const *entry);

struct Nuitka_LoaderObject {
    PyObject_HEAD

        struct Nuitka_MetaPathBasedLoaderEntry const *m_loader_entry;
};

#define SET_MODULE_STATE(module_state, value)                                                                          \
    do {                                                                                                               \
        PyObject *old_module = *(module_state);                                                                        \
        Py_XINCREF(value);                                                                                             \
        *(module_state) = value;                                                                                       \
        Py_XDECREF(old_module);                                                                                        \
    } while (0)

#define SET_MODULE_VALUE_STATE(value_state, value)                                                                     \
    do {                                                                                                               \
        PyObject *old_value = *(value_state);                                                                          \
        Py_XINCREF(value);                                                                                             \
        *(value_state) = value;                                                                                        \
        Py_XDECREF(old_value);                                                                                         \
    } while (0)

static void checkSysModulesDict(PyObject *sys_modules) {
#if defined(_NUITKA_EXPERIMENTAL_REQUIRE_SYS_MODULES_DICT)
    if (unlikely(!PyDict_CheckExact(sys_modules))) {
        NUITKA_CANNOT_GET_HERE("'sys.modules' is not a dictionary");
    }
#else
    NUITKA_UNREFERENCED_PARAMETER(sys_modules);
#endif
}

static bool removeSysModulesDictKeyIfPresent(PyThreadState *tstate, PyObject *sys_modules, PyObject *key) {
    int has_key = DICT_HAS_ITEM(tstate, sys_modules, key);

    if (unlikely(has_key == -1)) {
        return false;
    }

    if (has_key == 1 && unlikely(DICT_REMOVE_ITEM(tstate, sys_modules, key) == false)) {
        return false;
    }

    return true;
}

static bool removeSysModulesKeyIfPresent(PyThreadState *tstate, PyObject *sys_modules, PyObject *key) {
    if (PyDict_CheckExact(sys_modules)) {
        return removeSysModulesDictKeyIfPresent(tstate, sys_modules, key);
    }

    // Mapping objects tolerate a missing key like the dictionary path.
    if (unlikely(DEL_SUBSCRIPT(sys_modules, key) == false)) {
        if (CHECK_AND_CLEAR_KEY_ERROR_OCCURRED(tstate)) {
            return true;
        }

        return false;
    }

    return true;
}

static bool popSysModulesKeyIfPresent(PyThreadState *tstate, PyObject *sys_modules, PyObject *key) {
    if (PyDict_CheckExact(sys_modules)) {
        return removeSysModulesDictKeyIfPresent(tstate, sys_modules, key);
    }

    PyObject *result = CALL_METHOD_WITH_SINGLE_ARG(tstate, sys_modules, const_str_plain_pop, key);

    if (unlikely(result == NULL)) {
        if (CHECK_AND_CLEAR_KEY_ERROR_OCCURRED(tstate)) {
            return true;
        }

        return false;
    }

    Py_DECREF(result);

    return true;
}

static PyObject *getOriginalReloadFunction(PyThreadState *tstate) {
    static PyObject *reload_function = NULL;

    if (reload_function == NULL) {
#if PYTHON_VERSION < 0x300
        PyObject *reload_module = IMPORT_HARD_IMP();
#else
        PyObject *reload_module = IMPORT_HARD_IMPORTLIB();
#endif

        if (unlikely(reload_module == NULL)) {
            return NULL;
        }

        reload_function = LOOKUP_ATTRIBUTE(tstate, reload_module, const_str_plain_reload);

        if (unlikely(reload_function == NULL)) {
            return NULL;
        }
    }

    return reload_function;
}

static PyObject *acquireModuleLock(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                   PyObject *module_name);
static void releaseModuleLock(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                              PyObject *module_lock);
#if PYTHON_VERSION >= 0x300
static PyObject *getInternalEntryRuntimeName(struct Nuitka_MetaPathBasedLoaderEntry const *entry);
#endif

static char const *getLoaderModuleNameAsString(PyThreadState *tstate, PyObject *module_name) {
#if PYTHON_VERSION >= 0x300
    if (unlikely(!Nuitka_String_Check(module_name))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "fullname must be a string");
        return NULL;
    }
#else
    NUITKA_UNREFERENCED_PARAMETER(tstate);
#endif

    return Nuitka_String_AsString(module_name);
}

#if PYTHON_VERSION >= 0x350
static struct Nuitka_MetaPathBasedLoaderEntry const *getLoaderEntryFromObject(PyObject *loader) {
    if (loader != NULL && Py_TYPE(loader) == &Nuitka_Loader_Type) {
        return ((struct Nuitka_LoaderObject *)loader)->m_loader_entry;
    }

    return NULL;
}

static bool isLoaderEntryForNormalImport(struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    if (entry == NULL || (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        return false;
    }
#ifdef NUITKA_EXCLUDED_MODULE_FLAG
    if ((entry->flags & NUITKA_EXCLUDED_MODULE_FLAG) != 0) {
        return false;
    }
#endif
    return true;
}
#endif

#if PYTHON_VERSION >= 0x300
static struct Nuitka_MetaPathBasedLoaderEntry const *getInternalLoaderEntryFromSpec(PyThreadState *tstate,
                                                                                    PyObject *spec) {
    if (spec == NULL || spec == Py_None) {
        return NULL;
    }

    PyObject *loader = LOOKUP_ATTRIBUTE(tstate, spec, const_str_plain_loader);

    if (loader == NULL) {
        CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate);
        return NULL;
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = NULL;

    if (Py_TYPE(loader) == &Nuitka_Loader_Type) {
        struct Nuitka_MetaPathBasedLoaderEntry const *candidate =
            ((struct Nuitka_LoaderObject *)loader)->m_loader_entry;

        if (candidate != NULL && (candidate->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
            entry = candidate;
        }
    }

    Py_DECREF(loader);

    return entry;
}
#endif

PyObject *Nuitka_ReloadModule(PyThreadState *tstate, PyObject *module) {
#if PYTHON_VERSION >= 0x300
    // The "__spec__" value is only created for Python3 modules.
    PyObject *spec = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___spec__);

    if (spec != NULL) {
        struct Nuitka_MetaPathBasedLoaderEntry const *entry = getInternalLoaderEntryFromSpec(tstate, spec);
        Py_DECREF(spec);

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            return NULL;
        }

        if (entry != NULL) {
            if ((entry->flags & (NUITKA_EXTENSION_MODULE_FLAG | NUITKA_BYTECODE_FLAG)) != 0 ||
                entry->m_import_module == NULL) {
                RAISE_IMPORT_ERROR_STR(tstate, "Cannot reload non-compiled internal module");
                return NULL;
            }

            PyObject *lock_name = getInternalEntryRuntimeName(entry);

            if (unlikely(lock_name == NULL)) {
                return NULL;
            }

            PyObject *module_lock = acquireModuleLock(tstate, entry, lock_name);
            Py_DECREF(lock_name);

            if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }

            if (entry->m_module_state == NULL || *entry->m_module_state != module ||
                (entry->m_owner_state != NULL && *entry->m_owner_state != NULL && *entry->m_owner_state != tstate)) {
                releaseModuleLock(tstate, entry, module_lock);
                RAISE_IMPORT_ERROR_STR(tstate, "Internal module is not loaded");
                return NULL;
            }

            PyObject *result = entry->m_import_module(tstate, entry, module);

            if (unlikely(result == NULL)) {
                releaseModuleLock(tstate, entry, module_lock);
                return NULL;
            }

            if (entry->m_get_module_value != NULL) {
                PyObject *replacement = entry->m_get_module_value(tstate, entry, false);

                if (replacement != NULL) {
                    Py_DECREF(result);
                    releaseModuleLock(tstate, entry, module_lock);
                    return replacement;
                }
            }

            releaseModuleLock(tstate, entry, module_lock);

            return result;
        }
    } else if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
        return NULL;
    }
#endif

    PyObject *reload_function = getOriginalReloadFunction(tstate);

    if (unlikely(reload_function == NULL)) {
        return NULL;
    }

    return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, reload_function, module);
}

#if _NUITKA_EXE_MODE && !SYSFLAG_ISOLATED
#if PYTHON_VERSION >= 0x400
static inline bool isVerbose(void) {
    static int cached_verbose = -1;

    if (cached_verbose == -1) {
        PyThreadState *tstate = PyThreadState_GET();
        struct Nuitka_ExceptionPreservationItem saved_exception;

        // "PyConfig_GetInt()" requires that no exception is pending, so
        // preserve any pending one across the query.
        FETCH_ERROR_OCCURRED_STATE_UNTRACED(tstate, &saved_exception);

        if (unlikely(PyConfig_GetInt("verbose", &cached_verbose) < 0)) {
            CLEAR_ERROR_OCCURRED(tstate);
            cached_verbose = 0;
        }

        RESTORE_ERROR_OCCURRED_STATE_UNTRACED(tstate, &saved_exception);
    }

    return cached_verbose != 0;
}
#else
static inline bool isVerbose(void) { return Py_VerboseFlag != 0; }
#endif
#elif _NUITKA_SYSFLAG_VERBOSE
static inline bool isVerbose(void) { return true; }
#else
static inline bool isVerbose(void) { return false; }
#endif

static struct Nuitka_MetaPathBasedLoaderEntry **loader_entries = NULL;
static int loader_entry_count = 0;

void Nuitka_LoaderEntryName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char *buffer, size_t buffer_size) {
    if (entry->m_get_name != NULL) {
        entry->m_get_name(buffer, buffer_size, entry->m_name);
    } else {
        assert(entry->m_name != NULL);
        copyStringSafe(buffer, entry->m_name, buffer_size);
    }
}

bool Nuitka_LoaderEntryCompareName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char const *name) {
    if (entry->m_compare_name != NULL) {
        return entry->m_compare_name(name, entry->m_name);
    }

    char name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
    Nuitka_LoaderEntryName(entry, name_buffer, sizeof(name_buffer));

    return strcmp(name, name_buffer) == 0;
}

static void Nuitka_LoaderEntryDisplayName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char *buffer,
                                          size_t buffer_size) {
    if (entry->m_get_display_name != NULL) {
        copyStringSafe(buffer, entry->m_get_display_name(), buffer_size);
    } else {
        Nuitka_LoaderEntryName(entry, buffer, buffer_size);
    }
}

static void getInternalEntryRuntimeNameBuffer(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char *buffer,
                                              size_t buffer_size) {
    if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
        Nuitka_LoaderEntryName(entry, buffer, buffer_size);
    } else {
        Nuitka_LoaderEntryDisplayName(entry, buffer, buffer_size);
    }
}

#if PYTHON_VERSION >= 0x300
static PyObject *getInternalEntryRuntimeName(struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    char name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
    getInternalEntryRuntimeNameBuffer(entry, name_buffer, sizeof(name_buffer));

    return Nuitka_String_FromString(name_buffer);
}
#endif

static void raiseHaltedModuleImportError(PyThreadState *tstate, PyObject *module_name) {
    CHECK_OBJECT(module_name);

#if PYTHON_VERSION >= 0x360
    PyObject *message = Nuitka_String_FromFormat("import of %S halted; None in sys.modules", module_name);

    if (likely(message != NULL)) {
        RAISE_IMPORT_ERROR_SUBCLASS(tstate, PyExc_ModuleNotFoundError, message, module_name, NULL, NULL);
        Py_DECREF(message);
    }
#elif PYTHON_VERSION >= 0x330
    PyObject *message = Nuitka_String_FromFormat("import of %S halted; None in sys.modules", module_name);

    if (likely(message != NULL)) {
        RAISE_IMPORT_ERROR_SUBCLASS(tstate, PyExc_ImportError, message, module_name, NULL, NULL);
        Py_DECREF(message);
    }
#elif PYTHON_VERSION >= 0x300
    RAISE_IMPORT_ERROR_FORMAT(tstate, "import of %S halted; None in sys.modules", module_name);
#else
    RAISE_IMPORT_ERROR_FORMAT(tstate, "No module named %s", Nuitka_String_AsString(module_name));
#endif
}

static void raiseHaltedModuleEntryImportError(PyThreadState *tstate,
                                              struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    char name_buffer[NUITKA_LOADER_NAME_MAX_LEN];

    if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
        Nuitka_LoaderEntryDisplayName(entry, name_buffer, sizeof(name_buffer));
    } else {
        Nuitka_LoaderEntryName(entry, name_buffer, sizeof(name_buffer));
    }

    PyObject *module_name = Nuitka_String_FromString(name_buffer);

    if (likely(module_name != NULL)) {
        raiseHaltedModuleImportError(tstate, module_name);
        Py_DECREF(module_name);
    }
}

static void raiseMissingLoadedModuleError(PyThreadState *tstate, PyObject *module_name, char const *name) {
#if PYTHON_VERSION >= 0x300
    NUITKA_UNREFERENCED_PARAMETER(name);
    SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, module_name);
#else
    NUITKA_UNREFERENCED_PARAMETER(module_name);
    RAISE_IMPORT_ERROR_FORMAT(tstate, "Loaded module %s not found in sys.modules", name);
#endif
}

PyObject *Nuitka_MakeModulePackageName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *module_name) {
    CHECK_OBJECT(module_name);

    if (entry != NULL && entry->m_parent != NULL) {
        char parent_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];

        if ((entry->m_parent->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
            getInternalEntryRuntimeNameBuffer(entry->m_parent, parent_name_buffer, sizeof(parent_name_buffer));
        } else {
            Nuitka_LoaderEntryName(entry->m_parent, parent_name_buffer, sizeof(parent_name_buffer));
        }

        return Nuitka_String_FromString(parent_name_buffer);
    }

    PyObject *parent_name = makeParentModuleName(module_name);

    if (parent_name != NULL) {
        return parent_name;
    }

#if PYTHON_VERSION >= 0x300
    Py_INCREF_IMMORTAL(const_str_empty);
    return const_str_empty;
#else
    return NULL;
#endif
}

// Restore or remove "sys.modules[module_name]" if it still refers to "module"
// (or is absent when restoring "previous_sys_module"). Always consumes a
// reference to "previous_sys_module" when non-NULL.
static void restoreSysModuleEntry(PyThreadState *tstate, PyObject *module_name, PyObject *module,
                                  PyObject *previous_sys_module) {
    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    PyObject *published = Nuitka_GetModule(tstate, module_name);

    if (previous_sys_module != NULL) {
        if (published != previous_sys_module && (published == NULL || (module != NULL && published == module))) {
            Nuitka_SetModule(tstate, module_name, previous_sys_module);
        }

        Py_DECREF(previous_sys_module);
    } else if (module != NULL && published == module) {
        Nuitka_DelModule(tstate, module_name);
    }

    Py_XDECREF(published);

    CLEAR_ERROR_OCCURRED(tstate);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
}

static void unpublishInternalExtensionModule(PyThreadState *tstate, PyObject *module_name, PyObject *module) {
    restoreSysModuleEntry(tstate, module_name, module, NULL);
}

#if PYTHON_VERSION >= 0x350
struct Nuitka_InternalSavedSysModule {
    PyInterpreterState *interp;
    struct Nuitka_MetaPathBasedLoaderEntry const *entry;
    PyObject *module_weakref;
    uintptr_t module_ptr_tag;
    PyObject *spec_name;
    PyObject *previous_sys_module;
    struct Nuitka_InternalSavedSysModule *next;
};

static struct Nuitka_InternalSavedSysModule *internal_saved_sys_modules = NULL;

#ifdef Py_GIL_DISABLED
static PyMutex internal_saved_sys_modules_lock = {0};
#endif

static int resolveInternalSavedWeakref(PyObject *weakref, PyObject **target_out) {
#if PYTHON_VERSION >= 0x3d0
    return PyWeakref_GetRef(weakref, target_out);
#else
    PyObject *target = PyWeakref_GetObject(weakref);

    if (unlikely(target == NULL)) {
        *target_out = NULL;
        return -1;
    }

    if (target == Py_None) {
        *target_out = NULL;
        return 0;
    }

    *target_out = target;
    return 1;
#endif
}

static void freeInternalSavedSysModuleList(struct Nuitka_InternalSavedSysModule *head) {
    while (head != NULL) {
        struct Nuitka_InternalSavedSysModule *next = head->next;

        Py_XDECREF(head->module_weakref);
        Py_DECREF(head->spec_name);
        Py_XDECREF(head->previous_sys_module);
        PyMem_RawFree(head);

        head = next;
    }
}

#if PYTHON_VERSION >= 0x3d0
struct Nuitka_DeferredObjectRefNode {
    PyObject *obj;
    struct Nuitka_DeferredObjectRefNode *next;
};

static void releaseDeferredObjectRefs(PyObject **inline_refs, size_t inline_count,
                                      struct Nuitka_DeferredObjectRefNode *overflow_head) {
    for (size_t i = 0; i < inline_count; i++) {
        Py_DECREF(inline_refs[i]);
    }

    while (overflow_head != NULL) {
        struct Nuitka_DeferredObjectRefNode *next = overflow_head->next;
        Py_DECREF(overflow_head->obj);
        PyMem_RawFree(overflow_head);
        overflow_head = next;
    }
}
#endif

static void saveInternalModuleSysModule(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                        PyObject *module, PyObject *spec_name) {
    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    PyObject *previous_sys_module = Nuitka_GetModule(tstate, spec_name);
    CLEAR_ERROR_OCCURRED(tstate);

    PyObject *module_weakref = PyWeakref_NewRef(module, NULL);

    if (module_weakref == NULL) {
        CLEAR_ERROR_OCCURRED(tstate);
    }

    struct Nuitka_InternalSavedSysModule *node =
        (struct Nuitka_InternalSavedSysModule *)PyMem_RawMalloc(sizeof(struct Nuitka_InternalSavedSysModule));
    assert(node != NULL);

    node->interp = tstate->interp;
    node->entry = entry;
    node->module_weakref = module_weakref;
    node->module_ptr_tag = (uintptr_t)module;
    Py_INCREF(spec_name);
    node->spec_name = spec_name;
    node->previous_sys_module = previous_sys_module;

    struct Nuitka_InternalSavedSysModule *dead_list = NULL;
#if PYTHON_VERSION >= 0x3d0
    PyObject *deferred_refs[32];
    size_t deferred_count = 0;
    struct Nuitka_DeferredObjectRefNode *overflow_refs = NULL;
#endif

#ifdef Py_GIL_DISABLED
    PyMutex_Lock(&internal_saved_sys_modules_lock);
#endif

    struct Nuitka_InternalSavedSysModule **link = &internal_saved_sys_modules;

    while (*link != NULL) {
        struct Nuitka_InternalSavedSysModule *cur = *link;

        if (cur->interp == tstate->interp && cur->module_weakref != NULL) {
            PyObject *target = NULL;
            int status = resolveInternalSavedWeakref(cur->module_weakref, &target);

            if (status == 0) {
                *link = cur->next;
                cur->next = dead_list;
                dead_list = cur;
                continue;
            }

#if PYTHON_VERSION >= 0x3d0
            if (target != NULL) {
                if (deferred_count < sizeof(deferred_refs) / sizeof(deferred_refs[0])) {
                    deferred_refs[deferred_count++] = target;
                } else {
                    struct Nuitka_DeferredObjectRefNode *extra = (struct Nuitka_DeferredObjectRefNode *)PyMem_RawMalloc(
                        sizeof(struct Nuitka_DeferredObjectRefNode));
                    assert(extra != NULL);
                    extra->obj = target;
                    extra->next = overflow_refs;
                    overflow_refs = extra;
                }
            }
#endif
        }

        link = &cur->next;
    }

    node->next = internal_saved_sys_modules;
    internal_saved_sys_modules = node;

#ifdef Py_GIL_DISABLED
    PyMutex_Unlock(&internal_saved_sys_modules_lock);
#endif

#if PYTHON_VERSION >= 0x3d0
    releaseDeferredObjectRefs(deferred_refs, deferred_count, overflow_refs);
#endif
    freeInternalSavedSysModuleList(dead_list);

    CLEAR_ERROR_OCCURRED(tstate);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
}

static PyObject *popInternalModuleSysModule(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                            PyObject *module, PyObject *fallback_spec_name, bool *found_out,
                                            PyObject **saved_spec_name_out) {
    *found_out = false;
    *saved_spec_name_out = NULL;

    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    struct Nuitka_InternalSavedSysModule *matched = NULL;
    struct Nuitka_InternalSavedSysModule *dead_list = NULL;
#if PYTHON_VERSION >= 0x3d0
    PyObject *deferred_refs[32];
    size_t deferred_count = 0;
    struct Nuitka_DeferredObjectRefNode *overflow_refs = NULL;
#endif

#ifdef Py_GIL_DISABLED
    PyMutex_Lock(&internal_saved_sys_modules_lock);
#endif

    struct Nuitka_InternalSavedSysModule **link = &internal_saved_sys_modules;

    while (*link != NULL) {
        struct Nuitka_InternalSavedSysModule *cur = *link;

        if (cur->interp == tstate->interp && cur->module_weakref != NULL) {
            PyObject *target = NULL;
            int status = resolveInternalSavedWeakref(cur->module_weakref, &target);

            if (status == 0) {
                *link = cur->next;
                cur->next = dead_list;
                dead_list = cur;
                continue;
            }

            bool is_match = (status == 1 && cur->entry == entry && target == module);

#if PYTHON_VERSION >= 0x3d0
            if (target != NULL) {
                if (deferred_count < sizeof(deferred_refs) / sizeof(deferred_refs[0])) {
                    deferred_refs[deferred_count++] = target;
                } else {
                    struct Nuitka_DeferredObjectRefNode *extra = (struct Nuitka_DeferredObjectRefNode *)PyMem_RawMalloc(
                        sizeof(struct Nuitka_DeferredObjectRefNode));
                    assert(extra != NULL);
                    extra->obj = target;
                    extra->next = overflow_refs;
                    overflow_refs = extra;
                }
            }
#endif

            if (is_match) {
                *link = cur->next;
                matched = cur;
                break;
            }
        }

        link = &cur->next;
    }

    if (matched == NULL && fallback_spec_name != NULL && Nuitka_String_CheckExact(fallback_spec_name)) {
        uintptr_t module_tag = (uintptr_t)module;
        link = &internal_saved_sys_modules;

        while (*link != NULL) {
            struct Nuitka_InternalSavedSysModule *cur = *link;

            if (cur->interp == tstate->interp && cur->entry == entry && cur->module_weakref == NULL &&
                cur->module_ptr_tag == module_tag && Nuitka_String_CheckExact(cur->spec_name) &&
                PyUnicode_Compare(cur->spec_name, fallback_spec_name) == 0) {
                *link = cur->next;
                matched = cur;
                break;
            }

            link = &cur->next;
        }
    }

#ifdef Py_GIL_DISABLED
    PyMutex_Unlock(&internal_saved_sys_modules_lock);
#endif

#if PYTHON_VERSION >= 0x3d0
    releaseDeferredObjectRefs(deferred_refs, deferred_count, overflow_refs);
#endif
    freeInternalSavedSysModuleList(dead_list);

    PyObject *previous_sys_module = NULL;

    if (matched != NULL) {
        *found_out = true;
        Py_XDECREF(matched->module_weakref);
        *saved_spec_name_out = matched->spec_name;
        previous_sys_module = matched->previous_sys_module;
        PyMem_RawFree(matched);
    }

    CLEAR_ERROR_OCCURRED(tstate);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    return previous_sys_module;
}
#endif

NUITKA_MAY_BE_UNUSED static void PRINT_ENTRY_STRING(struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    char buffer[NUITKA_LOADER_NAME_MAX_LEN];

    Nuitka_LoaderEntryName(entry, buffer, sizeof(buffer));

    PRINT_STRING(buffer);
}

static bool hasFrozenModule(char const *name) {
    if (PyImport_FrozenModules == NULL) {
        return false;
    }

    for (struct _frozen const *p = PyImport_FrozenModules; p->name != NULL; p++) {
        if (strcmp(p->name, name) == 0) {
            return true;
        }
    }

    return false;
}

PyObject *Nuitka_ImportModuleEntryValue(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    assert(entry != NULL);
    assert(entry->m_import_module != NULL);
    assert(entry->m_get_module_value != NULL);

    PyObject *value = entry->m_get_module_value(tstate, entry, false);

    if (value != NULL) {
        if (unlikely(value == Py_None)) {
            Py_DECREF(value);
            raiseHaltedModuleEntryImportError(tstate, entry);
            return NULL;
        }

        PyThreadState *owner = entry->m_owner_state != NULL ? *entry->m_owner_state : NULL;

        // A value without an owner is either a recognized pre-seed or a
        // loaded module. While another thread owns the load, go through the
        // importer to wait for the module lock.
        if (owner == NULL || owner == tstate) {
            return value;
        }

        Py_DECREF(value);
    }

    PyObject *result = entry->m_import_module(tstate, entry, NULL);

    // The initial load returns the executed module, while a module may have
    // replaced itself through a recognized "sys.modules" assignment. Give
    // importers the entry value that resulted from that.
    if (result != NULL) {
        PyObject *replacement = entry->m_get_module_value(tstate, entry, false);

        if (replacement != NULL) {
            Py_DECREF(result);

            return replacement;
        }
    }

    return result;
}

static PyObject *getSysModulesEntryValue(PyThreadState *tstate, PyObject *sys_modules,
                                         struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key) {
    assert(entry != NULL);
    assert(entry->m_get_module_value != NULL);

    PyObject *value = entry->m_get_module_value(tstate, entry, false);

    if (value != NULL) {
        return value;
    }

    // Public modules may be pre-populated in "sys.modules" outside the loader before first load.
    if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0 &&
        (entry->m_owner_state == NULL || *entry->m_owner_state == NULL || *entry->m_owner_state == tstate) &&
        (entry->m_module_state == NULL || *entry->m_module_state == NULL ||
         (entry->m_owner_state != NULL && *entry->m_owner_state == tstate))) {
        PyObject *module;

        if (PyDict_CheckExact(sys_modules)) {
            module = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, sys_modules, key);
        } else {
            module = LOOKUP_SUBSCRIPT(tstate, sys_modules, key);

            if (module == NULL) {
                CHECK_AND_CLEAR_KEY_ERROR_OCCURRED(tstate);
            }
        }

        return module;
    }

    return NULL;
}

static struct Nuitka_MetaPathBasedLoaderEntry const *findInternalSysModulesRuntimeEntry(PyThreadState *tstate,
                                                                                        PyObject *key) {
    if (!Nuitka_String_CheckExact(key)) {
        return NULL;
    }

    Py_ssize_t key_size;
#if PYTHON_VERSION >= 0x300
    char const *key_name = PyUnicode_AsUTF8AndSize(key, &key_size);

    if (unlikely(key_name == NULL)) {
        // A string containing lone surrogates cannot name a UTF-8 loader entry.
        // Leave genuine failures such as MemoryError untouched.
        _CHECK_AND_CLEAR_EXCEPTION_OCCURRED(tstate, PyExc_UnicodeEncodeError);
        return NULL;
    }
#else
    key_size = PyString_GET_SIZE(key);
    char const *key_name = Nuitka_String_AsString_Unchecked(key);
#endif

    if (memchr(key_name, 0, (size_t)key_size) != NULL) {
        return NULL;
    }

    for (int i = 0; i < loader_entry_count; i++) {
        struct Nuitka_MetaPathBasedLoaderEntry const *candidate = loader_entries[i];

        if ((candidate->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0 ||
            (candidate->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0 || candidate->m_get_display_name == NULL ||
            candidate->m_get_module_value == NULL) {
            continue;
        }

        char const *name = candidate->m_get_display_name();

        if (strlen(name) == (size_t)key_size && memcmp(name, key_name, (size_t)key_size) == 0) {
            return candidate;
        }

        if (Nuitka_LoaderEntryCompareName(candidate, key_name)) {
            return candidate;
        }
    }

    return NULL;
}

PyObject *Nuitka_LookupSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                       struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key) {
    checkSysModulesDict(sys_modules);

    if (entry == NULL && PyDict_CheckExact(sys_modules)) {
        entry = findInternalSysModulesRuntimeEntry(tstate, key);

        if (HAS_ERROR_OCCURRED(tstate) != false) {
            return NULL;
        }
    }

    if (entry == NULL) {
        if (PyDict_CheckExact(sys_modules)) {
            PyObject *value = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, sys_modules, key);

            if (value == NULL && HAS_ERROR_OCCURRED(tstate) == false) {
                SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
            }

            return value;
        }

        return LOOKUP_SUBSCRIPT(tstate, sys_modules, key);
    }

    PyObject *value = getSysModulesEntryValue(tstate, sys_modules, entry, key);

    if (value == NULL && HAS_ERROR_OCCURRED(tstate) == false) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
    }

    return value;
}

PyObject *Nuitka_GetSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                    struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key,
                                    PyObject *default_value) {
    PyObject *value;

    checkSysModulesDict(sys_modules);

    if (entry != NULL) {
        value = getSysModulesEntryValue(tstate, sys_modules, entry, key);
    } else if (PyDict_CheckExact(sys_modules)) {
        value = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, sys_modules, key);
    } else if (default_value != NULL) {
        PyObject *args[] = {key, default_value};

        value = CALL_METHOD_WITH_ARGS2(tstate, sys_modules, const_str_plain_get, args);
    } else {
        value = CALL_METHOD_WITH_SINGLE_ARG(tstate, sys_modules, const_str_plain_get, key);
    }

    if (value != NULL) {
        return value;
    }

    if (HAS_ERROR_OCCURRED(tstate) != false) {
        return NULL;
    }

    if (default_value == NULL) {
        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }

    Py_INCREF(default_value);
    return default_value;
}

bool Nuitka_SetSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                               struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key, PyObject *value,
                               uint64_t reserved) {
    checkSysModulesDict(sys_modules);

    if (entry == NULL) {
        if (PyDict_CheckExact(sys_modules)) {
            return DICT_SET_ITEM(tstate, sys_modules, key, value);
        }

        return SET_SUBSCRIPT(tstate, sys_modules, key, value);
    }

    assert(entry->m_set_module_value != NULL);

    if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        entry->m_set_module_value(entry, value, reserved);
        return true;
    }

    if (PyDict_CheckExact(sys_modules)) {
        if (unlikely(DICT_SET_ITEM(tstate, sys_modules, key, value) == false)) {
            return false;
        }
    } else if (unlikely(SET_SUBSCRIPT(tstate, sys_modules, key, value) == false)) {
        return false;
    }

    entry->m_set_module_value(entry, value, reserved);
    return true;
}

bool Nuitka_DelSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                               struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key, uint64_t reserved) {
    checkSysModulesDict(sys_modules);

    if (entry != NULL && (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        assert(entry->m_set_module_value != NULL);

        PyObject *value = getSysModulesEntryValue(tstate, sys_modules, entry, key);

        if (value == NULL) {
            if (HAS_ERROR_OCCURRED(tstate) == false) {
                SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
            }

            return false;
        }

        Py_DECREF(value);

        entry->m_set_module_value(entry, NULL, reserved);
        return true;
    }

    if (entry == NULL) {
        if (PyDict_CheckExact(sys_modules)) {
            return DICT_REMOVE_ITEM(tstate, sys_modules, key);
        }

        return DEL_SUBSCRIPT(sys_modules, key);
    }

    assert(entry->m_set_module_value != NULL);

    PyObject *value = getSysModulesEntryValue(tstate, sys_modules, entry, key);

    if (value == NULL) {
        if (HAS_ERROR_OCCURRED(tstate) == false) {
            SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        }

        return false;
    }

    Py_DECREF(value);

    if (unlikely(removeSysModulesKeyIfPresent(tstate, sys_modules, key) == false)) {
        return false;
    }

    entry->m_set_module_value(entry, NULL, reserved);
    return true;
}

PyObject *Nuitka_PopSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                    struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key,
                                    PyObject *default_value, uint64_t reserved) {
    checkSysModulesDict(sys_modules);

    if (entry != NULL && (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        assert(entry->m_set_module_value != NULL);

        PyObject *value = getSysModulesEntryValue(tstate, sys_modules, entry, key);

        if (value == NULL) {
            if (HAS_ERROR_OCCURRED(tstate) != false) {
                return NULL;
            }

            if (default_value != NULL) {
                Py_INCREF(default_value);
                return default_value;
            }

            SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
            return NULL;
        }

        entry->m_set_module_value(entry, NULL, reserved);
        return value;
    }

    if (entry == NULL) {
        if (PyDict_CheckExact(sys_modules)) {
            if (default_value != NULL) {
                return DICT_POP3(tstate, sys_modules, key, default_value);
            } else {
                return DICT_POP2(tstate, sys_modules, key);
            }
        }

        if (default_value != NULL) {
            PyObject *args[] = {key, default_value};

            return CALL_METHOD_WITH_ARGS2(tstate, sys_modules, const_str_plain_pop, args);
        }

        return CALL_METHOD_WITH_SINGLE_ARG(tstate, sys_modules, const_str_plain_pop, key);
    }

    assert(entry->m_set_module_value != NULL);

    PyObject *value = getSysModulesEntryValue(tstate, sys_modules, entry, key);

    if (value == NULL) {
        if (HAS_ERROR_OCCURRED(tstate) != false) {
            return NULL;
        }

        if (default_value != NULL) {
            Py_INCREF(default_value);
            return default_value;
        }

        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        return NULL;
    }

    if (unlikely(popSysModulesKeyIfPresent(tstate, sys_modules, key) == false)) {
        Py_DECREF(value);
        return NULL;
    }

    entry->m_set_module_value(entry, NULL, reserved);
    return value;
}

static char *appendModuleNameAsPath(char *buffer, char const *module_name, size_t buffer_size) {
    while (*buffer != 0) {
        buffer++;
        buffer_size -= 1;
    }

    while (*module_name) {
        if (buffer_size < 1) {
            abort();
        }

        if (*module_name == '.') {
            *buffer++ = SEP;
            module_name++;
        } else {
            *buffer++ = *module_name++;
        }

        buffer_size -= 1;
    }

    *buffer = 0;

    return buffer;
}

#if defined(_WIN32) && _NUITKA_STANDALONE_MODE

static void appendModuleNameAsPathW(wchar_t *buffer, wchar_t const *module_name_wstr, Py_ssize_t size,
                                    size_t buffer_size) {
    wchar_t const *w = module_name_wstr;

    while (size > 0) {
        wchar_t c = *w++;
        size -= 1;

        if (c == L'.') {
            c = FILENAME_SEP_CHAR;
        }

        appendWCharSafeW(buffer, c, buffer_size);
    }
}
#endif

// TODO: This updates the wrong absolute path. We ought to change it to
// the "module_path_name" at the time of writing it, then we save a few
// bytes in the blob, and don't have to create that string here.
#if _NUITKA_STANDALONE_MODE
static void patchCodeObjectPaths(PyCodeObject *code_object, PyObject *module_path) {
    PyObject *old_filename = code_object->co_filename;
    Py_INCREF(module_path);
    code_object->co_filename = module_path;
    Py_XDECREF(old_filename);

    Py_ssize_t consts_count = PyTuple_GET_SIZE(code_object->co_consts);

    for (Py_ssize_t i = 0; i < consts_count; i++) {
        PyObject *constant_value = PyTuple_GET_ITEM(code_object->co_consts, i);

        if (PyCode_Check(constant_value)) {
            patchCodeObjectPaths((PyCodeObject *)constant_value, module_path);
        }
    }
}
#endif

NUITKA_MAY_BE_UNUSED static PyObject *MAKE_RELATIVE_PATH_FROM_NAME(char const *name, bool is_package, bool dir_only) {
    char buffer[MAXPATHLEN + 1] = {0};

    appendModuleNameAsPath(buffer, name, sizeof(buffer));

    if (dir_only == false) {
        if (is_package) {
            appendCharSafe(buffer, SEP, sizeof(buffer));
            appendStringSafe(buffer, "__init__.py", sizeof(buffer));
        } else {
            appendStringSafe(buffer, ".py", sizeof(buffer));
        }
    } else {
        if (is_package == false) {
            char *sep = strrchr(buffer, SEP);
            if (sep) {
                *sep = 0;
            } else {
                buffer[0] = '.';
                buffer[1] = 0;
            }
        }
    }

    PyObject *module_path_entry_base = Nuitka_String_FromString(buffer);

    PyObject *result = MAKE_RELATIVE_PATH(module_path_entry_base);

    Py_DECREF(module_path_entry_base);

    return result;
}

static PyObject *_makeDunderPathObject(PyThreadState *tstate, PyObject *module_path_entry) {
    CHECK_OBJECT(module_path_entry);

    PyObject *path_list = MAKE_LIST_EMPTY(tstate, 1);
    if (unlikely(path_list == NULL)) {
        return NULL;
    }

    PyList_SET_ITEM0(path_list, 0, module_path_entry);

    CHECK_OBJECT(path_list);
    return path_list;
}

static PyObject *getModuleDirectory(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                    PyObject *module_name);
static PyObject *getModuleFileValue(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                    PyObject *module_name);

#if PYTHON_VERSION >= 0x350
static PyObject *createModuleSpec(PyThreadState *tstate, PyObject *module_name, PyObject *origin, bool is_package,
                                  struct Nuitka_MetaPathBasedLoaderEntry const *entry);
#endif

static PyObject *execInternalModuleFromCodeObject(PyThreadState *tstate, PyObject *module, PyCodeObject *code_object,
                                                  PyObject *module_path,
                                                  struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    CHECK_OBJECT(module);
    assert(PyModule_Check(module));
    CHECK_OBJECT(code_object);
    CHECK_OBJECT(module_path);

    PyDictObject *module_dict = MODULE_DICT(module);
    CHECK_OBJECT(module_dict);

    PyObject *existing_builtins =
        GET_STRING_DICT_VALUE1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___builtins__);

    if (existing_builtins == NULL) {
        CHECK_OBJECT(dict_builtin);
        UPDATE_STRING_DICT0(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___builtins__,
                            (PyObject *)dict_builtin);
    } else {
        Py_DECREF(existing_builtins);
    }

    UPDATE_STRING_DICT0(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___file__, module_path);

#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x3f0
    PyObject *existing_cached =
        GET_STRING_DICT_VALUE1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___cached__);

    if (existing_cached == NULL) {
        UPDATE_STRING_DICT0(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___cached__, Py_None);
    } else {
        Py_DECREF(existing_cached);
    }
#endif

    PyObject *existing_loader =
        GET_STRING_DICT_VALUE1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___loader__);

    if (existing_loader == NULL || existing_loader == Py_None) {
        Py_XDECREF(existing_loader);

        PyObject *module_loader = Nuitka_Loader_New(entry);
        UPDATE_STRING_DICT1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___loader__, module_loader);
    } else {
        Py_DECREF(existing_loader);
    }

#if PYTHON_VERSION >= 0x300
    PyObject *created_spec = NULL;
    PyObject *existing_spec =
        GET_STRING_DICT_VALUE1(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___spec__);

    if (existing_spec == NULL || existing_spec == Py_None) {
        Py_XDECREF(existing_spec);

        PyObject *bootstrap_module = getImportLibBootstrapModule();
        CHECK_OBJECT(bootstrap_module);

        PyObject *spec_from_module = PyObject_GetAttrString(bootstrap_module, "_spec_from_module");
        CHECK_OBJECT(spec_from_module);

        created_spec = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, spec_from_module, module);
        Py_DECREF(spec_from_module);

        if (unlikely(created_spec == NULL)) {
            return NULL;
        }

        if (unlikely(SET_ATTRIBUTE(tstate, created_spec, const_str_plain__initializing, Py_True) == false)) {
            Py_DECREF(created_spec);
            return NULL;
        }

        UPDATE_STRING_DICT0(tstate, module_dict, (Nuitka_StringObject *)const_str_plain___spec__, created_spec);
    } else {
        Py_DECREF(existing_spec);
    }
#endif

#if PYTHON_VERSION < 0x300
    PyObject *eval_result = PyEval_EvalCode(code_object, (PyObject *)module_dict, (PyObject *)module_dict);
#else
    PyObject *eval_result = PyEval_EvalCode((PyObject *)code_object, (PyObject *)module_dict, (PyObject *)module_dict);
#endif

#if PYTHON_VERSION >= 0x300
    if (created_spec != NULL) {
        if (likely(eval_result != NULL)) {
            if (unlikely(SET_ATTRIBUTE(tstate, created_spec, const_str_plain__initializing, Py_False) == false)) {
                Py_DECREF(eval_result);
                Py_DECREF(created_spec);
                return NULL;
            }
        }

        Py_DECREF(created_spec);
    }
#endif

    if (unlikely(eval_result == NULL)) {
        return NULL;
    }

    Py_DECREF(eval_result);

    Py_INCREF(module);
    return module;
}

static PyObject *loadModuleFromCodeObject(PyThreadState *tstate, PyObject *module, PyObject *module_name,
                                          PyCodeObject *code_object,
                                          struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    assert(code_object != NULL);

    char const *name = Nuitka_String_AsString(module_name);
    bool is_package = (entry->flags & NUITKA_PACKAGE_FLAG) != 0;
    bool is_internal = (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0;

    if (likely(!is_internal)) {
        Nuitka_SetModuleString(tstate, name, module);
    }

    // Bytecode modules also get the compiled module information. On Python
    // 3.11, for packages it has to be added after the module code ran, or
    // else their "LOAD_ATTR_MODULE" dict slots would shift relative to the
    // compiled packages.
    assert(Nuitka_dunder_compiled_value != NULL);

    bool set_uncompiled_before = true;

#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3c0
    set_uncompiled_before = !is_package;
#endif

    if (set_uncompiled_before) {
        if (unlikely(SET_ATTRIBUTE(tstate, module, const_str_plain___uncompiled__, Nuitka_dunder_compiled_value) ==
                     false)) {
            return NULL;
        }
    }

    PyObject *module_path_entry = NULL;
    PyObject *module_path;

#if defined(_NUITKA_FREEZER_HAS_FILE_PATH)
    if (entry->file_path != NULL) {
        module_path = getModuleFileValue(tstate, entry, module_name);

        if (unlikely(module_path == NULL)) {
            return NULL;
        }

        if (is_package) {
            module_path_entry = getModuleDirectory(tstate, entry, module_name);

            if (unlikely(module_path_entry == NULL)) {
                Py_DECREF(module_path);

                return NULL;
            }
        }
    } else
#endif
    {
        char buffer[MAXPATHLEN + 1] = {0};
        char const *path_name = name;

#if _NUITKA_MODULE_MODE
        path_name = stripModuleRootPrefix(path_name);
#endif

        if (is_package) {
            appendModuleNameAsPath(buffer, path_name, sizeof(buffer));
            PyObject *module_path_entry_base = Nuitka_String_FromString(buffer);

            module_path_entry = MAKE_RELATIVE_PATH(module_path_entry_base);
            Py_DECREF(module_path_entry_base);

            appendCharSafe(buffer, SEP, sizeof(buffer));
            appendStringSafe(buffer, "__init__.py", sizeof(buffer));
        } else {
            appendModuleNameAsPath(buffer, path_name, sizeof(buffer));
            appendStringSafe(buffer, ".py", sizeof(buffer));
        }

        PyObject *module_path_name = Nuitka_String_FromString(buffer);

        module_path = MAKE_RELATIVE_PATH(module_path_name);
        Py_DECREF(module_path_name);
    }

    if (is_package) {
        // Set __path__ properly, unlike CPython's frozen module importer.
        PyObject *path_list = _makeDunderPathObject(tstate, module_path_entry);
        Py_DECREF(module_path_entry);

        bool res = SET_ATTRIBUTE(tstate, module, const_str_plain___path__, path_list);
        Py_DECREF(path_list);

        if (unlikely(res == false)) {
            Py_DECREF(module_path);
            return NULL;
        }

        PyObject *package_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___name__);
        CHECK_OBJECT(package_name);

        bool b_res = SET_ATTRIBUTE(tstate, module, const_str_plain___package__, package_name);

        Py_DECREF(package_name);

        if (unlikely(b_res == false)) {
            Py_DECREF(module_path);
            return NULL;
        }
    } else {
        PyObject *package_name = Nuitka_MakeModulePackageName(entry, module_name);

        if (package_name != NULL) {
            bool b_res = SET_ATTRIBUTE(tstate, module, const_str_plain___package__, package_name);

            Py_DECREF(package_name);

            if (unlikely(b_res == false)) {
                Py_DECREF(module_path);
                return NULL;
            }
        }
    }

#if _NUITKA_STANDALONE_MODE
    patchCodeObjectPaths(code_object, module_path);
#endif

#if PYTHON_VERSION >= 0x350
    if (likely(!is_internal)) {
        // Direct loading of embedded bytecode must not make CPython invent a
        // SourceFileLoader for a file that is not shipped with the binary.
        PyObject *spec = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___spec__);
        if (spec == NULL && CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
            Py_DECREF(module_path);
            return NULL;
        }
        if (spec == NULL || spec == Py_None) {
            Py_XDECREF(spec);
            spec = createModuleSpec(tstate, module_name, module_path, is_package, entry);
            if (unlikely(spec == NULL)) {
                Py_DECREF(module_path);
                return NULL;
            }
            if (unlikely(SET_ATTRIBUTE(tstate, module, const_str_plain___spec__, spec) == false)) {
                Py_DECREF(spec);
                Py_DECREF(module_path);
                return NULL;
            }
        }
        PyObject *loader = LOOKUP_ATTRIBUTE(tstate, spec, const_str_plain_loader);
        Py_DECREF(spec);
        if (unlikely(loader == NULL)) {
            Py_DECREF(module_path);
            return NULL;
        }
        bool set_loader = SET_ATTRIBUTE(tstate, module, const_str_plain___loader__, loader);
        Py_DECREF(loader);
        if (unlikely(set_loader == false)) {
            Py_DECREF(module_path);
            return NULL;
        }
    }
#endif

    PGO_onModuleEntered(name);

    if (unlikely(is_internal)) {
        module = execInternalModuleFromCodeObject(tstate, module, code_object, module_path, entry);
    } else {
#if PYTHON_VERSION >= 0x300
        module = PyImport_ExecCodeModuleObject(module_name, (PyObject *)code_object, module_path, NULL);
#else
        module = PyImport_ExecCodeModuleEx((char *)name, (PyObject *)code_object, Nuitka_String_AsString(module_path));
#endif
    }

    PGO_onModuleExit(name, module == NULL);

    Py_DECREF(module_path);

    if (!set_uncompiled_before && module != NULL) {
        if (unlikely(SET_ATTRIBUTE(tstate, module, const_str_plain___uncompiled__, Nuitka_dunder_compiled_value) ==
                     false)) {
            Py_DECREF(module);

            return NULL;
        }
    }

    return module;
}

static bool compareToEntryName(char const *name, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    return Nuitka_LoaderEntryCompareName(entry, name);
}

static struct Nuitka_MetaPathBasedLoaderEntry *findEntry(char const *name, bool internal) {
    for (int i = 0; i < loader_entry_count; i++) {
        if (!internal && (loader_entries[i]->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
            continue;
        }

        if (compareToEntryName(name, loader_entries[i])) {
            return loader_entries[i];
        }
    }

    return NULL;
}

#if !_NUITKA_STANDALONE_MODE
static struct Nuitka_MetaPathBasedLoaderEntry *findContainingPackageEntry(char const *name) {
    // Consider the package name of the searched entry.
    char const *package_name_end = strrchr(name, '.');
    if (package_name_end == NULL) {
        return NULL;
    }

    size_t length = package_name_end - name;

    // Longer names cannot match any entry, 'Nuitka_LoaderEntryCompareName'
    // rejects entries of that length already.
    if (length >= NUITKA_LOADER_NAME_MAX_LEN) {
        return NULL;
    }

    char package_name[NUITKA_LOADER_NAME_MAX_LEN];
    memcpy(package_name, name, length);
    package_name[length] = '\0';

    struct Nuitka_MetaPathBasedLoaderEntry *entry = findEntry(package_name, false);
    if (entry != NULL && (entry->flags & NUITKA_PACKAGE_FLAG) != 0) {
        return entry;
    }

    return NULL;
}

#if PYTHON_VERSION < 0x300
static PyObject *_getImportingSuffixesByPriority(PyThreadState *tstate, int kind) {
    static PyObject *result = NULL;

    if (result == NULL) {
        result = MAKE_LIST_EMPTY(tstate, 0);

        PyObject *imp_module = PyImport_ImportModule("imp");
        CHECK_OBJECT(imp_module);

        PyObject *get_suffixes_func = PyObject_GetAttrString(imp_module, "get_suffixes");
        Py_DECREF(imp_module);
        CHECK_OBJECT(get_suffixes_func);

        PyObject *suffix_list = CALL_FUNCTION_NO_ARGS(tstate, get_suffixes_func);
        Py_DECREF(get_suffixes_func);
        CHECK_OBJECT(suffix_list);

        for (int i = 0; i < PyList_GET_SIZE(suffix_list); i++) {
            PyObject *module_kind = PyTuple_GET_ITEM(PyList_GET_ITEM(suffix_list, i), 2);

            if (PyInt_AsLong(module_kind) == kind) {
                LIST_APPEND0(result, PyTuple_GET_ITEM(PyList_GET_ITEM(suffix_list, i), 0));
            }
        }

        Py_DECREF(suffix_list);
    }

    return result;
}
#endif

static PyObject *getExtensionModuleSuffixesByPriority(PyThreadState *tstate) {
    static PyObject *result = NULL;

    if (result == NULL) {
#if PYTHON_VERSION < 0x300
        result = _getImportingSuffixesByPriority(tstate, 3);
#else
        PyObject *machinery_module = PyImport_ImportModule("importlib.machinery");
        CHECK_OBJECT(machinery_module);

        result = PyObject_GetAttrString(machinery_module, "EXTENSION_SUFFIXES");
        Py_DECREF(machinery_module);
#endif
    }

    CHECK_OBJECT(result);
    return result;
}

static PyObject *installed_extension_modules = NULL;

static bool isExtensionModulePackageFilename(filename_char_t const *filename) {
#if defined(_WIN32)
    wchar_t const *basename = filename;

    for (wchar_t const *p = filename; *p != 0; p++) {
        if (*p == L'\\' || *p == L'/') {
            basename = p + 1;
        }
    }

    return wcsncmp(basename, L"__init__.", 9) == 0;
#else
    char const *last_sep = strrchr(filename, '/');
    char const *basename = last_sep != NULL ? last_sep + 1 : filename;

    return strncmp(basename, "__init__.", 9) == 0;
#endif
}

#if PYTHON_VERSION >= 0x300
static bool isExtensionModulePackageFilenameObject(PyThreadState *tstate, PyObject *filename_obj) {
    CHECK_OBJECT(filename_obj);
    assert(Nuitka_String_Check(filename_obj));

#if defined(_WIN32)
    wchar_t *filename_wstr = Nuitka_Unicode_AsWideCharString(tstate, filename_obj, NULL);

    if (unlikely(filename_wstr == NULL)) {
        CLEAR_ERROR_OCCURRED(tstate);
        return false;
    }

    bool result = isExtensionModulePackageFilename(filename_wstr);
    NuitkaMem_Free(filename_wstr);
    return result;
#else
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    char const *filename_cstr = Nuitka_String_AsString(filename_obj);

    if (unlikely(filename_cstr == NULL)) {
        return false;
    }

    return isExtensionModulePackageFilename(filename_cstr);
#endif
}
#endif

static void registerInstalledExtensionModule(PyThreadState *tstate, PyObject *module_name, PyObject *directory,
                                             PyObject *candidate) {
    PyObject *fullpath = JOIN_PATH2(directory, candidate);

    if (installed_extension_modules == NULL) {
        installed_extension_modules = MAKE_DICT_EMPTY(tstate);
    }

// Normalize to unicode on Python 2 Windows so callIntoInstalledExtensionModule can expect PyUnicode_CheckExact.
#if PYTHON_VERSION < 0x300 && defined(_WIN32)
    PyObject *tmp = Nuitka_PyUnicode_FromObject(fullpath);
    Py_DECREF(fullpath);
    fullpath = tmp;
#endif

    DICT_SET_ITEM_INFALLIBLE(tstate, installed_extension_modules, module_name, fullpath);
    Py_DECREF(fullpath);
}

static PyObject *getScanFilenameString(PyObject *filename) {
    if (Nuitka_String_CheckExact(filename)) {
        Py_INCREF(filename);
        return filename;
    }

#if PYTHON_VERSION < 0x300
    if (PyUnicode_CheckExact(filename)) {
        Py_ssize_t len = PyUnicode_GET_SIZE(filename);
        Py_UNICODE const *data = PyUnicode_AS_UNICODE(filename);

        for (Py_ssize_t i = 0; i < len; i += 1) {
            if (data[i] > 0x7f) {
                return NULL;
            }
        }

        PyObject *ascii = Nuitka_String_FromStringAndSize(NULL, len);
        assert(ascii != NULL);

        char *dest = PyString_AS_STRING(ascii);

        for (Py_ssize_t i = 0; i < len; i += 1) {
            dest[i] = (char)data[i];
        }

        return ascii;
    }
#endif

    return NULL;
}

static bool matchExtensionCandidateBySuffix(PyThreadState *tstate, PyObject *module_name, PyObject *suffix_list,
                                            PyObject *candidates, size_t prefix_len) {
    Py_ssize_t candidates_size = PyList_GET_SIZE(candidates);

    if (candidates_size == 0) {
        return false;
    }

    for (Py_ssize_t s = 0; s < PyList_GET_SIZE(suffix_list); s += 1) {
        PyObject *suffix = PyList_GET_ITEM(suffix_list, s);
        char const *suffix_str = Nuitka_String_AsString(suffix);

        for (Py_ssize_t j = 0; j < candidates_size; j += 1) {
            PyObject *entry = PyList_GET_ITEM(candidates, j);
            PyObject *directory = PyTuple_GET_ITEM(entry, 0);
            PyObject *candidate = PyTuple_GET_ITEM(entry, 1);
            char const *candidate_str = Nuitka_String_AsString(candidate);

            if (strcmp(suffix_str, candidate_str + prefix_len) == 0) {
                registerInstalledExtensionModule(tstate, module_name, directory, candidate);
                return true;
            }
        }
    }

    return false;
}

static bool scanModuleInPackagePath(PyThreadState *tstate, PyObject *module_name, char const *parent_module_name) {
    PyObject *sys_modules = Nuitka_GetSysModules(tstate);

    PyObject *parent_module = DICT_GET_ITEM_STRING(tstate, sys_modules, parent_module_name);
    if (parent_module == NULL) {
        CLEAR_ERROR_OCCURRED(tstate);
        return false;
    }

    PyObject *parent_path = LOOKUP_ATTRIBUTE(tstate, parent_module, const_str_plain___path__);
    if (parent_path == NULL) {
        CLEAR_ERROR_OCCURRED(tstate);
        return false;
    }

    if (!PyList_Check(parent_path)) {
        Py_DECREF(parent_path);
        return false;
    }

    PyObject *package_candidates = MAKE_LIST_EMPTY(tstate, 0);
    PyObject *module_candidates = MAKE_LIST_EMPTY(tstate, 0);
    PyObject *suffix_list = getExtensionModuleSuffixesByPriority(tstate);

    char const *module_relative_name_str = Nuitka_String_AsString(module_name) + strlen(parent_module_name) + 1;
    size_t module_relative_name_len = strlen(module_relative_name_str);

    bool result = false;

    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(parent_path) && !result; i += 1) {
        PyObject *path_element = PyList_GET_ITEM(parent_path, i);

#if PYTHON_VERSION < 0x300
        if (!PyString_Check(path_element) && !PyUnicode_Check(path_element)) {
            continue;
        }
#else
        if (!Nuitka_String_Check(path_element)) {
            continue;
        }
#endif

        Py_INCREF(path_element);

        PyObject *filenames_list = OS_LISTDIR(tstate, path_element);

        if (filenames_list == NULL) {
            CLEAR_ERROR_OCCURRED(tstate);
            Py_DECREF(path_element);
            continue;
        }

        Py_ssize_t filenames_list_size = PyList_GET_SIZE(filenames_list);

        for (Py_ssize_t j = 0; j < filenames_list_size; j += 1) {
            PyObject *filename = PyList_GET_ITEM(filenames_list, j);
            PyObject *filename_obj = getScanFilenameString(filename);

            if (filename_obj != NULL) {
                char const *filename_str = Nuitka_String_AsString(filename_obj);

                if (unlikely(filename_str == NULL)) {
                    CLEAR_ERROR_OCCURRED(tstate);
                    Py_DECREF(filename_obj);
                    continue;
                }

                if (strncmp(filename_str, module_relative_name_str, module_relative_name_len) == 0 &&
                    filename_str[module_relative_name_len] == '.') {
                    LIST_APPEND1(module_candidates, MAKE_TUPLE2(tstate, path_element, filename_obj));
                } else if (strcmp(filename_str, module_relative_name_str) == 0) {
                    PyObject *sub_dir = JOIN_PATH2(path_element, filename_obj);
                    PyObject *sub_filenames_list = OS_LISTDIR(tstate, sub_dir);

                    if (sub_filenames_list == NULL) {
                        CLEAR_ERROR_OCCURRED(tstate);
                    } else {
                        Py_ssize_t sub_size = PyList_GET_SIZE(sub_filenames_list);

                        for (Py_ssize_t k = 0; k < sub_size; k += 1) {
                            PyObject *sub_filename = PyList_GET_ITEM(sub_filenames_list, k);
                            PyObject *sub_filename_obj = getScanFilenameString(sub_filename);

                            if (sub_filename_obj != NULL) {
                                char const *sub_filename_str = Nuitka_String_AsString(sub_filename_obj);

                                if (unlikely(sub_filename_str == NULL)) {
                                    CLEAR_ERROR_OCCURRED(tstate);
                                } else if (strncmp(sub_filename_str, "__init__.", 9) == 0) {
                                    LIST_APPEND1(package_candidates, MAKE_TUPLE2(tstate, sub_dir, sub_filename_obj));
                                }

                                Py_DECREF(sub_filename_obj);
                            }
                        }

                        Py_DECREF(sub_filenames_list);
                    }

                    Py_DECREF(sub_dir);
                }

                Py_DECREF(filename_obj);
            }
        }

        Py_DECREF(filenames_list);
        Py_DECREF(path_element);

        result = matchExtensionCandidateBySuffix(tstate, module_name, suffix_list, package_candidates, 8);

        if (!result) {
            result = matchExtensionCandidateBySuffix(tstate, module_name, suffix_list, module_candidates,
                                                     module_relative_name_len);
        }

        LIST_CLEAR(package_candidates);
        LIST_CLEAR(module_candidates);
    }

    Py_DECREF(parent_path);
    Py_DECREF(package_candidates);
    Py_DECREF(module_candidates);

    return result;
}

static PyObject *callIntoExtensionModule(PyThreadState *tstate, char const *full_name, const filename_char_t *filename,
                                         bool is_package, struct Nuitka_MetaPathBasedLoaderEntry const *entry);

static PyObject *callIntoInstalledExtensionModule(PyThreadState *tstate, PyObject *module_name,
                                                  PyObject *extension_module_filename) {
#if _WIN32
    // We can rely on unicode object to be there in case of Windows, to have an easier time to
    // create the string needed.
    assert(PyUnicode_CheckExact(extension_module_filename));

    wchar_t *extension_module_filename_str = Nuitka_Unicode_AsWideCharString(tstate, extension_module_filename, NULL);

    if (unlikely(extension_module_filename_str == NULL)) {
        return NULL;
    }
#else
    char const *extension_module_filename_str = Nuitka_String_AsString(extension_module_filename);
#endif

    bool is_package = isExtensionModulePackageFilename(extension_module_filename_str);
    PyObject *result = callIntoExtensionModule(tstate, Nuitka_String_AsString(module_name),
                                               extension_module_filename_str, is_package, NULL);

#if _WIN32
    NuitkaMem_Free(extension_module_filename_str);
#endif

    return result;
}

#endif

static char const *getEntryModeString(struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    char const *mode = "compiled";

    if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
        mode = "extension";
    } else if ((entry->flags & NUITKA_BYTECODE_FLAG) != 0) {
        mode = "bytecode";
    }

    return mode;
}

static char *_kw_list_find_module[] = {(char *)"fullname", (char *)"unused", NULL};

static PyObject *_nuitka_loader_find_module(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;
    PyObject *unused;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O|O:find_module", (char **)_kw_list_find_module, &module_name,
                                          &unused);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    char const *name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(name == NULL)) {
        return NULL;
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # considering responsibility (find_module)\n", name);
    }

    struct Nuitka_MetaPathBasedLoaderEntry *entry = findEntry(name, false);

    if (entry) {
        if (isVerbose()) {
            PySys_WriteStderr("import %s # claimed responsibility (%s)\n", name, getEntryModeString(entry));
        }

        return Nuitka_Loader_New(entry);
    }

    if (hasFrozenModule(name)) {
        if (isVerbose()) {
            PySys_WriteStderr("import %s # claimed responsibility (frozen)\n", name);
        }

        return Nuitka_Loader_New(NULL);
    }

#if !_NUITKA_STANDALONE_MODE
    entry = findContainingPackageEntry(name);

    if (entry != NULL) {
        char entry_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryName(entry, entry_name_buffer, sizeof(entry_name_buffer));

        bool result = scanModuleInPackagePath(tstate, module_name, entry_name_buffer);

        if (result) {
            return Nuitka_Loader_New(NULL);
        }
    }
#endif

    if (isVerbose()) {
        PySys_WriteStderr("import %s # denied responsibility\n", name);
    }

    Py_INCREF_IMMORTAL(Py_None);
    return Py_None;
}

static char const *_kw_list_get_data[] = {"filename", NULL};

static PyObject *_nuitka_loader_get_data(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *filename;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:get_data", (char **)_kw_list_get_data, &filename);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    return GET_FILE_BYTES(tstate, filename);
}

static bool setModuleFileValue(PyThreadState *tstate, PyObject *module, filename_char_t const *filename) {
    CHECK_OBJECT(module);
    assert(filename != NULL);

    PyObject *new_file_value = Nuitka_String_FromFilename(filename);

    if (likely(PyModule_Check(module))) {
        PyObject *dict = PyModule_GetDict(module);
        DICT_SET_ITEM1_INFALLIBLE(tstate, dict, const_str_plain___file__, new_file_value);
        return true;
    }

    bool res = SET_ATTRIBUTE(tstate, module, const_str_plain___file__, new_file_value);
    Py_DECREF(new_file_value);

    if (unlikely(res == false)) {
        return CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate);
    }

    return true;
}

#if PYTHON_VERSION < 0x300
typedef void (*entrypoint_t)(void);
#else
typedef PyObject *(*entrypoint_t)(void);
#endif

#if !defined(_WIN32) && !defined(__wasi__)
// Shared libraries loading.
#include <dlfcn.h>
#endif

static bool _fillExtensionModuleDllEntryFunctionName(PyThreadState *tstate, char *buffer, size_t buffer_size,
                                                     char const *name, bool is_export_hook) {
    int written;

#if PYTHON_VERSION >= 0x350
    PyObject *name_obj = Nuitka_String_FromString(name);

    if (unlikely(name_obj == NULL)) {
        return false;
    }

    PyObject *name_ascii = UNICODE_ENCODE2(tstate, name_obj, const_str_plain_ascii);

    if (name_ascii == NULL) {
        DROP_ERROR_OCCURRED(tstate);

        PyObject *name_punycode = UNICODE_ENCODE2(tstate, name_obj, const_str_plain_punycode);
        Py_DECREF(name_obj);

        if (unlikely(name_punycode == NULL)) {
            if (HAS_ERROR_OCCURRED(tstate) == false) {
                RAISE_IMPORT_ERROR_FORMAT(tstate, "Cannot encode extension module name '%s'", name);
            }

            return false;
        }

        char const *punycode_str = Nuitka_Bytes_AsString(name_punycode);

        if (unlikely(punycode_str == NULL)) {
            Py_DECREF(name_punycode);
            return false;
        }

        if (is_export_hook) {
            written = snprintf(buffer, buffer_size, "PyModExportU_%s", punycode_str);
        } else {
            written = snprintf(buffer, buffer_size, "PyInitU_%s", punycode_str);
        }

        Py_DECREF(name_punycode);
    } else {
        Py_DECREF(name_ascii);
        Py_DECREF(name_obj);

        if (is_export_hook) {
            written = snprintf(buffer, buffer_size, "PyModExport_%s", name);
        } else {
            written = snprintf(buffer, buffer_size, "PyInit_%s", name);
        }
    }
#else
    NUITKA_UNREFERENCED_PARAMETER(is_export_hook);

    // Module export hooks do not exist before Python 3.15, and the "PyInit"
    // naming is used for all earlier versions.
    written = snprintf(buffer, buffer_size,
#if PYTHON_VERSION < 0x300
                       "init%s",
#else
                       "PyInit_%s",
#endif
                       name);
#endif

    if (unlikely(written < 0 || (size_t)written >= buffer_size)) {
        RAISE_IMPORT_ERROR_FORMAT(tstate, "Extension module name '%s' is too long", name);
        return false;
    }

    return true;
}

#if _NUITKA_STANDALONE_MODE
static filename_char_t *_makeModuleCFilenameValue(PyThreadState *tstate, filename_char_t *filename_buffer,
                                                  size_t filename_buffer_size, char const *module_name_cstr,
                                                  PyObject *module_name, bool is_package) {
#ifdef _WIN32
    NUITKA_UNREFERENCED_PARAMETER(module_name_cstr);
#if _NUITKA_DLL_MODE
    filename_char_t const *base_directory = getDllDirectory();
#else
    filename_char_t const *base_directory = getBinaryDirectoryWideChars(true);
#endif
    Py_ssize_t module_name_size;
    wchar_t *module_name_wstr = Nuitka_Unicode_AsWideCharString(tstate, module_name, &module_name_size);

    if (unlikely(module_name_wstr == NULL)) {
        return NULL;
    }

    size_t required_size = wcslen(base_directory) + 1 + (size_t)module_name_size + (is_package ? 9 : 0) +
                           strlen(_NUITKA_EXTENSION_MODULE_SUFFIX) + 1;
    filename_char_t *filename = filename_buffer;
    size_t filename_size = filename_buffer_size;

    if (unlikely(required_size > filename_buffer_size)) {
        filename = (filename_char_t *)NuitkaMem_Malloc(required_size * sizeof(filename_char_t));
        assert(filename != NULL);

        filename_size = required_size;
    }

    copyStringSafeW(filename, base_directory, filename_size);
    appendWCharSafeW(filename, FILENAME_SEP_CHAR, filename_size);
    appendModuleNameAsPathW(filename, module_name_wstr, module_name_size, filename_size);

    NuitkaMem_Free(module_name_wstr);

    if (is_package) {
        appendWCharSafeW(filename, FILENAME_SEP_CHAR, filename_size);
        appendStringSafeW(filename, "__init__", filename_size);
    }
    appendStringSafeW(filename, _NUITKA_EXTENSION_MODULE_SUFFIX, filename_size);

    return filename;
#else
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    NUITKA_UNREFERENCED_PARAMETER(module_name);
#if _NUITKA_DLL_MODE
    filename_char_t const *base_directory = getDllDirectory();
#else
    filename_char_t const *base_directory = getBinaryDirectoryHostEncoded(true);
#endif
    size_t required_size = strlen(base_directory) + 1 + strlen(module_name_cstr) + (is_package ? 9 : 0) +
                           strlen(_NUITKA_EXTENSION_MODULE_SUFFIX) + 1;
    filename_char_t *filename = filename_buffer;
    size_t filename_size = filename_buffer_size;

    if (unlikely(required_size > filename_buffer_size)) {
        filename = (filename_char_t *)NuitkaMem_Malloc(required_size);
        assert(filename != NULL);

        filename_size = required_size;
    }

    copyStringSafe(filename, base_directory, filename_size);
    appendCharSafe(filename, FILENAME_SEP_CHAR, filename_size);
    appendModuleNameAsPath(filename, module_name_cstr, filename_size);
    if (is_package) {
        appendCharSafe(filename, FILENAME_SEP_CHAR, filename_size);
        appendStringSafe(filename, "__init__", filename_size);
    }
    appendStringSafe(filename, _NUITKA_EXTENSION_MODULE_SUFFIX, filename_size);

    return filename;
#endif
}
#endif

#if PYTHON_VERSION >= 0x3c0 && defined(_NUITKA_USE_UNEXPOSED_API)
extern _Thread_local const char *pkgcontext;
#endif

#if PYTHON_VERSION < 0x3f0
static const char *NuitkaImport_SwapPackageContext(const char *new_context) {
// TODO: The locking APIs for 3.13 give errors here that are not explained
// yet.
#if PYTHON_VERSION >= 0x3c0
    // spell-checker: ignore pkgcontext
    struct _import_runtime_state *imports = Nuitka_PyRuntime__imports;
    const char *old_context = imports->pkgcontext;
    imports->pkgcontext = new_context;
// TODO: Peter: Potentially need to add a 3.15 API upstream for this
#if PYTHON_VERSION >= 0x3c0 && defined(_NUITKA_USE_UNEXPOSED_API) && PYTHON_VERSION < 0x3f0
    pkgcontext = new_context;
#endif
    return old_context;
#elif PYTHON_VERSION >= 0x370
    char const *old_context = _Py_PackageContext;
    _Py_PackageContext = (char *)new_context;
    return old_context;
#else
    char *old_context = _Py_PackageContext;
    _Py_PackageContext = (char *)new_context;
    return (char const *)old_context;
#endif
}
#endif

// Musl defines no symbol to identify itself, so non-glibc Linux is used to
// avoid this for the common case, and the actual error string decides at
// runtime.
#if defined(__linux__) && !defined(__GLIBC__) && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                  \
    !defined(_NUITKA_NO_DEPLOYMENT_STATIC_EXTENSION_LOADING)
static void raiseStaticExtensionModuleImportError(char const *full_name, char const *filename) {
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(
        PyExc_RuntimeError,
        "Cannot dynamically load extension module '%s' from '%s', because this is a statically linked binary. Static \
linking, e.g. with '-static', does not allow dynamic loading of extension modules. Disable this message with \
'--no-deployment-flag=static-extension-loading'.",
        full_name, filename);
}
#endif

static entrypoint_t _loadExtensionModuleInitAddress(PyThreadState *tstate, char const *full_name,
                                                    const filename_char_t *filename, bool *is_export_hook) {
    char const *dot = strrchr(full_name, '.');
    char const *name;

    if (dot == NULL) {
        name = full_name;
    } else {
        name = dot + 1;
    }

#if PYTHON_VERSION >= 0x3f0
    assert(is_export_hook != NULL);
    *is_export_hook = false;

    char export_function_name[NUITKA_LOADER_NAME_MAX_LEN + 32];
    if (unlikely(_fillExtensionModuleDllEntryFunctionName(tstate, export_function_name, sizeof(export_function_name),
                                                          name, true) == false)) {
        return NULL;
    }
#endif

    char entry_function_name[NUITKA_LOADER_NAME_MAX_LEN + 32];
    if (unlikely(_fillExtensionModuleDllEntryFunctionName(tstate, entry_function_name, sizeof(entry_function_name),
                                                          name, false) == false)) {
        return NULL;
    }

#ifdef _WIN32
    if (isVerbose()) {
        PySys_WriteStderr("import %s # LoadLibraryExW(\"%S\");\n", full_name, filename);
    }

#ifndef _NUITKA_EXPERIMENTAL_DEBUG_STANDALONE
    // Disable all but critical errors, prevents dialogs from showing.
    // spell-checker: ignore SEM_FAILCRITICALERRORS
    unsigned int old_mode = SetErrorMode(SEM_FAILCRITICALERRORS);
#endif

    HINSTANCE hDLL;
#if PYTHON_VERSION >= 0x380
    Py_BEGIN_ALLOW_THREADS;
    hDLL = LoadLibraryExW(filename, NULL,
    // LOAD_LIBRARY_SEARCH_APPLICATION_DIR searches the host executable's
    // directory rather than the loaded DLL's distribution directory.
#if !_NUITKA_DLL_MODE
                          LOAD_LIBRARY_SEARCH_APPLICATION_DIR |
#endif
                              LOAD_LIBRARY_SEARCH_SYSTEM32 | LOAD_LIBRARY_SEARCH_USER_DIRS |
                              LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR);
    Py_END_ALLOW_THREADS;
#else
    hDLL = LoadLibraryExW(filename, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
#endif

#ifndef _NUITKA_EXPERIMENTAL_DEBUG_STANDALONE
    SetErrorMode(old_mode);
#endif

    if (unlikely(hDLL == NULL)) {
        char buffer[1024];

        wchar_t error_message[1024];
        int size;

        unsigned int error_code = GetLastError();

        size = FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, NULL, error_code, 0,
                              error_message, (DWORD)(sizeof(error_message) / sizeof(wchar_t)), NULL);

        // Report either way even if failed to get error message.
        if (size == 0) {
            int ret = snprintf(buffer, sizeof(buffer), "LoadLibraryExW '%ls' failed with error code %u", filename,
                               error_code);

            assert(ret >= 0);
        } else {
            // Strip trailing newline.
            if (size >= 2 && error_message[size - 2] == L'\r' && error_message[size - 1] == L'\n') {
                size -= 2;
                error_message[size] = L'\0';
            }
            int ret = snprintf(buffer, sizeof(buffer), "LoadLibraryExW '%ls' failed: %ls", filename, error_message);
            assert(ret >= 0);
        }

        RAISE_IMPORT_ERROR_STR(tstate, buffer);
        return NULL;
    }

    // Avoid a cast between incompatible function types, which newer compilers
    // warn about.
    union {
        FARPROC as_proc;
        entrypoint_t as_function;
    } entrypoint_union;

#if PYTHON_VERSION >= 0x3f0
    entrypoint_union.as_proc = GetProcAddress(hDLL, export_function_name);

    if (entrypoint_union.as_function != NULL) {
        *is_export_hook = true;
    } else {
        entrypoint_union.as_proc = GetProcAddress(hDLL, entry_function_name);
    }
#else
    entrypoint_union.as_proc = GetProcAddress(hDLL, entry_function_name);
#endif

    entrypoint_t entrypoint = entrypoint_union.as_function;

    if (unlikely(entrypoint == NULL)) {
        FreeLibrary(hDLL);
    }
#else
    // This code would work for all versions, we are avoiding access to interpreter
    // structure internals of 3.8 or higher.
    // spell-checker: ignore dlopenflags,getdlopenflags

#ifdef __wasi__
    const char *error = "dynamic libraries are not implemented in wasi";
    RAISE_IMPORT_ERROR_STR(tstate, error);
    return NULL;
#else
    PyObject *dlopenflags_object = CALL_FUNCTION_NO_ARGS(tstate, Nuitka_SysGetObject("getdlopenflags"));

    if (unlikely(dlopenflags_object == NULL)) {
        return NULL;
    }

    int dlopenflags = PyInt_AsLong(dlopenflags_object);
    Py_DECREF(dlopenflags_object);

    if (unlikely(dlopenflags == -1 && HAS_ERROR_OCCURRED(tstate))) {
        return NULL;
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # dlopen(\"%s\", %x);\n", full_name, filename, dlopenflags);
    }

    void *handle = dlopen(filename, dlopenflags);

    if (unlikely(handle == NULL)) {
        const char *error = dlerror();

        if (unlikely(error == NULL)) {
            error = "unknown dlopen() error";
        }

#if defined(__linux__) && !defined(__GLIBC__) && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                  \
    !defined(_NUITKA_NO_DEPLOYMENT_STATIC_EXTENSION_LOADING)
        // Statically linked musl has a "dlopen" stub that always fails like
        // this, so explain the actual cause instead.
        if (strcmp(error, "Dynamic loading not supported") == 0) {
            raiseStaticExtensionModuleImportError(full_name, (char const *)filename);
            return NULL;
        }
#endif

        RAISE_IMPORT_ERROR_STR(tstate, error);
        return NULL;
    }

#if PYTHON_VERSION >= 0x3f0
    entrypoint_t entrypoint = (entrypoint_t)dlsym(handle, export_function_name);

    if (entrypoint != NULL) {
        *is_export_hook = true;
    } else {
        entrypoint = (entrypoint_t)dlsym(handle, entry_function_name);
    }
#else
    entrypoint_t entrypoint = (entrypoint_t)dlsym(handle, entry_function_name);
#endif

    if (unlikely(entrypoint == NULL)) {
        dlclose(handle);
    }
#endif
#endif

    if (unlikely(entrypoint == NULL) && !HAS_ERROR_OCCURRED(tstate)) {
#if PYTHON_VERSION >= 0x3f0
        RAISE_IMPORT_ERROR_FORMAT(tstate, "dynamic module '%s' does not define module export function (%s or %s)",
                                  full_name, export_function_name, entry_function_name);
#else
        RAISE_IMPORT_ERROR_FORMAT(tstate, "dynamic module '%s' does not define module export function (%s)", full_name,
                                  entry_function_name);
#endif
    }

    return entrypoint;
}

static PyObject *makeDirectoryFromFilename(filename_char_t const *filename) {
#if defined(_WIN32)
    wchar_t const *last_sep = NULL;

    for (wchar_t const *p = filename; *p != 0; p++) {
        if (*p == L'\\' || *p == L'/') {
            last_sep = p;
        }
    }

    if (last_sep == NULL) {
        if (filename[0] != 0 && filename[1] == L':') {
            return NuitkaUnicode_FromWideChar(filename, 2);
        }

        return NuitkaUnicode_FromWideChar(L".", 1);
    }

    Py_ssize_t dir_len = (Py_ssize_t)(last_sep - filename);
    Py_ssize_t root_len = 0;

    if (filename[0] != 0 && filename[1] == L':') {
        root_len = 3;
    } else if (filename[0] == L'\\' && filename[1] == L'\\' && filename[2] == L'?' && filename[3] == L'\\' &&
               filename[4] != 0 && filename[5] == L':') {
        root_len = 7;
    } else if (filename[0] == L'\\' || filename[0] == L'/') {
        root_len = 1;
    }

    while (dir_len > root_len && (filename[dir_len - 1] == L'\\' || filename[dir_len - 1] == L'/')) {
        dir_len -= 1;
    }

    // Preserve the trailing separator on drive and extended root paths (e.g. "C:\\foo.pyd").
    if (dir_len == 0 || (dir_len == 2 && filename[1] == L':') || (root_len == 7 && dir_len == 6)) {
        dir_len += 1;
    }

    return NuitkaUnicode_FromWideChar(filename, dir_len);
#else
    char const *last_sep = strrchr(filename, '/');

    if (last_sep == NULL) {
        return Nuitka_String_FromString(".");
    }

    Py_ssize_t dir_len = (Py_ssize_t)(last_sep - filename);

    while (dir_len > 1 && filename[dir_len - 1] == '/') {
        dir_len -= 1;
    }

    if (dir_len == 0) {
        dir_len = 1;
    }

    return Nuitka_String_FromStringAndSize(filename, dir_len);
#endif
}

#if PYTHON_VERSION >= 0x300
static PyObject *makeDirectoryFromFilenameObject(PyThreadState *tstate, PyObject *filename_obj) {
    CHECK_OBJECT(filename_obj);
    assert(Nuitka_String_Check(filename_obj));

#if defined(_WIN32)
    wchar_t *filename_wstr = Nuitka_Unicode_AsWideCharString(tstate, filename_obj, NULL);

    if (unlikely(filename_wstr == NULL)) {
        return NULL;
    }

    PyObject *result = makeDirectoryFromFilename(filename_wstr);
    NuitkaMem_Free(filename_wstr);
    return result;
#else
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    char const *filename_cstr = Nuitka_String_AsString(filename_obj);

    if (unlikely(filename_cstr == NULL)) {
        return NULL;
    }

    return makeDirectoryFromFilename(filename_cstr);
#endif
}
#endif

#if PYTHON_VERSION >= 0x350
// Python 3.15 comes with PyImport_CreateModuleFromInitfunc, which saves us
// from a lot of the hacks that we're doing in other versions. Most importantly,
// we don't need access to the package context (which isn't exported anywhere
// starting in 3.15).
static int _setExtensionModuleAttributes(PyThreadState *tstate, PyObject *module, PyObject *spec_value,
                                         PyObject *full_name_obj, const filename_char_t *filename, bool is_package,
                                         struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    if (unlikely(SET_ATTRIBUTE(tstate, module, const_str_plain___spec__, spec_value) == false)) {
        if (PyModule_Check(module) || CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
            return -1;
        }
    }

    if (unlikely(setModuleFileValue(tstate, module, filename) == false)) {
        return -1;
    }

    if (is_package) {
        PyObject *path_list = PyObject_GetAttrString(spec_value, "submodule_search_locations");

        if (unlikely(path_list == NULL)) {
            if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
                return -1;
            }
        }

        if (path_list == NULL || path_list == Py_None ||
            (PyList_CheckExact(path_list) && PyList_GET_SIZE(path_list) == 0)) {
            Py_XDECREF(path_list);

            PyObject *package_dir =
                entry != NULL ? getModuleDirectory(tstate, entry, full_name_obj) : makeDirectoryFromFilename(filename);

            if (unlikely(package_dir == NULL)) {
                return -1;
            }

            path_list = _makeDunderPathObject(tstate, package_dir);
            Py_DECREF(package_dir);

            if (unlikely(path_list == NULL)) {
                return -1;
            }

            if (unlikely(PyObject_SetAttrString(spec_value, "submodule_search_locations", path_list) == -1)) {
                Py_DECREF(path_list);
                return -1;
            }
        }

        PyObject *existing_path = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___path__);

        if (unlikely(existing_path == NULL)) {
            if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
                Py_DECREF(path_list);
                return -1;
            }
        }

        bool res = true;

        if (existing_path == NULL || existing_path == Py_None) {
            Py_XDECREF(existing_path);

            res = SET_ATTRIBUTE(tstate, module, const_str_plain___path__, path_list);

            if (unlikely(res == false)) {
                if (PyModule_Check(module) == false && CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
                    res = true;
                }
            }
        } else {
            Py_DECREF(existing_path);
        }

        Py_DECREF(path_list);

        if (unlikely(res == false)) {
            return -1;
        }
    }

    PyObject *package_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___package__);

    if (unlikely(package_name == NULL)) {
        if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
            return -1;
        }
    }

    if (package_name == NULL || package_name == Py_None) {
        bool had_package_attr = (package_name != NULL);
        Py_XDECREF(package_name);

        if (had_package_attr || PyModule_Check(module)) {
            PyObject *expected_package;

            if (is_package) {
                expected_package = full_name_obj;
                Py_INCREF(expected_package);
            } else {
                expected_package = Nuitka_MakeModulePackageName(entry, full_name_obj);

                if (unlikely(expected_package == NULL)) {
                    return -1;
                }
            }

            bool package_res = SET_ATTRIBUTE(tstate, module, const_str_plain___package__, expected_package);
            Py_DECREF(expected_package);

            if (unlikely(package_res == false)) {
                if (PyModule_Check(module) || CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
                    return -1;
                }
            }
        }
    } else {
        Py_DECREF(package_name);
    }

    return 0;
}
#endif

#if _NUITKA_EXTENSION_MODULE_PRESERVATION_HACK && PYTHON_VERSION < 0x3f0
struct Nuitka_ExtensionPreservationState {
    PyObject *base_name_obj;
    PyObject *prefix_name_obj;
    PyObject *preserved_basename_module;
    PyObject *preserved_sub_modules;
};

static void saveExtensionPreservationState(PyThreadState *tstate, char const *full_name,
                                           struct Nuitka_ExtensionPreservationState *state) {
    state->base_name_obj = NULL;
    state->prefix_name_obj = NULL;
    state->preserved_basename_module = NULL;
    state->preserved_sub_modules = NULL;

    char const *base_name = strrchr(full_name, '.');

    if (base_name == NULL) {
        return;
    }

    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    state->base_name_obj = Nuitka_String_FromString(base_name + 1);
    state->prefix_name_obj = Nuitka_String_FromStringAndSize(full_name, base_name - full_name + 1);

    if (unlikely(state->base_name_obj == NULL || state->prefix_name_obj == NULL)) {
        Py_XDECREF(state->base_name_obj);
        Py_XDECREF(state->prefix_name_obj);
        state->base_name_obj = NULL;
        state->prefix_name_obj = NULL;

        CLEAR_ERROR_OCCURRED(tstate);
        RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
        return;
    }

    state->preserved_basename_module = Nuitka_GetModule(tstate, state->base_name_obj);

    if (state->preserved_basename_module != NULL) {
        state->preserved_sub_modules = MAKE_DICT_EMPTY(tstate);

        PyObject *modules_dict = Nuitka_GetSysModules(tstate);

        if (PyDict_CheckExact(modules_dict)) {
            Py_ssize_t pos = 0;
            PyObject *key, *value;

            PyObject *base_name_prefix =
                BINARY_OPERATION_ADD_OBJECT_UNICODE_UNICODE(state->base_name_obj, const_str_dot);
#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
            PRINT_STRING("Scanning for sub-modules needing protection:");
            PRINT_ITEM_LINE(base_name_prefix);
#endif
            while (Nuitka_DictNext(modules_dict, &pos, &key, &value)) {
                if (!Nuitka_String_CheckExact(key)) {
                    continue;
                }

                // TODO: Should have nuitka_bool return values for these as well maybe.
                PyObject *starts_with_result = UNICODE_STARTSWITH2(tstate, key, base_name_prefix);

                if (unlikely(starts_with_result == NULL)) {
                    CLEAR_ERROR_OCCURRED(tstate);
                    continue;
                }

                if (CHECK_IF_TRUE(starts_with_result) == 1) {
                    DICT_SET_ITEM_INFALLIBLE(tstate, state->preserved_sub_modules, key, value);
                }

                Py_DECREF(starts_with_result);
            }

            Py_DECREF(base_name_prefix);
        }

#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
        PRINT_ITEM_LINE(state->preserved_sub_modules);
#endif
    }

    CLEAR_ERROR_OCCURRED(tstate);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
}

static void finishExtensionPreservationState(PyThreadState *tstate, NUITKA_MAY_BE_UNUSED char const *full_name,
                                             struct Nuitka_ExtensionPreservationState *state,
                                             bool relocate_new_submodules) {
    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    if (state->preserved_basename_module != NULL) {
#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
        PRINT_STRING("Module Preservation: Handling preservation for extension module ");
        PRINT_STRING(full_name);
        PRINT_NEW_LINE();
        PRINT_STRING("Module Preservation: Restoring preserved module ");
        PRINT_ITEM(state->base_name_obj);

        PyObject *current = Nuitka_GetModule(tstate, state->base_name_obj);
        if (current == state->preserved_basename_module) {
            PRINT_STRING(" (unchanged, identical object)");
        } else if (current != NULL) {
            PRINT_STRING(" (overwriting current value ");
            PRINT_ITEM(current);
            PRINT_STRING(")");
        }
        Py_XDECREF(current);
        PRINT_STRING(" with preserved value ");
        PRINT_ITEM_LINE(state->preserved_basename_module);
#endif
        Nuitka_SetModule(tstate, state->base_name_obj, state->preserved_basename_module);
        Py_DECREF(state->preserved_basename_module);
        state->preserved_basename_module = NULL;
    }

    if (state->base_name_obj != NULL) {
        if (relocate_new_submodules) {
            PyObject *need_correction = MAKE_LIST_EMPTY(tstate, 0);

            {
                PyObject *modules_dict = Nuitka_GetSysModules(tstate);

                if (PyDict_CheckExact(modules_dict)) {
                    Py_ssize_t pos = 0;
                    PyObject *key, *value;

                    PyObject *base_name_prefix =
                        BINARY_OPERATION_ADD_OBJECT_UNICODE_UNICODE(state->base_name_obj, const_str_dot);
#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
                    PRINT_STRING("Module Preservation: Scanning for modules needing correction (renaming) under '");
                    PRINT_ITEM(base_name_prefix);
                    PRINT_STRING("'\n");
#endif
                    while (Nuitka_DictNext(modules_dict, &pos, &key, &value)) {
                        if (!Nuitka_String_CheckExact(key)) {
                            continue;
                        }

                        // TODO: Should have nuitka_bool return values for these as well maybe.
                        PyObject *starts_with_result = UNICODE_STARTSWITH2(tstate, key, base_name_prefix);

                        if (unlikely(starts_with_result == NULL)) {
                            CLEAR_ERROR_OCCURRED(tstate);
                            continue;
                        }

                        if (CHECK_IF_TRUE(starts_with_result) == 1) {
                            LIST_APPEND0(need_correction, key);
                        }

                        Py_DECREF(starts_with_result);
                    }

                    Py_DECREF(base_name_prefix);
                }
            }

#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
            PRINT_STRING("Module Preservation: The following modules need correction: ");
            PRINT_ITEM_LINE(need_correction);
#endif

            Py_ssize_t n = PyList_GET_SIZE(need_correction);

            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *module_to_correct_name = PyList_GET_ITEM(need_correction, i);

                PyObject *correct_module_name =
                    BINARY_OPERATION_ADD_OBJECT_UNICODE_UNICODE(state->prefix_name_obj, module_to_correct_name);

                PyObject *module_to_correct = Nuitka_GetModule(tstate, module_to_correct_name);

                if (module_to_correct != NULL) {
#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
                    PRINT_STRING("Module Preservation: Relocating (moving) ");
                    PRINT_ITEM(module_to_correct_name);
                    PRINT_STRING(" to ");
                    PRINT_ITEM(correct_module_name);
                    PRINT_STRING(" (Module object: ");
                    PRINT_ITEM(module_to_correct);
                    PRINT_STRING(")\n");
#endif
                    Nuitka_SetModule(tstate, correct_module_name, module_to_correct);
                    Nuitka_DelModule(tstate, module_to_correct_name);
                    Py_DECREF(module_to_correct);
                }

                Py_DECREF(correct_module_name);
            }

            Py_DECREF(need_correction);
        }

        if (state->preserved_sub_modules != NULL) {
            Py_ssize_t pos = 0;
            PyObject *key, *value;

            while (Nuitka_DictNext(state->preserved_sub_modules, &pos, &key, &value)) {
#if _NUITKA_EXPERIMENTAL_DEBUG_EXTENSION_MODULE_PRESERVATION_HACK
                PRINT_STRING("Module Preservation: Restoring preserved submodule: ");
                PRINT_ITEM(key);

                PyObject *current = Nuitka_GetModule(tstate, key);
                if (current == value) {
                    PRINT_STRING(" (unchanged, identical object)\n");
                } else if (current != NULL) {
                    PRINT_STRING(" (changed from ");
                    PRINT_ITEM(current);
                    PRINT_STRING(")\n");
                } else {
                    PRINT_STRING(" (new)\n");
                }
                Py_XDECREF(current);
#endif
                Nuitka_SetModule(tstate, key, value);
            }

            Py_DECREF(state->preserved_sub_modules);
            state->preserved_sub_modules = NULL;
        }

        Py_DECREF(state->base_name_obj);
        Py_XDECREF(state->prefix_name_obj);
        state->base_name_obj = NULL;
        state->prefix_name_obj = NULL;
    }

    CLEAR_ERROR_OCCURRED(tstate);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
}
#endif

static PyObject *_callIntoExtensionModule(PyThreadState *tstate, char const *full_name, const filename_char_t *filename,
                                          bool is_package, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
#if PYTHON_VERSION >= 0x3f0
    // For single-phase modules, this will return the fully constructed module
    // object, and for multi-phase this returns the unexecuted module.
    bool is_export_hook = false;
    entrypoint_t entrypoint = _loadExtensionModuleInitAddress(tstate, full_name, filename, &is_export_hook);

    if (entrypoint == NULL) {
        return NULL;
    }

    PyObject *full_name_obj = Nuitka_String_FromString(full_name);
    PyObject *origin = Nuitka_String_FromFilename(filename);
    bool pgo_entered = false;

    PyObject *spec_value = createModuleSpec(tstate, full_name_obj, origin, is_package, entry);

    if (unlikely(spec_value == NULL)) {
        goto error;
    }

    PGO_onModuleEntered(full_name);
    pgo_entered = true;

    if (isVerbose()) {
        PySys_WriteStderr("import %s # calling entrypoint\n", full_name);
    }

    PyObject *module;

    if (is_export_hook) {
        // The module export hook returns a slots array rather than a module def
        // or module, and the module is created from these slots.
        PySlot *slots = (PySlot *)entrypoint();

        if (unlikely(slots == NULL)) {
            if (unlikely(!HAS_ERROR_OCCURRED(tstate))) {
                SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(
                    PyExc_SystemError, "module export hook for module '%s' failed without setting an exception",
                    full_name);
            }

            goto error;
        }

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(
                PyExc_SystemError, "module export hook for module '%s' raised unreported exception", full_name);

            goto error;
        }

        module = PyModule_FromSlotsAndSpec(slots, spec_value);
    } else {
        module = PyImport_CreateModuleFromInitfunc(spec_value, entrypoint);
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # return from entrypoint\n", full_name);
    }

    PGO_onModuleExit(full_name, module == NULL);
    pgo_entered = false;

    if (unlikely(module == NULL)) {
        if (unlikely(!HAS_ERROR_OCCURRED(tstate))) {
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_SystemError, "dynamic module '%s' not initialized properly",
                                                full_name);
        }

        goto error;
    }

    // The import machinery sets attributes like "__spec__" and "__file__" on
    // the module before executing it.
    if (_setExtensionModuleAttributes(tstate, module, spec_value, full_name_obj, filename, is_package, entry) != 0) {
        Py_DECREF(module);
        goto error;
    }

    Py_DECREF(spec_value);
    Py_DECREF(full_name_obj);
    Py_DECREF(origin);

    return module;

error:
    if (pgo_entered) {
        PGO_onModuleExit(full_name, true);
    }

    Py_XDECREF(spec_value);
    Py_XDECREF(full_name_obj);
    Py_XDECREF(origin);
    return NULL;

#else
    char const *dot = strrchr(full_name, '.');
    char const *package;

    if (dot == NULL) {
        package = NULL;
    } else {
        // The extension modules do expect it to be full name in context.
        package = (char *)full_name;
    }

    entrypoint_t entrypoint = _loadExtensionModuleInitAddress(tstate, full_name, filename, NULL);

    if (entrypoint == NULL) {
        return NULL;
    }

    char const *old_context = NuitkaImport_SwapPackageContext(package);

#if _NUITKA_EXTENSION_MODULE_PRESERVATION_HACK
    struct Nuitka_ExtensionPreservationState preservation_state;
    saveExtensionPreservationState(tstate, full_name, &preservation_state);
#endif

    PGO_onModuleEntered(full_name);

    if (isVerbose()) {
        PySys_WriteStderr("import %s # calling entrypoint\n", full_name);
    }

#if PYTHON_VERSION < 0x350
    Nuitka_DelModuleString(tstate, full_name);
#endif

#if PYTHON_VERSION < 0x300
    (*entrypoint)();
#else
    PyObject *module = (*entrypoint)();
#endif

    if (isVerbose()) {
        PySys_WriteStderr("import %s # return from entrypoint\n", full_name);
    }

    NuitkaImport_SwapPackageContext(old_context);

#if PYTHON_VERSION < 0x300
    PyObject *module = Nuitka_GetModuleString(tstate, full_name);
#endif

    PGO_onModuleExit(full_name, module == NULL);

#if _NUITKA_EXTENSION_MODULE_PRESERVATION_HACK
    finishExtensionPreservationState(tstate, full_name, &preservation_state,
                                     module != NULL && Py_TYPE(module) != &PyModuleDef_Type);
#endif

    if (unlikely(module == NULL)) {
        if (unlikely(!HAS_ERROR_OCCURRED(tstate))) {
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_SystemError, "dynamic module '%s' not initialized properly",
                                                full_name);
        }

        return NULL;
    }

#if PYTHON_VERSION >= 0x300
#if PYTHON_VERSION >= 0x350
    PyModuleDef *def;

    if (Py_TYPE(module) == &PyModuleDef_Type) {
        if (isVerbose()) {
            PySys_WriteStderr("import %s # entrypoint returned module def\n", full_name);
        }

        def = (PyModuleDef *)module;

        PyObject *full_name_obj = Nuitka_String_FromString(full_name);

        PyObject *origin = Nuitka_String_FromFilename(filename);

        PyObject *spec_value = createModuleSpec(tstate, full_name_obj, origin, is_package, entry);

        if (unlikely(spec_value == NULL)) {
            Py_DECREF(full_name_obj);
            Py_DECREF(origin);
            return NULL;
        }

        module = PyModule_FromDefAndSpec(def, spec_value);

        if (unlikely(module == NULL)) {
            Py_DECREF(spec_value);
            Py_DECREF(full_name_obj);
            Py_DECREF(origin);

            if (unlikely(!HAS_ERROR_OCCURRED(tstate))) {
                SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_SystemError,
                                                    "dynamic module '%s' not initialized properly from def", full_name);
            }

            return NULL;
        }

        int res = _setExtensionModuleAttributes(tstate, module, spec_value, full_name_obj, filename, is_package, entry);
        Py_DECREF(spec_value);
        Py_DECREF(full_name_obj);
        Py_DECREF(origin);

        if (unlikely(res != 0)) {
            Py_DECREF(module);
            return NULL;
        }

        CHECK_OBJECT(module);

        return module;
    } else {
        if (isVerbose()) {
            PySys_WriteStderr("import %s # entrypoint returned module\n", full_name);
        }

        if (unlikely(!PyModule_Check(module))) {
            Py_DECREF(module);
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_SystemError,
                                                "initialization of %s did not return an extension module", full_name);
            return NULL;
        }

        def = PyModule_GetDef(module);

        if (unlikely(def == NULL)) {
            Py_DECREF(module);
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_SystemError,
                                                "initialization of %s did not return an extension module", full_name);
            return NULL;
        }

        def->m_base.m_init = entrypoint;

#if PYTHON_VERSION >= 0x3d0
        if (PyState_FindModule(def) == NULL) {
            if (unlikely(PyState_AddModule(module, def) == -1)) {
                Py_DECREF(module);
                return NULL;
            }
        }
#endif

        if (unlikely(setModuleFileValue(tstate, module, filename) == false)) {
            Py_DECREF(module);
            return NULL;
        }

        PyObject *full_name_obj = Nuitka_String_FromString(full_name);

        if (unlikely(full_name_obj == NULL)) {
            Py_DECREF(module);
            return NULL;
        }

        if (unlikely(SET_ATTRIBUTE(tstate, module, const_str_plain___name__, full_name_obj) == false)) {
            Py_DECREF(full_name_obj);
            Py_DECREF(module);
            return NULL;
        }

        PyObject *origin = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___file__);

        if (unlikely(origin == NULL)) {
            if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
                Py_DECREF(full_name_obj);
                Py_DECREF(module);
                return NULL;
            }
        }

        PyObject *spec_value = createModuleSpec(tstate, full_name_obj, origin, is_package, entry);
        Py_XDECREF(origin);

        if (unlikely(spec_value == NULL)) {
            Py_DECREF(full_name_obj);
            Py_DECREF(module);
            return NULL;
        }

        int attr_res =
            _setExtensionModuleAttributes(tstate, module, spec_value, full_name_obj, filename, is_package, entry);
        Py_DECREF(spec_value);
        Py_DECREF(full_name_obj);

        if (unlikely(attr_res != 0)) {
            Py_DECREF(module);
            return NULL;
        }
    }

    if (likely(def != NULL)) {
        def->m_base.m_init = entrypoint;
    }

#else
    PyModuleDef *def = PyModule_GetDef(module);

    if (unlikely(def == NULL)) {
        Py_DECREF(module);
        SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_SystemError,
                                            "initialization of %s did not return an extension module", full_name);

        return NULL;
    }

    def->m_base.m_init = entrypoint;
#endif
#endif

    // Set filename attribute if not already set, in some branches we don't
    // do it, esp. not for older Python.
    if (unlikely(setModuleFileValue(tstate, module, filename) == false)) {
        Py_DECREF(module);
        return NULL;
    }

#if PYTHON_VERSION < 0x350
    if (is_package) {
        PyObject *existing_path = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___path__);

        if (unlikely(existing_path == NULL)) {
            if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
                Py_DECREF(module);
                return NULL;
            }
        }

        if (existing_path == NULL || existing_path == Py_None) {
            Py_XDECREF(existing_path);

            PyObject *package_dir;

            if (entry != NULL) {
                PyObject *full_name_obj = Nuitka_String_FromString(full_name);
                package_dir = getModuleDirectory(tstate, entry, full_name_obj);
                Py_DECREF(full_name_obj);
            } else {
                package_dir = makeDirectoryFromFilename(filename);
            }

            if (unlikely(package_dir == NULL)) {
                Py_DECREF(module);
                return NULL;
            }

            PyObject *path_list = _makeDunderPathObject(tstate, package_dir);
            Py_DECREF(package_dir);

            if (unlikely(path_list == NULL)) {
                Py_DECREF(module);
                return NULL;
            }

            bool path_res = SET_ATTRIBUTE(tstate, module, const_str_plain___path__, path_list);
            Py_DECREF(path_list);

            if (unlikely(path_res == false)) {
                if (PyModule_Check(module) == false && CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
                    path_res = true;
                }
            }

            if (unlikely(path_res == false)) {
                Py_DECREF(module);
                return NULL;
            }
        } else {
            Py_DECREF(existing_path);
        }
    }
#endif

    // Call the standard import fix-ups for extension modules. Their interface
    // changed over releases.
#if PYTHON_VERSION < 0x300
    PyObject *res2 = _PyImport_FixupExtension((char *)full_name, (char *)filename);

    if (unlikely(res2 == NULL)) {
        Py_DECREF(module);
        return NULL;
    }
#else
    PyObject *full_name_obj = PyUnicode_FromString(full_name);
    CHECK_OBJECT(full_name_obj);
    PyObject *filename_obj = Nuitka_String_FromFilename(filename);

    CHECK_OBJECT(filename_obj);

#if PYTHON_VERSION < 0x3d0
    int res = _PyImport_FixupExtensionObject(module, full_name_obj, filename_obj
#if PYTHON_VERSION >= 0x370
                                             ,
                                             Nuitka_GetSysModules(tstate)
#endif
    );
#endif

#if PYTHON_VERSION >= 0x3d0
    Nuitka_SetModuleString(tstate, full_name, module);
#endif

    Py_DECREF(full_name_obj);
    Py_DECREF(filename_obj);

#if PYTHON_VERSION < 0x3d0
    if (unlikely(res == -1)) {
        Py_DECREF(module);
        return NULL;
    }
#endif
#endif

    return module;
#endif
}

static PyObject *callIntoExtensionModule(PyThreadState *tstate, char const *full_name, const filename_char_t *filename,
                                         bool is_package, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    bool is_internal = (entry != NULL && (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0);
    PyObject *full_name_obj = NULL;
    PyObject *previous_sys_module = NULL;

    if (unlikely(is_internal)) {
        full_name_obj = Nuitka_String_FromString(full_name);

        if (unlikely(full_name_obj == NULL)) {
            return NULL;
        }

        previous_sys_module = Nuitka_GetModule(tstate, full_name_obj);

        if (previous_sys_module != NULL) {
            Nuitka_DelModule(tstate, full_name_obj);
        }
    }

    PyObject *result = _callIntoExtensionModule(tstate, full_name, filename, is_package, entry);

    if (unlikely(is_internal)) {
        restoreSysModuleEntry(tstate, full_name_obj, result, previous_sys_module);
        Py_DECREF(full_name_obj);
    }

    return result;
}

void Nuitka_LoadTriggeredModule(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *trigger_entry) {
    if (trigger_entry == NULL) {
        return;
    }

    if (isVerbose()) {
        char trigger_display_name[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryDisplayName(trigger_entry, trigger_display_name, sizeof(trigger_display_name));

        PySys_WriteStderr("Loading %s\n", trigger_display_name);
    }

    PyObject *trigger_module = trigger_entry->m_import_module(tstate, trigger_entry, NULL);

    if (unlikely(trigger_module == NULL)) {
        char trigger_display_name[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryDisplayName(trigger_entry, trigger_display_name, sizeof(trigger_display_name));

        if ((trigger_entry->flags & NUITKA_ABORT_MODULE_FLAG) != 0) {
            printf("Critical error loading %s.\n", trigger_display_name);
            abort();
        } else {
            PyObject *trigger_display_name_str = Nuitka_String_FromString(trigger_display_name);
            Nuitka_WriteUnraisable(tstate, trigger_display_name_str);
            Py_DECREF(trigger_display_name_str);
        }
    } else {
        Py_DECREF(trigger_module);
    }
}

static void loadPostLoadCode(PyThreadState *tstate, PyObject *module_name, char const *name, PyObject *module,
                             struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    assert(entry != NULL);

    PyObject *parent_module = NULL;
    PyObject *bound_module = NULL;
    PyObject *base_name_obj = NULL;
    PyObject *parent_name_obj = NULL;
    bool bound_module_is_new = false;

    // Python's import machinery normally handles sys.modules placement and parent package binding
    // strictly after the loader finishes executing. However, post-load hooks execute before the
    // loader returns. We must temporarily emulate these bindings so that post-load code using
    // standard `import x` or `sys.modules["x"]` operates on the fully constructed target module.
    if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0) {
        if (Nuitka_HasModule(tstate, module_name) == false) {
            if (isVerbose()) {
                PySys_WriteStderr("Adding module '%s' to sys.modules temporarily for -postLoad.\n", name);
            }

            Nuitka_SetModule(tstate, module_name, module);
        }
    }

    char const *dot = strrchr(name, '.');

    if (dot != NULL) {
        if (entry->m_parent != NULL) {
            parent_module = Nuitka_ImportModuleEntryValue(tstate, entry->m_parent);
        } else {
            parent_name_obj = Nuitka_String_FromStringAndSize(name, dot - name);
            parent_module = Nuitka_GetModule(tstate, parent_name_obj);
        }

        DROP_ERROR_OCCURRED(tstate);

        if (parent_module != NULL) {
            base_name_obj = Nuitka_String_FromString(dot + 1);

            if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
                if (entry->m_get_module_value != NULL) {
                    bound_module = entry->m_get_module_value(tstate, entry, false);
                }
            } else {
                bound_module = Nuitka_GetModule(tstate, module_name);
                DROP_ERROR_OCCURRED(tstate);
            }

            if (bound_module == NULL) {
                bound_module = module;
            } else {
                bound_module_is_new = true;
            }

            if (isVerbose()) {
                PySys_WriteStderr("Binding submodule '%s' to parent module temporarily for -postLoad.\n", name);
            }

            if (unlikely(SET_ATTRIBUTE(tstate, parent_module, base_name_obj, bound_module) == false)) {
                CLEAR_ERROR_OCCURRED(tstate);
            }
        }
    }

    Nuitka_LoadTriggeredModule(tstate, entry->m_post_load);

    if (bound_module_is_new) {
        Py_DECREF(bound_module);
    }

    Py_XDECREF(parent_module);
    Py_XDECREF(parent_name_obj);
    Py_XDECREF(base_name_obj);
}

#if PYTHON_VERSION >= 0x350
static bool executeExtensionModule(PyObject *module) {
    if (unlikely(!PyModule_Check(module))) {
        return true;
    }

#if PYTHON_VERSION >= 0x3f0
    // CPython's _imp.exec_dynamic uses non-NULL module state to skip
    // re-executing multi-phase modules on reload and repeated exec_module().
    if (PyModule_GetState(module) != NULL) {
        return true;
    }

    int res = PyModule_Exec(module);
#else
    PyModuleDef *def = PyModule_GetDef(module);
    if (def == NULL || def->m_slots == NULL) {
        return true;
    }

    // CPython's _imp.exec_dynamic uses non-NULL module state to skip
    // re-executing multi-phase modules on reload and repeated exec_module().
    if (PyModule_GetState(module) != NULL) {
        return true;
    }

    int res = PyModule_ExecDef(module, def);
#endif

    if (unlikely(res == -1)) {
        return false;
    }

    return true;
}
#endif

#if PYTHON_VERSION >= 0x300
static void _fixupSpecAttribute(PyThreadState *tstate, PyObject *module) {
    PyObject *spec_value = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___spec__);

    if (spec_value == NULL) {
        CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate);
        return;
    }

    if (spec_value != Py_None) {
        if (HAS_ATTR_BOOL(tstate, spec_value, const_str_plain__initializing)) {
            SET_ATTRIBUTE(tstate, spec_value, const_str_plain__initializing, Py_False);
        }
    }

    Py_DECREF(spec_value);
}
#endif

static char **_bytecode_data = NULL;

#if PYTHON_VERSION >= 0x350
static PyCodeObject *getBytecodeCodeObject(PyThreadState *tstate, PyObject *module_name,
                                           struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    assert((entry->flags & NUITKA_BYTECODE_FLAG) != 0);
    assert(isLoaderEntryForNormalImport(entry));
    assert(_bytecode_data != NULL);

    PyCodeObject *code_object =
        (PyCodeObject *)PyMarshal_ReadObjectFromString(_bytecode_data[entry->bytecode_index], entry->bytecode_size);

    if (unlikely(code_object == NULL)) {
        return NULL;
    }

#if _NUITKA_STANDALONE_MODE
    PyObject *module_path = getModuleFileValue(tstate, entry, module_name);
    if (unlikely(module_path == NULL)) {
        Py_DECREF(code_object);
        return NULL;
    }
    patchCodeObjectPaths(code_object, module_path);
    Py_DECREF(module_path);
#else
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    NUITKA_UNREFERENCED_PARAMETER(module_name);
#endif

    return code_object;
}

static bool execBytecodeIntoModule(PyThreadState *tstate, PyObject *module, PyCodeObject *code_object) {
    PyObject *module_dict = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___dict__);
    if (unlikely(module_dict == NULL)) {
        return false;
    }

    if (unlikely(!PyDict_Check(module_dict))) {
        Py_DECREF(module_dict);
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "module.__dict__ must be a dict");
        return false;
    }

    int has_builtins = PyDict_Contains(module_dict, const_str_plain___builtins__);
    if (unlikely(has_builtins < 0)) {
        Py_DECREF(module_dict);
        return false;
    }

    if (has_builtins == 0) {
        if (unlikely(PyDict_SetItem(module_dict, const_str_plain___builtins__, (PyObject *)dict_builtin) < 0)) {
            Py_DECREF(module_dict);
            return false;
        }
    }

    PyObject *result = PyEval_EvalCode((PyObject *)code_object, module_dict, module_dict);
    Py_DECREF(module_dict);
    if (unlikely(result == NULL)) {
        return false;
    }

    Py_DECREF(result);
    return true;
}
#endif

#if _NUITKA_STANDALONE_MODE && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                                    \
    !defined(_NUITKA_NO_DEPLOYMENT_EXCLUDED_MODULE_USAGE)
static void raiseExcludedModuleImportError(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    char display_name[NUITKA_LOADER_NAME_MAX_LEN];
    Nuitka_LoaderEntryDisplayName(entry, display_name, sizeof(display_name));

    RAISE_IMPORT_ERROR_FORMAT(tstate,
                              "Module '%s' was actively excluded from Nuitka compilation. Disable with "
                              "'--no-deployment-flag=excluded-module-usage': %s",
                              display_name, (char const *)entry->python_init_func);
}
#endif

static PyObject *loadModule(PyThreadState *tstate, PyObject *module, PyObject *module_name,
                            struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
#if _NUITKA_STANDALONE_MODE && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                                    \
    !defined(_NUITKA_NO_DEPLOYMENT_EXCLUDED_MODULE_USAGE)
    if ((entry->flags & NUITKA_EXCLUDED_MODULE_FLAG) != 0) {
        raiseExcludedModuleImportError(tstate, entry);
        return NULL;
    }
#endif

#if _NUITKA_STANDALONE_MODE
    if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
        bool is_package = (entry->flags & NUITKA_PACKAGE_FLAG) != 0;
        char const *module_name_cstr = Nuitka_String_AsString(module_name);

        if (unlikely(module_name_cstr == NULL)) {
            return NULL;
        }

        filename_char_t filename_buffer[MAXPATHLEN + 1];
        filename_char_t *filename =
            _makeModuleCFilenameValue(tstate, filename_buffer, sizeof(filename_buffer) / sizeof(filename_char_t),
                                      module_name_cstr, module_name, is_package);

        if (unlikely(filename == NULL)) {
            return NULL;
        }

        PyObject *extension_module = callIntoExtensionModule(tstate, module_name_cstr, filename, is_package, entry);

        if (unlikely(filename != filename_buffer)) {
            NuitkaMem_Free(filename);
        }

        if (unlikely(extension_module == NULL)) {
            return NULL;
        }

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            restoreSysModuleEntry(tstate, module_name, extension_module, NULL);
            Py_DECREF(extension_module);
            return NULL;
        }

        if (isVerbose()) {
            char display_name[NUITKA_LOADER_NAME_MAX_LEN];
            Nuitka_LoaderEntryDisplayName(entry, display_name, sizeof(display_name));

            PySys_WriteStderr("Loaded %s\n", display_name);
        }

        return extension_module;
    } else
#endif
        if ((entry->flags & NUITKA_BYTECODE_FLAG) != 0) {
        // TODO: Do not use marshal, but our own stuff, once we
        // can do code objects too.

        PyCodeObject *code_object =
            (PyCodeObject *)PyMarshal_ReadObjectFromString(_bytecode_data[entry->bytecode_index], entry->bytecode_size);

        // TODO: Probably a bit harsh reaction.
        if (unlikely(code_object == NULL)) {
            PyErr_Print();
            abort();
        }

        PyObject *result = loadModuleFromCodeObject(tstate, module, module_name, code_object, entry);
        Py_DECREF(code_object);

        return result;
    } else {
        assert((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) == 0);
        assert(entry->python_init_func);

        if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0)) {
            Nuitka_SetModule(tstate, module_name, module);
        }

        PyObject *result = entry->python_init_func(tstate, module);
        CHECK_OBJECT_X(result);

#if PYTHON_VERSION >= 0x300
        if (likely(result != NULL)) {
            _fixupSpecAttribute(tstate, result);
        }
#endif

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            Py_XDECREF(result);
            return NULL;
        }

        if (isVerbose()) {
            char display_name[NUITKA_LOADER_NAME_MAX_LEN];
            Nuitka_LoaderEntryDisplayName(entry, display_name, sizeof(display_name));

            PySys_WriteStderr("Loaded %s\n", display_name);
        }

        if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
            if (result != NULL) {
                return result;
            }

            Py_INCREF(module);
            return module;
        }

        Py_XDECREF(result);
        PyObject *registered_module = Nuitka_GetModule(tstate, module_name);

        if (unlikely(registered_module == NULL)) {
            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }

            if (unlikely((entry->flags & NUITKA_MAIN_MODULE_FLAG) != 0)) {
                Py_INCREF(module);
                return module;
            }

            raiseMissingLoadedModuleError(tstate, module_name, Nuitka_String_AsString(module_name));
            return NULL;
        }

        return registered_module;
    }
}

#if !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_PERFECT_SUPPORT)
// Replace the exception of a failed load of a module with intended perfect
// support with a runtime error asking for a Nuitka issue.
static void raisePerfectSupportError(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                     char const *name) {
    if ((entry->flags & NUITKA_PERFECT_SUPPORTED_FLAG) == 0) {
        return;
    }

    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    PyObject *exception_arg = PyUnicode_FromFormat("\
Nuitka: import of module '%s' failed unexpectedly despite intended \
perfect support, please raise a Nuitka issue and compile with an \
older version of the module in the meantime",
                                                   name);

    raiseReplacementRuntimeError(tstate, &saved_exception, exception_arg);
}
#endif

static PyObject *_EXECUTE_EMBEDDED_MODULE_ENTRY(PyThreadState *tstate,
                                                struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *module,
                                                PyObject *module_name, char const *name) {
    // In case of extension modules, that is fine to be NULL.
    CHECK_OBJECT_X(module);
    CHECK_OBJECT(module_name);

    bool frozen_import = entry == NULL && hasFrozenModule(name);

    if (entry != NULL || frozen_import) {
        // Execute the "preLoad" code produced for the module potentially. This
        // is from plugins typically, that want to modify things for the
        // module before loading, to e.g. set a plug-in path, or do some monkey
        // patching in order to make things compatible.
        Nuitka_LoadTriggeredModule(tstate, entry != NULL ? entry->m_pre_load : NULL);
    }

    PyObject *result = NULL;

    if (entry != NULL) {
#ifdef _NUITKA_EXPERIMENTAL_FORCE_GC_COLLECT_ON_IMPORT
        PyGC_Collect();
#endif

        result = loadModule(tstate, module, module_name, entry);

#if !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_PERFECT_SUPPORT)
        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            raisePerfectSupportError(tstate, entry, name);
        }
#endif

#ifdef _NUITKA_EXPERIMENTAL_FORCE_GC_COLLECT_ON_IMPORT
        PyGC_Collect();
#endif

        if (unlikely(result == NULL)) {
            return NULL;
        }
    }

    if (frozen_import) {
        PGO_onModuleEntered(name);
        int res = PyImport_ImportFrozenModule((char *)name);
        PGO_onModuleExit(name, res == -1);

        if (unlikely(res == -1)) {
            return NULL;
        }

        if (res == 1) {
            result = Nuitka_GetModule(tstate, module_name);
        }
    }

    if (result != NULL) {
        bool delay_post_load = entry != NULL && (entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0 && module == NULL;

#if PYTHON_VERSION >= 0x350
        if (delay_post_load == false && entry != NULL && (entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0 &&
            module != NULL) {
            bool inserted_sys_module = false;

            if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0 && Nuitka_HasModule(tstate, module_name) == false) {
                Nuitka_SetModule(tstate, module_name, result);
                inserted_sys_module = true;
            }

            if (unlikely(executeExtensionModule(result) == false)) {
                if (inserted_sys_module) {
                    restoreSysModuleEntry(tstate, module_name, result, NULL);
                }

                Py_DECREF(result);
                return NULL;
            }
        }
#endif

        if (delay_post_load == false) {
            if (entry != NULL) {
                loadPostLoadCode(tstate, module_name, name, result, entry);
            }
        }

        return result;
    }

    Py_INCREF_IMMORTAL(Py_None);
    return Py_None;
}

#if PYTHON_VERSION >= 0x300
// The module lock function of the import machinery, cached across loads.
static PyObject *getModuleLockFunction(void) {
    static PyObject *module_lock_function = NULL;

    if (module_lock_function == NULL) {
        PyObject *bootstrap_module = getImportLibBootstrapModule();
        CHECK_OBJECT(bootstrap_module);

        module_lock_function = PyObject_GetAttrString(bootstrap_module, "_get_module_lock");
        CHECK_OBJECT(module_lock_function);
    }

    return module_lock_function;
}
#endif

// Acquire the module lock that the import machinery uses for a module name.
// Returns a token to release it with, or NULL on error, or when there is no
// lock object (Python2 uses the recursive global import lock instead).
//
// The main module is executed like a script rather than imported, and holding
// the lock while it runs must be avoided, as the global import lock of Python2
// would otherwise stop threads from importing any module for the whole program
// run.
static PyObject *acquireModuleLock(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                   PyObject *module_name) {
    if (unlikely(entry != NULL && (entry->flags & NUITKA_MAIN_MODULE_FLAG) != 0)) {
        return NULL;
    }

#if PYTHON_VERSION < 0x300
    _PyImport_AcquireLock();

    return NULL;
#else
    PyObject *module_lock = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, getModuleLockFunction(), module_name);

    if (likely(module_lock != NULL)) {
        PyObject *acquire_result = CALL_METHOD_NO_ARGS(tstate, module_lock, const_str_plain_acquire);

        if (unlikely(acquire_result == NULL)) {
            Py_DECREF(module_lock);
            return NULL;
        }

        Py_DECREF(acquire_result);
    }

    return module_lock;
#endif
}

static void releaseModuleLock(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                              PyObject *module_lock) {
    if (unlikely(entry != NULL && (entry->flags & NUITKA_MAIN_MODULE_FLAG) != 0)) {
        return;
    }

#if PYTHON_VERSION < 0x300
    _PyImport_ReleaseLock();
#else
    if (module_lock != NULL) {
        struct Nuitka_ExceptionPreservationItem saved_exception_state;
        FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception_state);

        PyObject *release_result = CALL_METHOD_NO_ARGS(tstate, module_lock, const_str_plain_release);

        if (unlikely(release_result == NULL)) {
            CLEAR_ERROR_OCCURRED(tstate);
        } else {
            Py_DECREF(release_result);
        }

        RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception_state);

        Py_DECREF(module_lock);
    }
#endif
}

// Acquire the module load lock and check if the module was loaded in the
// meantime, or already exists in "sys.modules" to be adopted. Returns true
// when the caller has to load the module, then *module_lock_out holds the
// lock to release after the load. Returns false when *result_out holds the
// already loaded or adopted module (new reference), or NULL with an
// exception set.
static bool acquireModuleStateLock(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                   PyObject *module_name, PyObject **module_state, PyThreadState **owner_state,
                                   PyObject **value_state, bool adopt, PyObject **module_lock_out,
                                   PyObject **result_out) {
    PyObject *module_lock = acquireModuleLock(tstate, entry, module_name);

    if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
        *result_out = NULL;
        return false;
    }

    // Re-check under the lock, another thread may have loaded it in the
    // meantime, or a load may have failed and removed it again.
    if (*module_state != NULL) {
        PyObject *loaded_module = entry->m_get_module_value(tstate, entry, true);
        releaseModuleLock(tstate, entry, module_lock);

        if (unlikely(loaded_module == Py_None)) {
            Py_DECREF(loaded_module);
            raiseHaltedModuleImportError(tstate, module_name);
            *result_out = NULL;
            return false;
        }

        *result_out = loaded_module;
        return false;
    }

    if (adopt) {
        // Modules loaded before this load state existed, e.g. by the
        // interpreter itself at startup, are adopted, so that they are not
        // created a second time and lose attributes set on them since.
        PyObject *existing_module = Nuitka_GetModule(tstate, module_name);

        if (existing_module != NULL) {
            if (unlikely(existing_module == Py_None)) {
                Py_DECREF(existing_module);
                releaseModuleLock(tstate, entry, module_lock);
                raiseHaltedModuleImportError(tstate, module_name);
                *result_out = NULL;
                return false;
            }

            assert(*owner_state == NULL || *owner_state == tstate);

            SET_MODULE_STATE(module_state, existing_module);

            if (*owner_state == NULL) {
                SET_MODULE_VALUE_STATE(value_state, existing_module);
            }

            releaseModuleLock(tstate, entry, module_lock);

            *result_out = existing_module;
            return false;
        }

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            releaseModuleLock(tstate, entry, module_lock);
            *result_out = NULL;
            return false;
        }
    }

    *module_lock_out = module_lock;
    return true;
}

// Load the parent packages of an entry through their entries.
static bool loadParentEntryModules(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    struct Nuitka_MetaPathBasedLoaderEntry const *parent_entry = entry->m_parent;

    if (parent_entry != NULL && parent_entry->m_import_module != NULL) {
        if (unlikely(loadParentEntryModules(tstate, parent_entry) == false)) {
            return false;
        }

        PyObject *parent_module = Nuitka_ImportModuleEntryValue(tstate, parent_entry);

        if (unlikely(parent_module == NULL)) {
            return false;
        }

        Py_DECREF(parent_module);
    }

    return true;
}

// Import a module with explicit load state slots. The slots are three valued:
// both NULL for unloaded, a module with an owner thread state while loading,
// and a module with no owner when loaded. A NULL module means to create and
// run the module, a provided module (from importlib's "exec_module") is run
// and tracked.
PyObject *IMPORT_EMBEDDED_MODULE_STATE(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                       PyObject **module_state, PyThreadState **owner_state, PyObject **value_state,
                                       PyObject *module) {
    assert(entry != NULL);
    assert(module_state != NULL);
    assert(owner_state != NULL);

    if (module == NULL) {
        // Fast path for an already loaded or currently loading module. The
        // state alone decides this.
        if (*module_state == NULL) {
            PyObject *result = entry->m_get_module_value(tstate, entry, false);

            if (result != NULL) {
                if (unlikely(result == Py_None)) {
                    Py_DECREF(result);
                    raiseHaltedModuleEntryImportError(tstate, entry);
                    return NULL;
                }

                return result;
            }
        }

        if (*module_state != NULL && (*owner_state == NULL || *owner_state == tstate)) {
            PyObject *result = entry->m_get_module_value(tstate, entry, true);

            if (unlikely(result == Py_None)) {
                Py_DECREF(result);
                raiseHaltedModuleEntryImportError(tstate, entry);
                return NULL;
            }

            return result;
        }

        // Parents have to run first, and doing so may import this module in a
        // cyclic way, so the state is checked again afterwards.
        if (unlikely(loadParentEntryModules(tstate, entry) == false)) {
            return NULL;
        }

        if (*module_state == NULL) {
            PyObject *result = entry->m_get_module_value(tstate, entry, false);

            if (result != NULL) {
                if (unlikely(result == Py_None)) {
                    Py_DECREF(result);
                    raiseHaltedModuleEntryImportError(tstate, entry);
                    return NULL;
                }

                return result;
            }
        }

        if (*module_state != NULL && (*owner_state == NULL || *owner_state == tstate)) {
            PyObject *result = entry->m_get_module_value(tstate, entry, true);

            if (unlikely(result == Py_None)) {
                Py_DECREF(result);
                raiseHaltedModuleEntryImportError(tstate, entry);
                return NULL;
            }

            return result;
        }

        char module_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];

        if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
            getInternalEntryRuntimeNameBuffer(entry, module_name_buffer, sizeof(module_name_buffer));
        } else {
            Nuitka_LoaderEntryName(entry, module_name_buffer, sizeof(module_name_buffer));
        }

        PyObject *module_name = Nuitka_String_FromString(module_name_buffer);

        if (unlikely(module_name == NULL)) {
            return NULL;
        }

        PyObject *module_lock;
        PyObject *loaded_module;

        if (acquireModuleStateLock(tstate, entry, module_name, module_state, owner_state, value_state,
                                   (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0, &module_lock,
                                   &loaded_module) == false) {
            Py_DECREF(module_name);

            return loaded_module;
        }

        if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
            PyThreadState *previous_owner = *owner_state;
            *owner_state = tstate;

            // Single-phase extension init functions (such as shiboken6.Shiboken
            // under Nuitka) can trigger reentrant imports of themselves before
            // returning their real module object. Leave module/value state
            // empty until the real extension module exists, matching importlib's
            // create_module() behavior, and publish it before multi-phase exec.
            PyObject *result = _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, entry, NULL, module_name, module_name_buffer);

            if (unlikely(result == NULL)) {
                if (previous_owner == NULL) {
                    SET_MODULE_STATE(module_state, NULL);
                    SET_MODULE_VALUE_STATE(value_state, NULL);

#if PYTHON_VERSION < 0x300
                    if (likely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0)) {
                        Nuitka_DelModule(tstate, module_name);
                    }
#endif
                }

                *owner_state = previous_owner;

                releaseModuleLock(tstate, entry, module_lock);
                Py_DECREF(module_name);

                return NULL;
            }

#if PYTHON_VERSION >= 0x350
            PyObject *previous_module_state = *module_state;
            Py_XINCREF(previous_module_state);
#endif

            *owner_state = tstate;
            SET_MODULE_STATE(module_state, result);

            if (previous_owner == NULL) {
                SET_MODULE_VALUE_STATE(value_state, result);
            }

            NUITKA_MAY_BE_UNUSED bool inserted_sys_module = false;

            if (likely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0) &&
                Nuitka_HasModule(tstate, module_name) == false) {
                Nuitka_SetModule(tstate, module_name, result);
                inserted_sys_module = true;
            }

#if PYTHON_VERSION >= 0x350
            if (unlikely(executeExtensionModule(result) == false)) {
                if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
                    unpublishInternalExtensionModule(tstate, module_name, result);
                } else if (inserted_sys_module || previous_owner == NULL) {
                    restoreSysModuleEntry(tstate, module_name, result, NULL);
                }

                if (previous_owner == NULL) {
                    SET_MODULE_STATE(module_state, NULL);
                    SET_MODULE_VALUE_STATE(value_state, NULL);
                } else if (*module_state == result) {
                    SET_MODULE_STATE(module_state, previous_module_state);
                }

                Py_XDECREF(previous_module_state);

                *owner_state = previous_owner;

                Py_DECREF(result);
                releaseModuleLock(tstate, entry, module_lock);
                Py_DECREF(module_name);

                return NULL;
            }

            Py_XDECREF(previous_module_state);
#endif

            if (previous_owner == NULL) {
                loadPostLoadCode(tstate, module_name, module_name_buffer, result, entry);

                if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
                    unpublishInternalExtensionModule(tstate, module_name, result);
                }
            }

            *owner_state = previous_owner;

            releaseModuleLock(tstate, entry, module_lock);
            Py_DECREF(module_name);

            return result;
        }

#if PYTHON_VERSION < 0x300
        PyObject *created_module = PyModule_New(module_name_buffer);
#else
        PyObject *created_module = PyModule_NewObject(module_name);
#endif

        if (unlikely(created_module == NULL)) {
            releaseModuleLock(tstate, entry, module_lock);
            Py_DECREF(module_name);
            return NULL;
        }

        *owner_state = tstate;
        SET_MODULE_STATE(module_state, created_module);
        SET_MODULE_VALUE_STATE(value_state, created_module);

        PyObject *result =
            _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, entry, created_module, module_name, module_name_buffer);

        if (unlikely(result == NULL)) {
            if (unlikely((entry->flags & NUITKA_MAIN_MODULE_FLAG) != 0)) {
                // The main module is executed like a script. Its code objects
                // and functions may still be used after failed execution, e.g.
                // by "__del__" methods making frames during interpreter
                // finalization, so it must stay registered and referenced.
                *owner_state = NULL;
            } else {
                SET_MODULE_STATE(module_state, NULL);
                SET_MODULE_VALUE_STATE(value_state, NULL);
                *owner_state = NULL;

                if (likely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0)) {
                    restoreSysModuleEntry(tstate, module_name, created_module, NULL);
                }
            }

            Py_DECREF(created_module);

            releaseModuleLock(tstate, entry, module_lock);
            Py_DECREF(module_name);

            return NULL;
        }

        SET_MODULE_VALUE_STATE(value_state, result);
        *owner_state = NULL;

        Py_DECREF(created_module);

        releaseModuleLock(tstate, entry, module_lock);
        Py_DECREF(module_name);

        return result;
    }

    PyObject *module_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___name__);

    if (unlikely(module_name == NULL)) {
        return NULL;
    }

    char const *name = Nuitka_String_AsString(module_name);

    if (unlikely(name == NULL)) {
        Py_DECREF(module_name);
        return NULL;
    }

    PyThreadState *previous_owner = *owner_state;
    PyObject *previous_module_state = *module_state;
    Py_XINCREF(previous_module_state);

    PyObject *previous_value = entry->m_get_module_value(tstate, entry, false);

    *owner_state = tstate;

    if (*module_state != module) {
        SET_MODULE_STATE(module_state, module);
    }

    SET_MODULE_VALUE_STATE(value_state, module);

    PyObject *result;

    if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
        Py_INCREF(module);

#if PYTHON_VERSION >= 0x350
        if (unlikely(executeExtensionModule(module) == false)) {
            if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
                unpublishInternalExtensionModule(tstate, module_name, module);
            }

            Py_DECREF(module);

            SET_MODULE_STATE(module_state, previous_module_state);
            SET_MODULE_VALUE_STATE(value_state, previous_value);
            *owner_state = previous_owner;

            Py_XDECREF(previous_module_state);
            Py_XDECREF(previous_value);

            Py_DECREF(module_name);

            return NULL;
        }
#endif
        loadPostLoadCode(tstate, module_name, name, module, entry);

        result = module;
    } else {
        result = _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, entry, module, module_name, name);

        if (unlikely(result == NULL)) {
            SET_MODULE_STATE(module_state, previous_module_state);
            SET_MODULE_VALUE_STATE(value_state, previous_value);
            *owner_state = previous_owner;

            Py_XDECREF(previous_module_state);
            Py_XDECREF(previous_value);

            Py_DECREF(module_name);

            return NULL;
        }
    }

    SET_MODULE_VALUE_STATE(value_state, result);
    *owner_state = previous_owner;

    if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0 &&
                 (entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0)) {
        unpublishInternalExtensionModule(tstate, module_name, result);
    }

    Py_XDECREF(previous_module_state);
    Py_XDECREF(previous_value);

    Py_DECREF(module_name);

    return result;
}

// Execute a compiled module through its init function, with the pre- and
// post-load handling around it, and register it in "sys.modules".
//
// The executed module is returned as a new reference. "replaced_module" is set
// to a new reference of what "sys.modules" holds instead if the module code
// replaced itself there while executing, and to NULL otherwise; the
// replacement must not become the module of the compiled code, since it does
// not provide its globals, only the importer should receive it.
// "removed_from_sys_modules" is set to true if the module deleted itself from
// "sys.modules" while executing, in which case post-load binding is skipped so
// the deleted entry is not re-inserted.
static PyObject *executeCompiledModule(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                       PyObject *module, PyObject *module_name, char const *name,
                                       PyObject **replaced_module, bool *removed_from_sys_modules) {
    *replaced_module = NULL;
    *removed_from_sys_modules = false;

    Nuitka_LoadTriggeredModule(tstate, entry->m_pre_load);

#ifdef _NUITKA_EXPERIMENTAL_FORCE_GC_COLLECT_ON_IMPORT
    PyGC_Collect();
#endif

    if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0)) {
        Nuitka_SetModule(tstate, module_name, module);
    }

    PyObject *init_result = entry->python_init_func(tstate, module);
    CHECK_OBJECT_X(init_result);

#if PYTHON_VERSION >= 0x300
    if (likely(init_result != NULL)) {
        _fixupSpecAttribute(tstate, init_result);
    }
#endif

    Py_XDECREF(init_result);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
#if !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_PERFECT_SUPPORT)
        raisePerfectSupportError(tstate, entry, name);
#endif

        return NULL;
    }

    if (isVerbose()) {
        char display_name[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryDisplayName(entry, display_name, sizeof(display_name));

        PySys_WriteStderr("Loaded %s\n", display_name);
    }

    if (likely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0)) {
        PyObject *registered_module = Nuitka_GetModule(tstate, module_name);

        if (unlikely(registered_module == NULL)) {
            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }

            *removed_from_sys_modules = true;
        } else if (registered_module != module) {
            *replaced_module = registered_module;
        } else {
            Py_DECREF(registered_module);
        }
    }

    if (likely(*removed_from_sys_modules == false)) {
        loadPostLoadCode(tstate, module_name, name, module, entry);
    }

    Py_INCREF(module);

    return module;
}

// Import a compiled module with explicit load state slots. The slots are three
// valued: both NULL for unloaded, a module with an owner thread state while
// loading, and a module with no owner when loaded.
static PyObject *IMPORT_COMPILED_MODULE_DIRECT(PyThreadState *tstate,
                                               struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                               PyObject **module_state, PyThreadState **owner_state,
                                               PyObject **value_state) {
    assert(entry != NULL);
    assert((entry->flags & (NUITKA_EXTENSION_MODULE_FLAG | NUITKA_BYTECODE_FLAG)) == 0);
    assert(module_state != NULL);
    assert(owner_state != NULL);

    // Fast path for an already loaded or currently loading module. The state
    // alone decides this.
    if (*module_state == NULL) {
        PyObject *result = entry->m_get_module_value(tstate, entry, false);

        if (result != NULL) {
            if (unlikely(result == Py_None)) {
                Py_DECREF(result);
                raiseHaltedModuleEntryImportError(tstate, entry);
                return NULL;
            }

            return result;
        }
    }

    if (*module_state != NULL && (*owner_state == NULL || *owner_state == tstate)) {
        PyObject *result = entry->m_get_module_value(tstate, entry, true);

        if (unlikely(result == Py_None)) {
            Py_DECREF(result);
            raiseHaltedModuleEntryImportError(tstate, entry);
            return NULL;
        }

        return result;
    }

    // Parents have to run first, and doing so may import this module in a
    // cyclic way, so the state is checked again afterwards.
    if (unlikely(loadParentEntryModules(tstate, entry) == false)) {
        return NULL;
    }

    if (*module_state == NULL) {
        PyObject *result = entry->m_get_module_value(tstate, entry, false);

        if (result != NULL) {
            if (unlikely(result == Py_None)) {
                Py_DECREF(result);
                raiseHaltedModuleEntryImportError(tstate, entry);
                return NULL;
            }

            return result;
        }
    }

    if (*module_state != NULL && (*owner_state == NULL || *owner_state == tstate)) {
        PyObject *result = entry->m_get_module_value(tstate, entry, true);

        if (unlikely(result == Py_None)) {
            Py_DECREF(result);
            raiseHaltedModuleEntryImportError(tstate, entry);
            return NULL;
        }

        return result;
    }

    char module_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];

    if (unlikely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0)) {
        Nuitka_LoaderEntryDisplayName(entry, module_name_buffer, sizeof(module_name_buffer));
    } else {
        Nuitka_LoaderEntryName(entry, module_name_buffer, sizeof(module_name_buffer));
    }

    PyObject *module_name = Nuitka_String_FromString(module_name_buffer);

    if (unlikely(module_name == NULL)) {
        return NULL;
    }

    PyObject *module_lock;
    PyObject *loaded_module;

    if (acquireModuleStateLock(tstate, entry, module_name, module_state, owner_state, value_state,
                               (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0, &module_lock,
                               &loaded_module) == false) {
        Py_DECREF(module_name);

        return loaded_module;
    }

#if PYTHON_VERSION < 0x300
    PyObject *created_module = PyModule_New(module_name_buffer);
#else
    PyObject *created_module = PyModule_NewObject(module_name);
#endif

    if (unlikely(created_module == NULL)) {
        releaseModuleLock(tstate, entry, module_lock);
        Py_DECREF(module_name);

        return NULL;
    }

#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3c0 && _NUITKA_STANDALONE_MODE
    // Python 3.11 caches module attribute lookups per dict slot index, and
    // importlib puts an empty "__path__" into packages before their module
    // code runs, while direct imports bypass that initialization.
    if ((entry->flags & NUITKA_PACKAGE_FLAG) != 0) {
        PyObject *empty_path = MAKE_LIST_EMPTY(tstate, 0);
        CHECK_OBJECT(empty_path);

        NUITKA_MAY_BE_UNUSED bool res = SET_ATTRIBUTE(tstate, created_module, const_str_plain___path__, empty_path);
        assert(res != false);

        Py_DECREF(empty_path);
    }
#endif

    *owner_state = tstate;
    SET_MODULE_STATE(module_state, created_module);
    SET_MODULE_VALUE_STATE(value_state, created_module);

    bool removed_from_sys_modules = false;
    PyObject *replaced_module = NULL;
    PyObject *executed_module = executeCompiledModule(tstate, entry, created_module, module_name, module_name_buffer,
                                                      &replaced_module, &removed_from_sys_modules);

    if (unlikely(executed_module == NULL)) {
        if (unlikely((entry->flags & NUITKA_MAIN_MODULE_FLAG) != 0)) {
            // The main module is executed like a script. Its code objects
            // and functions may still be used after failed execution, e.g.
            // by "__del__" methods making frames during interpreter
            // finalization, so it must stay registered and referenced.
            *owner_state = NULL;
        } else {
            SET_MODULE_STATE(module_state, NULL);
            SET_MODULE_VALUE_STATE(value_state, NULL);
            *owner_state = NULL;

            if (likely((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0)) {
                restoreSysModuleEntry(tstate, module_name, created_module, NULL);
            }
        }

        Py_DECREF(created_module);

        releaseModuleLock(tstate, entry, module_lock);
        Py_DECREF(module_name);

        return NULL;
    }

    Py_DECREF(executed_module);

    if (unlikely(removed_from_sys_modules)) {
        if (unlikely((entry->flags & NUITKA_MAIN_MODULE_FLAG) != 0)) {
            SET_MODULE_VALUE_STATE(value_state, NULL);
            *owner_state = NULL;

            releaseModuleLock(tstate, entry, module_lock);
            Py_DECREF(module_name);

            return created_module;
        }

        SET_MODULE_STATE(module_state, NULL);
        SET_MODULE_VALUE_STATE(value_state, NULL);
        *owner_state = NULL;

        Py_DECREF(created_module);

        releaseModuleLock(tstate, entry, module_lock);
        raiseMissingLoadedModuleError(tstate, module_name, module_name_buffer);
        Py_DECREF(module_name);

        return NULL;
    }

    if (replaced_module != NULL) {
        SET_MODULE_VALUE_STATE(value_state, replaced_module);
    }

    *owner_state = NULL;

    releaseModuleLock(tstate, entry, module_lock);
    Py_DECREF(module_name);

    if (replaced_module != NULL) {
        Py_DECREF(created_module);

        return replaced_module;
    }

    return created_module;
}

static PyObject *IMPORT_COMPILED_MODULE_PROVIDED(PyThreadState *tstate,
                                                 struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                                 PyObject **module_state, PyThreadState **owner_state,
                                                 PyObject **value_state, PyObject *module) {
    assert(entry != NULL);
    assert((entry->flags & (NUITKA_EXTENSION_MODULE_FLAG | NUITKA_BYTECODE_FLAG)) == 0);
    assert(module_state != NULL);
    assert(owner_state != NULL);

    PyObject *module_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___name__);

    if (unlikely(module_name == NULL)) {
        return NULL;
    }

    char const *name = Nuitka_String_AsString(module_name);

    if (unlikely(name == NULL)) {
        Py_DECREF(module_name);
        return NULL;
    }

    PyThreadState *previous_owner = *owner_state;
    PyObject *previous_module_state = *module_state;
    Py_XINCREF(previous_module_state);

    PyObject *previous_value = entry->m_get_module_value(tstate, entry, false);

    *owner_state = tstate;

    if (*module_state != module) {
        SET_MODULE_STATE(module_state, module);
    }

    SET_MODULE_VALUE_STATE(value_state, module);

    bool removed_from_sys_modules = false;
    PyObject *replaced_module = NULL;
    PyObject *executed_module =
        executeCompiledModule(tstate, entry, module, module_name, name, &replaced_module, &removed_from_sys_modules);

    if (unlikely(executed_module == NULL)) {
        SET_MODULE_STATE(module_state, previous_module_state);
        SET_MODULE_VALUE_STATE(value_state, previous_value);
        *owner_state = previous_owner;

        Py_XDECREF(previous_module_state);
        Py_XDECREF(previous_value);

        Py_DECREF(module_name);

        return NULL;
    }

    Py_DECREF(executed_module);

    if (unlikely(removed_from_sys_modules)) {
        SET_MODULE_VALUE_STATE(value_state, NULL);
    } else if (replaced_module != NULL) {
        SET_MODULE_VALUE_STATE(value_state, replaced_module);
    }

    *owner_state = previous_owner;

    Py_XDECREF(previous_module_state);
    Py_XDECREF(previous_value);

    Py_DECREF(module_name);

    if (replaced_module != NULL) {
        return replaced_module;
    }

    Py_INCREF(module);

    return module;
}

// Import a compiled module with explicit load state slots. The slots are three
// valued: both NULL for unloaded, a module with an owner thread state while
// loading, and a module with no owner when loaded. A NULL module means to
// create and run the module, a provided module (from importlib's
// "exec_module") is run and tracked.
PyObject *IMPORT_COMPILED_MODULE(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                 PyObject **module_state, PyThreadState **owner_state, PyObject **value_state,
                                 PyObject *module) {
    if (module == NULL) {
        return IMPORT_COMPILED_MODULE_DIRECT(tstate, entry, module_state, owner_state, value_state);
    } else {
        return IMPORT_COMPILED_MODULE_PROVIDED(tstate, entry, module_state, owner_state, value_state, module);
    }
}

// Import a hard module through its loader entry, aborting on failure just like
// the "IMPORT_HARD_*" helpers do, for guaranteed imports that do not check.
PyObject *Nuitka_ImportHardModuleEntry(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    PyObject *result = Nuitka_ImportModuleEntryValue(tstate, entry);

    if (unlikely(result == NULL)) {
#ifndef __NUITKA_NO_ASSERT__
        PyErr_PrintEx(0);
#endif

        char entry_display_name[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryDisplayName(entry, entry_display_name, sizeof(entry_display_name));

        PRINT_FORMAT("%s : Unexpected failure of hard import of '%s'\n", __FUNCTION__, entry_display_name);
        abort();
    }

    return result;
}

// Note: This may become an entry point for hard coded imports of compiled
// stuff.
PyObject *IMPORT_EMBEDDED_MODULE(PyThreadState *tstate, char const *name, bool internal) {
    PyObject *module_name = Nuitka_String_FromString(name);

    if (unlikely(module_name == NULL)) {
        return NULL;
    }

    if (internal == false) {
        // Check if it's already loaded, and don't do it again otherwise.
        PyObject *module = Nuitka_GetModule(tstate, module_name);

        if (module != NULL) {
            if (unlikely(module == Py_None)) {
                Py_DECREF(module);
                raiseHaltedModuleImportError(tstate, module_name);
                Py_DECREF(module_name);
                return NULL;
            }

            Py_DECREF(module_name);
            return module;
        }

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            Py_DECREF(module_name);
            return NULL;
        }
    }

    // When the module has a direct import function, use it, so that all load
    // paths share the module load state and run it only once.
    struct Nuitka_MetaPathBasedLoaderEntry *entry = findEntry(name, internal);

    if (entry != NULL && entry->m_import_module != NULL) {
        PyObject *result = entry->m_import_module(tstate, entry, NULL);

        Py_DECREF(module_name);

        return result;
    }

#if PYTHON_VERSION < 0x300
    PyObject *module = PyModule_New(name);
#else
    PyObject *module = PyModule_NewObject(module_name);
#endif

    PyObject *result = _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, entry, module, module_name, name);

    if (unlikely(result == NULL)) {
        restoreSysModuleEntry(tstate, module_name, module, NULL);
    }

    Py_DECREF(module);
    Py_DECREF(module_name);

    return result;
}

PyObject *EXECUTE_EMBEDDED_MODULE(PyThreadState *tstate, PyObject *module) {
    PyObject *module_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___name__);
    assert(module_name);

    char const *name = Nuitka_String_AsString(module_name);

    if (unlikely(name == NULL)) {
        Py_DECREF(module_name);
        return NULL;
    }

    PyObject *previous_sys_module = Nuitka_GetModule(tstate, module_name);

    if (unlikely(previous_sys_module == NULL && HAS_ERROR_OCCURRED(tstate))) {
        Py_DECREF(module_name);
        return NULL;
    }

    PyObject *result = _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, findEntry(name, false), module, module_name, name);

    if (unlikely(result == NULL)) {
        restoreSysModuleEntry(tstate, module_name, module, previous_sys_module);
    } else {
        Py_XDECREF(previous_sys_module);
    }

    Py_DECREF(module_name);

    return result;
}

static struct Nuitka_MetaPathBasedLoaderEntry const *getLoaderEntryForName(PyObject *self, char const *name) {
    if (self != NULL && Py_TYPE(self) == &Nuitka_Loader_Type) {
        struct Nuitka_MetaPathBasedLoaderEntry const *loader_entry =
            ((struct Nuitka_LoaderObject *)self)->m_loader_entry;

        if (loader_entry != NULL) {
            if ((loader_entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
                char entry_name[NUITKA_LOADER_NAME_MAX_LEN];
                getInternalEntryRuntimeNameBuffer(loader_entry, entry_name, sizeof(entry_name));

                if (strcmp(name, entry_name) == 0) {
                    return loader_entry;
                }
            } else if (compareToEntryName(name, loader_entry)) {
                return loader_entry;
            }
        }
    }

    return findEntry(name, false);
}

static PyObject *createExtensionModule(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                       PyObject *module_name, char const *name) {
    PyObject *module_lock = acquireModuleLock(tstate, entry, module_name);

    if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
        return NULL;
    }

    if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0 &&
        ((entry->m_module_state != NULL && *entry->m_module_state != NULL) ||
         (entry->m_owner_state != NULL && *entry->m_owner_state != NULL && *entry->m_owner_state != tstate))) {
        releaseModuleLock(tstate, entry, module_lock);
        RAISE_IMPORT_ERROR_FORMAT(tstate, "Internal module '%s' is already loaded", name);
        return NULL;
    }

    PyObject **module_state = entry->m_module_state;
    PyThreadState **owner_state = entry->m_owner_state;
    PyThreadState *previous_owner = owner_state != NULL ? *owner_state : NULL;
    bool had_module_state = false;
    bool had_module_value = false;

    if (unlikely(previous_owner == tstate)) {
        if (module_state != NULL && *module_state != NULL) {
            PyObject *in_progress_module = *module_state;
            Py_INCREF(in_progress_module);
            releaseModuleLock(tstate, entry, module_lock);
            return in_progress_module;
        }

        if ((entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0) {
            PyObject *existing_module = Nuitka_GetModule(tstate, module_name);

            if (existing_module != NULL) {
                releaseModuleLock(tstate, entry, module_lock);

                if (unlikely(existing_module == Py_None)) {
                    Py_DECREF(existing_module);
                    raiseHaltedModuleImportError(tstate, module_name);
                    return NULL;
                }

                return existing_module;
            }

            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                releaseModuleLock(tstate, entry, module_lock);
                return NULL;
            }
        }
    }

    if (owner_state != NULL) {
        *owner_state = tstate;
    }

    if (module_state != NULL) {
        had_module_state = (*module_state != NULL);
    }

    if (previous_owner == NULL && entry->m_get_module_value != NULL) {
        PyObject *existing_value = entry->m_get_module_value(tstate, entry, false);

        if (existing_value != NULL) {
            had_module_value = true;
            Py_DECREF(existing_value);
        }
    }

    PyObject *previous_sys_module = NULL;
    bool restore_sys_module = (previous_owner == NULL);

    if (restore_sys_module) {
        previous_sys_module = Nuitka_GetModule(tstate, module_name);
    }

    PyObject *result = _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, entry, NULL, module_name, name);

    if (restore_sys_module) {
        restoreSysModuleEntry(tstate, module_name, result, previous_sys_module);
    }

    if (previous_owner == NULL) {
        if (module_state != NULL && had_module_state == false && *module_state != NULL) {
            SET_MODULE_STATE(module_state, NULL);
        }

        if (had_module_value == false && entry->m_set_module_value != NULL && entry->m_get_module_value != NULL) {
            PyObject *current_value = entry->m_get_module_value(tstate, entry, false);

            if (current_value != NULL) {
                Py_DECREF(current_value);
                entry->m_set_module_value(entry, NULL, 0);
            }
        }
    }

    if (owner_state != NULL) {
        *owner_state = previous_owner;
    }

    releaseModuleLock(tstate, entry, module_lock);

    return result;
}

static PyObject *_nuitka_loader_load_module(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;
    PyObject *unused;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O|O:load_module", (char **)_kw_list_find_module, &module_name,
                                          &unused);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    char const *name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(name == NULL)) {
        return NULL;
    }

    if (isVerbose()) {
        PySys_WriteStderr("Loading %s\n", name);
    }

#if !_NUITKA_STANDALONE_MODE
    if (installed_extension_modules != NULL) {
        PyObject *extension_module_filename = DICT_GET_ITEM0(tstate, installed_extension_modules, module_name);

        if (extension_module_filename != NULL) {
            PyObject *module_lock = acquireModuleLock(tstate, NULL, module_name);

            if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }

            // TODO: Should we not set __file__ for the module here, but there is no object.
            PyObject *result = callIntoInstalledExtensionModule(tstate, module_name, extension_module_filename);

            if (unlikely(result == NULL)) {
                releaseModuleLock(tstate, NULL, module_lock);
                return NULL;
            }

            NUITKA_MAY_BE_UNUSED bool inserted = false;

            if (Nuitka_HasModule(tstate, module_name) == false) {
                Nuitka_SetModule(tstate, module_name, result);
                inserted = true;
            }

#if PYTHON_VERSION >= 0x350
            if (unlikely(executeExtensionModule(result) == false)) {
                if (inserted) {
                    restoreSysModuleEntry(tstate, module_name, result, NULL);
                }

                Py_DECREF(result);
                releaseModuleLock(tstate, NULL, module_lock);
                return NULL;
            }
#endif

            releaseModuleLock(tstate, NULL, module_lock);
            return result;
        }
    }
#endif

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = getLoaderEntryForName(self, name);

    if (entry != NULL && (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        if (entry->m_import_module == NULL || entry->m_get_module_value == NULL) {
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Cannot load internal module '%s'", name);
            return NULL;
        }

        return Nuitka_ImportModuleEntryValue(tstate, entry);
    }

    if (entry != NULL && entry->m_import_module != NULL) {
        PyObject *module_lock = acquireModuleLock(tstate, entry, module_name);

        if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
            return NULL;
        }

        // The deprecated loader protocol is normally only used for modules that
        // are not in "sys.modules", and then the loader is responsible for
        // creating and running the module, and to return a new reference. The
        // direct importer alone would instead return the module of its load
        // state, which after a removal from "sys.modules" is not a fresh module,
        // so a module is created here to run the module code again.
        PyObject *existing_module = Nuitka_GetModule(tstate, module_name);

        if (existing_module != NULL) {
            if (unlikely(existing_module == Py_None)) {
                Py_DECREF(existing_module);
                releaseModuleLock(tstate, entry, module_lock);
                raiseHaltedModuleImportError(tstate, module_name);
                return NULL;
            }

            // Before Python 3.5, "importlib.reload()" loads the module again
            // through this protocol, and like its "exec_module" counterpart on
            // newer versions, it has to run the module code in the existing
            // namespace rather than returning the module unchanged.
            PyObject *result = entry->m_import_module(tstate, entry, existing_module);

            Py_DECREF(existing_module);

            if (likely(result != NULL)) {
                PyObject *registered_module = Nuitka_GetModule(tstate, module_name);

                if (unlikely(registered_module == NULL)) {
                    Py_DECREF(result);

                    if (HAS_ERROR_OCCURRED(tstate) == false) {
                        raiseMissingLoadedModuleError(tstate, module_name, name);
                    }

                    releaseModuleLock(tstate, entry, module_lock);
                    return NULL;
                }

                Py_DECREF(result);
                result = registered_module;
            }

            releaseModuleLock(tstate, entry, module_lock);
            return result;
        }

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            releaseModuleLock(tstate, entry, module_lock);
            return NULL;
        }

        PyObject *created_module;

        if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
            // Extension modules create and initialize their own module, the
            // same way the "create_module" protocol method does it.
            created_module = createExtensionModule(tstate, entry, module_name, name);

            if (likely(created_module != NULL) && Nuitka_HasModule(tstate, module_name) == false) {
                Nuitka_SetModule(tstate, module_name, created_module);
            }
        } else {
#if PYTHON_VERSION < 0x300
            created_module = PyModule_New(name);
#else
            created_module = PyModule_NewObject(module_name);
#endif
        }

        if (unlikely(created_module == NULL)) {
            releaseModuleLock(tstate, entry, module_lock);
            return NULL;
        }

        PyObject *result = entry->m_import_module(tstate, entry, created_module);

        if (unlikely(result == NULL)) {
            restoreSysModuleEntry(tstate, module_name, created_module, NULL);
        } else {
            PyObject *registered_module = Nuitka_GetModule(tstate, module_name);

            if (unlikely(registered_module == NULL)) {
                Py_DECREF(result);
                result = NULL;

                if (HAS_ERROR_OCCURRED(tstate) == false) {
                    raiseMissingLoadedModuleError(tstate, module_name, name);
                }
            } else {
                Py_DECREF(result);
                result = registered_module;
            }
        }

        Py_DECREF(created_module);
        releaseModuleLock(tstate, entry, module_lock);

        return result;
    }

    return IMPORT_EMBEDDED_MODULE(tstate, name, false);
}

static char const *_kw_list_is_package[] = {"fullname", NULL};

static PyObject *_nuitka_loader_is_package(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:is_package", (char **)_kw_list_is_package, &module_name);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    char const *name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(name == NULL)) {
        return NULL;
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = getLoaderEntryForName(self, name);

    PyObject *result;

    if (entry) {
        result = BOOL_FROM((entry->flags & NUITKA_PACKAGE_FLAG) != 0);
    } else {
        // TODO: Maybe needs to be an exception.
        result = Py_None;
    }

    Py_INCREF_IMMORTAL(result);
    return result;
}

static PyObject *loaderIterModules(struct Nuitka_LoaderObject *self, PyObject *prefix, bool internal) {
    NUITKA_MAY_BE_UNUSED PyThreadState *tstate = PyThreadState_GET();

    PyObject *result = MAKE_LIST_EMPTY(tstate, 0);

    for (int index = 0; index < loader_entry_count; index++) {
        struct Nuitka_MetaPathBasedLoaderEntry *current = loader_entries[index];

        if (current->m_parent != self->m_loader_entry) {
            continue;
        }

        if ((current->flags & NUITKA_MAIN_MODULE_FLAG) != 0) {
            continue;
        }

        if (internal == false && (current->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
            continue;
        }

        char current_buffer[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryName(current, current_buffer, sizeof(current_buffer));
        char const *current_name = current_buffer;

        PyObject *name;
        if (self->m_loader_entry != NULL) {
            char const *basename = strrchr(current_name, '.');

            if (basename == NULL) {
                basename = current_name;
            } else {
                basename += 1;
            }

            name = Nuitka_String_FromString(basename);
        } else {
            name = Nuitka_String_FromString(current_name);
        }

        if (CHECK_IF_TRUE(prefix)) {
            PyObject *old = name;
#if PYTHON_VERSION < 0x300
            name = STR_CONCAT(tstate, prefix, name);
#else
            name = UNICODE_CONCAT(tstate, prefix, name);
#endif
            Py_DECREF(old);

            if (unlikely(name == NULL)) {
                Py_DECREF(result);
                return NULL;
            }
        }

        PyObject *r = MAKE_TUPLE_EMPTY(tstate, 2);
        PyTuple_SET_ITEM(r, 0, name);
        PyTuple_SET_ITEM_IMMORTAL(r, 1, BOOL_FROM((current->flags & NUITKA_PACKAGE_FLAG) != 0));

        LIST_APPEND1(result, r);
    }

    return result;
}

#ifndef _NUITKA_DISABLE_ITER_MODULES
static char const *_kw_list_iter_modules[] = {"package", NULL};

static PyObject *_nuitka_loader_iter_modules(PyObject *self_obj, PyObject *args, PyObject *kwds) {
    PyObject *prefix;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:iter_modules", (char **)_kw_list_iter_modules, &prefix);

    if (unlikely(res == 0)) {
        return NULL;
    }

    return loaderIterModules((struct Nuitka_LoaderObject *)self_obj, prefix, false);
}
#endif

#if PYTHON_VERSION >= 0x360
static PyObject *getPkgutilModuleInfoClass(PyThreadState *tstate) {
    static PyObject *module_info_class = NULL;

    if (module_info_class == NULL) {
        PyObject *pkgutil_module = IMPORT_HARD_PKGUTIL();
        module_info_class = LOOKUP_ATTRIBUTE(tstate, pkgutil_module, const_str_plain_ModuleInfo);

        if (unlikely(module_info_class == NULL)) {
            NUITKA_ERROR_EXIT("Unexpected failure to find 'pkgutil.ModuleInfo'");
        }
    }

    return module_info_class;
}
#endif

static PyObject *makePkgutilModuleInfo(PyThreadState *tstate, PyObject *finder, PyObject *name, PyObject *is_package) {
#if PYTHON_VERSION >= 0x360
    PyObject *module_info_class = getPkgutilModuleInfoClass(tstate);
    PyObject *args[3] = {finder, name, is_package};

    return CALL_FUNCTION_WITH_ARGS3(tstate, module_info_class, args);
#else
    return MAKE_TUPLE3(tstate, finder, name, is_package);
#endif
}

static struct Nuitka_MetaPathBasedLoaderEntry *findPackageEntryForPath(PyThreadState *tstate, PyObject *path,
                                                                       bool internal) {
    for (int entry_index = 0; entry_index < loader_entry_count; entry_index++) {
        struct Nuitka_MetaPathBasedLoaderEntry const *current = loader_entries[entry_index];

        if ((current->flags & NUITKA_PACKAGE_FLAG) == 0) {
            continue;
        }

        if (internal == false && (current->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
            continue;
        }

        PyObject *module_directory = getModuleDirectory(tstate, current, NULL);

        if (unlikely(module_directory == NULL)) {
            return NULL;
        }

        nuitka_bool cmp_res = compareFilePaths(tstate, module_directory, path);

        Py_DECREF(module_directory);

        if (unlikely(cmp_res == NUITKA_BOOL_EXCEPTION)) {
            return NULL;
        }

        if (cmp_res == NUITKA_BOOL_TRUE) {
            return (struct Nuitka_MetaPathBasedLoaderEntry *)current;
        }
    }

    return NULL;
}

static bool addPkgutilImporterEntries(PyThreadState *tstate, PyObject *result, PyObject *seen, PyObject *importer,
                                      PyObject *prefix) {
    if (importer == NULL || importer == Py_None) {
        return true;
    }

    PyObject *entries;

    if (Py_TYPE(importer) == &Nuitka_Loader_Type) {
        // Nuitka's own packages are enumerated from the loader entry table.
        entries = loaderIterModules((struct Nuitka_LoaderObject *)importer, prefix, true);
    } else {
        PyObject *pkgutil_module = IMPORT_HARD_PKGUTIL();
        PyObject *iter_importer_modules =
            LOOKUP_ATTRIBUTE(tstate, pkgutil_module, const_str_plain_iter_importer_modules);

        if (unlikely(iter_importer_modules == NULL)) {
            return false;
        }

        PyObject *call_args[2] = {importer, prefix};
        entries = CALL_FUNCTION_WITH_ARGS2(tstate, iter_importer_modules, call_args);

        Py_DECREF(iter_importer_modules);
    }

    if (unlikely(entries == NULL)) {
        return false;
    }

    PyObject *iterator = MAKE_ITERATOR(tstate, entries);

    Py_DECREF(entries);

    if (unlikely(iterator == NULL)) {
        return false;
    }

    PyObject *item;

    while (true) {
        item = ITERATOR_NEXT(iterator);

        if (item == NULL) {
            break;
        }

        if (unlikely(PyTuple_Check(item) == false || PyTuple_GET_SIZE(item) != 2)) {
            SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError,
                                            "iter_importer_modules() returned an invalid entry");
            Py_DECREF(item);
            Py_DECREF(iterator);

            return false;
        }

        PyObject *info = makePkgutilModuleInfo(tstate, importer, PyTuple_GET_ITEM(item, 0), PyTuple_GET_ITEM(item, 1));

        Py_DECREF(item);

        if (unlikely(info == NULL)) {
            Py_DECREF(iterator);

            return false;
        }

        PyObject *name = PyTuple_GET_ITEM(info, 1);
        int contains = PySet_Contains(seen, name);

        if (unlikely(contains == -1)) {
            Py_DECREF(info);
            Py_DECREF(iterator);

            return false;
        }

        if (contains != 0) {
            Py_DECREF(info);

            continue;
        }

        if (unlikely(PySet_Add(seen, name) < 0)) {
            Py_DECREF(info);
            Py_DECREF(iterator);

            return false;
        }

        if (unlikely(LIST_APPEND0(result, info) == false)) {
            Py_DECREF(info);
            Py_DECREF(iterator);

            return false;
        }

        Py_DECREF(info);
    }

    Py_DECREF(iterator);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        return CHECK_AND_CLEAR_STOP_ITERATION_OCCURRED(tstate);
    }

    return true;
}

static bool addPkgutilPathEntries(PyThreadState *tstate, PyObject *result, PyObject *seen, PyObject *path,
                                  PyObject *prefix) {
    struct Nuitka_MetaPathBasedLoaderEntry *entry = findPackageEntryForPath(tstate, path, true);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        return false;
    }

    if (entry != NULL) {
        PyObject *loader = Nuitka_Loader_New(entry);

        bool res = addPkgutilImporterEntries(tstate, result, seen, loader, prefix);

        Py_DECREF(loader);

        return res;
    }

    PyObject *pkgutil_module = IMPORT_HARD_PKGUTIL();
    PyObject *get_importer = LOOKUP_ATTRIBUTE(tstate, pkgutil_module, const_str_plain_get_importer);

    if (unlikely(get_importer == NULL)) {
        return false;
    }

    PyObject *importer = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, get_importer, path);

    Py_DECREF(get_importer);

    if (unlikely(importer == NULL)) {
        return false;
    }

    bool res = addPkgutilImporterEntries(tstate, result, seen, importer, prefix);

    Py_DECREF(importer);

    return res;
}

static bool addPkgutilImporterListEntries(PyThreadState *tstate, PyObject *result, PyObject *seen, PyObject *importers,
                                          PyObject *prefix) {
    PyObject *iterator = MAKE_ITERATOR(tstate, importers);

    if (unlikely(iterator == NULL)) {
        return false;
    }

    PyObject *importer;

    while (true) {
        importer = ITERATOR_NEXT(iterator);

        if (importer == NULL) {
            break;
        }

        bool res = addPkgutilImporterEntries(tstate, result, seen, importer, prefix);

        Py_DECREF(importer);

        if (unlikely(res == false)) {
            Py_DECREF(iterator);

            return false;
        }
    }

    Py_DECREF(iterator);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        return CHECK_AND_CLEAR_STOP_ITERATION_OCCURRED(tstate);
    }

    return true;
}

static bool addPkgutilPathListEntries(PyThreadState *tstate, PyObject *result, PyObject *seen, PyObject *paths,
                                      PyObject *prefix) {
    PyObject *iterator = MAKE_ITERATOR(tstate, paths);

    if (unlikely(iterator == NULL)) {
        return false;
    }

    PyObject *path;

    while (true) {
        path = ITERATOR_NEXT(iterator);

        if (path == NULL) {
            break;
        }

        bool res = addPkgutilPathEntries(tstate, result, seen, path, prefix);

        Py_DECREF(path);

        if (unlikely(res == false)) {
            Py_DECREF(iterator);

            return false;
        }
    }

    Py_DECREF(iterator);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        return CHECK_AND_CLEAR_STOP_ITERATION_OCCURRED(tstate);
    }

    return true;
}

static bool addPkgutilPathArgumentEntries(PyThreadState *tstate, PyObject *result, PyObject *seen, PyObject *path,
                                          PyObject *prefix) {
#if PYTHON_VERSION >= 0x300
    if (Nuitka_String_Check(path)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError,
                                        "path must be None or list of paths to look for modules in");

        return false;
    }
#endif

    return addPkgutilPathListEntries(tstate, result, seen, path, prefix);
}

PyObject *NUITKA_PKGUTIL_ITER_MODULES(PyThreadState *tstate, PyObject *path, PyObject *prefix) {
    CHECK_OBJECT_X(path);
    CHECK_OBJECT(prefix);

    PyObject *result = MAKE_LIST_EMPTY(tstate, 0);
    PyObject *seen = PySet_New(NULL);

    if (unlikely(result == NULL || seen == NULL)) {
        Py_XDECREF(result);
        Py_XDECREF(seen);

        return NULL;
    }

    bool res;

    if (path == NULL || path == Py_None) {
        res = addPkgutilImporterListEntries(tstate, result, seen, Nuitka_SysGetObject("meta_path"), prefix);

        if (likely(res)) {
            res = addPkgutilPathListEntries(tstate, result, seen, Nuitka_SysGetObject("path"), prefix);
        }
    } else {
        res = addPkgutilPathArgumentEntries(tstate, result, seen, path, prefix);
    }

    Py_DECREF(seen);

    if (unlikely(res == false)) {
        Py_DECREF(result);

        return NULL;
    }

    PyObject *result_iterator = MAKE_ITERATOR_INFALLIBLE(result);

    Py_DECREF(result);

    return result_iterator;
}

static PyObject *getModuleDirectory(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                    PyObject *module_name) {
#if defined(_NUITKA_FREEZER_HAS_FILE_PATH)
#if defined(_WIN32)
    wchar_t buffer[MAXPATHLEN + 1];
    copyStringSafeW(buffer, entry->file_path, sizeof(buffer) / sizeof(buffer[0]));
    stripFilenameW(buffer);
    PyObject *dir_name = NuitkaUnicode_FromWideChar(buffer, -1);
#else
    char buffer[MAXPATHLEN + 1];
    copyStringSafe(buffer, entry->file_path, sizeof(buffer));

    PyObject *dir_name = Nuitka_String_FromString(dirname(buffer));
#endif
#else
    char name_buffer[NUITKA_LOADER_NAME_MAX_LEN];

    // Use the runtime name if available.
    if (module_name != NULL) {
        copyStringSafe(name_buffer, Nuitka_String_AsString(module_name), sizeof(name_buffer));
    } else {
        Nuitka_LoaderEntryName(entry, name_buffer, sizeof(name_buffer));
    }

    char const *name = name_buffer;

#if _NUITKA_MODULE_MODE
    name = stripModuleRootPrefix(name);
#endif

    PyObject *dir_name = MAKE_RELATIVE_PATH_FROM_NAME(name, (entry->flags & NUITKA_PACKAGE_FLAG) != 0, true);
#endif

    return dir_name;
}

#if PYTHON_VERSION >= 0x300
// Used in module template too, therefore exported.
PyObject *getImportLibBootstrapModule(void) {
    static PyObject *importlib = NULL;
    if (importlib == NULL) {
        importlib = PyImport_ImportModule("importlib._bootstrap");
    }

    return importlib;
}
#endif

NUITKA_MAY_BE_UNUSED static PyObject *
getModuleFileValue(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *module_name) {
#if PYTHON_VERSION >= 0x350
    // Use the same path construction as direct loading of embedded bytecode,
    // including top-level modules without an extra dot path component.
    if ((entry->flags & NUITKA_BYTECODE_FLAG) != 0 && (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0
#if defined(_NUITKA_FREEZER_HAS_FILE_PATH)
        && entry->file_path == NULL
#endif
    ) {
        char name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
        if (module_name != NULL) {
            char const *module_name_str = Nuitka_String_AsString(module_name);
            if (unlikely(module_name_str == NULL)) {
                return NULL;
            }
            copyStringSafe(name_buffer, module_name_str, sizeof(name_buffer));
        } else {
            Nuitka_LoaderEntryName(entry, name_buffer, sizeof(name_buffer));
        }

        char const *name = name_buffer;
#if _NUITKA_MODULE_MODE
        name = stripModuleRootPrefix(name);
#endif
        return MAKE_RELATIVE_PATH_FROM_NAME(name, (entry->flags & NUITKA_PACKAGE_FLAG) != 0, false);
    }
#endif

    PyObject *dir_name = getModuleDirectory(tstate, entry, module_name);

    if (unlikely(dir_name == NULL)) {
        return NULL;
    }

    char filename_buffer[1024];

    if ((entry->flags & NUITKA_PACKAGE_FLAG) != 0) {
        copyStringSafe(filename_buffer, "__init__", sizeof(filename_buffer));
    } else {
        char const *basename;
        char entry_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];

        // Use the runtime name when the caller has it
        if (module_name != NULL) {
            basename = Nuitka_String_AsString(module_name);

            if (unlikely(basename == NULL)) {
                Py_DECREF(dir_name);
                return NULL;
            }

            char const *dot = strrchr(basename, '.');
            if (dot != NULL) {
                basename = dot + 1;
            }
        } else {
            Nuitka_LoaderEntryName(entry, entry_name_buffer, sizeof(entry_name_buffer));

            basename = strrchr(entry_name_buffer, '.');

            if (basename == NULL) {
                basename = entry_name_buffer;
            } else {
                basename += 1;
            }
        }

        copyStringSafe(filename_buffer, basename, sizeof(filename_buffer));
    }

    if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
        appendStringSafe(filename_buffer, _NUITKA_EXTENSION_MODULE_SUFFIX, sizeof(filename_buffer));
    } else {
        appendStringSafe(filename_buffer, ".py", sizeof(filename_buffer));
    }

    PyObject *module_filename = Nuitka_String_FromString(filename_buffer);

    if (unlikely(module_filename == NULL)) {
        Py_DECREF(dir_name);
        return NULL;
    }

    PyObject *result = JOIN_PATH2(dir_name, module_filename);

    Py_DECREF(dir_name);
    Py_DECREF(module_filename);

    return result;
}

#if PYTHON_VERSION >= 0x300

static PyObject *_nuitka_loader_repr_module(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module;
    PyObject *unused;

    int res =
        PyArg_ParseTupleAndKeywords(args, kwds, "O|O:module_repr", (char **)_kw_list_find_module, &module, &unused);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    char const *module_name_str = PyModule_GetName(module);

    if (unlikely(module_name_str == NULL)) {
        return NULL;
    }

    PyObject *filename = Nuitka_GetFilenameObject(tstate, module);
    PyObject *result = PyUnicode_FromFormat("<module '%s' from %R>", module_name_str, filename);
    Py_DECREF(filename);

    return result;
}

static PyObject *getModuleSpecClass(PyObject *importlib_module) {
    static PyObject *module_spec_class = NULL;

    if (module_spec_class == NULL) {
        module_spec_class = PyObject_GetAttrString(importlib_module, "ModuleSpec");
    }

    return module_spec_class;
}

static PyObject *createModuleSpec(PyThreadState *tstate, PyObject *module_name, PyObject *origin, bool is_package,
                                  struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    CHECK_OBJECT(module_name);
    assert(Nuitka_String_Check(module_name));
    CHECK_OBJECT_X(origin);

    PyObject *importlib_module = getImportLibBootstrapModule();

    if (unlikely(importlib_module == NULL)) {
        return NULL;
    }

    PyObject *module_spec_class = getModuleSpecClass(importlib_module);

    if (unlikely(module_spec_class == NULL)) {
        return NULL;
    }

    PyObject *spec_loader = Nuitka_Loader_New(entry);

    PyObject *args = MAKE_TUPLE2(tstate, module_name, spec_loader);
    Py_DECREF(spec_loader);

    PyObject *kw_values[] = {is_package ? Py_True : Py_False, origin};

    char const *kw_keys[] = {"is_package", "origin"};

    PyObject *kw_args = MAKE_DICT_CSTR_X(tstate, kw_keys, kw_values, sizeof(kw_values) / sizeof(PyObject *));

    PyObject *result = CALL_FUNCTION(tstate, module_spec_class, args, kw_args);

    Py_DECREF(args);
    Py_DECREF(kw_args);

#if PYTHON_VERSION >= 0x350
    if (result != NULL && entry != NULL && (entry->flags & NUITKA_BYTECODE_FLAG) != 0 &&
        (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) == 0) {
        if (unlikely(PyObject_SetAttrString(result, "has_location", Py_True) == -1)) {
            Py_DECREF(result);
            return NULL;
        }
    }
#endif

    if (likely(result != NULL) && is_package && (entry != NULL || (origin != NULL && origin != Py_None))) {
        PyObject *package_dir = entry != NULL ? getModuleDirectory(tstate, entry, module_name)
                                              : makeDirectoryFromFilenameObject(tstate, origin);

        if (unlikely(package_dir == NULL)) {
            Py_DECREF(result);
            return NULL;
        }

        PyObject *search_locations = _makeDunderPathObject(tstate, package_dir);
        Py_DECREF(package_dir);

        if (unlikely(search_locations == NULL)) {
            Py_DECREF(result);
            return NULL;
        }

        int attr_res = PyObject_SetAttrString(result, "submodule_search_locations", search_locations);
        Py_DECREF(search_locations);

        if (unlikely(attr_res == -1)) {
            Py_DECREF(result);
            return NULL;
        }
    }

    return result;
}

#if !_NUITKA_STANDALONE_MODE
// We might have to load stuff from installed modules in our package namespaces.
static PyObject *createModuleSpecViaPathFinder(PyThreadState *tstate, PyObject *module_name,
                                               char const *parent_module_name) {
    if (scanModuleInPackagePath(tstate, module_name, parent_module_name)) {
        PyObject *extension_module_filename = DICT_GET_ITEM0(tstate, installed_extension_modules, module_name);
        CHECK_OBJECT(extension_module_filename);

        bool is_package = isExtensionModulePackageFilenameObject(tstate, extension_module_filename);
        return createModuleSpec(tstate, module_name, extension_module_filename, is_package, NULL);
    } else {
        // Without error this means we didn't make it.
        return NULL;
    }
}
#endif

#if _NUITKA_STANDALONE_MODE
static PyObject *getImportLibPathFinderClass(void) {
    static PyObject *path_finder_class = NULL;

    if (path_finder_class == NULL) {
        static PyObject *machinery_module = NULL;

        if (machinery_module == NULL) {
            machinery_module = PyImport_ImportModule("importlib.machinery");
        }

        path_finder_class = PyObject_GetAttrString(machinery_module, "PathFinder");
    }

    return path_finder_class;
}

static PyObject *findExternalModuleSpecViaPathFinder(PyThreadState *tstate, PyObject *module_name,
                                                     PyObject *search_path,
                                                     struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    if ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) == 0 || (entry->flags & NUITKA_PACKAGE_FLAG) == 0) {
        return NULL;
    }

    PyObject *path_finder_class = getImportLibPathFinderClass();

    if (unlikely(path_finder_class == NULL)) {
        return NULL;
    }

    PyObject *find_spec = PyObject_GetAttrString(path_finder_class, "find_spec");

    if (unlikely(find_spec == NULL)) {
        return NULL;
    }

    PyObject *args[2] = {module_name, search_path == NULL ? Py_None : search_path};
    PyObject *path_finder_spec = CALL_FUNCTION_WITH_ARGS2(tstate, find_spec, args);

    Py_DECREF(find_spec);

    if (path_finder_spec == NULL) {
        return NULL;
    }

    if (path_finder_spec == Py_None) {
        Py_DECREF(path_finder_spec);
        return NULL;
    }

    PyObject *origin = PyObject_GetAttrString(path_finder_spec, "origin");

    if (unlikely(origin == NULL)) {
        Py_DECREF(path_finder_spec);
        return NULL;
    }

    PyObject *module_origin = getModuleFileValue(tstate, entry, module_name);

    if (unlikely(module_origin == NULL)) {
        Py_DECREF(origin);
        Py_DECREF(path_finder_spec);
        return NULL;
    }

    nuitka_bool same_origin = RICH_COMPARE_EQ_NBOOL_OBJECT_OBJECT(origin, module_origin);

    Py_DECREF(origin);
    Py_DECREF(module_origin);

    if (unlikely(same_origin == NUITKA_BOOL_EXCEPTION)) {
        Py_DECREF(path_finder_spec);
        return NULL;
    }

    if (same_origin == NUITKA_BOOL_TRUE) {
        Py_DECREF(path_finder_spec);
        return NULL;
    }

    return path_finder_spec;
}
#endif

static char const *_kw_list_find_spec[] = {"fullname", "path", "target", NULL};

static PyObject *_nuitka_loader_find_spec(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;
    PyObject *path_arg = Py_None;
    PyObject *target_arg = Py_None;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O|OO:find_spec", (char **)_kw_list_find_spec, &module_name,
                                          &path_arg, &target_arg);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    char const *full_name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(full_name == NULL)) {
        return NULL;
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # considering responsibility (find_spec)\n", full_name);
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = findEntry(full_name, false);

#if !_NUITKA_STANDALONE_MODE
    // We need to deal with things located in compiled packages, that were not included,
    // e.g. extension modules, but also other files, that were asked to not be included
    // or added later.
    if (entry == NULL) {
        entry = findContainingPackageEntry(full_name);

        if (entry != NULL) {
            char entry_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
            Nuitka_LoaderEntryName(entry, entry_name_buffer, sizeof(entry_name_buffer));

            PyObject *result = createModuleSpecViaPathFinder(tstate, module_name, entry_name_buffer);

            if (result != NULL) {
                if (isVerbose()) {
                    char display_name[NUITKA_LOADER_NAME_MAX_LEN];
                    Nuitka_LoaderEntryDisplayName(entry, display_name, sizeof(display_name));

                    PySys_WriteStderr("import %s # claimed responsibility (%s, contained in compiled package %s)\n",
                                      full_name, getEntryModeString(entry), display_name);
                }

                return result;
            }

            if (HAS_ERROR_OCCURRED(tstate)) {
                return NULL;
            }

            entry = NULL;
        }
    }
#endif

#if _NUITKA_STANDALONE_MODE
    if (entry != NULL) {
        PyObject *path_finder_spec = findExternalModuleSpecViaPathFinder(tstate, module_name, path_arg, entry);

        if (path_finder_spec != NULL) {
            if (isVerbose()) {
                PySys_WriteStderr("import %s # denied responsibility to PathFinder alternative\n", full_name);
            }

            return path_finder_spec;
        }

        if (HAS_ERROR_OCCURRED(tstate)) {
            return NULL;
        }
    }
#endif

    if (entry == NULL) {
        if (isVerbose()) {
            PySys_WriteStderr("import %s # denied responsibility\n", full_name);
        }

        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # claimed responsibility (%s)\n", Nuitka_String_AsString(module_name),
                          getEntryModeString(entry));
    }

#if _NUITKA_STANDALONE_MODE && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                                    \
    !defined(_NUITKA_NO_DEPLOYMENT_EXCLUDED_MODULE_USAGE)
    if ((entry->flags & NUITKA_EXCLUDED_MODULE_FLAG) != 0) {
        // Excluded modules behave like modules that are not installed, so that
        // availability probes such as "importlib.util.find_spec" return None.
        // The actual import still raises from "loadModule".
        if (isVerbose()) {
            PySys_WriteStderr("import %s # denied responsibility (excluded)\n", full_name);
        }

        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }
#endif

    PyObject *origin = getModuleFileValue(tstate, entry, module_name);

    if (unlikely(origin == NULL)) {
        return NULL;
    }

    PyObject *result = createModuleSpec(tstate, module_name, origin, (entry->flags & NUITKA_PACKAGE_FLAG) != 0, entry);

    Py_DECREF(origin);

    return result;
}

#if PYTHON_VERSION >= 0x300
static PyObject *getOriginalFindSpecFunction(PyThreadState *tstate) {
    static PyObject *find_spec_function = NULL;

    if (find_spec_function == NULL) {
        PyObject *util_module = IMPORT_HARD_IMPORTLIB__UTIL();

        if (unlikely(util_module == NULL)) {
            return NULL;
        }

        find_spec_function = LOOKUP_ATTRIBUTE(tstate, util_module, const_str_plain_find_spec);

        if (unlikely(find_spec_function == NULL)) {
            return NULL;
        }
    }

    return find_spec_function;
}

static PyObject *getSpecFromLoadedModule(PyThreadState *tstate, PyObject *module, PyObject *name) {
    if (module == Py_None) {
        Py_DECREF(module);
        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }

    PyObject *spec = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___spec__);
    Py_DECREF(module);

    if (unlikely(spec == NULL)) {
        if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
            PyErr_Format(PyExc_ValueError, "%S.__spec__ is not set", name);
        }

        return NULL;
    }

    if (spec == Py_None) {
        Py_DECREF(spec);
        PyErr_Format(PyExc_ValueError, "%S.__spec__ is None", name);
        return NULL;
    }

    return spec;
}

static PyObject *getLoadedInternalModuleForFindSpec(PyThreadState *tstate,
                                                    struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    if (entry->m_get_module_value == NULL) {
        return NULL;
    }

#ifndef Py_GIL_DISABLED
    PyThreadState *owner = entry->m_owner_state != NULL ? *entry->m_owner_state : NULL;

    if (owner == NULL || owner == tstate) {
        return entry->m_get_module_value(tstate, entry, false);
    }
#endif

    PyObject *lock_name = getInternalEntryRuntimeName(entry);

    if (unlikely(lock_name == NULL)) {
        return NULL;
    }

    PyObject *module_lock = acquireModuleLock(tstate, entry, lock_name);
    Py_DECREF(lock_name);

    if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
        return NULL;
    }

    PyObject *module = entry->m_get_module_value(tstate, entry, false);

    releaseModuleLock(tstate, entry, module_lock);

    return module;
}

static PyObject *resolveRelativeNameForFindSpec(char const *name_str, PyObject *package) {
    if (package == NULL || Nuitka_String_Check(package) == false) {
        return NULL;
    }

    char const *package_str = Nuitka_String_AsString(package);

    if (unlikely(package_str == NULL)) {
        return NULL;
    }

    size_t level = 0;

    while (name_str[level] == '.') {
        level += 1;
    }

    if (level == 0 || package_str[0] == 0) {
        return NULL;
    }

    size_t dot = strlen(package_str);

    for (size_t i = level; i > 1; i--) {
        while (dot > 0 && package_str[dot - 1] != '.') {
            dot -= 1;
        }

        if (dot == 0) {
            return NULL;
        }

        dot -= 1;
    }

    char const *remainder = name_str + level;
    size_t remainder_len = strlen(remainder);
    char resolved_buffer[NUITKA_LOADER_NAME_MAX_LEN];

    if (dot + (remainder_len > 0 ? 1 + remainder_len : 0) >= sizeof(resolved_buffer)) {
        return NULL;
    }

    memcpy(resolved_buffer, package_str, dot);

    if (remainder_len > 0) {
        resolved_buffer[dot] = '.';
        memcpy(resolved_buffer + dot + 1, remainder, remainder_len + 1);
    } else {
        resolved_buffer[dot] = 0;
    }

    return Nuitka_String_FromString(resolved_buffer);
}

PyObject *Nuitka_FindSpec(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                          struct Nuitka_MetaPathBasedLoaderEntry const *parent_entry, PyObject *name,
                          PyObject *package) {
    if (entry != NULL && (entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
#if _NUITKA_STANDALONE_MODE && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                                    \
    !defined(_NUITKA_NO_DEPLOYMENT_EXCLUDED_MODULE_USAGE)
        if ((entry->flags & NUITKA_EXCLUDED_MODULE_FLAG) != 0) {
            Py_INCREF_IMMORTAL(Py_None);
            return Py_None;
        }
#endif

        {
            PyObject *module = getLoadedInternalModuleForFindSpec(tstate, entry);

            if (module != NULL) {
                return getSpecFromLoadedModule(tstate, module, name);
            }

            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }
        }

        if (unlikely(loadParentEntryModules(tstate, entry) == false)) {
            return NULL;
        }

        {
            PyObject *module = getLoadedInternalModuleForFindSpec(tstate, entry);

            if (module != NULL) {
                return getSpecFromLoadedModule(tstate, module, name);
            }

            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                return NULL;
            }
        }

        PyObject *spec_name = getInternalEntryRuntimeName(entry);

        if (unlikely(spec_name == NULL)) {
            return NULL;
        }

        PyObject *origin = getModuleFileValue(tstate, entry, spec_name);

        if (unlikely(origin == NULL)) {
            Py_DECREF(spec_name);
            return NULL;
        }

        PyObject *result =
            createModuleSpec(tstate, spec_name, origin, (entry->flags & NUITKA_PACKAGE_FLAG) != 0, entry);

        Py_DECREF(spec_name);
        Py_DECREF(origin);

        return result;
    }

    if (entry == NULL && parent_entry != NULL && (parent_entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0 &&
        parent_entry->m_import_module != NULL && parent_entry->m_get_module_value != NULL) {
        bool parent_excluded = false;
#if _NUITKA_STANDALONE_MODE && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                                    \
    !defined(_NUITKA_NO_DEPLOYMENT_EXCLUDED_MODULE_USAGE)
        parent_excluded = (parent_entry->flags & NUITKA_EXCLUDED_MODULE_FLAG) != 0;
#endif
        if (parent_excluded == false) {
            PyObject *lookup_name = NULL;

            if (Nuitka_String_Check(name)) {
                char const *name_str = Nuitka_String_AsString(name);

                if (unlikely(name_str == NULL)) {
                    return NULL;
                }

                if (name_str[0] == '.') {
                    lookup_name = resolveRelativeNameForFindSpec(name_str, package);

                    if (unlikely(lookup_name == NULL && HAS_ERROR_OCCURRED(tstate))) {
                        return NULL;
                    }
                } else {
                    Py_INCREF(name);
                    lookup_name = name;
                }
            }

            if (lookup_name != NULL) {
                PyObject *existing = Nuitka_GetModule(tstate, lookup_name);

                if (existing != NULL) {
                    PyObject *spec = getSpecFromLoadedModule(tstate, existing, lookup_name);
                    Py_DECREF(lookup_name);
                    return spec;
                }

                if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                    Py_DECREF(lookup_name);
                    return NULL;
                }
            }

            PyObject *parent_module = Nuitka_ImportModuleEntryValue(tstate, parent_entry);

            if (unlikely(parent_module == NULL)) {
                Py_XDECREF(lookup_name);
                return NULL;
            }

            PyObject *parent_path = LOOKUP_ATTRIBUTE(tstate, parent_module, const_str_plain___path__);
            Py_DECREF(parent_module);

            if (parent_path != NULL) {
                Py_DECREF(parent_path);
                Py_XDECREF(lookup_name);
                Py_INCREF_IMMORTAL(Py_None);
                return Py_None;
            }

            if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
                PyObject *error_name = lookup_name != NULL ? lookup_name : name;
                PyObject *message = Nuitka_String_FromFormat(
                    "__path__ attribute not found on parent while trying to find %R", error_name);

                if (likely(message != NULL)) {
                    PyObject *name_attr = Nuitka_String_Check(error_name) ? error_name : NULL;
#if PYTHON_VERSION >= 0x360
                    RAISE_IMPORT_ERROR_SUBCLASS(tstate, PyExc_ModuleNotFoundError, message, name_attr, NULL, NULL);
#elif PYTHON_VERSION >= 0x330
                    RAISE_IMPORT_ERROR_SUBCLASS(tstate, PyExc_ImportError, message, name_attr, NULL, NULL);
#else
                    RAISE_IMPORT_ERROR(tstate, message);
#endif
                    Py_DECREF(message);
                }
            }

            Py_XDECREF(lookup_name);
            return NULL;
        }
    }

    PyObject *find_spec_function = getOriginalFindSpecFunction(tstate);

    if (unlikely(find_spec_function == NULL)) {
        return NULL;
    }

    if (package == NULL) {
        return CALL_FUNCTION_WITH_SINGLE_ARG(tstate, find_spec_function, name);
    } else {
        PyObject *args[2] = {name, package};

        return CALL_FUNCTION_WITH_ARGS2(tstate, find_spec_function, args);
    }
}
#endif

#if PYTHON_VERSION >= 0x350
static char const *_kw_list_create_module[] = {"spec", NULL};

static PyObject *_nuitka_loader_create_module(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *spec;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:create_module", (char **)_kw_list_create_module, &spec);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    PyObject *module_name = LOOKUP_ATTRIBUTE(tstate, spec, const_str_plain_name);

    if (unlikely(module_name == NULL)) {
        return NULL;
    }

    char const *name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(name == NULL)) {
        Py_DECREF(module_name);
        return NULL;
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # create module\n", name);
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *self_entry = getLoaderEntryFromObject(self);
    struct Nuitka_MetaPathBasedLoaderEntry const *spec_internal_entry = getInternalLoaderEntryFromSpec(tstate, spec);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        Py_DECREF(module_name);
        return NULL;
    }

    if (self_entry != NULL && (self_entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        if (spec_internal_entry != self_entry) {
            RAISE_IMPORT_ERROR_STR(tstate, "Loader does not match spec");
            Py_DECREF(module_name);
            return NULL;
        }

        if (self_entry->m_import_module == NULL) {
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Cannot create module from spec for internal module '%s'", name);
            Py_DECREF(module_name);
            return NULL;
        }

        PyObject *expected_name = getInternalEntryRuntimeName(self_entry);

        if (unlikely(expected_name == NULL)) {
            Py_DECREF(module_name);
            return NULL;
        }

        char const *expected_name_str = Nuitka_String_AsString(expected_name);

        if (unlikely(expected_name_str == NULL || strcmp(name, expected_name_str) != 0)) {
            if (!HAS_ERROR_OCCURRED(tstate)) {
                RAISE_IMPORT_ERROR_FORMAT(tstate, "Spec name '%s' does not match internal module", name);
            }

            Py_DECREF(expected_name);
            Py_DECREF(module_name);
            return NULL;
        }

        PyObject *module_lock = acquireModuleLock(tstate, self_entry, expected_name);
        Py_DECREF(expected_name);

        if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
            Py_DECREF(module_name);
            return NULL;
        }

        if ((self_entry->m_module_state != NULL && *self_entry->m_module_state != NULL) ||
            (self_entry->m_owner_state != NULL && *self_entry->m_owner_state != NULL)) {
            releaseModuleLock(tstate, self_entry, module_lock);
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Internal module '%s' is already loaded", name);
            Py_DECREF(module_name);
            return NULL;
        }

        PyObject *internal_result;

        if ((self_entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0) {
            char real_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
            Nuitka_LoaderEntryName(self_entry, real_name_buffer, sizeof(real_name_buffer));

            PyObject *real_name = Nuitka_String_FromString(real_name_buffer);

            if (unlikely(real_name == NULL)) {
                releaseModuleLock(tstate, self_entry, module_lock);
                Py_DECREF(module_name);
                return NULL;
            }

            internal_result = createExtensionModule(tstate, self_entry, real_name, real_name_buffer);

            Py_DECREF(real_name);
        } else {
            internal_result = PyModule_NewObject(module_name);
        }

        if (internal_result != NULL) {
            saveInternalModuleSysModule(tstate, self_entry, internal_result, module_name);
        }

        releaseModuleLock(tstate, self_entry, module_lock);
        Py_DECREF(module_name);
        return internal_result;
    }

    if (unlikely(spec_internal_entry != NULL)) {
        RAISE_IMPORT_ERROR_STR(tstate, "Loader does not match spec");
        Py_DECREF(module_name);
        return NULL;
    }

    // During spec creation, we have populated the dictionary with a filename to load from
    // for extension modules that were found installed in the system and below our package.
#if !_NUITKA_STANDALONE_MODE
    if (installed_extension_modules != NULL) {
        PyObject *extension_module_filename = DICT_GET_ITEM0(tstate, installed_extension_modules, module_name);

        if (extension_module_filename != NULL) {
            PyObject *module_lock = acquireModuleLock(tstate, NULL, module_name);

            if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
                Py_DECREF(module_name);
                return NULL;
            }

            PyObject *previous_sys_module = Nuitka_GetModule(tstate, module_name);
            PyObject *result = callIntoInstalledExtensionModule(tstate, module_name, extension_module_filename);
            restoreSysModuleEntry(tstate, module_name, result, previous_sys_module);

            releaseModuleLock(tstate, NULL, module_lock);
            Py_DECREF(module_name);
            return result;
        }
    }
#endif

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = findEntry(name, false);

    PyObject *result;

    if ((entry != NULL) && ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0)) {
        result = createExtensionModule(tstate, entry, module_name, name);
    } else {
        result = PyModule_NewObject(module_name);
    }

    Py_DECREF(module_name);

    return result;
}

static char const *_kw_list_exec_module[] = {"module", NULL};

static PyObject *_nuitka_loader_exec_module(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:exec_module", (char **)_kw_list_exec_module, &module);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    PyObject *module_name = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___name__);

    if (unlikely(module_name == NULL)) {
        return NULL;
    }

    char const *name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(name == NULL)) {
        Py_DECREF(module_name);
        return NULL;
    }

    if (isVerbose()) {
        PySys_WriteStderr("import %s # execute module\n", name);
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *self_entry = getLoaderEntryFromObject(self);
    PyObject *module_spec = LOOKUP_ATTRIBUTE(tstate, module, const_str_plain___spec__);

    if (module_spec == NULL && CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate) == false) {
        Py_DECREF(module_name);
        return NULL;
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *spec_internal_entry =
        module_spec != NULL ? getInternalLoaderEntryFromSpec(tstate, module_spec) : NULL;

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        Py_XDECREF(module_spec);
        Py_DECREF(module_name);
        return NULL;
    }

    if (self_entry != NULL && (self_entry->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
        if (self_entry->m_import_module == NULL) {
            Py_XDECREF(module_spec);
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Cannot execute internal module '%s'", name);
            Py_DECREF(module_name);
            return NULL;
        }

        PyObject *expected_name = getInternalEntryRuntimeName(self_entry);

        if (unlikely(expected_name == NULL)) {
            Py_XDECREF(module_spec);
            Py_DECREF(module_name);
            return NULL;
        }

        char const *expected_name_str = Nuitka_String_AsString(expected_name);

        if (unlikely(expected_name_str == NULL)) {
            Py_DECREF(expected_name);
            Py_XDECREF(module_spec);
            Py_DECREF(module_name);
            return NULL;
        }

        PyObject *module_lock = acquireModuleLock(tstate, self_entry, expected_name);

        if (unlikely(module_lock == NULL && HAS_ERROR_OCCURRED(tstate))) {
            Py_DECREF(expected_name);
            Py_XDECREF(module_spec);
            Py_DECREF(module_name);
            return NULL;
        }

        bool found_created_record = false;
        PyObject *saved_spec_name = NULL;
        PyObject *previous_sys_module = popInternalModuleSysModule(tstate, self_entry, module, expected_name,
                                                                   &found_created_record, &saved_spec_name);

        bool spec_matches = true;

        if (module_spec != NULL && module_spec != Py_None) {
            if (spec_internal_entry != self_entry) {
                spec_matches = false;
            } else {
                PyObject *spec_name = LOOKUP_ATTRIBUTE(tstate, module_spec, const_str_plain_name);

                if (spec_name == NULL) {
                    CLEAR_ERROR_OCCURRED(tstate);
                    spec_matches = false;
                } else {
                    char const *spec_name_str =
                        Nuitka_String_Check(spec_name) ? Nuitka_String_AsString(spec_name) : NULL;

                    if (spec_name_str == NULL || strcmp(spec_name_str, expected_name_str) != 0) {
                        CLEAR_ERROR_OCCURRED(tstate);
                        spec_matches = false;
                    }

                    Py_DECREF(spec_name);
                }
            }
        }

        Py_XDECREF(module_spec);

        PyObject *result = NULL;

        if (unlikely(spec_matches == false)) {
            RAISE_IMPORT_ERROR_STR(tstate, "Loader does not match module spec");
        } else if (unlikely(strcmp(name, expected_name_str) != 0)) {
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Module name '%s' does not match internal module", name);
        } else if (unlikely((self_entry->flags & NUITKA_EXTENSION_MODULE_FLAG) == 0 && !PyModule_CheckExact(module))) {
            RAISE_IMPORT_ERROR_STR(tstate, "Cannot execute internal module in non-module object");
        } else if ((self_entry->m_module_state != NULL && *self_entry->m_module_state != NULL &&
                    *self_entry->m_module_state != module) ||
                   (self_entry->m_owner_state != NULL && *self_entry->m_owner_state != NULL &&
                    *self_entry->m_owner_state != tstate)) {
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Internal module '%s' is already loaded", name);
        } else if ((self_entry->flags & (NUITKA_EXTENSION_MODULE_FLAG | NUITKA_BYTECODE_FLAG)) != 0 &&
                   self_entry->m_module_state != NULL && *self_entry->m_module_state == module &&
                   (self_entry->m_owner_state == NULL || *self_entry->m_owner_state == NULL)) {
            RAISE_IMPORT_ERROR_STR(tstate, "Cannot reload non-compiled internal module");
        } else if ((self_entry->m_module_state == NULL || *self_entry->m_module_state != module) &&
                   found_created_record == false) {
            RAISE_IMPORT_ERROR_FORMAT(tstate, "Internal module '%s' was not created by its loader", name);
        } else {
            result = self_entry->m_import_module(tstate, self_entry, module);
        }

        PyObject *restore_name = saved_spec_name != NULL ? saved_spec_name : expected_name;
        restoreSysModuleEntry(tstate, restore_name, module, previous_sys_module);

        if (restore_name != module_name) {
            restoreSysModuleEntry(tstate, module_name, module, NULL);
        }

        Py_XDECREF(saved_spec_name);
        Py_DECREF(expected_name);

        releaseModuleLock(tstate, self_entry, module_lock);
        Py_DECREF(module_name);

        return result;
    }

    Py_XDECREF(module_spec);

    if (unlikely(spec_internal_entry != NULL)) {
        RAISE_IMPORT_ERROR_STR(tstate, "Loader does not match module spec");
        Py_DECREF(module_name);
        return NULL;
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = findEntry(name, false);

    if (self_entry != NULL && self_entry != entry &&
        ((self_entry->flags & NUITKA_BYTECODE_FLAG) != 0 ||
         (entry != NULL && (entry->flags & NUITKA_BYTECODE_FLAG) != 0))) {
        RAISE_IMPORT_ERROR_FORMAT(tstate, "Loader does not match module %s", name);
        Py_DECREF(module_name);
        return NULL;
    }

    // An explicitly created non-internal bytecode module that is not registered
    // in sys.modules can be executed in its own namespace. Do not replace the
    // canonical module or its import state, as normal source loaders do not.
    if (entry != NULL && (entry->flags & NUITKA_BYTECODE_FLAG) != 0) {
        PyObject *registered_module = Nuitka_GetModule(tstate, module_name);
        if (unlikely(registered_module == NULL && HAS_ERROR_OCCURRED(tstate))) {
            Py_DECREF(module_name);
            return NULL;
        }
        bool independent_module = registered_module != module || !PyModule_CheckExact(module);
        Py_XDECREF(registered_module);

        if (independent_module) {
            if (unlikely(!isLoaderEntryForNormalImport(entry))) {
                RAISE_IMPORT_ERROR_FORMAT(tstate, "Loader does not handle module %s", name);
                Py_DECREF(module_name);
                return NULL;
            }

            PyCodeObject *code_object = getBytecodeCodeObject(tstate, module_name, entry);
            Py_DECREF(module_name);
            if (unlikely(code_object == NULL)) {
                return NULL;
            }

            bool result = execBytecodeIntoModule(tstate, module, code_object);
            Py_DECREF(code_object);
            if (unlikely(result == false)) {
                return NULL;
            }

            return Py_NewRef_IMMORTAL(Py_None);
        }
    }

    // Route the module through its direct import function, so that the load
    // state is shared with direct imports and it runs only once.
    if ((entry != NULL) && (entry->m_import_module != NULL)) {
        PyObject *result = entry->m_import_module(tstate, entry, module);

        Py_DECREF(module_name);

        if (result != NULL && (entry->flags & NUITKA_BYTECODE_FLAG) != 0) {
            Py_DECREF(result);
            return Py_NewRef_IMMORTAL(Py_None);
        }

        return result;
    }

    if ((entry != NULL) && ((entry->flags & NUITKA_EXTENSION_MODULE_FLAG) != 0)) {
        Py_INCREF(module);

        if (unlikely(executeExtensionModule(module) == false)) {
            Py_DECREF(module_name);
            Py_DECREF(module);

            return NULL;
        }

        loadPostLoadCode(tstate, module_name, name, module, entry);

        Py_DECREF(module_name);

        CHECK_OBJECT(module);

        return module;
    }

    if (unlikely(executeExtensionModule(module) == false)) {
        Py_DECREF(module_name);

        return NULL;
    }

    PyObject *result = _EXECUTE_EMBEDDED_MODULE_ENTRY(tstate, entry, module, module_name, name);

    Py_DECREF(module_name);

    if (result != NULL && entry != NULL && (entry->flags & NUITKA_BYTECODE_FLAG) != 0) {
        Py_DECREF(result);
        return Py_NewRef_IMMORTAL(Py_None);
    }

    return result;
}

#if !_NUITKA_FLAG_ISOLATED && PYTHON_VERSION >= 0x350

static struct Nuitka_MetaPathBasedLoaderEntry const *
getLoaderEntryForNormalImport(PyThreadState *tstate, PyObject *self, PyObject *module_name) {
    char const *name = getLoaderModuleNameAsString(tstate, module_name);
    if (unlikely(name == NULL)) {
        return NULL;
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = getLoaderEntryFromObject(self);

    if (entry == NULL) {
        entry = findEntry(name, false);
    } else if (!isLoaderEntryForNormalImport(entry) || !compareToEntryName(name, entry)) {
        entry = NULL;
    }

    if (unlikely(!isLoaderEntryForNormalImport(entry))) {
        RAISE_IMPORT_ERROR_FORMAT(tstate, "Loader does not handle module %s", name);
        return NULL;
    }

    return entry;
}

static char const *_kw_list_get_module_info[] = {"fullname", NULL};

static PyObject *_nuitka_loader_get_filename(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name = Py_None;
    if (unlikely(PyArg_ParseTupleAndKeywords(args, kwds, "|O:get_filename", (char **)_kw_list_get_module_info,
                                             &module_name) == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();
    struct Nuitka_MetaPathBasedLoaderEntry const *entry;

    if (module_name == Py_None) {
        entry = getLoaderEntryFromObject(self);
        if (unlikely(!isLoaderEntryForNormalImport(entry))) {
            RAISE_IMPORT_ERROR_STR(tstate, "Loader does not handle a module for normal import");
            return NULL;
        }
        module_name = NULL;
    } else {
        entry = getLoaderEntryForNormalImport(tstate, self, module_name);
        if (unlikely(entry == NULL)) {
            return NULL;
        }
    }

    return getModuleFileValue(tstate, entry, module_name);
}

static PyObject *_nuitka_loader_get_code(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;
    if (unlikely(PyArg_ParseTupleAndKeywords(args, kwds, "O:get_code", (char **)_kw_list_get_module_info,
                                             &module_name) == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();
    struct Nuitka_MetaPathBasedLoaderEntry const *entry = getLoaderEntryForNormalImport(tstate, self, module_name);

    if (unlikely(entry == NULL)) {
        return NULL;
    }

    // Native compiled and extension modules do not have a Python code object.
    if ((entry->flags & NUITKA_BYTECODE_FLAG) == 0) {
        return Py_NewRef_IMMORTAL(Py_None);
    }

    return (PyObject *)getBytecodeCodeObject(tstate, module_name, entry);
}

static PyObject *_nuitka_loader_get_source(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;
    if (unlikely(PyArg_ParseTupleAndKeywords(args, kwds, "O:get_source", (char **)_kw_list_get_module_info,
                                             &module_name) == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();
    if (unlikely(getLoaderEntryForNormalImport(tstate, self, module_name) == NULL)) {
        return NULL;
    }

    // Embedded bytecode and native compiled modules are sourceless loaders.
    return Py_NewRef_IMMORTAL(Py_None);
}
#endif

#if PYTHON_VERSION >= 0x370

// The resource reader class is implemented in a separate file.
#include "MetaPathBasedLoaderResourceReader.c"

static char const *_kw_list_get_resource_reader[] = {"fullname", NULL};

static PyObject *_nuitka_loader_get_resource_reader(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *module_name;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:get_resource_reader", (char **)_kw_list_get_resource_reader,
                                          &module_name);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    char const *name = getLoaderModuleNameAsString(tstate, module_name);

    if (unlikely(name == NULL)) {
        return NULL;
    }

    struct Nuitka_MetaPathBasedLoaderEntry const *entry = getLoaderEntryForName(self, name);

    if (entry) {
        if (isVerbose()) {
            PySys_WriteStderr("import %s # get_resource_reader (%s)\n", name, getEntryModeString(entry));
        }

        return Nuitka_ResourceReader_New(entry, module_name);
    }

    SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_RuntimeError, "Requested resource reader for unhandled module '%s'",
                                        name);
    return NULL;
}

#endif

#endif

#endif

static char const *_kw_list_find_distributions[] = {"context", NULL};

static PyObject *_nuitka_loader_find_distributions(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *context;

    int res =
        PyArg_ParseTupleAndKeywords(args, kwds, "O:find_distributions", (char **)_kw_list_find_distributions, &context);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    PyObject *name = LOOKUP_ATTRIBUTE(tstate, context, const_str_plain_name);

    if (unlikely(name == NULL)) {
        return NULL;
    }

    PyObject *temp = MAKE_LIST_EMPTY(tstate, 0);

    Py_ssize_t pos = 0;
    PyObject *distribution_name;

    while (Nuitka_DistributionNext(&pos, &distribution_name)) {
        bool include = false;
        if (name == Py_None) {
            include = true;
        } else {
            PyObject *name_lower = CALL_METHOD_NO_ARGS(tstate, name, const_str_plain_lower);
            if (unlikely(name_lower == NULL)) {
                Py_DECREF(name);
                Py_DECREF(temp);
                return NULL;
            }
            PyObject *distribution_name_lower = CALL_METHOD_NO_ARGS(tstate, distribution_name, const_str_plain_lower);
            if (unlikely(distribution_name_lower == NULL)) {
                Py_DECREF(name_lower);
                Py_DECREF(name);
                Py_DECREF(temp);
                return NULL;
            }

            nuitka_bool cmp_res = RICH_COMPARE_EQ_NBOOL_OBJECT_OBJECT(name_lower, distribution_name_lower);

            Py_DECREF(name_lower);
            Py_DECREF(distribution_name_lower);

            if (unlikely(cmp_res == NUITKA_BOOL_EXCEPTION)) {
                Py_DECREF(name);
                Py_DECREF(temp);
                return NULL;
            }

            include = cmp_res == NUITKA_BOOL_TRUE;
        }

        if (include) {
            PyObject *distribution = Nuitka_Distribution_New(tstate, distribution_name, false);

            if (unlikely(distribution == NULL)) {
                Py_DECREF(name);
                Py_DECREF(temp);
                return NULL;
            }

            LIST_APPEND1(temp, distribution);
        }
    }

    Py_DECREF(name);

    // We are expected to return an iterator.
    PyObject *result = MAKE_ITERATOR_INFALLIBLE(temp);

    Py_DECREF(temp);
    return result;
}

#if !_NUITKA_FLAG_ISOLATED

static char const *_kw_list_sys_path_hook[] = {"path", NULL};

static PyObject *_nuitka_loader_sys_path_hook(PyObject *self, PyObject *args, PyObject *kwds) {
    PyObject *path;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:sys_path_hook", (char **)_kw_list_sys_path_hook, &path);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    for (int entry_index = 0; entry_index < loader_entry_count; entry_index++) {
        struct Nuitka_MetaPathBasedLoaderEntry *current = loader_entries[entry_index];

        // Internal modules are not reachable through the path hook.
        if ((current->flags & NUITKA_INTERNAL_MODULE_FLAG) != 0) {
            continue;
        }

        if ((current->flags & NUITKA_PACKAGE_FLAG) != 0) {
            PyObject *module_directory = getModuleDirectory(tstate, current, NULL);
            if (unlikely(module_directory == NULL)) {
                return NULL;
            }

            nuitka_bool cmp_res = compareFilePaths(tstate, module_directory, path);
            Py_DECREF(module_directory);

            if (unlikely(cmp_res == NUITKA_BOOL_EXCEPTION)) {
                return NULL;
            }

            if (cmp_res == NUITKA_BOOL_TRUE) {
                return Nuitka_Loader_New(current);
            }
        }
    }

    SET_CURRENT_EXCEPTION_TYPE0(tstate, PyExc_ImportError);
    return NULL;
}

#endif

static PyMethodDef Nuitka_Loader_methods[] = {
#ifndef _NUITKA_DISABLE_ITER_MODULES
    {"iter_modules", CAST_METHOD_KW(_nuitka_loader_iter_modules), METH_VARARGS | METH_KEYWORDS, NULL},
#endif
    {"get_data", CAST_METHOD_KW(_nuitka_loader_get_data), METH_STATIC | METH_VARARGS | METH_KEYWORDS, NULL},
    {"find_module", CAST_METHOD_KW(_nuitka_loader_find_module), METH_STATIC | METH_VARARGS | METH_KEYWORDS, NULL},
    {"load_module", CAST_METHOD_KW(_nuitka_loader_load_module), METH_VARARGS | METH_KEYWORDS, NULL},
    {"is_package", CAST_METHOD_KW(_nuitka_loader_is_package), METH_VARARGS | METH_KEYWORDS, NULL},
#if PYTHON_VERSION >= 0x300
    {"module_repr", CAST_METHOD_KW(_nuitka_loader_repr_module), METH_STATIC | METH_VARARGS | METH_KEYWORDS, NULL},
    {"find_spec", CAST_METHOD_KW(_nuitka_loader_find_spec), METH_STATIC | METH_VARARGS | METH_KEYWORDS, NULL},
#endif
#if PYTHON_VERSION >= 0x350
    {"create_module", CAST_METHOD_KW(_nuitka_loader_create_module), METH_VARARGS | METH_KEYWORDS, NULL},
    {"exec_module", CAST_METHOD_KW(_nuitka_loader_exec_module), METH_VARARGS | METH_KEYWORDS, NULL},
#if !_NUITKA_FLAG_ISOLATED
    {"get_filename", CAST_METHOD_KW(_nuitka_loader_get_filename), METH_VARARGS | METH_KEYWORDS, NULL},
    {"get_code", CAST_METHOD_KW(_nuitka_loader_get_code), METH_VARARGS | METH_KEYWORDS, NULL},
    {"get_source", CAST_METHOD_KW(_nuitka_loader_get_source), METH_VARARGS | METH_KEYWORDS, NULL},
#endif
#endif
#if PYTHON_VERSION >= 0x370
    {"get_resource_reader", CAST_METHOD_KW(_nuitka_loader_get_resource_reader), METH_VARARGS | METH_KEYWORDS, NULL},
#endif

    {"find_distributions", CAST_METHOD_KW(_nuitka_loader_find_distributions),
     METH_STATIC | METH_VARARGS | METH_KEYWORDS, NULL},

#if !_NUITKA_FLAG_ISOLATED
    {"sys_path_hook", CAST_METHOD_KW(_nuitka_loader_sys_path_hook), METH_STATIC | METH_VARARGS | METH_KEYWORDS, NULL},
#endif

    {NULL, NULL} // terminator
};

static PyObject *Nuitka_Loader_tp_repr(PyObject *self) {
    struct Nuitka_LoaderObject *loader = (struct Nuitka_LoaderObject *)self;

    if (loader->m_loader_entry == NULL) {
        // TODO: Indicate in module mode, which one it is for.
        return Nuitka_String_FromString("<nuitka_module_loader>");
    } else {
        char display_name[NUITKA_LOADER_NAME_MAX_LEN];
        Nuitka_LoaderEntryDisplayName(loader->m_loader_entry, display_name, sizeof(display_name));

        return Nuitka_String_FromFormat("<nuitka_module_loader for '%s'>", display_name);
    }
}

#include "nuitka/freelists.h"

// TODO: A free list is not the right thing for those, they are probably living forever, but it's
// no big harm too, but make it small, maybe be allowing a toggle that makes a specific macro not
// use the free list mechanism at all.

#define MAX_LOADER_FREE_LIST_COUNT 10
static struct Nuitka_LoaderObject *free_list_loaders = NULL;
static int free_list_loaders_count = 0;
NUITKA_FREELIST_DECLARE_LOCK(free_list_loaders)

static void Nuitka_Loader_tp_dealloc(PyObject *self) {
    struct Nuitka_LoaderObject *loader = (struct Nuitka_LoaderObject *)self;

    Nuitka_GC_UnTrack(self);

    releaseToFreeList(free_list_loaders, loader, MAX_LOADER_FREE_LIST_COUNT);
}

static int Nuitka_Loader_tp_traverse(PyObject *self, visitproc visit, void *arg) { return 0; }

static PyObject *Nuitka_Loader_get_name(PyObject *self, void *closure) {
    struct Nuitka_LoaderObject *loader = (struct Nuitka_LoaderObject *)self;

    if (loader->m_loader_entry == NULL) {
        return Nuitka_String_FromString("<nuitka_module_loader>");
    }

    char entry_name_buffer[NUITKA_LOADER_NAME_MAX_LEN];
    Nuitka_LoaderEntryName(loader->m_loader_entry, entry_name_buffer, sizeof(entry_name_buffer));

    PyObject *result = Nuitka_String_FromString(entry_name_buffer);

    return result;
}

static PyObject *Nuitka_Loader_get_path(PyObject *self, void *closure) {
#if _NUITKA_FLAG_ISOLATED
    PyErr_SetString(PyExc_RuntimeError, "loader.path is not supported in isolated mode");
    return NULL;
#else
    struct Nuitka_LoaderObject *loader = (struct Nuitka_LoaderObject *)self;

    if (loader->m_loader_entry == NULL) {
        Py_RETURN_NONE;
    }

    PyThreadState *tstate = PyThreadState_GET();
    PyObject *result = getModuleFileValue(tstate, loader->m_loader_entry, NULL);

    return result;
#endif
}

static PyObject *Nuitka_Loader_get__module__(PyObject *self, void *closure) {
    PyObject *result = const_str_plain___nuitka__;

    Py_INCREF_IMMORTAL(result);
    return result;
}

static PyGetSetDef Nuitka_Loader_tp_getset[] = {{(char *)"__module__", (getter)Nuitka_Loader_get__module__, NULL, NULL},
                                                {(char *)"name", (getter)Nuitka_Loader_get_name, NULL, NULL},
                                                {(char *)"path", (getter)Nuitka_Loader_get_path, NULL, NULL},
                                                {NULL}};

PyTypeObject Nuitka_Loader_Type = {
    PyVarObject_HEAD_INIT(NULL, 0) "nuitka_module_loader",
    sizeof(struct Nuitka_LoaderObject),      // tp_basicsize
    0,                                       // tp_itemsize
    (destructor)Nuitka_Loader_tp_dealloc,    // tp_dealloc
    0,                                       // tp_print
    0,                                       // tp_getattr
    0,                                       // tp_setattr
    0,                                       // tp_reserved
    (reprfunc)Nuitka_Loader_tp_repr,         // tp_repr
    0,                                       // tp_as_number
    0,                                       // tp_as_sequence
    0,                                       // tp_as_mapping
    0,                                       // tp_hash
    0,                                       // tp_call
    0,                                       // tp_str
    0,                                       // tp_getattro (PyObject_GenericGetAttr)
    0,                                       // tp_setattro
    0,                                       // tp_as_buffer
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC, // tp_flags
    0,                                       // tp_doc
    (traverseproc)Nuitka_Loader_tp_traverse, // tp_traverse
    0,                                       // tp_clear
    0,                                       // tp_richcompare
    0,                                       // tp_weaklistoffset
    0,                                       // tp_iter
    0,                                       // tp_iternext
    Nuitka_Loader_methods,                   // tp_methods
    0,                                       // tp_members
    Nuitka_Loader_tp_getset,                 // tp_getset
};

/* Used by modules to register child loaders for packages. */
PyObject *Nuitka_Loader_New(struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    struct Nuitka_LoaderObject *result;

    allocateFromFreeListFixed(free_list_loaders, struct Nuitka_LoaderObject, Nuitka_Loader_Type);
    Nuitka_GC_Track(result);

    result->m_loader_entry = entry;

    return (PyObject *)result;
}

#if _NUITKA_MODULE_MODE
char const *getMetaPathBasedLoaderModuleRoot(void) {
    return (char const *)FT_ATOMIC_LOAD_PTR_ACQUIRE(module_root_prefix);
}

char const *getMetaPathBasedLoaderModuleRootLeaf(void) {
    return (char const *)FT_ATOMIC_LOAD_PTR_ACQUIRE(module_root_leaf);
}

void getModuleNameWithPackageLoadedPrefix(char *buffer, size_t buffer_size, char const *name) {
    char const *prefix = (char const *)FT_ATOMIC_LOAD_PTR_ACQUIRE(module_root_prefix);

    if (prefix != NULL) {
        char const *leaf = (char const *)FT_ATOMIC_LOAD_PTR_RELAXED(module_root_leaf);
        assert(leaf != NULL);

        // The compiled unit may itself have been compiled under a dotted name,
        // in which case its entry names already include the package prefix.
        size_t leaf_len = strlen(leaf);

        if (strncmp(name, leaf, leaf_len) == 0 && (name[leaf_len] == '.' || name[leaf_len] == 0)) {
            copyStringSafe(buffer, prefix, buffer_size);
            appendStringSafe(buffer, name, buffer_size);

            return;
        }
    }

    copyStringSafe(buffer, name, buffer_size);
}

void updateMetaPathBasedLoaderModuleRoot(char const *module_root_name) {
    assert(module_root_name != NULL);
    char const *last_dot = strrchr(module_root_name, '.');

    if (last_dot != NULL) {
        // Remember the prefix to prepend to module names, up to and including
        // the last dot, e.g. "duckdb." for a load root of "duckdb.duckdb".
        char *new_prefix = duplicateStringPointer(module_root_name);
        new_prefix[last_dot - module_root_name + 1] = 0;

        char const *current_prefix = (char const *)FT_ATOMIC_LOAD_PTR_ACQUIRE(module_root_prefix);

        if (current_prefix != NULL) {
            char const *current_leaf = (char const *)FT_ATOMIC_LOAD_PTR_RELAXED(module_root_leaf);
            assert(strcmp(current_prefix, new_prefix) == 0);
            assert(current_leaf != NULL && strcmp(current_leaf, last_dot + 1) == 0);
            free(new_prefix);
        } else {
            // Release-store prefix after leaf so concurrent free-threaded readers
            // observing a non-NULL prefix also observe the initialized leaf.
            FT_ATOMIC_STORE_PTR_RELAXED(module_root_leaf, duplicateStringPointer(last_dot + 1));
            FT_ATOMIC_STORE_PTR_RELEASE(module_root_prefix, new_prefix);
        }
    }
}
#endif

void registerMetaPathBasedLoader(struct Nuitka_MetaPathBasedLoaderEntry **_loader_entries,
                                 unsigned char **bytecode_data, int entry_count) {
    if (loader_entries) {
        assert(_loader_entries == loader_entries);
        assert(entry_count == loader_entry_count);

        return;
    }

    _bytecode_data = (char **)bytecode_data;

    if (isVerbose()) {
        PySys_WriteStderr("Setup nuitka compiled module/bytecode/extension importer.\n");
    }

    loader_entries = _loader_entries;
    loader_entry_count = entry_count;

#if _NUITKA_MODULE_MODE && PYTHON_VERSION < 0x3c0
    if (_Py_PackageContext != NULL) {
        updateMetaPathBasedLoaderModuleRoot(_Py_PackageContext);
    }
#endif

    Nuitka_PyType_Ready(&Nuitka_Loader_Type, // type
                        NULL,                // base
                        true,                // generic_get_attr
                        false,               // generic_set_attr
                        false,               // self_iter
                        false,               // await_self_iter
                        false                // await_self_aiter
    );

#if PYTHON_VERSION >= 0x370
    Nuitka_PyType_Ready(&Nuitka_ResourceReader_Type, // type
                        NULL,                        // base
                        true,                        // generic_get_attr
                        false,                       // generic_set_attr
                        false,                       // self_iter
                        false,                       // await_self_iter
                        false                        // await_self_aiter
    );
#endif

    PyObject *global_loader = Nuitka_Loader_New(NULL);

    LIST_INSERT_CONST(Nuitka_SysGetObject("meta_path"),
#if PYTHON_VERSION < 0x300
                      0,
#else
                      2,
#endif

                      global_loader);

#if !_NUITKA_FLAG_ISOLATED
    // Our "sys.path_hooks" entry uses "os.path" to compare filenames, so we need
    // to load it without.
    PyThreadState *tstate = PyThreadState_GET();
    IMPORT_HARD_OS_PATH(tstate);

    // Register our loader as a "sys.path_hook" so it can provide for the paths.
#if _NUITKA_STANDALONE_MODE
    LIST_INSERT_CONST(Nuitka_SysGetObject("path_hooks"), 0, PyObject_GetAttrString(global_loader, "sys_path_hook"));
#else
    // TODO: For accelerated mode the loader doesn't have the ability
    // to handle "site-packages" on its own yet, and therefore we
    // cannot have it take precedence.
    LIST_APPEND1(Nuitka_SysGetObject("path_hooks"), PyObject_GetAttrString(global_loader, "sys_path_hook"));
#endif
#endif
}

#if _NUITKA_STANDALONE_MODE
// This is called for the technical module imported early on during interpreter
// init, to still get compatible "__file__" attributes.
void setEarlyFrozenModulesFileAttribute(PyThreadState *tstate) {
    PyObject *sys_modules = Nuitka_GetSysModules(tstate);
    Py_ssize_t pos = 0;
    PyObject *key, *value;

    PyObject *builtin_module_names = Nuitka_SysGetObject("builtin_module_names");

    while (Nuitka_DictNext(sys_modules, &pos, &key, &value)) {
        if (key != NULL && value != NULL && PyModule_Check(value)) {
            bool is_package = HAS_ATTR_BOOL(tstate, value, const_str_plain___path__);

            if (is_package || HAS_ATTR_BOOL(tstate, value, const_str_plain___file__) ||
                PySequence_Contains(builtin_module_names, key) == 0) {
                PyObject *file_value = MAKE_RELATIVE_PATH_FROM_NAME(Nuitka_String_AsString(key), is_package, false);
                SET_ATTRIBUTE(tstate, value, const_str_plain___file__, file_value);
                Py_DECREF(file_value);
                CHECK_OBJECT(file_value);

                // For consistency, the modules Nuitka provides early also get
                // the "__uncompiled__" value, not only the ones loaded via the
                // meta path based loader later on.
                NUITKA_MAY_BE_UNUSED bool res =
                    SET_ATTRIBUTE(tstate, value, const_str_plain___uncompiled__, Nuitka_dunder_compiled_value);
                assert(res != false);
            }
        }
    }

    assert(!HAS_ERROR_OCCURRED(tstate));
}

#endif

// The importlib distribution class is implemented in a separate file.
#include "MetaPathBasedLoaderImportlibMetadataDistribution.c"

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
