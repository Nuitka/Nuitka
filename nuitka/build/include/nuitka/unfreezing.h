//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_UNFREEZING_H__
#define __NUITKA_UNFREEZING_H__

#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

#ifndef NUITKA_LOADER_NAME_MAX_LEN
#define NUITKA_LOADER_NAME_MAX_LEN 2048
#endif

/* Modes for loading modules, can be compiled, external shared library, or
 * bytecode. */
#define NUITKA_COMPILED_MODULE 0
#define NUITKA_EXTENSION_MODULE_FLAG 1
#define NUITKA_PACKAGE_FLAG 2
#define NUITKA_BYTECODE_FLAG 4

#define NUITKA_ABORT_MODULE_FLAG 8

#define NUITKA_INTERNAL_MODULE_FLAG 16

#define NUITKA_PERFECT_SUPPORTED_FLAG 32

#define NUITKA_MAIN_MODULE_FLAG 128

#if _NUITKA_STANDALONE_MODE && !defined(_NUITKA_DEPLOYMENT_MODE) &&                                                    \
    !defined(_NUITKA_NO_DEPLOYMENT_EXCLUDED_MODULE_USAGE)
#define NUITKA_EXCLUDED_MODULE_FLAG 64
#endif

struct Nuitka_MetaPathBasedLoaderEntry;

typedef PyObject *(*module_init_func)(PyThreadState *tstate, PyObject *module);

#if PYTHON_VERSION >= 0x370 && _NUITKA_EXE_MODE && !_NUITKA_STANDALONE_MODE &&                                         \
    defined(_NUITKA_FILE_REFERENCE_ORIGINAL_MODE)
#define _NUITKA_FREEZER_HAS_FILE_PATH
#endif

struct Nuitka_MetaPathBasedLoaderEntry {
    // The module name data, optional to be overloaded by m_get_name to
    // resolve into runtime packages.
    char const *m_name;

    void (*m_get_name)(char *buffer, size_t buffer_size, char const *name);

    // Optional function to check if a given module name matches this entry.
    // When NULL, the name is compared against the runtime name.
    bool (*m_compare_name)(char const *name, char const *m_name);

    // Optional function returning a display name for this entry, used for
    // error messages and debug output. When NULL, the runtime name is used.
    char const *(*m_get_display_name)(void);

    // Optional entry of the "preLoad" code to be executed before this module,
    // or NULL. This avoids a name based connection to that trigger module.
    struct Nuitka_MetaPathBasedLoaderEntry const *m_pre_load;

    // Optional entry of the "postLoad" code to be executed after this module,
    // or NULL. This avoids a name based connection to that trigger module.
    struct Nuitka_MetaPathBasedLoaderEntry const *m_post_load;

    // Optional entry of the parent package, or NULL for top level modules.
    // This avoids a name based connection for "iter_modules".
    struct Nuitka_MetaPathBasedLoaderEntry const *m_parent;

    // Entry function if compiled module, otherwise NULL.
    module_init_func python_init_func;

    // Function to import this module directly, or NULL. A NULL module means
    // the module is created and run, a provided module is run and tracked.
    // Returns a new reference, or NULL with an exception set.
    PyObject *(*m_import_module)(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                 PyObject *module);

    // Optional load state slots of the entry importer, or NULL. The module
    // slot keeps a reference to the loaded module, so it cannot be unloaded,
    // the owner slot holds the thread state that currently loads the module.
    PyObject **m_module_state;
    PyThreadState **m_owner_state;

    // Get the value that importers of this entry should receive. The value
    // keeps a reference and is separate from the load state.
    PyObject *(*m_get_module_value)(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                    bool include_loaded);

    // Set or clear the importer value to the given value.
    void (*m_set_module_value)(struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *value, uint64_t reserved);

    // For bytecode modules, start and size inside the constants blob.
    int bytecode_index;
    int bytecode_size;

    // Flags: Indicators if this is compiled, bytecode or shared library.
    int flags;

    // For accelerated mode, we need to be able to tell where the module "__file__"
    // lives, so we can resolve resource reader paths, not relative to the binary
    // but to code location without loading it.
#if defined(_NUITKA_FREEZER_HAS_FILE_PATH)
#if defined _WIN32
    wchar_t const *file_path;
#else
    char const *file_path;
#endif
#endif
};

// Direct entries for modules executed by the startup code. They are NULL if
// the module is not included, which standalone rejects, while accelerated mode
// falls back to a name based import.
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_MainModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_ParentsMainModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_ForkserverModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_ResourceTrackerModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_MultiprocessResourceTrackerModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_SemaphoreTrackerModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_JoblibPopenLokyWin32ModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_JoblibPopenLokyPosixModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_JoblibResourceTrackerModuleEntry;
extern struct Nuitka_MetaPathBasedLoaderEntry const *const Nuitka_AnyioToProcessModuleEntry;

/* Import a module with explicit load state slots. A NULL module means the
 * module is created and run, a provided module is run and tracked. Returns a
 * new reference, or NULL with an exception set.
 */
extern PyObject *IMPORT_EMBEDDED_MODULE_STATE(PyThreadState *tstate,
                                              struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                              PyObject **module_state, PyThreadState **owner_state,
                                              PyObject **value_state, PyObject *module);

// Import a compiled module through its loader entry with explicit load state
// slots. A NULL module means the module is created and run, a provided module
// is run and tracked. Returns a new reference, or NULL with an exception set.
extern PyObject *IMPORT_COMPILED_MODULE(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                        PyObject **module_state, PyThreadState **owner_state, PyObject **value_state,
                                        PyObject *module);

/* Import a hard module through its loader entry, aborting on failure like the
 * "IMPORT_HARD_*" helpers do, for guaranteed imports that do not check.
 */
extern PyObject *Nuitka_ImportHardModuleEntry(PyThreadState *tstate,
                                              struct Nuitka_MetaPathBasedLoaderEntry const *entry);

/* Import an included module through its loader entry, returning the value that
 * importers should receive. Returns a new reference.
 */
extern PyObject *Nuitka_ImportModuleEntryValue(PyThreadState *tstate,
                                               struct Nuitka_MetaPathBasedLoaderEntry const *entry);

/* Operations for the "sys.modules" nodes to use. An entry of NULL means it's not
 * an included module.
 */
extern PyObject *Nuitka_LookupSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                              struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key);
extern PyObject *Nuitka_GetSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                           struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key,
                                           PyObject *default_value);
extern bool Nuitka_SetSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                      struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key,
                                      PyObject *value, uint64_t reserved);
extern bool Nuitka_DelSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                      struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key,
                                      uint64_t reserved);
extern PyObject *Nuitka_PopSysModulesValue(PyThreadState *tstate, PyObject *sys_modules,
                                           struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *key,
                                           PyObject *default_value, uint64_t reserved);

/* Reload a module, using its Nuitka loader entry for private modules without
 * publishing them in "sys.modules", and the normal import machinery otherwise.
 * Returns a new reference.
 */
extern PyObject *Nuitka_ReloadModule(PyThreadState *tstate, PyObject *module);

#if PYTHON_VERSION >= 0x300
/* Find a module spec, using the given loader entry.
 */
extern PyObject *Nuitka_FindSpec(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                 struct Nuitka_MetaPathBasedLoaderEntry const *parent_entry, PyObject *name,
                                 PyObject *package);
#endif

/* Load the pre- or post-load trigger module of an entry, if any. */
extern void Nuitka_LoadTriggeredModule(PyThreadState *tstate,
                                       struct Nuitka_MetaPathBasedLoaderEntry const *trigger_entry);

/* For embedded modules, register the meta path based loader. Used by main
 * program/package only.
 */
extern void registerMetaPathBasedLoader(struct Nuitka_MetaPathBasedLoaderEntry **loader_entries,
                                        unsigned char **bytecode_data, int entry_count);

/* Produce the runtime name of a loader entry into a buffer. When "m_get_name"
 * is non-NULL it is invoked with "m_name"; otherwise "m_name" is copied directly.
 */
extern void Nuitka_LoaderEntryName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char *buffer,
                                   size_t buffer_size);

/* Compute the runtime "__package__" value for a non-package module from its
 * parent loader entry or runtime module name. Returns a new reference, or NULL
 * on Python 2 for top-level modules.
 */
extern PyObject *Nuitka_MakeModulePackageName(struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                              PyObject *module_name);

/* Check if a module name matches a loader entry. When "m_compare_name" is
 * non-NULL it is invoked with "m_name"; otherwise the runtime name is produced
 * via "Nuitka_LoaderEntryName" and compared with "strcmp".
 */
extern bool Nuitka_LoaderEntryCompareName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char const *name);

// For module mode, embedded modules may have to be shifted to below the
// namespace they are loaded into.
#if _NUITKA_MODULE_MODE
extern char const *getMetaPathBasedLoaderModuleRoot(void);
extern char const *getMetaPathBasedLoaderModuleRootLeaf(void);
extern void updateMetaPathBasedLoaderModuleRoot(char const *module_root_name);
extern void getModuleNameWithPackageLoadedPrefix(char *buffer, size_t buffer_size, char const *name);
#endif

/* Create a loader object responsible for a package. */
extern PyObject *Nuitka_Loader_New(struct Nuitka_MetaPathBasedLoaderEntry const *entry);

// Create a distribution object from the given metadata.
extern PyObject *Nuitka_Distribution_New(PyThreadState *tstate, PyObject *name, bool internal);

#if PYTHON_VERSION >= 0x3a0
// Runtime entry point enumeration for recognized calls in compiled code.
extern PyObject *Nuitka_ImportlibMetadata_EntryPoints(PyThreadState *tstate, PyObject *params);
#endif

// Check if we provide a distribution object ourselves.
extern bool Nuitka_DistributionNext(Py_ssize_t *pos, PyObject **distribution_name_ptr);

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
