//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

PyObject *STRING_FROM_CHAR(unsigned char c) {
    // TODO: A switch statement might be faster, because no object needs to be
    // created at all, this here is how CPython does it.
    char s[1];
    s[0] = (char)c;

    return Nuitka_String_FromStringAndSize(s, 1);
}

// TODO: Consider an interned single-char string table on Python 2.
PyObject *BUILTIN_CHR(PyThreadState *tstate, PyObject *value) {
#if PYTHON_VERSION >= 0x300
#if PYTHON_VERSION < 0x3a0
    // Older CPython rejects float values before converting, and still accepts
    // "__int__" for other types.
    if (unlikely(PyFloat_Check(value))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "integer argument expected, got float");
        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x380
    // Older CPython argument parsing converts to a C long, and then checks the
    // C int range with its own messages.
    long x = PyLong_AsLong(value);

    if (unlikely(x == -1 && HAS_ERROR_OCCURRED(tstate))) {
        return NULL;
    }

    if (unlikely(x > INT_MAX)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "signed integer is greater than maximum");
        return NULL;
    }

    if (unlikely(x < INT_MIN)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "signed integer is less than minimum");
        return NULL;
    }
#else
    // Same conversion as CPython, so non-integer values get the "TypeError"
    // message of the Python version, and errors of "__index__" propagate.
    int overflow;
    long x = Nuitka_PyLong_AsLongAndOverflow(value, &overflow);

    if (unlikely(x == -1 && HAS_ERROR_OCCURRED(tstate))) {
        return NULL;
    }

#if PYTHON_VERSION >= 0x3d0
    // Values too large are simply not in the allowed range, also those that
    // do not fit the C "int" taken by "PyUnicode_FromOrdinal".
    if (unlikely(overflow != 0 || x > INT_MAX || x < INT_MIN)) {
        x = -1;
    }
#else
    // Older CPython requires a C "int" value first.
    if (unlikely(overflow != 0 || x > INT_MAX || x < INT_MIN)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "Python int too large to convert to C int");
        return NULL;
    }
#endif
#endif
#else
    // Python2.6 truncates float values, while Python2.7 rejects them.
#if PYTHON_VERSION >= 0x270
    if (unlikely(PyFloat_Check(value))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "integer argument expected, got float");
        return NULL;
    }
#endif

    long x = PyInt_AsLong(value);

    if (unlikely(x == -1 && HAS_ERROR_OCCURRED(tstate))) {
        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x300
    if (unlikely(x < 0 || x >= 256)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "chr() arg not in range(256)");
        return NULL;
    }

    // TODO: A switch statement might be faster, because no object needs to be
    // created at all, this is how CPython does it.
    char s[1];
    s[0] = (char)x;

    return PyString_FromStringAndSize(s, 1);
#else
    PyObject *result = PyUnicode_FromOrdinal(x);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    assert(PyUnicode_Check(result));

    return result;
#endif
}

PyObject *BUILTIN_ORD(PyObject *value) {
    long result;

    if (likely(PyBytes_Check(value))) {
        Py_ssize_t size = PyBytes_GET_SIZE(value);

        if (likely(size == 1)) {
            result = (long)(((unsigned char *)PyBytes_AS_STRING(value))[0]);
        } else {
            PyErr_Format(PyExc_TypeError, "ord() expected a character, but string of length %zd found", size);
            return NULL;
        }
    } else if (PyByteArray_Check(value)) {
        Py_ssize_t size = PyByteArray_GET_SIZE(value);

        if (likely(size == 1)) {
            result = (long)(((unsigned char *)PyByteArray_AS_STRING(value))[0]);
        } else {
            PyErr_Format(PyExc_TypeError,
                         "ord() expected a character, but byte array of length "
                         "%zd found",
                         size);
            return NULL;
        }
    } else if (PyUnicode_Check(value)) {
#if PYTHON_VERSION >= 0x300
        if (unlikely(PyUnicode_READY(value) == -1)) {
            return NULL;
        }

        Py_ssize_t size = PyUnicode_GET_LENGTH(value);
#else
        Py_ssize_t size = PyUnicode_GET_SIZE(value);
#endif

        if (likely(size == 1)) {
#if PYTHON_VERSION >= 0x300
            result = (long)(PyUnicode_READ_CHAR(value, 0));
#else
            result = (long)(*PyUnicode_AS_UNICODE(value));
#endif
        } else {
            PyErr_Format(PyExc_TypeError,
                         "ord() expected a character, but unicode string of "
                         "length %zd found",
                         size);
            return NULL;
        }
    } else {
        PyErr_Format(PyExc_TypeError, "ord() expected string of length 1, but %s found", Py_TYPE(value)->tp_name);
        return NULL;
    }

    return Nuitka_PyInt_FromLong(result);
}

#if PYTHON_VERSION >= 0x300

#define _PyUnicode_UTF8_LENGTH(op) (((PyCompactUnicodeObject *)(op))->utf8_length)
#define PyUnicode_UTF8_LENGTH(op)                                                                                      \
    (assert(_PyUnicode_CHECK(op)), assert(PyUnicode_IS_READY(op)),                                                     \
     PyUnicode_IS_COMPACT_ASCII(op) ? ((PyASCIIObject *)(op))->length : _PyUnicode_UTF8_LENGTH(op))
#define _PyUnicode_WSTR(op) (((PyASCIIObject *)(op))->wstr)
#if PYTHON_VERSION < 0x3c0
#define _PyUnicode_WSTR_LENGTH(op) (((PyCompactUnicodeObject *)(op))->wstr_length)
#endif
#define _PyUnicode_LENGTH(op) (((PyASCIIObject *)(op))->length)
#define _PyUnicode_STATE(op) (((PyASCIIObject *)(op))->state)
#define _PyUnicode_HASH(op) (((PyASCIIObject *)(op))->hash)
#define _PyUnicode_KIND(op) (((PyASCIIObject *)(op))->state.kind)
#define _PyUnicode_DATA_ANY(op) (((PyUnicodeObject *)(op))->data.any)

#if PYTHON_VERSION < 0x3c0
#undef PyUnicode_READY
#define PyUnicode_READY(op) ((PyUnicode_IS_READY(op) ? 0 : _PyUnicode_Ready(op)))
#endif

#define _PyUnicode_SHARE_UTF8(op) (assert(!PyUnicode_IS_COMPACT_ASCII(op)), (_PyUnicode_UTF8(op) == PyUnicode_DATA(op)))
#define _PyUnicode_SHARE_WSTR(op) ((_PyUnicode_WSTR(unicode) == PyUnicode_DATA(op)))

#define _PyUnicode_HAS_UTF8_MEMORY(op)                                                                                 \
    ((!PyUnicode_IS_COMPACT_ASCII(op) && _PyUnicode_UTF8(op) && _PyUnicode_UTF8(op) != PyUnicode_DATA(op)))

#define _PyUnicode_HAS_WSTR_MEMORY(op)                                                                                 \
    ((_PyUnicode_WSTR(op) && (!PyUnicode_IS_READY(op) || _PyUnicode_WSTR(op) != PyUnicode_DATA(op))))

// This is available in internal headers starting in 3.15
#if PYTHON_VERSION < 0x3f0
#define _PyUnicode_CONVERT_BYTES(from_type, to_type, begin, end, to)                                                   \
    do {                                                                                                               \
        to_type *_to = (to_type *)(to);                                                                                \
        const from_type *_iter = (from_type *)(begin);                                                                 \
        const from_type *_end = (from_type *)(end);                                                                    \
        Py_ssize_t n = (_end) - (_iter);                                                                               \
        const from_type *_unrolled_end = _iter + _Py_SIZE_ROUND_DOWN(n, 4);                                            \
        while (_iter < (_unrolled_end)) {                                                                              \
            _to[0] = (to_type)_iter[0];                                                                                \
            _to[1] = (to_type)_iter[1];                                                                                \
            _to[2] = (to_type)_iter[2];                                                                                \
            _to[3] = (to_type)_iter[3];                                                                                \
            _iter += 4;                                                                                                \
            _to += 4;                                                                                                  \
        }                                                                                                              \
        while (_iter < (_end))                                                                                         \
            *_to++ = (to_type)(*_iter++);                                                                              \
    } while (0)
#endif

extern int ucs1lib_find_max_char(const Py_UCS1 *begin, const Py_UCS1 *end);

static void _NuitkaUnicode_FastCopyCharacters(PyObject *to, Py_ssize_t to_start, PyObject *from, Py_ssize_t from_start,
                                              Py_ssize_t how_many) {
    assert(from_start + how_many <= PyUnicode_GET_LENGTH(from));
    assert(to_start + how_many <= PyUnicode_GET_LENGTH(to));

    assert(how_many > 0);

    unsigned int from_kind = PyUnicode_KIND(from);
    void *from_data = PyUnicode_DATA(from);

    unsigned int to_kind = PyUnicode_KIND(to);
    void *to_data = PyUnicode_DATA(to);

    if (from_kind == to_kind) {
        memcpy((char *)to_data + to_kind * to_start, (char *)from_data + from_kind * from_start, to_kind * how_many);
    } else if (from_kind == PyUnicode_1BYTE_KIND && to_kind == PyUnicode_2BYTE_KIND) {
        _PyUnicode_CONVERT_BYTES(Py_UCS1, Py_UCS2, PyUnicode_1BYTE_DATA(from) + from_start,
                                 PyUnicode_1BYTE_DATA(from) + from_start + how_many,
                                 PyUnicode_2BYTE_DATA(to) + to_start);
    } else if (from_kind == PyUnicode_1BYTE_KIND && to_kind == PyUnicode_4BYTE_KIND) {
        _PyUnicode_CONVERT_BYTES(Py_UCS1, Py_UCS4, PyUnicode_1BYTE_DATA(from) + from_start,
                                 PyUnicode_1BYTE_DATA(from) + from_start + how_many,
                                 PyUnicode_4BYTE_DATA(to) + to_start);
    } else if (from_kind == PyUnicode_2BYTE_KIND && to_kind == PyUnicode_4BYTE_KIND) {
        _PyUnicode_CONVERT_BYTES(Py_UCS2, Py_UCS4, PyUnicode_2BYTE_DATA(from) + from_start,
                                 PyUnicode_2BYTE_DATA(from) + from_start + how_many,
                                 PyUnicode_4BYTE_DATA(to) + to_start);
    } else {
        assert(PyUnicode_MAX_CHAR_VALUE(from) > PyUnicode_MAX_CHAR_VALUE(to));

        if (from_kind == PyUnicode_2BYTE_KIND && to_kind == PyUnicode_1BYTE_KIND) {
            _PyUnicode_CONVERT_BYTES(Py_UCS2, Py_UCS1, PyUnicode_2BYTE_DATA(from) + from_start,
                                     PyUnicode_2BYTE_DATA(from) + from_start + how_many,
                                     PyUnicode_1BYTE_DATA(to) + to_start);
        } else if (from_kind == PyUnicode_4BYTE_KIND && to_kind == PyUnicode_1BYTE_KIND) {
            _PyUnicode_CONVERT_BYTES(Py_UCS4, Py_UCS1, PyUnicode_4BYTE_DATA(from) + from_start,
                                     PyUnicode_4BYTE_DATA(from) + from_start + how_many,
                                     PyUnicode_1BYTE_DATA(to) + to_start);
        } else if (from_kind == PyUnicode_4BYTE_KIND && to_kind == PyUnicode_2BYTE_KIND) {
            _PyUnicode_CONVERT_BYTES(Py_UCS4, Py_UCS2, PyUnicode_4BYTE_DATA(from) + from_start,
                                     PyUnicode_4BYTE_DATA(from) + from_start + how_many,
                                     PyUnicode_2BYTE_DATA(to) + to_start);
        } else {
            assert(false);
        }
    }
}

static int _NuitkaUnicode_modifiable(PyObject *unicode) {
    if (!_PyObject_IsUniquelyReferenced(unicode)) {
        return 0;
    }
    if (_PyUnicode_HASH(unicode) != -1) {
        return 0;
    }
    // TODO: That ought to be impossible with refcnt 1.
    if (PyUnicode_CHECK_INTERNED(unicode)) {
        return 0;
    }
    return 1;
}

#if PYTHON_VERSION < 0x3c0
static PyObject *_NuitkaUnicode_New(Py_ssize_t length) {
    assert(length != 0);

    if (length > ((PY_SSIZE_T_MAX / (Py_ssize_t)sizeof(Py_UNICODE)) - 1)) {
        return PyErr_NoMemory();
    }

    PyUnicodeObject *unicode = PyObject_New(PyUnicodeObject, &PyUnicode_Type);

    if (unlikely(unicode == NULL)) {
        return NULL;
    }
    Py_ssize_t new_size = sizeof(Py_UNICODE) * ((size_t)length + 1);

    _PyUnicode_WSTR_LENGTH(unicode) = length;
    _PyUnicode_HASH(unicode) = -1;
    _PyUnicode_STATE(unicode).interned = 0;
    _PyUnicode_STATE(unicode).kind = 0;
    _PyUnicode_STATE(unicode).compact = 0;
    _PyUnicode_STATE(unicode).ready = 0;
    _PyUnicode_STATE(unicode).ascii = 0;
    _PyUnicode_DATA_ANY(unicode) = NULL;
    _PyUnicode_LENGTH(unicode) = 0;
    _PyUnicode_UTF8(unicode) = NULL;
    _PyUnicode_UTF8_LENGTH(unicode) = 0;

    _PyUnicode_WSTR(unicode) = (Py_UNICODE *)NuitkaObject_Malloc(new_size);
    if (!_PyUnicode_WSTR(unicode)) {
        Py_DECREF(unicode);
        PyErr_NoMemory();
        return NULL;
    }

    _PyUnicode_WSTR(unicode)[0] = 0;
    _PyUnicode_WSTR(unicode)[length] = 0;

    return (PyObject *)unicode;
}

static PyObject *_NuitkaUnicode_resize_copy(PyObject *unicode, Py_ssize_t length) {
    if (_PyUnicode_KIND(unicode) != PyUnicode_WCHAR_KIND) {
        PyObject *copy = Nuitka_Unicode_New(length, PyUnicode_MAX_CHAR_VALUE(unicode));
        if (unlikely(copy == NULL)) {
            return NULL;
        }

        Py_ssize_t copy_length = Py_MIN(length, PyUnicode_GET_LENGTH(unicode));
        _NuitkaUnicode_FastCopyCharacters(copy, 0, unicode, 0, copy_length);

        return copy;
    } else {
        PyObject *w = _NuitkaUnicode_New(length);
        if (unlikely(w == NULL)) {
            return NULL;
        }
        Py_ssize_t copy_length = _PyUnicode_WSTR_LENGTH(unicode);
        copy_length = Py_MIN(copy_length, length);
        memcpy(_PyUnicode_WSTR(w), _PyUnicode_WSTR(unicode), copy_length * sizeof(wchar_t));
        return w;
    }
}

#else

static PyObject *_NuitkaUnicode_resize_copy(PyObject *unicode, Py_ssize_t length) {
    // TODO: We should inline this one as well, it's doable and would save a bunch
    // for the copying case as well.
    PyObject *copy = Nuitka_Unicode_New(length, PyUnicode_MAX_CHAR_VALUE(unicode));

    if (unlikely(copy == NULL)) {
        return NULL;
    }

    Py_ssize_t copy_length = Py_MIN(length, PyUnicode_GET_LENGTH(unicode));
    _NuitkaUnicode_FastCopyCharacters(copy, 0, unicode, 0, copy_length);
    return copy;
}

#endif

// We use older form code, make some backward compatible defines available.
#if PYTHON_VERSION >= 0x390

#ifdef Py_REF_DEBUG
#define _Py_DEC_REFTOTAL Nuitka_Py_DecRefTotal(_PyThreadState_GET());
#else
#define _Py_DEC_REFTOTAL
#endif

#ifdef Py_TRACE_REFS
#define _Py_ForgetReference(unicode) _Py_ForgetReference(unicode)
#else
#define _Py_ForgetReference(unicode)
#endif

#endif

#if PYTHON_VERSION < 0x3c0
static PyObject *_NuitkaUnicode_resize_compact(PyObject *unicode, Py_ssize_t length) {
    assert(PyUnicode_IS_COMPACT(unicode));

    Py_ssize_t char_size = PyUnicode_KIND(unicode);
    Py_ssize_t struct_size;

    if (PyUnicode_IS_ASCII(unicode)) {
        struct_size = sizeof(PyASCIIObject);
    } else {
        struct_size = sizeof(PyCompactUnicodeObject);
    }

    int share_wstr = _PyUnicode_SHARE_WSTR(unicode);

    if (unlikely(length > ((PY_SSIZE_T_MAX - struct_size) / char_size - 1))) {
        PyErr_NoMemory();
        return NULL;
    }
    Py_ssize_t new_size = (struct_size + (length + 1) * char_size);

    if (_PyUnicode_HAS_UTF8_MEMORY(unicode)) {
        NuitkaObject_Free(_PyUnicode_UTF8(unicode));
        _PyUnicode_UTF8(unicode) = NULL;
        _PyUnicode_UTF8_LENGTH(unicode) = 0;
    }

    _Py_DEC_REFTOTAL;
    _Py_ForgetReference(unicode);

    PyObject *new_unicode = (PyObject *)NuitkaObject_Realloc(unicode, new_size);
    if (unlikely(new_unicode == NULL)) {
        Nuitka_Py_NewReference(unicode);

        PyErr_NoMemory();
        return NULL;
    }

    unicode = new_unicode;
    Nuitka_Py_NewReference(unicode);

    _PyUnicode_LENGTH(unicode) = length;

    if (share_wstr) {
        _PyUnicode_WSTR(unicode) = (wchar_t *)PyUnicode_DATA(unicode);
        if (!PyUnicode_IS_ASCII(unicode)) {
            _PyUnicode_WSTR_LENGTH(unicode) = length;
        }
    } else if (_PyUnicode_HAS_WSTR_MEMORY(unicode)) {
        NuitkaObject_Free(_PyUnicode_WSTR(unicode));
        _PyUnicode_WSTR(unicode) = NULL;
        if (!PyUnicode_IS_ASCII(unicode)) {
            _PyUnicode_WSTR_LENGTH(unicode) = 0;
        }
    }

    PyUnicode_WRITE(PyUnicode_KIND(unicode), PyUnicode_DATA(unicode), length, 0);

    return unicode;
}

static int _NuitkaUnicode_resize_inplace(PyObject *unicode, Py_ssize_t length) {
    assert(!PyUnicode_IS_COMPACT(unicode));
    assert(_PyObject_IsUniquelyReferenced(unicode));

    if (PyUnicode_IS_READY(unicode)) {
        void *data = _PyUnicode_DATA_ANY(unicode);
        Py_ssize_t char_size = PyUnicode_KIND(unicode);
        int share_wstr = _PyUnicode_SHARE_WSTR(unicode);
        int share_utf8 = _PyUnicode_SHARE_UTF8(unicode);

        if (unlikely(length > (PY_SSIZE_T_MAX / char_size - 1))) {
            PyErr_NoMemory();
            return -1;
        }

        Py_ssize_t new_size = (length + 1) * char_size;

        if (!share_utf8 && _PyUnicode_HAS_UTF8_MEMORY(unicode)) {
            NuitkaObject_Free(_PyUnicode_UTF8(unicode));
            _PyUnicode_UTF8(unicode) = NULL;
            _PyUnicode_UTF8_LENGTH(unicode) = 0;
        }

        data = (PyObject *)NuitkaObject_Realloc(data, new_size);
        if (data == NULL) {
            PyErr_NoMemory();
            return -1;
        }

        _PyUnicode_DATA_ANY(unicode) = data;
        if (share_wstr) {
            _PyUnicode_WSTR(unicode) = (wchar_t *)data;
            _PyUnicode_WSTR_LENGTH(unicode) = length;
        }
        if (share_utf8) {
            _PyUnicode_UTF8(unicode) = (char *)data;
            _PyUnicode_UTF8_LENGTH(unicode) = length;
        }
        _PyUnicode_LENGTH(unicode) = length;
        PyUnicode_WRITE(PyUnicode_KIND(unicode), data, length, 0);

        if (share_wstr || _PyUnicode_WSTR(unicode) == NULL) {
            return 0;
        }
    }
    assert(_PyUnicode_WSTR(unicode) != NULL);

    if (length > PY_SSIZE_T_MAX / (Py_ssize_t)sizeof(wchar_t) - 1) {
        PyErr_NoMemory();
        return -1;
    }
    Py_ssize_t new_size = sizeof(wchar_t) * (length + 1);
    wchar_t *wstr = _PyUnicode_WSTR(unicode);
    wstr = (wchar_t *)NuitkaObject_Realloc(wstr, new_size);

    if (!wstr) {
        PyErr_NoMemory();
        return -1;
    }
    _PyUnicode_WSTR(unicode) = wstr;
    _PyUnicode_WSTR(unicode)[length] = 0;
    _PyUnicode_WSTR_LENGTH(unicode) = length;

    return 0;
}

static int _NuitkaUnicode_resize(PyObject **p_unicode, Py_ssize_t length) {
    assert(p_unicode != NULL);
    assert(*p_unicode != NULL);
    assert(0 <= length);

    PyObject *unicode = *p_unicode;
    assert(PyUnicode_Check(unicode));
    Py_ssize_t old_length;

    if (_PyUnicode_KIND(unicode) == PyUnicode_WCHAR_KIND) {
        old_length = PyUnicode_WSTR_LENGTH(unicode);
    } else {
        old_length = PyUnicode_GET_LENGTH(unicode);
    }

    if (old_length == length) {
        return 0;
    }

    if (length == 0) {
        CHECK_OBJECT(const_str_empty);
        Py_INCREF_IMMORTAL(const_str_empty);
        Py_SETREF(*p_unicode, const_str_empty);
        return 0;
    }

    if (!_NuitkaUnicode_modifiable(unicode)) {
        PyObject *copy = _NuitkaUnicode_resize_copy(unicode, length);
        if (unlikely(copy == NULL)) {
            return -1;
        }
        Py_DECREF(*p_unicode);
        *p_unicode = copy;

        return 0;
    }

    if (PyUnicode_IS_COMPACT(unicode)) {
        PyObject *new_unicode = _NuitkaUnicode_resize_compact(unicode, length);

        if (unlikely(new_unicode == NULL)) {
            return -1;
        }

        *p_unicode = new_unicode;
        return 0;
    }

    return _NuitkaUnicode_resize_inplace(unicode, length);
}
#else

#ifndef __NUITKA_NO_ASSERT__
static void _Nuitka_unicode_fill_invalid(PyObject *unicode, Py_ssize_t old_length) {
    int kind = PyUnicode_KIND(unicode);
    Py_UCS1 *data = PyUnicode_1BYTE_DATA(unicode);
    Py_ssize_t length = _PyUnicode_LENGTH(unicode);
    if (length <= old_length)
        return;
    memset(data + old_length * kind, 0xff, (length - old_length) * kind);
}
#endif

static PyObject *_NuitkaUnicode_resize_compact(PyObject *unicode, Py_ssize_t length) {
    assert(PyUnicode_IS_COMPACT(unicode));

    Py_ssize_t char_size = PyUnicode_KIND(unicode);
    Py_ssize_t struct_size;

    if (PyUnicode_IS_ASCII(unicode)) {
        struct_size = sizeof(PyASCIIObject);
    } else {
        struct_size = sizeof(PyCompactUnicodeObject);
    }

#ifndef __NUITKA_NO_ASSERT__
    Py_ssize_t old_length = _PyUnicode_LENGTH(unicode);
#endif

    // assert(_Nuitka_unicode_modifiable(unicode));

    if (unlikely(length > ((PY_SSIZE_T_MAX - struct_size) / char_size - 1))) {
        PyErr_NoMemory();
        return NULL;
    }
    Py_ssize_t new_size = (struct_size + (length + 1) * char_size);

    if (_PyUnicode_HAS_UTF8_MEMORY(unicode)) {
        NuitkaObject_Free(_PyUnicode_UTF8(unicode));
        _PyUnicode_UTF8(unicode) = NULL;
        _PyUnicode_UTF8_LENGTH(unicode) = 0;
    }
    _Py_ForgetReference(unicode);

    PyObject *new_unicode = (PyObject *)NuitkaObject_Realloc(unicode, new_size);
    if (unlikely(new_unicode == NULL)) {
        Nuitka_Py_NewReferenceNoTotal(unicode);

        PyErr_NoMemory();
        return NULL;
    }

    unicode = new_unicode;
    Nuitka_Py_NewReferenceNoTotal(unicode);

    _PyUnicode_LENGTH(unicode) = length;

#ifndef __NUITKA_NO_ASSERT__
    _Nuitka_unicode_fill_invalid(unicode, old_length);
#endif

    PyUnicode_WRITE(PyUnicode_KIND(unicode), PyUnicode_DATA(unicode), length, 0);
    assert(Nuitka_PyUnicode_CheckConsistency(unicode, 0));

    return unicode;
}

static int _NuitkaUnicode_resize_inplace(PyObject *unicode, Py_ssize_t length) {
    assert(!PyUnicode_IS_COMPACT(unicode));
    assert(_PyObject_IsUniquelyReferenced(unicode));

#ifndef __NUITKA_NO_ASSERT__
    Py_ssize_t old_length = _PyUnicode_LENGTH(unicode);
#endif

    void *data = _PyUnicode_DATA_ANY(unicode);
    Py_ssize_t char_size = PyUnicode_KIND(unicode);
    int share_utf8 = _PyUnicode_SHARE_UTF8(unicode);

    if (unlikely(length > (PY_SSIZE_T_MAX / char_size - 1))) {
        PyErr_NoMemory();
        return -1;
    }

    Py_ssize_t new_size = (length + 1) * char_size;

    if (!share_utf8 && _PyUnicode_HAS_UTF8_MEMORY(unicode)) {
        NuitkaObject_Free(_PyUnicode_UTF8(unicode));
        _PyUnicode_UTF8(unicode) = NULL;
        _PyUnicode_UTF8_LENGTH(unicode) = 0;
    }

    data = NuitkaObject_Realloc(data, new_size);
    if (unlikely(data == NULL)) {
        PyErr_NoMemory();
        return -1;
    }

    _PyUnicode_DATA_ANY(unicode) = data;
    if (share_utf8) {
        _PyUnicode_UTF8(unicode) = (char *)data;
        _PyUnicode_UTF8_LENGTH(unicode) = length;
    }
    _PyUnicode_LENGTH(unicode) = length;
    PyUnicode_WRITE(PyUnicode_KIND(unicode), data, length, 0);
#ifndef __NUITKA_NO_ASSERT__
    _Nuitka_unicode_fill_invalid(unicode, old_length);
#endif

    assert(Nuitka_PyUnicode_CheckConsistency(unicode, 0));
    return 0;
}

static int _NuitkaUnicode_resize(PyObject **p_unicode, Py_ssize_t length) {
    assert(p_unicode != NULL);
    assert(*p_unicode != NULL);
    assert(0 <= length);

    PyObject *unicode = *p_unicode;
    assert(PyUnicode_Check(unicode));
    Py_ssize_t old_length;

    old_length = PyUnicode_GET_LENGTH(unicode);
    if (old_length == length) {
        return 0;
    }

    if (length == 0) {
        CHECK_OBJECT(const_str_empty);
        Py_INCREF_IMMORTAL(const_str_empty);
        Py_SETREF(*p_unicode, const_str_empty);
        return 0;
    }

    if (!_NuitkaUnicode_modifiable(unicode)) {
        PyObject *copy = _NuitkaUnicode_resize_copy(unicode, length);
        if (unlikely(copy == NULL)) {
            return -1;
        }
        Py_SETREF(*p_unicode, copy);

        return 0;
    }

    if (PyUnicode_IS_COMPACT(unicode)) {
        PyObject *new_unicode = _NuitkaUnicode_resize_compact(unicode, length);

        if (unlikely(new_unicode == NULL)) {
            return -1;
        }

        *p_unicode = new_unicode;
        return 0;
    }

    return _NuitkaUnicode_resize_inplace(unicode, length);
}
#endif

PyObject *UNICODE_CONCAT(PyThreadState *tstate, PyObject *left, PyObject *right) {
    if (left == const_str_empty) {
        Py_INCREF(right);
        return right;
    }
    if (right == const_str_empty) {
        Py_INCREF(left);
        return left;
    }

    if (PyUnicode_READY(left) == -1 || PyUnicode_READY(right) == -1) {
        return NULL;
    }

    Py_ssize_t left_len = PyUnicode_GET_LENGTH(left);
    Py_ssize_t right_len = PyUnicode_GET_LENGTH(right);

    if (unlikely(left_len == 0)) {
        Py_INCREF(right);
        return right;
    }
    if (unlikely(right_len == 0)) {
        Py_INCREF(left);
        return left;
    }

    if (left_len > PY_SSIZE_T_MAX - right_len) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "strings are too large to concat");
        return NULL;
    }
    Py_ssize_t new_len = left_len + right_len;

    Py_UCS4 max_char = PyUnicode_MAX_CHAR_VALUE(left);
    Py_UCS4 max_char2 = PyUnicode_MAX_CHAR_VALUE(right);
    max_char = Py_MAX(max_char, max_char2);

    PyObject *result = Nuitka_Unicode_New(new_len, max_char);
    if (unlikely(result == NULL)) {
        return NULL;
    }

    _NuitkaUnicode_FastCopyCharacters(result, 0, left, 0, left_len);
    _NuitkaUnicode_FastCopyCharacters(result, left_len, right, 0, right_len);

    return result;
}

bool UNICODE_APPEND(PyThreadState *tstate, PyObject **p_left, PyObject *right) {
    assert(p_left);

    PyObject *left = *p_left;

    if (left == const_str_empty) {
        Py_DECREF(left);
        Py_INCREF(right);
        *p_left = right;
        return true;
    }

    if (right == const_str_empty) {
        return true;
    }

    if (PyUnicode_READY(left) == -1 || PyUnicode_READY(right) == -1) {
        return false;
    }

    Py_ssize_t left_len = PyUnicode_GET_LENGTH(left);
    Py_ssize_t right_len = PyUnicode_GET_LENGTH(right);

    if (unlikely(right_len == 0)) {
        return true;
    }
    if (unlikely(left_len == 0)) {
        Py_INCREF(right);
        Py_SETREF(*p_left, right);
        return true;
    }

    if (left_len > PY_SSIZE_T_MAX - right_len) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "strings are too large to concat");
        return false;
    }
    Py_ssize_t new_len = left_len + right_len;

    if (_NuitkaUnicode_modifiable(left) && PyUnicode_KIND(right) <= PyUnicode_KIND(left) &&
        !(PyUnicode_IS_ASCII(left) && !PyUnicode_IS_ASCII(right))) {
        if (unlikely(_NuitkaUnicode_resize(p_left, new_len) != 0)) {
            return false;
        }

        _NuitkaUnicode_FastCopyCharacters(*p_left, left_len, right, 0, right_len);
    } else {
        Py_UCS4 max_char = PyUnicode_MAX_CHAR_VALUE(left);
        Py_UCS4 max_char2 = PyUnicode_MAX_CHAR_VALUE(right);

        max_char = Py_MAX(max_char, max_char2);

        PyObject *res = Nuitka_Unicode_New(new_len, max_char);
        if (unlikely(res == NULL)) {
            return false;
        }

        _NuitkaUnicode_FastCopyCharacters(res, 0, left, 0, left_len);
        _NuitkaUnicode_FastCopyCharacters(res, left_len, right, 0, right_len);

        Py_DECREF(left);
        *p_left = res;
    }

    return true;
}
#endif

PyObject *UNICODE_JOIN(PyThreadState *tstate, PyObject *str, PyObject *iterable) {
    CHECK_OBJECT(str);
    CHECK_OBJECT(iterable);
    assert(PyUnicode_CheckExact(str));

    return PyUnicode_Join(str, iterable);
}

PyObject *UNICODE_PARTITION(PyThreadState *tstate, PyObject *str, PyObject *sep) {
    CHECK_OBJECT(str);
    CHECK_OBJECT(sep);
    assert(PyUnicode_CheckExact(str));

    return PyUnicode_Partition(str, sep);
}

PyObject *UNICODE_RPARTITION(PyThreadState *tstate, PyObject *str, PyObject *sep) {
    CHECK_OBJECT(str);
    CHECK_OBJECT(sep);
    assert(PyUnicode_CheckExact(str));

    return PyUnicode_RPartition(str, sep);
}
#if PYTHON_VERSION < 0x300

PyObject *STR_JOIN(PyThreadState *tstate, PyObject *str, PyObject *iterable) {
    CHECK_OBJECT(str);
    CHECK_OBJECT(iterable);
    assert(PyString_CheckExact(str));

    return _PyString_Join(str, iterable);
}

PyObject *STR_CONCAT(PyThreadState *tstate, PyObject *left, PyObject *right) {
    if (unlikely(!PyString_Check(left) || !PyString_Check(right))) {
        if (PyUnicode_Check(left) || PyUnicode_Check(right)) {
            return UNICODE_CONCAT(tstate, left, right);
        }

        if (PyByteArray_Check(left) || PyByteArray_Check(right)) {
            return PyByteArray_Concat(left, right);
        }

        SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("cannot concatenate 'str' and '%s' objects",
                                             PyString_Check(right) ? left : right);
        return NULL;
    }

    if ((PyString_GET_SIZE(left) == 0 || PyString_GET_SIZE(right) == 0) && PyString_CheckExact(left) &&
        PyString_CheckExact(right)) {
        if (PyString_GET_SIZE(left) == 0) {
            Py_INCREF(right);
            return right;
        }

        Py_INCREF(left);
        return left;
    }

    if (PyString_GET_SIZE(left) < 0 || PyString_GET_SIZE(right) < 0 ||
        PyString_GET_SIZE(left) > PY_SSIZE_T_MAX - PyString_GET_SIZE(right)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "strings are too large to concat");
        return NULL;
    }

    Py_ssize_t size = PyString_GET_SIZE(left) + PyString_GET_SIZE(right);

    if (size > PY_SSIZE_T_MAX - (Py_ssize_t)sizeof(PyStringObject)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_OverflowError, "strings are too large to concat");
        return NULL;
    }

    PyObject *result = Nuitka_String_FromStringAndSize(NULL, size);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    memcpy(PyString_AS_STRING(result), PyString_AS_STRING(left), PyString_GET_SIZE(left));
    memcpy(PyString_AS_STRING(result) + PyString_GET_SIZE(left), PyString_AS_STRING(right), PyString_GET_SIZE(right));

    CHECK_OBJECT(result);

    return result;
}

#endif

PyObject *NuitkaUnicode_FromWideChar(wchar_t const *str, Py_ssize_t size) {
#if PYTHON_VERSION < 0x300
    if (size == -1) {
        size = wcslen(str);
    }
#endif

    return PyUnicode_FromWideChar(str, size);
}

wchar_t *Nuitka_Unicode_AsWideCharString(PyThreadState *tstate, PyObject *str, Py_ssize_t *size) {
    CHECK_OBJECT(str);

#if PYTHON_VERSION >= 0x300
    assert(PyUnicode_Check(str));

#if PYTHON_VERSION < 0x3c0
    if (unlikely(PyUnicode_READY(str) == -1)) {
        return NULL;
    }
#endif

    Py_ssize_t length = PyUnicode_GET_LENGTH(str);
    int kind = PyUnicode_KIND(str);
    void const *data = PyUnicode_DATA(str);

    if (kind == PyUnicode_1BYTE_KIND) {
        Py_UCS1 const *src = (Py_UCS1 const *)data;

        if (size == NULL && length > 0 && unlikely(memchr(src, 0, (size_t)length) != NULL)) {
            SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "embedded null character");
            return NULL;
        }

        wchar_t *result = (wchar_t *)NuitkaMem_Malloc(((size_t)length + 1) * sizeof(wchar_t));
        assert(result != NULL);

        for (Py_ssize_t i = 0; i < length; i++) {
            result[i] = (wchar_t)src[i];
        }
        result[length] = 0;

        if (size != NULL) {
            *size = length;
        }

        return result;
    } else if (kind == PyUnicode_2BYTE_KIND) {
        Py_UCS2 const *src = (Py_UCS2 const *)data;

        if (size == NULL) {
            for (Py_ssize_t i = 0; i < length; i++) {
                if (unlikely(src[i] == 0)) {
                    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "embedded null character");
                    return NULL;
                }
            }
        }

        wchar_t *result = (wchar_t *)NuitkaMem_Malloc(((size_t)length + 1) * sizeof(wchar_t));
        assert(result != NULL);

#if SIZEOF_WCHAR_T == 2
        if (length > 0) {
            memcpy(result, src, (size_t)length * sizeof(wchar_t));
        }
#else
        for (Py_ssize_t i = 0; i < length; i++) {
            result[i] = (wchar_t)src[i];
        }
#endif
        result[length] = 0;

        if (size != NULL) {
            *size = length;
        }

        return result;
    } else {
        assert(kind == PyUnicode_4BYTE_KIND);
        Py_UCS4 const *src = (Py_UCS4 const *)data;

#if SIZEOF_WCHAR_T == 2
        Py_ssize_t wlen = length;

        for (Py_ssize_t i = 0; i < length; i++) {
            Py_UCS4 ch = src[i];

            if (size == NULL && unlikely(ch == 0)) {
                SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "embedded null character");
                return NULL;
            }

            if (ch > 0xFFFF) {
                wlen++;
            }
        }

        wchar_t *result = (wchar_t *)NuitkaMem_Malloc(((size_t)wlen + 1) * sizeof(wchar_t));
        assert(result != NULL);

        wchar_t *dst = result;

        for (Py_ssize_t i = 0; i < length; i++) {
            Py_UCS4 ch = src[i];

            if (ch <= 0xFFFF) {
                *dst++ = (wchar_t)ch;
            } else {
                assert(ch <= 0x10FFFF);
                ch -= 0x10000;
                *dst++ = (wchar_t)(0xD800 | (ch >> 10));
                *dst++ = (wchar_t)(0xDC00 | (ch & 0x3FF));
            }
        }
        *dst = 0;
        assert(dst - result == wlen);

        if (size != NULL) {
            *size = wlen;
        }

        return result;
#else
        assert(sizeof(wchar_t) == sizeof(Py_UCS4));

        if (size == NULL) {
            for (Py_ssize_t i = 0; i < length; i++) {
                if (unlikely(src[i] == 0)) {
                    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "embedded null character");
                    return NULL;
                }
            }
        }

        wchar_t *result = (wchar_t *)NuitkaMem_Malloc(((size_t)length + 1) * sizeof(wchar_t));
        assert(result != NULL);

        if (length > 0) {
            memcpy(result, src, (size_t)length * sizeof(wchar_t));
        }
        result[length] = 0;

        if (size != NULL) {
            *size = length;
        }

        return result;
#endif
    }
#else
    PyObject *unicode;

    if (!PyUnicode_Check(str)) {
        unicode = PyObject_Unicode(str);

        if (unlikely(unicode == NULL)) {
            return NULL;
        }
    } else {
        unicode = str;
    }

    Py_ssize_t length = PyUnicode_GET_SIZE(unicode);
    Py_UNICODE const *src = PyUnicode_AS_UNICODE(unicode);

    if (size == NULL) {
        for (Py_ssize_t i = 0; i < length; i++) {
            if (unlikely(src[i] == 0)) {
                if (unicode != str) {
                    Py_DECREF(unicode);
                }

                SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "embedded null character");
                return NULL;
            }
        }
    }

    size_t result_size = ((size_t)length + 1) * sizeof(wchar_t);
    wchar_t *result = (wchar_t *)NuitkaMem_Malloc(result_size);
    assert(result != NULL);

    Py_ssize_t wlen;
#if defined(_WIN32)
    assert(sizeof(wchar_t) == sizeof(Py_UNICODE));

    if (length > 0) {
        memcpy(result, src, (size_t)length * sizeof(wchar_t));
    }
    wlen = length;
#else
    // POSIX Python 2 builds may use narrow 2-byte Py_UNICODE with 4-byte wchar_t;
    // PyUnicode_AsWideChar writes into our NuitkaMem_Malloc buffer directly.
    wlen = PyUnicode_AsWideChar((PyUnicodeObject *)unicode, result, length);
    assert(wlen >= 0 && wlen <= length);
#endif
    result[wlen] = 0;

    if (unicode != str) {
        Py_DECREF(unicode);
    }

    if (size != NULL) {
        *size = wlen;
    }

    return result;
#endif
}

PyObject *BUILTIN_UNICODE1(PyObject *value) {
#if PYTHON_VERSION >= 0x300
    if (PyUnicode_CheckExact(value)) {
#if !defined(Py_DEBUG) && PYTHON_VERSION >= 0x300
        if (PyUnicode_READY(value) < 0) {
            return NULL;
        }
#endif

        Py_INCREF(value);
        return value;
    }

    if (Py_TYPE(value)->tp_str == NULL) {
        return PyObject_Repr(value);
    }

    // Guard against custom "tp_str" implementations recursing infinitely.
    if (Py_EnterRecursiveCall((char *)" while getting the str of an object")) {
        return NULL;
    }

    PyObject *result = (*Py_TYPE(value)->tp_str)(value);

    Py_LeaveRecursiveCall();

    if (unlikely(result == NULL)) {
        return NULL;
    }

    if (unlikely(!PyUnicode_Check(result))) {
        SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("__str__ returned non-string (type %s)", result);

        Py_DECREF(result);
        return NULL;
    }

#if !defined(Py_DEBUG) && PYTHON_VERSION >= 0x300
    if (PyUnicode_READY(result) < 0) {
        Py_DECREF(result);
        return NULL;
    }
#endif

    return result;
#else
    // TODO: Inline this occasionally, however this is not too performance
    // relevant in most cases.
    return PyObject_Unicode(value);
#endif
}

PyObject *BUILTIN_UNICODE3(PyObject *value, PyObject *encoding, PyObject *errors) {
    CHECK_OBJECT_X(value);
    CHECK_OBJECT_X(encoding);
    CHECK_OBJECT_X(errors);

    char const *encoding_str;

    if (encoding == NULL) {
        encoding_str = NULL;
    }
#if PYTHON_VERSION < 0x300
    else if (Nuitka_String_Check(encoding)) {
        encoding_str = Nuitka_String_AsString_Unchecked(encoding);

        if (unlikely(strlen(encoding_str) != (size_t)PyString_GET_SIZE(encoding))) {
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("unicode() argument 2 must be string without null bytes, not %s",
                                                 encoding);
            return NULL;
        }
    } else if (PyUnicode_Check(encoding)) {
        PyObject *uarg2 = _PyUnicode_AsDefaultEncodedString(encoding, NULL);
        if (unlikely(uarg2 == NULL)) {
            return NULL;
        }

        encoding_str = Nuitka_String_AsString_Unchecked(uarg2);

        if (unlikely(strlen(encoding_str) != (size_t)PyString_GET_SIZE(uarg2))) {
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("unicode() argument 2 must be string without null bytes, not %s",
                                                 encoding);
            return NULL;
        }
    }
#else
    else if (PyUnicode_Check(encoding)) {
        Py_ssize_t encoding_size;
        encoding_str = PyUnicode_AsUTF8AndSize(encoding, &encoding_size);

        if (unlikely(encoding_str == NULL)) {
            return NULL;
        }

        if (unlikely(strlen(encoding_str) != (size_t)encoding_size)) {
            SET_CURRENT_EXCEPTION_TYPE0_STR(PyThreadState_GET(), PyExc_ValueError, "embedded null character");
            return NULL;
        }
    }
#endif
    else {
        SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("unicode() argument 2 must be string, not %s", encoding);
        return NULL;
    }

    char const *errors_str;

    if (errors == NULL) {
        errors_str = NULL;
    }
#if PYTHON_VERSION < 0x300
    else if (Nuitka_String_Check(errors)) {
        errors_str = Nuitka_String_AsString_Unchecked(errors);

        if (unlikely(strlen(errors_str) != (size_t)PyString_GET_SIZE(errors))) {
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("unicode() argument 3 must be string without null bytes, not %s",
                                                 errors);
            return NULL;
        }
    } else if (PyUnicode_Check(errors)) {
        PyObject *uarg3 = _PyUnicode_AsDefaultEncodedString(errors, NULL);
        if (unlikely(uarg3 == NULL)) {
            return NULL;
        }

        errors_str = Nuitka_String_AsString_Unchecked(uarg3);

        if (unlikely(strlen(errors_str) != (size_t)PyString_GET_SIZE(uarg3))) {
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("unicode() argument 3 must be string without null bytes, not %s",
                                                 errors);
            return NULL;
        }
    }
#else
    else if (PyUnicode_Check(errors)) {
        Py_ssize_t errors_size;
        errors_str = PyUnicode_AsUTF8AndSize(errors, &errors_size);

        if (unlikely(errors_str == NULL)) {
            return NULL;
        }

        if (unlikely(strlen(errors_str) != (size_t)errors_size)) {
            SET_CURRENT_EXCEPTION_TYPE0_STR(PyThreadState_GET(), PyExc_ValueError, "embedded null character");
            return NULL;
        }
    }
#endif
    else {
        SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("unicode() argument 3 must be string, not %s", errors);
        return NULL;
    }

    if (value == NULL) {
        // CPython converts 'encoding' and 'errors' to strings before its
        // no-object early exit that returns the empty string.
        return Nuitka_Unicode_New(0, 0);
    }

    PyObject *result = PyUnicode_FromEncodedObject(value, encoding_str, errors_str);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    assert(PyUnicode_Check(result));

    return result;
}

#if PYTHON_VERSION < 0x300
PyObject *_BUILTIN_STR(PyObject *value) {
    CHECK_OBJECT(value);

    if (PyString_CheckExact(value) || PyUnicode_CheckExact(value)) {
        Py_INCREF(value);
        return value;
    }

    // Guard against custom "tp_str" implementations recursing infinitely.
    if (Py_EnterRecursiveCall((char *)" while getting the str of an object")) {
        return NULL;
    }

    PyObject *result;

    if (Py_TYPE(value)->tp_str == NULL) {
        result = PyObject_Repr(value);
    } else {
        result = (*Py_TYPE(value)->tp_str)(value);
    }

    Py_LeaveRecursiveCall();

    if (unlikely(result == NULL)) {
        return NULL;
    }

    if (unlikely(!PyString_Check(result) && !PyUnicode_Check(result))) {
        SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("__str__ returned non-string (type %s)", result);
        Py_DECREF(result);
        return NULL;
    }

    if (PyUnicode_Check(result)) {
        PyObject *str = PyUnicode_AsEncodedString(result, NULL, NULL);
        Py_DECREF(result);

        if (likely(str != NULL)) {
            result = str;
        } else {
            return NULL;
        }
    }

    assert(PyString_Check(result));
    return result;
}

PyObject *BUILTIN_STR(PyObject *value) {
    PyObject *result = _BUILTIN_STR(value);

    if (result != NULL && PyUnicode_CheckExact(result)) {
        PyObject *converted = PyUnicode_AsEncodedString(value, NULL, NULL);

        Py_DECREF(result);
        result = converted;
    }

    return result;
}

#endif

PyObject *Nuitka_Unicode_New(Py_ssize_t size, Py_UCS4 max_char) {
    assert(size >= 0);

    if (size == 0) {
#if PYTHON_VERSION < 0x300
        return PyUnicode_FromUnicode(NULL, 0);
#else
        CHECK_OBJECT(const_str_empty);
        Py_INCREF_IMMORTAL(const_str_empty);
        return const_str_empty;
#endif
    }

#ifndef MAX_UNICODE
#define MAX_UNICODE 0x10ffff
#endif

#if PYTHON_VERSION >= 0x300 && defined(_NUITKA_EXE_MODE)
    if (max_char < 128) {
        if (unlikely(size > (PY_SSIZE_T_MAX - (Py_ssize_t)sizeof(PyASCIIObject) - 1))) {
            return PyErr_NoMemory();
        }

        PyASCIIObject *ascii = (PyASCIIObject *)NuitkaObject_Malloc(sizeof(PyASCIIObject) + size + 1);
        if (unlikely(ascii == NULL)) {
            return PyErr_NoMemory();
        }

        Nuitka_Py_NewReference((PyObject *)ascii);
        Py_SET_TYPE(ascii, &PyUnicode_Type);

        ascii->length = size;
        ascii->hash = -1;
        ascii->state.ascii = 1;
        ascii->state.compact = 1;
        ascii->state.kind = PyUnicode_1BYTE_KIND;
        ascii->state.interned = 0;
#if PYTHON_VERSION < 0x3c0
        ascii->state.ready = 1;
        ascii->wstr = NULL;
#endif
#if PYTHON_VERSION >= 0x3c7
        ascii->state.statically_allocated = 0;
#endif

        ((char *)(ascii + 1))[size] = 0;

#ifdef Py_DEBUG
        memset((char *)(ascii + 1), 0xff, size);
#endif

        assert(Nuitka_PyUnicode_CheckConsistency((PyObject *)ascii, 0));

        return (PyObject *)ascii;
    }

    int kind;
    Py_ssize_t char_size;

    if (max_char < 256) {
        kind = PyUnicode_1BYTE_KIND;
        char_size = 1;
    } else if (max_char < 65536) {
        kind = PyUnicode_2BYTE_KIND;
        char_size = 2;
    } else {
        assert(max_char <= MAX_UNICODE);
        kind = PyUnicode_4BYTE_KIND;
        char_size = 4;
    }

    if (unlikely(size > ((PY_SSIZE_T_MAX - (Py_ssize_t)sizeof(PyCompactUnicodeObject)) / char_size - 1))) {
        return PyErr_NoMemory();
    }

    Py_ssize_t struct_size = sizeof(PyCompactUnicodeObject) + (size + 1) * char_size;
    PyObject *result = (PyObject *)NuitkaObject_Malloc(struct_size);
    if (unlikely(result == NULL)) {
        return PyErr_NoMemory();
    }

    Nuitka_Py_NewReference(result);
    Py_SET_TYPE(result, &PyUnicode_Type);

    PyCompactUnicodeObject *compact = (PyCompactUnicodeObject *)result;
    compact->_base.length = size;
    compact->_base.hash = -1;
    compact->_base.state.ascii = 0;
    compact->_base.state.compact = 1;
    compact->_base.state.kind = kind;
    compact->_base.state.interned = 0;
#if PYTHON_VERSION < 0x3c0
    compact->_base.state.ready = 1;
    compact->_base.wstr = NULL;
#endif
#if PYTHON_VERSION >= 0x3c7
    compact->_base.state.statically_allocated = 0;
#endif

    compact->utf8 = NULL;
    compact->utf8_length = 0;

    void *data = (void *)(compact + 1);

#if PYTHON_VERSION < 0x3c0
    int is_sharing = 0;
    if (kind == PyUnicode_2BYTE_KIND) {
        if (sizeof(wchar_t) == 2) {
            is_sharing = 1;
        }
    } else if (kind == PyUnicode_4BYTE_KIND) {
        if (sizeof(wchar_t) == 4) {
            is_sharing = 1;
        }
    }

    if (is_sharing) {
        compact->wstr_length = size;
        compact->_base.wstr = (wchar_t *)data;
    } else {
        compact->wstr_length = 0;
        compact->_base.wstr = NULL;
    }
#endif
    if (kind == PyUnicode_1BYTE_KIND) {
        ((char *)data)[size] = 0;
    } else if (kind == PyUnicode_2BYTE_KIND) {
        ((Py_UCS2 *)data)[size] = 0;
    } else {
        ((Py_UCS4 *)data)[size] = 0;
    }

#ifdef Py_DEBUG
    memset(data, 0xff, size * kind);
#endif

    assert(Nuitka_PyUnicode_CheckConsistency(result, 0));

    return result;
#elif PYTHON_VERSION >= 0x300
    return PyUnicode_New(size, max_char);
#else
    return PyUnicode_FromUnicode(NULL, size);
#endif
}

PyObject *Nuitka_PyUnicode_FromObject(PyObject *obj) {
    CHECK_OBJECT(obj);

    if (PyUnicode_CheckExact(obj)) {
#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x3c0
        if (unlikely(PyUnicode_READY(obj) == -1)) {
            return NULL;
        }
#endif
        return Py_NewRef(obj);
    }

#if PYTHON_VERSION >= 0x300
    if (PyUnicode_Check(obj)) {
#if PYTHON_VERSION < 0x3c0
        if (unlikely(PyUnicode_READY(obj) == -1)) {
            return NULL;
        }
#endif

        Py_ssize_t length = PyUnicode_GET_LENGTH(obj);
        if (length == 0) {
            return Py_NewRef_IMMORTAL(const_str_empty);
        }

        PyObject *result = Nuitka_Unicode_New(length, PyUnicode_MAX_CHAR_VALUE(obj));
        CHECK_OBJECT(result);

        _NuitkaUnicode_FastCopyCharacters(result, 0, obj, 0, length);
        return result;
    }

    SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("Can't convert '%s' object to str implicitly", obj);
    return NULL;
#else
    if (PyUnicode_Check(obj)) {
        Py_ssize_t length = PyUnicode_GET_SIZE(obj);
        PyObject *result = Nuitka_Unicode_New(length, 0);
        CHECK_OBJECT(result);

        if (length > 0) {
            memcpy(PyUnicode_AS_UNICODE(result), PyUnicode_AS_UNICODE(obj), (size_t)length * sizeof(Py_UNICODE));
        }

        return result;
    }

    return PyUnicode_FromEncodedObject(obj, NULL, "strict");
#endif
}

Py_ssize_t Nuitka_Unicode_FindChar(PyObject *str, Py_UCS4 ch, Py_ssize_t start, Py_ssize_t end, int direction) {
    CHECK_OBJECT(str);
    assert(PyUnicode_Check(str));

#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x3c0
    if (unlikely(PyUnicode_READY(str) == -1)) {
        return -2;
    }
#endif

    Py_ssize_t len = PyUnicode_GET_LENGTH(str);
    if (end > len) {
        end = len;
    } else if (end < 0) {
        end += len;
        if (end < 0) {
            end = 0;
        }
    }
    if (start < 0) {
        start += len;
        if (start < 0) {
            start = 0;
        }
    }
    if (start >= end) {
        return -1;
    }

#if PYTHON_VERSION >= 0x300
    if (ch > PyUnicode_MAX_CHAR_VALUE(str)) {
        return -1;
    }

    int kind = PyUnicode_KIND(str);
    void const *data = PyUnicode_DATA(str);

    if (kind == PyUnicode_1BYTE_KIND) {
        Py_UCS1 const *d = (Py_UCS1 const *)data;
        if (direction > 0) {
            void const *pos = memchr(d + start, (int)ch, (size_t)(end - start));
            return pos != NULL ? (Py_ssize_t)((Py_UCS1 const *)pos - d) : -1;
        } else {
            for (Py_ssize_t i = end - 1; i >= start; i--) {
                if (d[i] == (Py_UCS1)ch) {
                    return i;
                }
            }
            return -1;
        }
    } else if (kind == PyUnicode_2BYTE_KIND) {
        Py_UCS2 const *d = (Py_UCS2 const *)data;
        if (direction > 0) {
            for (Py_ssize_t i = start; i < end; i++) {
                if (d[i] == (Py_UCS2)ch) {
                    return i;
                }
            }
        } else {
            for (Py_ssize_t i = end - 1; i >= start; i--) {
                if (d[i] == (Py_UCS2)ch) {
                    return i;
                }
            }
        }
        return -1;
    } else {
        assert(kind == PyUnicode_4BYTE_KIND);
        Py_UCS4 const *d = (Py_UCS4 const *)data;
        if (direction > 0) {
            for (Py_ssize_t i = start; i < end; i++) {
                if (d[i] == ch) {
                    return i;
                }
            }
        } else {
            for (Py_ssize_t i = end - 1; i >= start; i--) {
                if (d[i] == ch) {
                    return i;
                }
            }
        }
        return -1;
    }
#else
#if Py_UNICODE_SIZE == 2
    if (ch > 0xffff) {
        return -1;
    }
#endif

    Py_UNICODE const *d = PyUnicode_AS_UNICODE(str);
    if (direction > 0) {
        for (Py_ssize_t i = start; i < end; i++) {
            if ((Py_UCS4)d[i] == ch) {
                return i;
            }
        }
    } else {
        for (Py_ssize_t i = end - 1; i >= start; i--) {
            if ((Py_UCS4)d[i] == ch) {
                return i;
            }
        }
    }
    return -1;
#endif
}

PyObject *Nuitka_Unicode_Substring(PyObject *str, Py_ssize_t start, Py_ssize_t end) {
    CHECK_OBJECT(str);
    assert(PyUnicode_Check(str));

    if (unlikely(start < 0 || end < 0)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(PyThreadState_GET(), PyExc_IndexError, "string index out of range");
        return NULL;
    }

#if PYTHON_VERSION >= 0x300
#if PYTHON_VERSION < 0x3c0
    if (unlikely(PyUnicode_READY(str) == -1)) {
        return NULL;
    }
#endif

    Py_ssize_t str_len = PyUnicode_GET_LENGTH(str);
    if (end > str_len) {
        end = str_len;
    }

    if (start == 0 && end == str_len) {
        return Nuitka_PyUnicode_FromObject(str);
    }

    if (start >= end) {
        return Py_NewRef_IMMORTAL(const_str_empty);
    }

    Py_ssize_t slice_len = end - start;
    Py_UCS4 max_char = 0x7f;

    if (!PyUnicode_IS_ASCII(str)) {
        int kind = PyUnicode_KIND(str);

        if (kind == PyUnicode_1BYTE_KIND) {
            Py_UCS1 const *d = PyUnicode_1BYTE_DATA(str) + start;
            for (Py_ssize_t i = 0; i < slice_len; i++) {
                if (d[i] >= 0x80) {
                    max_char = 0xff;
                    break;
                }
            }
        } else if (kind == PyUnicode_2BYTE_KIND) {
            Py_UCS2 const *d = PyUnicode_2BYTE_DATA(str) + start;
            for (Py_ssize_t i = 0; i < slice_len; i++) {
                if (d[i] > max_char) {
                    max_char = d[i];
                    if (max_char >= 0x100) {
                        max_char = 0xffff;
                        break;
                    }
                }
            }
        } else {
            assert(kind == PyUnicode_4BYTE_KIND);
            Py_UCS4 const *d = PyUnicode_4BYTE_DATA(str) + start;
            for (Py_ssize_t i = 0; i < slice_len; i++) {
                if (d[i] > max_char) {
                    max_char = d[i];
                    if (max_char >= 0x10000) {
                        max_char = 0x10ffff;
                        break;
                    }
                }
            }
        }
    }

    PyObject *result = Nuitka_Unicode_New(slice_len, max_char);
    CHECK_OBJECT(result);

    _NuitkaUnicode_FastCopyCharacters(result, 0, str, start, slice_len);
    return result;
#else
    Py_ssize_t str_len = PyUnicode_GET_SIZE(str);
    if (end > str_len) {
        end = str_len;
    }

    if (start == 0 && end == str_len) {
        return Nuitka_PyUnicode_FromObject(str);
    }

    if (start >= end) {
        return Nuitka_Unicode_New(0, 0);
    }

    Py_ssize_t slice_len = end - start;
    PyObject *result = Nuitka_Unicode_New(slice_len, 0);
    CHECK_OBJECT(result);

    memcpy(PyUnicode_AS_UNICODE(result), PyUnicode_AS_UNICODE(str) + start, (size_t)slice_len * sizeof(Py_UNICODE));
    return result;
#endif
}

int Nuitka_Unicode_CompareWithASCIIString(PyObject *unicode, char const *ascii) {
    // Replacement for "PyUnicode_CompareWithASCIIString" that avoids internal encoding.
    if (unlikely(!PyUnicode_Check(unicode))) {
        return -1;
    }

#ifndef __NUITKA_NO_ASSERT__
    for (char const *ascii_char = ascii; *ascii_char != 0; ascii_char++) {
        assert((unsigned char)*ascii_char < 128);
    }
#endif

#if PYTHON_VERSION >= 0x300
    if (!PyUnicode_IS_ASCII(unicode)) {
        return 1;
    }

    Py_ssize_t size = PyUnicode_GET_LENGTH(unicode);
    Py_UCS1 const *data = PyUnicode_1BYTE_DATA(unicode);

    for (Py_ssize_t i = 0; i < size; i++) {
        unsigned char c = (unsigned char)ascii[i];

        if (c == 0) {
            return 1;
        }

        if (data[i] != c) {
            return data[i] < c ? -1 : 1;
        }
    }

    return ascii[size] != 0 ? -1 : 0;
#else
    Py_ssize_t size = PyUnicode_GET_SIZE(unicode);
    Py_UNICODE const *data = PyUnicode_AS_UNICODE(unicode);

    for (Py_ssize_t i = 0; i < size; i++) {
        unsigned char c = (unsigned char)ascii[i];

        if (c == 0) {
            return 1;
        }

        if (data[i] != (Py_UNICODE)c) {
            return data[i] < (Py_UNICODE)c ? -1 : 1;
        }
    }

    return ascii[size] != 0 ? -1 : 0;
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
