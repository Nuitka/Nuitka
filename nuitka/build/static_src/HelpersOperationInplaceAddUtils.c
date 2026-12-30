//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// TODO: Generate specialized in-place add slots too.

#if defined(__IDE_ONLY__)
#include "nuitka/prelude.h"
#endif

#if PYTHON_VERSION < 0x300
#include <stddef.h>

#define PyStringObject_SIZE (offsetof(PyStringObject, ob_sval) + 1)

NUITKA_MAY_BE_UNUSED static bool STRING_RESIZE(PyObject **value, Py_ssize_t newsize) {
    assert(newsize >= 0);

    if (unlikely((size_t)newsize > (size_t)PY_SSIZE_T_MAX - PyStringObject_SIZE)) {
        PyErr_NoMemory();

        return false;
    }

    PyObject *old_value = *value;

    _Py_DEC_REFTOTAL;
    _Py_ForgetReference(old_value);

    PyObject *new_value = (PyObject *)NuitkaObject_Realloc((char *)old_value, PyStringObject_SIZE + newsize);

    if (unlikely(new_value == NULL)) {
        Nuitka_Py_NewReference(old_value);
        PyErr_NoMemory();

        return false;
    }

    Nuitka_Py_NewReference(new_value);

    PyStringObject *sv = (PyStringObject *)new_value;
    Py_SIZE(sv) = newsize;

    sv->ob_sval[newsize] = '\0';
    sv->ob_shash = -1;

    *value = new_value;
    return true;
}

NUITKA_MAY_BE_UNUSED static bool STRING_ADD_INPLACE(PyObject **operand1, PyObject *operand2) {
    assert(PyString_CheckExact(*operand1));
    assert(!PyString_CHECK_INTERNED(*operand1));
    assert(PyString_CheckExact(operand2));

    Py_ssize_t operand1_size = PyString_GET_SIZE(*operand1);
    Py_ssize_t operand2_size = PyString_GET_SIZE(operand2);

    if (unlikely(operand1_size > PY_SSIZE_T_MAX - operand2_size)) {
        PyErr_Format(PyExc_OverflowError, "strings are too large to concat");

        return false;
    }

    Py_ssize_t new_size = operand1_size + operand2_size;

    if (unlikely(STRING_RESIZE(operand1, new_size) == false)) {
        return false;
    }

    memcpy(PyString_AS_STRING(*operand1) + operand1_size, PyString_AS_STRING(operand2), operand2_size);

    return true;
}
#endif

#if PYTHON_VERSION >= 0x300
NUITKA_MAY_BE_UNUSED static bool BYTES_ADD_INCREMENTAL(PyObject **operand1, PyObject *operand2) {
    assert(PyBytes_CheckExact(*operand1));
    assert(PyBytes_CheckExact(operand2));

    Py_buffer wb;
    wb.len = -1;

    {
        NUITKA_MAY_BE_UNUSED int res = PyObject_GetBuffer(operand2, &wb, PyBUF_SIMPLE);
        assert(res == 0);
    }
    assert(wb.len >= 0);

    Py_ssize_t oldsize = PyBytes_GET_SIZE(*operand1);

    if (oldsize > PY_SSIZE_T_MAX - wb.len) {
        PyErr_NoMemory();
        PyBuffer_Release(&wb);
        return false;
    }
    if (_PyBytes_Resize(operand1, oldsize + wb.len) < 0) {
        PyBuffer_Release(&wb);
        return false;
    }

    memcpy(PyBytes_AS_STRING(*operand1) + oldsize, wb.buf, wb.len);
    PyBuffer_Release(&wb);
    return true;
}
#endif

NUITKA_MAY_BE_UNUSED static bool UNICODE_ADD_INCREMENTAL(PyThreadState *tstate, PyObject **operand1,
                                                         PyObject *operand2) {
    Py_ssize_t operand2_size = PyUnicode_GET_LENGTH(operand2);
    if (operand2_size == 0) {
        return true;
    }

#if PYTHON_VERSION < 0x300
    Py_ssize_t operand1_size = PyUnicode_GET_SIZE(*operand1);

    if (unlikely(operand1_size > PY_SSIZE_T_MAX - operand2_size)) {
        PyErr_Format(PyExc_OverflowError, "strings are too large to concat");

        return false;
    }

    Py_ssize_t new_size = operand1_size + operand2_size;

    if (unlikely(PyUnicode_Resize(operand1, new_size) != 0)) {
        return false;
    }

    memcpy(PyUnicode_AS_UNICODE(*operand1) + operand1_size, PyUnicode_AS_UNICODE(operand2),
           operand2_size * sizeof(Py_UNICODE));

    return true;
#else
    assert(!PyUnicode_CHECK_INTERNED(*operand1));

    return UNICODE_APPEND(tstate, operand1, operand2);
#endif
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
