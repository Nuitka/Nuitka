//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This implements the resource reader of C compiled modules and
// shared library extension modules bundled for standalone mode with
// newer Python.

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#include "nuitka/unfreezing.h"

static char const *_kw_list_get_data[2];
#endif

static void Nuitka_LoaderEntryDisplayName(struct Nuitka_MetaPathBasedLoaderEntry const *entry, char *buffer,
                                          size_t buffer_size);
static PyObject *getModuleDirectory(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                    PyObject *module_name);

#if PYTHON_VERSION >= 0x370

struct Nuitka_ResourceReaderObject {
    PyObject_HEAD

        // The loader entry, to know what this is about exactly.
        struct Nuitka_MetaPathBasedLoaderEntry const *m_loader_entry;

    // The runtime name of the module, if known.
    PyObject *m_module_name;
};

static void Nuitka_ResourceReader_tp_dealloc(PyObject *self) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)self;

    Nuitka_GC_UnTrack(self);
    Py_XDECREF(reader->m_module_name);
    PyObject_GC_Del(reader);
}

static PyObject *Nuitka_ResourceReader_tp_repr(PyObject *self) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)self;

    char display_name[NUITKA_LOADER_NAME_MAX_LEN];
    Nuitka_LoaderEntryDisplayName(reader->m_loader_entry, display_name, sizeof(display_name));

    return PyUnicode_FromFormat("<nuitka_resource_reader for '%s'>", display_name);
}

static int Nuitka_ResourceReader_tp_traverse(PyObject *self, visitproc visit, void *arg) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)self;

    if (reader->m_module_name != NULL && !Nuitka_String_CheckExact(reader->m_module_name)) {
        Py_VISIT(reader->m_module_name);
    }

    return 0;
}

static PyObject *_Nuitka_ResourceReader_resource_path(PyThreadState *tstate, struct Nuitka_ResourceReaderObject *reader,
                                                      PyObject *resource) {
    PyObject *dir_name = getModuleDirectory(tstate, reader->m_loader_entry, reader->m_module_name);

    if (unlikely(dir_name == NULL)) {
        return NULL;
    }

    PyObject *result = JOIN_PATH2(dir_name, resource);
    Py_DECREF(dir_name);

    return result;
}

static PyObject *Nuitka_ResourceReader_resource_path(PyObject *reader_obj, PyObject *args, PyObject *kwds) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)reader_obj;
    PyObject *resource;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:resource_path", (char **)_kw_list_get_data, &resource);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    return _Nuitka_ResourceReader_resource_path(tstate, reader, resource);
}

static PyObject *Nuitka_ResourceReader_open_resource(PyObject *reader_obj, PyObject *args, PyObject *kwds) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)reader_obj;
    PyObject *resource;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:open_resource", (char **)_kw_list_get_data, &resource);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    PyObject *filename = _Nuitka_ResourceReader_resource_path(tstate, reader, resource);
    if (unlikely(filename == NULL)) {
        return NULL;
    }

    PyObject *result = BUILTIN_OPEN_BINARY_READ_SIMPLE(tstate, filename);
    Py_DECREF(filename);
    return result;
}

static PyObject *Nuitka_ResourceReader_is_resource(PyObject *reader_obj, PyObject *args, PyObject *kwds) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)reader_obj;
    PyObject *resource;

    int res = PyArg_ParseTupleAndKeywords(args, kwds, "O:is_resource", (char **)_kw_list_get_data, &resource);

    if (unlikely(res == 0)) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();

    PyObject *filename = _Nuitka_ResourceReader_resource_path(tstate, reader, resource);
    if (unlikely(filename == NULL)) {
        return NULL;
    }

    PyObject *result = OS_PATH_FILE_ISFILE(tstate, filename);
    Py_DECREF(filename);
    return result;
}

static PyObject *Nuitka_ResourceReader_contents(PyObject *reader_obj, PyObject *args, PyObject *kwds) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)reader_obj;

    PyThreadState *tstate = PyThreadState_GET();

    PyObject *dir_name = getModuleDirectory(tstate, reader->m_loader_entry, reader->m_module_name);

    if (unlikely(dir_name == NULL)) {
        return NULL;
    }

    PyObject *result = OS_LISTDIR(tstate, dir_name);
    Py_DECREF(dir_name);
    return result;
}

#include "MetaPathBasedLoaderResourceReaderFiles.c"

static PyObject *Nuitka_ResourceReader_files(PyObject *reader_obj, PyObject *args, PyObject *kwds) {
    struct Nuitka_ResourceReaderObject *reader = (struct Nuitka_ResourceReaderObject *)reader_obj;

    PyThreadState *tstate = PyThreadState_GET();
    return Nuitka_ResourceReaderFiles_New(tstate, reader->m_loader_entry, reader->m_module_name, const_str_empty);
}

static PyMethodDef Nuitka_ResourceReader_methods[] = {
    {"resource_path", CAST_METHOD_KW(Nuitka_ResourceReader_resource_path), METH_VARARGS | METH_KEYWORDS, NULL},
    {"open_resource", CAST_METHOD_KW(Nuitka_ResourceReader_open_resource), METH_VARARGS | METH_KEYWORDS, NULL},
    {"is_resource", CAST_METHOD_KW(Nuitka_ResourceReader_is_resource), METH_VARARGS | METH_KEYWORDS, NULL},
    {"contents", CAST_METHOD_KW(Nuitka_ResourceReader_contents), METH_NOARGS, NULL},
    {"files", CAST_METHOD_KW(Nuitka_ResourceReader_files), METH_NOARGS, NULL},
    {NULL}};

static PyTypeObject Nuitka_ResourceReader_Type = {
    PyVarObject_HEAD_INIT(NULL, 0) "nuitka_resource_reader",
    sizeof(struct Nuitka_ResourceReaderObject),      // tp_basicsize
    0,                                               // tp_itemsize
    (destructor)Nuitka_ResourceReader_tp_dealloc,    // tp_dealloc
    0,                                               // tp_print
    0,                                               // tp_getattr
    0,                                               // tp_setattr
    0,                                               // tp_reserved
    (reprfunc)Nuitka_ResourceReader_tp_repr,         // tp_repr
    0,                                               // tp_as_number
    0,                                               // tp_as_sequence
    0,                                               // tp_as_mapping
    0,                                               // tp_hash
    0,                                               // tp_call
    0,                                               // tp_str
    0,                                               // tp_getattro (PyObject_GenericGetAttr)
    0,                                               // tp_setattro
    0,                                               // tp_as_buffer
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC,         // tp_flags
    0,                                               // tp_doc
    (traverseproc)Nuitka_ResourceReader_tp_traverse, // tp_traverse
    0,                                               // tp_clear
    0,                                               // tp_richcompare
    0,                                               // tp_weaklistoffset
    0,                                               // tp_iter
    0,                                               // tp_iternext
    Nuitka_ResourceReader_methods,                   // tp_methods
    0,                                               // tp_members
    0,                                               // tp_getset
};

static PyObject *Nuitka_ResourceReader_New(struct Nuitka_MetaPathBasedLoaderEntry const *entry, PyObject *module_name) {
    struct Nuitka_ResourceReaderObject *result;

    result = (struct Nuitka_ResourceReaderObject *)Nuitka_GC_New(&Nuitka_ResourceReader_Type);
    Nuitka_GC_Track(result);

    result->m_loader_entry = entry;
    result->m_module_name = module_name;
    Py_XINCREF(result->m_module_name);

    return (PyObject *)result;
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
