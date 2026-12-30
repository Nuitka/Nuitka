//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_CHECKERS_H__
#define __NUITKA_CHECKERS_H__

#ifdef __IDE_ONLY__
#include "nuitka/cpython_api_compat.h"
#include "nuitka/defines.h"
#ifdef Py_GIL_DISABLED
#include <pyatomic.h>
#endif
#endif

NUITKA_MAY_BE_UNUSED static inline bool Nuitka_CheckObjectRefcnt(PyObject *value) {
#ifdef Py_GIL_DISABLED
    uint32_t local = _Py_atomic_load_uint32_relaxed(&value->ob_ref_local);

    if (local == _Py_IMMORTAL_REFCNT_LOCAL) {
        return true;
    }

    Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&value->ob_ref_shared);
    Py_ssize_t shared_refcnt = Py_ARITHMETIC_RIGHT_SHIFT(Py_ssize_t, shared, _Py_REF_SHARED_SHIFT);

    if (likely((Py_ssize_t)local + shared_refcnt > 0)) {
        return true;
    }

    // Under free-threading, biased reference count merges zero ob_ref_local
    // before updating ob_ref_shared with _Py_REF_MERGED, and two-field reads
    // can tear across threads. Only merged counts, objects owned by the
    // current thread, or shared deltas impossible for any 32-bit local count
    // (such as freed memory fills) are definite failures.
    if ((shared & _Py_REF_SHARED_FLAG_MASK) == _Py_REF_MERGED || _Py_IsOwnedByCurrentThread(value)) {
        return false;
    }

#if PY_SSIZE_T_MAX > UINT32_MAX
    if (shared_refcnt <= -(Py_ssize_t)UINT32_MAX) {
        return false;
    }
#endif

    return true;
#else
    return Py_REFCNT(value) > 0;
#endif
}

#ifdef Py_GIL_DISABLED
#define CHECK_OBJECT(value) (assert((value) != NULL), assert(Nuitka_CheckObjectRefcnt(_PyObject_CAST(value))))
#define CHECK_OBJECT_X(value) (assert((value) == NULL || Nuitka_CheckObjectRefcnt(_PyObject_CAST(value))))
#else
#define CHECK_OBJECT(value) (assert((value) != NULL), assert(Py_REFCNT(value) > 0))
#define CHECK_OBJECT_X(value) (assert((value) == NULL || Py_REFCNT(value) > 0))
#endif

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
