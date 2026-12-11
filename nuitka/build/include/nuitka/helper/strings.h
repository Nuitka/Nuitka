//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_HELPER_STRINGS_H__
#define __NUITKA_HELPER_STRINGS_H__

#ifdef __IDE_ONLY__
#include "nuitka/cpython_api_compat.h"
#endif

#if PYTHON_VERSION < 0x300
extern PyObject *STR_JOIN(PyThreadState *tstate, PyObject *str, PyObject *iterable);
extern PyObject *STR_CONCAT(PyThreadState *tstate, PyObject *left, PyObject *right);
#endif

extern PyObject *UNICODE_JOIN(PyThreadState *tstate, PyObject *str, PyObject *iterable);
extern PyObject *UNICODE_PARTITION(PyThreadState *tstate, PyObject *str, PyObject *sep);
extern PyObject *UNICODE_RPARTITION(PyThreadState *tstate, PyObject *str, PyObject *sep);

extern PyObject *NuitkaUnicode_FromWideChar(wchar_t const *str, Py_ssize_t size);
extern wchar_t *Nuitka_Unicode_AsWideCharString(PyThreadState *tstate, PyObject *str, Py_ssize_t *size);
extern PyObject *Nuitka_Unicode_New(Py_ssize_t size, Py_UCS4 max_char);
extern PyObject *Nuitka_PyUnicode_FromObject(PyObject *obj);
extern Py_ssize_t Nuitka_Unicode_FindChar(PyObject *str, Py_UCS4 ch, Py_ssize_t start, Py_ssize_t end, int direction);
extern PyObject *Nuitka_Unicode_Substring(PyObject *str, Py_ssize_t start, Py_ssize_t end);

/* Our own version of "PyUnicode_CompareWithASCIIString". It compares
   a unicode object with an ASCII C string, returning 0 for equality, and
   non-zero otherwise. The C string must be ASCII, and no exception is raised,
   making it suitable for error handling paths. In debug builds, non-ASCII
   arguments are rejected by an assertion.
*/
extern int Nuitka_Unicode_CompareWithASCIIString(PyObject *unicode, char const *ascii);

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
