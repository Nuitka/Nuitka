//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This implements the "importlib.metadata.distribution" values, also for
// the backport "importlib_metadata.distribution"

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#include "nuitka/unfreezing.h"

extern PyTypeObject Nuitka_Loader_Type;
#endif

static struct Nuitka_MetaPathBasedLoaderEntry *findEntry(char const *name, bool internal);
static PyObject *getModuleDirectory(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                    PyObject *module_name);

static PyObject *metadata_values_dict = NULL;

void setDistributionsMetadata(PyThreadState *tstate, PyObject *metadata_values) {
    metadata_values_dict = MAKE_DICT_EMPTY(tstate);

    int res = DICT_UPDATE_FROM_SEQ(tstate, metadata_values_dict, metadata_values);

    if (res != 0) {
        NUITKA_CANNOT_GET_HERE("Failed to setup distributions metadata");
    }
}

bool Nuitka_DistributionNext(Py_ssize_t *pos, PyObject **distribution_name_ptr) {
    PyObject *value;
    return Nuitka_DictNext(metadata_values_dict, pos, distribution_name_ptr, &value);
}

PyObject *Nuitka_Distribution_New(PyThreadState *tstate, PyObject *name, bool internal) {
    // TODO: Have our own Python code to be included in compiled form,
    // this duplicates with inspect patcher code.
    static PyObject *nuitka_distribution_type = NULL;
    static PyObject *importlib_metadata_distribution = NULL;
    // TODO: Use pathlib.Path for "locate_file" result should be more compatible.

    if (nuitka_distribution_type == NULL) {
        static char const *nuitka_distribution_code = "\n\
import os,sys\n\
if sys.version_info >= (3, 8):\n\
    from importlib.metadata import Distribution,distribution\n\
else:\n\
    from importlib_metadata import Distribution,distribution\n\
class nuitka_distribution(Distribution):\n\
    def __init__(self, package_name, path, metadata, entry_points):\n\
        self.package_name = package_name; self._path = path\n\
        self.metadata_data = metadata; self.entry_points_data = entry_points\n\
    def read_text(self, filename):\n\
        if filename == 'METADATA':\n\
            return self.metadata_data\n\
        elif filename == 'entry_points.txt':\n\
            return self.entry_points_data\n\
        elif filename == 'top_level.txt':\n\
            return self.package_name + '\\n'\n\
    def locate_file(self, path):\n\
        return os.path.join(self._path, path)\n\
";

        PyObject *nuitka_distribution_code_object = Py_CompileString(nuitka_distribution_code, "<exec>", Py_file_input);
        CHECK_OBJECT(nuitka_distribution_code_object);

        {
            PyObject *module =
                PyImport_ExecCodeModule((char *)"nuitka_distribution_patch", nuitka_distribution_code_object);
            CHECK_OBJECT(module);

            nuitka_distribution_type = PyObject_GetAttrString(module, "nuitka_distribution");
            CHECK_OBJECT(nuitka_distribution_type);

            importlib_metadata_distribution = PyObject_GetAttrString(module, "distribution");
            CHECK_OBJECT(importlib_metadata_distribution);

            {
                NUITKA_MAY_BE_UNUSED bool bool_res = Nuitka_DelModuleString(tstate, "nuitka_distribution_patch");
                assert(bool_res != false);
            }

            Py_DECREF(module);
        }
    }

    PyObject *metadata_value_item = DICT_GET_ITEM0(tstate, metadata_values_dict, name);
    if (metadata_value_item == NULL) {
        PyObject *result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, importlib_metadata_distribution, name);

        return result;
    } else {
        PyObject *package_name = PyTuple_GET_ITEM(metadata_value_item, 0);
        PyObject *metadata = PyTuple_GET_ITEM(metadata_value_item, 1);
        PyObject *entry_points = PyTuple_GET_ITEM(metadata_value_item, 2);

        struct Nuitka_MetaPathBasedLoaderEntry *entry =
            findEntry(Nuitka_String_AsString_Unchecked(package_name), internal);

        if (unlikely(entry == NULL)) {
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_RuntimeError,
                                                "cannot locate package '%s' associated with metadata",
                                                Nuitka_String_AsString(package_name));

            return NULL;
        }

        PyObject *module_dir = getModuleDirectory(tstate, entry, package_name);
        if (unlikely(module_dir == NULL)) {
            return NULL;
        }

        PyObject *args[4] = {package_name, module_dir, metadata, entry_points};
        PyObject *result = CALL_FUNCTION_WITH_ARGS4(tstate, nuitka_distribution_type, args);
        Py_DECREF(module_dir);
        return result;
    }
}

#if PYTHON_VERSION >= 0x3a0
// Observe the same normalized-name deduplication as importlib.metadata.entry_points:
// the first distribution of each normalized name supplies all its entry points.
static bool addDistributionEntryPoints(PyThreadState *tstate, PyObject *result, PyObject *seen,
                                       PyObject *distribution) {
    PyObject *name = LOOKUP_ATTRIBUTE(tstate, distribution, const_str_plain__normalized_name);
    if (unlikely(name == NULL)) {
        return false;
    }

    int contains = PySet_Contains(seen, name);
    if (unlikely(contains < 0)) {
        Py_DECREF(name);
        return false;
    }

    if (contains != 0) {
        Py_DECREF(name);
        return true;
    }

    int added = PySet_Add(seen, name);
    Py_DECREF(name);

    if (unlikely(added < 0)) {
        return false;
    }

    PyObject *entry_points = LOOKUP_ATTRIBUTE(tstate, distribution, const_str_plain_entry_points);
    if (unlikely(entry_points == NULL)) {
        return false;
    }

    // Consume this iterable before proceeding to the next distribution.
    PyObject *iterator = MAKE_ITERATOR(tstate, entry_points);
    Py_DECREF(entry_points);
    if (unlikely(iterator == NULL)) {
        return false;
    }

    PyObject *entry_point;
    while ((entry_point = ITERATOR_NEXT(iterator)) != NULL) {
        bool status = LIST_APPEND0(result, entry_point);
        Py_DECREF(entry_point);

        if (unlikely(!status)) {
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

static bool addFinderEntryPoints(PyThreadState *tstate, PyObject *result, PyObject *seen, PyObject *finder,
                                 PyObject *context) {
    if (Py_TYPE(finder) == &Nuitka_Loader_Type) {
        // Only the directly compiled entry_points call uses this internal
        // metadata lookup. Do not change the generic find_distributions
        // permission or the module import machinery.
        Py_ssize_t pos = 0;
        PyObject *distribution_name;

        while (Nuitka_DistributionNext(&pos, &distribution_name)) {
            PyObject *distribution = Nuitka_Distribution_New(tstate, distribution_name, true);
            if (unlikely(distribution == NULL)) {
                return false;
            }

            bool status = addDistributionEntryPoints(tstate, result, seen, distribution);
            Py_DECREF(distribution);
            if (unlikely(!status)) {
                return false;
            }
        }

        return true;
    }

    // As with Distribution.discover, other meta path finders may supply
    // distributions. The context and ordering are the same as for them.
    PyObject *resolver = LOOKUP_ATTRIBUTE(tstate, finder, const_str_plain_find_distributions);
    if (resolver == NULL) {
        if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
            return true;
        }

        return false;
    }

    int truth = CHECK_IF_TRUE(resolver);
    if (truth <= 0) {
        Py_DECREF(resolver);
        return truth == 0;
    }

    PyObject *distributions = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, resolver, context);
    Py_DECREF(resolver);
    if (unlikely(distributions == NULL)) {
        return false;
    }

    PyObject *iterator = MAKE_ITERATOR(tstate, distributions);
    Py_DECREF(distributions);
    if (unlikely(iterator == NULL)) {
        return false;
    }

    PyObject *distribution;
    while ((distribution = ITERATOR_NEXT(iterator)) != NULL) {
        bool status = addDistributionEntryPoints(tstate, result, seen, distribution);
        Py_DECREF(distribution);
        if (unlikely(!status)) {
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

PyObject *Nuitka_ImportlibMetadata_EntryPoints(PyThreadState *tstate, PyObject *params) {
    PyObject *metadata = IMPORT_HARD_IMPORTLIB__METADATA();

    PyObject *finder_type = LOOKUP_ATTRIBUTE(tstate, metadata, const_str_plain_DistributionFinder);
    if (unlikely(finder_type == NULL)) {
        return NULL;
    }

    PyObject *context_type = LOOKUP_ATTRIBUTE(tstate, finder_type, const_str_plain_Context);
    Py_DECREF(finder_type);
    if (unlikely(context_type == NULL)) {
        return NULL;
    }

    PyObject *context = CALL_FUNCTION_NO_ARGS(tstate, context_type);
    Py_DECREF(context_type);
    if (unlikely(context == NULL)) {
        return NULL;
    }

    PyObject *iterator = MAKE_ITERATOR(tstate, Nuitka_SysGetObject("meta_path"));
    if (unlikely(iterator == NULL)) {
        Py_DECREF(context);
        return NULL;
    }

    PyObject *seen = PySet_New(NULL);
    PyObject *entry_points = MAKE_LIST_EMPTY(tstate, 0);
    CHECK_OBJECT(seen);
    CHECK_OBJECT(entry_points);

    bool status = true;
    PyObject *finder;
    while ((finder = ITERATOR_NEXT(iterator)) != NULL) {
        status = addFinderEntryPoints(tstate, entry_points, seen, finder, context);
        Py_DECREF(finder);
        if (unlikely(!status)) {
            break;
        }
    }
    Py_DECREF(iterator);
    Py_DECREF(context);
    Py_DECREF(seen);

    if (unlikely(!status || (HAS_ERROR_OCCURRED(tstate) && !CHECK_AND_CLEAR_STOP_ITERATION_OCCURRED(tstate)))) {
        Py_DECREF(entry_points);
        return NULL;
    }

    // Retain the Python version's own EntryPoints/SelectableGroups semantics
    // for filtering, order, and return type.
#if PYTHON_VERSION < 0x3c0
    PyObject *groups_type = LOOKUP_ATTRIBUTE(tstate, metadata, const_str_plain_SelectableGroups);
    PyObject *constructor = groups_type != NULL ? LOOKUP_ATTRIBUTE(tstate, groups_type, const_str_plain_load) : NULL;
    Py_XDECREF(groups_type);
#else
    PyObject *constructor = LOOKUP_ATTRIBUTE(tstate, metadata, const_str_plain_EntryPoints);
#endif

    PyObject *groups = constructor != NULL ? CALL_FUNCTION_WITH_SINGLE_ARG(tstate, constructor, entry_points) : NULL;
    Py_XDECREF(constructor);
    Py_DECREF(entry_points);
    if (unlikely(groups == NULL)) {
        return NULL;
    }

    PyObject *select = LOOKUP_ATTRIBUTE(tstate, groups, const_str_plain_select);
    Py_DECREF(groups);
    if (unlikely(select == NULL)) {
        return NULL;
    }

    PyObject *result = CALL_FUNCTION_WITH_KW_ARGS(tstate, select, params);
    Py_DECREF(select);
    return result;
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
