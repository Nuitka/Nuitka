//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_COMPILED_FUNCTION_H__
#define __NUITKA_COMPILED_FUNCTION_H__

#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

struct Nuitka_FunctionObject;

typedef PyObject *(*function_impl_code)(PyThreadState *tstate, struct Nuitka_FunctionObject const *, PyObject **);

struct Nuitka_FunctionObject {
    PyObject_VAR_HEAD

        PyObject *m_name;

    PyObject *m_module;
    // The writable __module__ attribute is independent of the owning module.
    PyObject *m_module_name;
    PyObject *m_doc;

    PyCodeObject *m_code_object;
    Py_ssize_t m_args_overall_count;
    Py_ssize_t m_args_positional_count;
    Py_ssize_t m_args_keywords_count;
    bool m_args_simple;
    Py_ssize_t m_args_star_list_index;
    Py_ssize_t m_args_star_dict_index;

#if PYTHON_VERSION >= 0x380
    Py_ssize_t m_args_pos_only_count;
#endif

    // Direct pointer to co_varnames (< 3.11) or co_localsplusnames (3.11+) items.
    PyObject **m_varnames;

    function_impl_code m_c_code;

#if PYTHON_VERSION >= 0x380
    vectorcallfunc m_vectorcall;
#endif

    PyObject *m_dict;
    PyObject *m_weakrefs;

    // Tuple of positional defaults (__defaults__), or Py_None.
    PyObject *m_defaults;

#if PYTHON_VERSION >= 0x300
    // Dict of keyword-only defaults (__kwdefaults__), or NULL.
    PyObject *m_kwdefaults;

    PyObject *m_annotations;
#endif

#if PYTHON_VERSION >= 0x3e0
    PyObject *m_annotate;
#endif

#if PYTHON_VERSION >= 0x300
    PyObject *m_qualname;
#endif

#if PYTHON_VERSION >= 0x3c0
    PyObject *m_type_params;
#endif

    PyObject *m_constant_return_value;

    Nuitka_ObjectCounter_t m_counter;

    Py_ssize_t m_closure_given;
    struct Nuitka_CellObject *m_closure[1];
};

extern PyTypeObject Nuitka_Function_Type;

#if PYTHON_VERSION < 0x300
extern struct Nuitka_FunctionObject *Nuitka_Function_New(function_impl_code c_code, PyObject *name,
                                                         PyCodeObject *code_object, PyObject *defaults,
                                                         PyObject *module, PyObject *doc,
                                                         struct Nuitka_CellObject **closure, Py_ssize_t closure_given);
#else
extern struct Nuitka_FunctionObject *Nuitka_Function_New(function_impl_code c_code, PyObject *name, PyObject *qualname,
                                                         PyCodeObject *code_object, PyObject *defaults,
                                                         PyObject *kw_defaults, PyObject *annotations, PyObject *module,
                                                         PyObject *doc, struct Nuitka_CellObject **closure,
                                                         Py_ssize_t closure_given, PyObject *type_params);
#endif

extern void Nuitka_Function_EnableConstReturnTrue(struct Nuitka_FunctionObject *function);

extern void Nuitka_Function_EnableConstReturnFalse(struct Nuitka_FunctionObject *function);

extern void Nuitka_Function_EnableConstReturnGeneric(struct Nuitka_FunctionObject *function, PyObject *value);

#if PYTHON_VERSION >= 0x3e0
extern int Nuitka_NormalizeForceCAnnotateFormat(PyThreadState *tstate, PyObject *format);
extern PyObject *Nuitka_FormatEvaluateStringResult(PyThreadState *tstate, PyObject *value);
extern PyObject *Nuitka_FormatAnnotateStringResult(PyThreadState *tstate, PyObject *annotations);
#endif

#ifdef _NUITKA_PLUGIN_DILL_ENABLED
extern PyObject *Nuitka_Function_GetFunctionState(struct Nuitka_FunctionObject *function,
                                                  function_impl_code const *function_table);
extern struct Nuitka_FunctionObject *
Nuitka_Function_CreateFunctionViaCodeIndex(PyObject *module, PyObject *function_qualname, PyObject *function_index,
                                           PyObject *code_object_desc, PyObject *constant_return_value,
                                           PyObject *defaults, PyObject *kw_defaults, PyObject *doc, PyObject *closure,
                                           PyObject *annotations, PyObject *func_dict, PyObject *func_module_name,
                                           function_impl_code const *function_table, int function_table_size);
extern PyObject *Nuitka_Function_ExtractCodeObjectDescription(PyThreadState *tstate,
                                                              struct Nuitka_FunctionObject *function);
#endif

static inline bool Nuitka_Function_Check(PyObject *obj) { return Py_TYPE(obj) == &Nuitka_Function_Type; }

PyObject *Nuitka_CallLargeFunctionWithDefaults(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                               PyObject *obj, PyObject *const *args, Py_ssize_t args_size);

PyObject *Nuitka_CallFunctionWithDefaults(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                          PyObject **python_pars, Py_ssize_t given);

// MSVC reports C4789 after inlining even when the small array is unreachable.
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4789)
#endif
static inline Py_ssize_t Nuitka_CopyPositionalArgs(PyObject **python_pars, PyObject *obj, PyObject *const *args,
                                                   Py_ssize_t args_size) {
    Py_ssize_t offset = obj != NULL;
    if (obj != NULL) {
        python_pars[0] = Py_NewRef(obj);
    }

    for (Py_ssize_t i = 0; i < args_size; i++) {
        python_pars[i + offset] = Py_NewRef(args[i]);
    }

    return args_size + offset;
}
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

static inline Py_ALWAYS_INLINE PyObject *
Nuitka_CallSimpleFunctionWithDefaults(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                      PyObject *obj, PyObject *const *args, Py_ssize_t args_size) {
    assert(function->m_args_simple);
    assert(args_size + (obj != NULL) <= function->m_args_positional_count);

    if (unlikely(function->m_args_positional_count > _PY_FASTCALL_SMALL_STACK)) {
        return Nuitka_CallLargeFunctionWithDefaults(tstate, function, obj, args, args_size);
    }

    PyObject *python_pars[_PY_FASTCALL_SMALL_STACK];
    Py_ssize_t given = Nuitka_CopyPositionalArgs(python_pars, obj, args, args_size);
    return Nuitka_CallFunctionWithDefaults(tstate, function, python_pars, given);
}

PyObject *Nuitka_CallFunctionPosArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                     PyObject *const *args, Py_ssize_t args_size);

PyObject *Nuitka_CallFunctionVectorcall(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                        PyObject *const *args, Py_ssize_t args_size, PyObject *const *kw_names,
                                        Py_ssize_t kw_size);
PyObject *Nuitka_CallFunctionPosArgsKwArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                           PyObject *const *args, Py_ssize_t args_size, PyObject *kw);
PyObject *Nuitka_CallFunctionPosArgsKwSplit(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                            PyObject *const *args, Py_ssize_t args_size, PyObject *const *kw_values,
                                            PyObject *kw_names);

PyObject *Nuitka_CallMethodFunctionPosArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                           PyObject *obj, PyObject *const *args, Py_ssize_t args_size);

static inline PyObject *Nuitka_CallMethodFunctionNoArgs(PyThreadState *tstate,
                                                        struct Nuitka_FunctionObject const *function, PyObject *obj) {
    return Nuitka_CallMethodFunctionPosArgs(tstate, function, obj, NULL, 0);
}

PyObject *Nuitka_CallMethodFunctionPosArgsKwArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                 PyObject *obj, PyObject *const *args, Py_ssize_t args_size,
                                                 PyObject *kw);

#if _DEBUG_REFCOUNTS
extern int count_active_Nuitka_Function_Type;
extern int count_allocated_Nuitka_Function_Type;
extern int count_released_Nuitka_Function_Type;
#endif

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
