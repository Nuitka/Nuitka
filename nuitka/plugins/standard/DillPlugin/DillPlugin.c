//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// C code for use when the dill-plugin is active

#include "nuitka/prelude.h"

void registerDillPluginTables(PyThreadState *tstate, PyObject *module_name, PyMethodDef *reduce_compiled_function,
                              PyMethodDef *create_compiled_function) {
    CHECK_OBJECT(module_name);
    assert(Nuitka_String_Check(module_name));
    CHECK_OBJECT(dict_builtin);

    PyObject *key = Nuitka_String_FromString("compiled_function_tables");
    CHECK_OBJECT(key);

    PyObject *function_tables = GET_STRING_DICT_VALUE1(tstate, dict_builtin, (Nuitka_StringObject *)key);

    if (function_tables == NULL) {
        PyObject *new_tables = MAKE_DICT_EMPTY(tstate);
        function_tables = DICT_SETDEFAULT3(tstate, (PyObject *)dict_builtin, key, new_tables);
        Py_DECREF(new_tables);
        CHECK_OBJECT(function_tables);
    }

    Py_DECREF(key);

    assert(PyDict_Check(function_tables));

    PyObject *funcs = MAKE_TUPLE2_0(tstate, PyCFunction_New(reduce_compiled_function, NULL),
                                    PyCFunction_New(create_compiled_function, NULL));

    DICT_SET_ITEM1_INFALLIBLE(tstate, function_tables, module_name, funcs);
    Py_DECREF(function_tables);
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
