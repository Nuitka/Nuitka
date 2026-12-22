//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_CHECKERS_H__
#define __NUITKA_CHECKERS_H__

#ifdef __IDE_ONLY__
#include "nuitka/cpython_api_compat.h"
#endif
#define CHECK_OBJECT(value) (assert((value) != NULL), assert(Py_REFCNT(value) > 0))
#define CHECK_OBJECT_X(value) (assert((value) == NULL || Py_REFCNT(value) > 0))

// The free-threaded garbage collector can traverse objects whose refcount
// reached zero after merging the owning thread's queued references.
#ifdef Py_GIL_DISABLED
#define CHECK_OBJECT_GC_TRAVERSE(value) (assert((value) != NULL), assert(Py_REFCNT(value) >= 0))
#else
#define CHECK_OBJECT_GC_TRAVERSE(value) CHECK_OBJECT(value)
#endif

#ifndef __NUITKA_NO_ASSERT__
#define CHECK_OBJECTS(values, count)                                                                                   \
    {                                                                                                                  \
        for (int i = 0; i < count; i++) {                                                                              \
            CHECK_OBJECT((values)[i]);                                                                                 \
        }                                                                                                              \
    }
#else
#define CHECK_OBJECTS(values, count)
#endif

extern void CHECK_OBJECT_DEEP(PyObject *value);
extern void CHECK_OBJECT_DEEP_NAMED(char const *name, PyObject *value);
extern void CHECK_OBJECTS_DEEP(PyObject *const *values, Py_ssize_t size);

extern bool Nuitka_Type_IsSubtype(PyTypeObject *a, PyTypeObject *b);

#if PYTHON_VERSION >= 0x3e0
extern PyObject *Nuitka_PyType_GetFullyQualifiedName(PyTypeObject *type);
#endif

static inline int Nuitka_PyObject_TypeCheck(PyObject *obj, PyTypeObject *type) {
    return Py_TYPE(obj) == type || Nuitka_Type_IsSubtype(Py_TYPE(obj), type);
}

extern int Nuitka_Object_IsInstance(PyThreadState *tstate, PyObject *instance, PyObject *cls);
extern int Nuitka_Object_IsSubclass(PyThreadState *tstate, PyObject *derived, PyObject *cls);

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
