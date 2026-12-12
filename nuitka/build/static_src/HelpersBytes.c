//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

#if PYTHON_VERSION >= 0x300

// Avoid trailing struct alignment padding after ob_sval[1]; +1 reserves the NUL terminator.
#define PyBytesObject_SIZE (offsetof(PyBytesObject, ob_sval) + 1)

#if NUITKA_BYTES_HAS_FREELIST

#if PYTHON_VERSION < 0x3b0
static struct _Py_bytes_state *Nuitka_Py_get_bytes_state(void) {
    PyInterpreterState *interp = _PyInterpreterState_GET();
    return &interp->bytes;
}
#elif PYTHON_VERSION < 0x3c0
#define BYTES_CHARACTERS _Py_SINGLETON(bytes_characters)
#define BYTES_CHARACTER(ch) ((PyBytesObject *)&(BYTES_CHARACTERS[ch]));
#define BYTES_EMPTY (&_Py_SINGLETON(bytes_empty))
#else
#define BYTES_CHARACTERS (Nuitka_PyRuntime__static_objects->singletons.bytes_characters)
#define BYTES_CHARACTER(ch) ((PyBytesObject *)&(BYTES_CHARACTERS[ch]));
#define BYTES_EMPTY (&Nuitka_PyRuntime__static_objects->singletons.bytes_empty)
#endif

PyObject *Nuitka_Bytes_New(Py_ssize_t size) {
    assert(size >= 0);

    PyBytesObject *op = (PyBytesObject *)NuitkaObject_Malloc(PyBytesObject_SIZE + size);
    assert(op != NULL);

    Py_SET_TYPE(op, &PyBytes_Type);
    Py_SET_SIZE(op, size);

    Nuitka_Py_NewReference((PyObject *)op);

    op->ob_shash = -1;
    op->ob_sval[size] = '\0';

    return (PyObject *)op;
}

PyObject *Nuitka_Bytes_FromStringAndSize(const char *data, Py_ssize_t size) {
    assert(size >= 0);
    PyBytesObject *op;

    if (size == 1) {
        // For Python3.10 we can use the internal cache.
#if PYTHON_VERSION < 0x3b0
        struct _Py_bytes_state *state = Nuitka_Py_get_bytes_state();

        op = state->characters[*data & UCHAR_MAX];

        if (op != NULL) {
            Py_INCREF(op);
            return (PyObject *)op;
        }
#else
        op = BYTES_CHARACTER(*data & 255);
        Py_INCREF(op);
        return (PyObject *)op;
#endif
    }

    if (size == 0) {
#if PYTHON_VERSION < 0x3b0
        struct _Py_bytes_state *state = Nuitka_Py_get_bytes_state();

        assert(state->empty_string != NULL);
        Py_INCREF(state->empty_string);

        return state->empty_string;
#else
        Py_INCREF(BYTES_EMPTY);
        return (PyObject *)BYTES_EMPTY;

#endif
    }

    op = (PyBytesObject *)NuitkaObject_Malloc(PyBytesObject_SIZE + size);
    assert(op != NULL);

    Py_SET_TYPE(op, &PyBytes_Type);
    Py_SET_SIZE(op, size);

    Nuitka_Py_NewReference((PyObject *)op);

    op->ob_shash = -1;
    memcpy(op->ob_sval, data, size);
    op->ob_sval[size] = '\0';

#if PYTHON_VERSION < 0x3b0
    // For Python3.10 we might have to populate the cache.
    if (size == 1) {
        struct _Py_bytes_state *state = Nuitka_Py_get_bytes_state();
        Py_INCREF(op);
        state->characters[*data & UCHAR_MAX] = op;
    }
#endif

    return (PyObject *)op;
}

#endif

void Nuitka_Bytes_AsStringAndSize(PyObject *obj, char **s, Py_ssize_t *len) {
    CHECK_OBJECT(obj);
    assert(s != NULL);
    assert(len != NULL);
    assert(PyBytes_Check(obj));

    *s = PyBytes_AS_STRING(obj);
    *len = PyBytes_GET_SIZE(obj);
}

char *Nuitka_Bytes_AsString(PyObject *obj) {
    CHECK_OBJECT(obj);
    assert(PyBytes_Check(obj));

    return PyBytes_AS_STRING(obj);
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
