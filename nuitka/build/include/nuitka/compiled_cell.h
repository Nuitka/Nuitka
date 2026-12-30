//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_COMPILED_CELL_H__
#define __NUITKA_COMPILED_CELL_H__

// Binary-compatible with PyCellObject.

/* This file is included from another C file, help IDEs to still parse it on its own. */
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

extern PyTypeObject Nuitka_Cell_Type;

static inline bool Nuitka_Cell_Check(PyObject *obj) { return Py_TYPE(obj) == &Nuitka_Cell_Type; }
static inline bool Nuitka_CellOrPyCell_Check(PyObject *obj) { return Nuitka_Cell_Check(obj) || PyCell_Check(obj); }

struct Nuitka_CellObject {
    PyObject_HEAD

        PyObject *ob_ref;
};

// New0 borrows value (increfs it); New1 steals a reference to value.
extern struct Nuitka_CellObject *Nuitka_Cell_NewEmpty(void);
extern struct Nuitka_CellObject *Nuitka_Cell_New0(PyObject *value);
extern struct Nuitka_CellObject *Nuitka_Cell_New1(PyObject *value);

#ifdef __NUITKA_NO_ASSERT__
#define Nuitka_Cell_GET(cell) (((struct Nuitka_CellObject *)(cell))->ob_ref)
#else
#define Nuitka_Cell_GET(cell)                                                                                          \
    (CHECK_OBJECT(cell), assert(Nuitka_Cell_Check((PyObject *)cell)), (((struct Nuitka_CellObject *)(cell))->ob_ref))
#endif

NUITKA_MAY_BE_UNUSED static inline PyObject *Nuitka_CellOrPyCell_GetRef(PyObject *cell) {
    CHECK_OBJECT(cell);
    assert(Nuitka_CellOrPyCell_Check(cell));

#ifdef Py_GIL_DISABLED
    return PyCell_GetRef((PyCellObject *)cell);
#else
    return Py_XNewRef(((struct Nuitka_CellObject *)cell)->ob_ref);
#endif
}

NUITKA_MAY_BE_UNUSED static inline bool Nuitka_CellOrPyCell_IsEmpty(PyObject *cell) {
    CHECK_OBJECT(cell);
    assert(Nuitka_CellOrPyCell_Check(cell));

#ifdef Py_GIL_DISABLED
    bool result;
    Py_BEGIN_CRITICAL_SECTION(cell);
    result = ((struct Nuitka_CellObject *)cell)->ob_ref == NULL;
    Py_END_CRITICAL_SECTION();
    return result;
#else
    return ((struct Nuitka_CellObject *)cell)->ob_ref == NULL;
#endif
}

#if _DEBUG_REFCOUNTS
extern int count_active_Nuitka_Cell_Type;
extern int count_allocated_Nuitka_Cell_Type;
extern int count_released_Nuitka_Cell_Type;
#endif

NUITKA_MAY_BE_UNUSED static inline void Nuitka_Cell_SET(struct Nuitka_CellObject *cell_object, PyObject *value) {
    CHECK_OBJECT_X(value);
    CHECK_OBJECT(cell_object);

    assert(Nuitka_Cell_Check((PyObject *)cell_object));
    cell_object->ob_ref = value;
}

NUITKA_MAY_BE_UNUSED static inline PyObject *Nuitka_CellOrPyCell_SwapTakeRef(PyObject *cell, PyObject *value) {
    CHECK_OBJECT_X(value);
    CHECK_OBJECT(cell);

    assert(Nuitka_CellOrPyCell_Check(cell));
#ifdef Py_GIL_DISABLED
    return PyCell_SwapTakeRef((PyCellObject *)cell, value);
#else
    PyObject *old = ((struct Nuitka_CellObject *)cell)->ob_ref;
    ((struct Nuitka_CellObject *)cell)->ob_ref = value;
    return old;
#endif
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_CellOrPyCell_SetTakeRef(PyObject *cell, PyObject *value) {
    PyObject *old = Nuitka_CellOrPyCell_SwapTakeRef(cell, value);
    Py_XDECREF(old);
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
