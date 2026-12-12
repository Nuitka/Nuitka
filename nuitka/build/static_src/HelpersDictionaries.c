//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

/* These helpers are used to work with dictionaries.

*/

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"

#include "nuitka/compiled_types_common.h"
#include "nuitka/freelists.h"
#endif

#include "nuitka/helper/dict_internals.h"

// spell-checker: ignore decref,dictiteritems_type,dictiterkeys_type,dictiterobject
// spell-checker: ignore dictitervalues_type,dictkeysview_type,dictvaluesview_type
// spell-checker: ignore dictviewobject,dkix,ixsize,ob_shash,qsbr

// Only needed for 3.13t right now, but I suspect we'll need to remove this
// guard later.
#ifdef Py_GIL_DISABLED

// From CPython
#define PyDict_LOG_MINSIZE 3

#if defined(WITH_FREELISTS) && PYTHON_VERSION >= 0x3d0
static struct _Py_dictkeys_freelist *get_dictkeys_freelist(void) {
    struct _Py_object_freelists *freelists = _Py_object_freelists_GET();
    return &freelists->dictkeys;
}
#endif

static void Nuitka_Py_dictkeys_free_keys_object(PyDictKeysObject *keys, bool use_qsbr) {
#ifdef Py_GIL_DISABLED
    if (use_qsbr) {
        NuitkaMem_FreeDelayed(keys);
        return;
    }
#endif

#if defined(WITH_FREELISTS) && PYTHON_VERSION >= 0x3d0
    struct _Py_dictkeys_freelist *freelist = get_dictkeys_freelist();
    if (DK_LOG_SIZE(keys) == PyDict_LOG_MINSIZE && freelist->numfree < PyDict_MAXFREELIST && freelist->numfree >= 0 &&
        DK_IS_UNICODE(keys)) {
        freelist->items[freelist->numfree++] = keys;
        return;
    }
#endif
    NuitkaMem_Free(keys);
}

#endif

#ifdef Py_GIL_DISABLED

static inline void ASSERT_DICT_LOCKED(PyObject *op) { _Py_CRITICAL_SECTION_ASSERT_OBJECT_LOCKED(op); }
#define ASSERT_DICT_LOCKED(op) ASSERT_DICT_LOCKED(_Py_CAST(PyObject *, op))
#define ASSERT_WORLD_STOPPED_OR_DICT_LOCKED(op)                                                                        \
    if (!Nuitka_GetStopTheWorld()->world_stopped) {                                                                    \
        ASSERT_DICT_LOCKED(op);                                                                                        \
    }
#define ASSERT_WORLD_STOPPED_OR_OBJ_LOCKED(op)                                                                         \
    if (!Nuitka_GetStopTheWorld()->world_stopped) {                                                                    \
        _Py_CRITICAL_SECTION_ASSERT_OBJECT_LOCKED(op);                                                                 \
    }

#define IS_DICT_SHARED(mp) _PyObject_GC_IS_SHARED(mp)
#define SET_DICT_SHARED(mp) _PyObject_GC_SET_SHARED(mp)
#define LOAD_INDEX(keys, size, idx)                                                                                    \
    _Py_atomic_load_int##size##_relaxed(&((const int##size##_t *)keys->dk_indices)[idx]);
#define STORE_INDEX(keys, size, idx, value)                                                                            \
    _Py_atomic_store_int##size##_relaxed(&((int##size##_t *)keys->dk_indices)[idx], (int##size##_t)value);
#define ASSERT_OWNED_OR_SHARED(mp) assert(_Py_IsOwnedByCurrentThread((PyObject *)mp) || IS_DICT_SHARED(mp));

#define LOCK_KEYS_IF_SPLIT(keys, kind)                                                                                 \
    if (kind == DICT_KEYS_SPLIT) {                                                                                     \
        LOCK_KEYS(keys);                                                                                               \
    }

#define UNLOCK_KEYS_IF_SPLIT(keys, kind)                                                                               \
    if (kind == DICT_KEYS_SPLIT) {                                                                                     \
        UNLOCK_KEYS(keys);                                                                                             \
    }

#define ASSERT_KEYS_LOCKED(keys) assert(PyMutex_IsLocked(&keys->dk_mutex))
#define LOAD_SHARED_KEY(key) _Py_atomic_load_ptr_acquire(&key)
#define STORE_SHARED_KEY(key, value) _Py_atomic_store_ptr_release(&key, value)
// Inc refs the keys object, giving the previous value
#define INCREF_KEYS(dk) _Py_atomic_add_ssize(&dk->dk_refcnt, 1)
// Dec refs the keys object, giving the previous value
#define DECREF_KEYS(dk) _Py_atomic_add_ssize(&dk->dk_refcnt, -1)
#define LOAD_KEYS_NENTRIES(keys) _Py_atomic_load_ssize_relaxed(&keys->dk_nentries)

#if PYTHON_VERSION >= 0x3e0
// Python 3.14 uses a negative refcount for immortal dictionary keys.
#define NUITKA_DICT_KEYS_IS_IMMORTAL(dk) (FT_ATOMIC_LOAD_SSIZE_RELAXED((dk)->dk_refcnt) < 0)
#else
#define NUITKA_DICT_KEYS_IS_IMMORTAL(dk) (FT_ATOMIC_LOAD_SSIZE_RELAXED((dk)->dk_refcnt) == _Py_IMMORTAL_REFCNT)
#endif

static inline void Nuitka_Py_dictkeys_incref(PyDictKeysObject *dk) {
    if (NUITKA_DICT_KEYS_IS_IMMORTAL(dk)) {
        return;
    }
#ifdef Py_REF_DEBUG
    _Py_IncRefTotal(_PyThreadState_GET());
#endif
    INCREF_KEYS(dk);
}

static inline void Nuitka_Py_dictkeys_decref(PyInterpreterState *interp, PyDictKeysObject *dk, bool use_qsbr) {
    if (NUITKA_DICT_KEYS_IS_IMMORTAL(dk)) {
        return;
    }
    assert(FT_ATOMIC_LOAD_SSIZE(dk->dk_refcnt) > 0);
#ifdef Py_REF_DEBUG
    _Py_DecRefTotal(_PyThreadState_GET());
#endif
    if (DECREF_KEYS(dk) == 1) {
        if (DK_IS_UNICODE(dk)) {
            PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(dk);
            Py_ssize_t i, n;
            for (i = 0, n = dk->dk_nentries; i < n; i++) {
                Py_XDECREF(entries[i].me_key);
                Py_XDECREF(entries[i].me_value);
            }
        } else {
            PyDictKeyEntry *entries = DK_ENTRIES(dk);
            Py_ssize_t i, n;
            for (i = 0, n = dk->dk_nentries; i < n; i++) {
                Py_XDECREF(entries[i].me_key);
                Py_XDECREF(entries[i].me_value);
            }
        }
        Nuitka_Py_dictkeys_free_keys_object(dk, use_qsbr);
    }
}

#define INCREF_KEYS_FT(dk) Nuitka_Py_dictkeys_incref(dk)
#define DECREF_KEYS_FT(dk, shared) Nuitka_Py_dictkeys_decref(_PyInterpreterState_GET(), dk, shared)

static inline void split_keys_entry_added(PyDictKeysObject *keys) {
    ASSERT_KEYS_LOCKED(keys);

    // We increase before we decrease so we never get too small of a value
    // when we're racing with reads
    _Py_atomic_store_ssize_relaxed(&keys->dk_nentries, keys->dk_nentries + 1);
    _Py_atomic_store_ssize_release(&keys->dk_usable, keys->dk_usable - 1);
}

#else /* Py_GIL_DISABLED */

#define ASSERT_DICT_LOCKED(op)
#define ASSERT_WORLD_STOPPED_OR_DICT_LOCKED(op)
#define ASSERT_WORLD_STOPPED_OR_OBJ_LOCKED(op)
#define ASSERT_KEYS_LOCKED(keys)
#define LOAD_SHARED_KEY(key) key
#define STORE_SHARED_KEY(key, value) key = value
#define INCREF_KEYS(dk) dk->dk_refcnt++
#define DECREF_KEYS(dk) dk->dk_refcnt--
#define LOAD_KEYS_NENTRIES(keys) keys->dk_nentries
#define INCREF_KEYS_FT(dk)
#define DECREF_KEYS_FT(dk, shared)
#define LOCK_KEYS_IF_SPLIT(keys, kind)
#define UNLOCK_KEYS_IF_SPLIT(keys, kind)
#define IS_DICT_SHARED(mp) (false)
#define SET_DICT_SHARED(mp)
#define LOAD_INDEX(keys, size, idx) ((const int##size##_t *)(keys->dk_indices))[idx]
#define STORE_INDEX(keys, size, idx, value) ((int##size##_t *)(keys->dk_indices))[idx] = (int##size##_t)value
#endif

Py_ssize_t Nuitka_Py_dict_lookup_threadsafe(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject **value_addr);
Py_ssize_t Nuitka_PyDictLookup(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr);

#if PYTHON_VERSION >= 0x3b0
static Py_ssize_t Nuitka_PyDictLookupWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr,
                                            richcmpfunc equal_func);
#endif

#ifdef Py_GIL_DISABLED
static PyObject *Nuitka_Py_dict_lookup_threadsafe_borrowed(PyDictObject *mp, PyObject *key, Py_hash_t hash);
static PyObject *Nuitka_Py_dict_lookup_threadsafe_borrowedWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                                 richcmpfunc equal_func);
static Py_ssize_t Nuitka_Py_dict_lookup_threadsafeWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                         PyObject **value_addr, richcmpfunc equal_func);
#endif

PyObject *DICT_GET_ITEM0(PyThreadState *tstate, PyObject *dict, PyObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));

    CHECK_OBJECT(key);

    Py_hash_t hash;

// This variant is uncertain about the hashing.
#if PYTHON_VERSION < 0x300
    if (PyString_CheckExact(key)) {
        hash = ((PyStringObject *)key)->ob_shash;

        if (unlikely(hash == -1)) {
            hash = PyString_Type.tp_hash(key);
        }
    } else {
        hash = HASH_VALUE_WITHOUT_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;
    PyDictEntry *entry = Nuitka_DictLookupLegacy(dict_object, key, hash);

    if (unlikely(entry == NULL || entry->me_value == NULL)) {
        return NULL;
    }

    CHECK_OBJECT(entry->me_value);
    return entry->me_value;
#else
    if (PyUnicode_CheckExact(key)) {
        hash = Nuitka_Py_unicode_get_hash(key);

        if (unlikely(hash == -1)) {
            hash = PyUnicode_Type.tp_hash(key);
        }
    } else {
        hash = HASH_VALUE_WITHOUT_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;

#if defined(Py_GIL_DISABLED)
    PyObject *borrowed_result = Nuitka_Py_dict_lookup_threadsafe_borrowed(dict_object, key, hash);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        CLEAR_ERROR_OCCURRED(tstate);
        return NULL;
    }

    return borrowed_result;
#endif

#if PYTHON_VERSION < 0x360
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34(dict_object, key, hash, &value_addr);

    if (unlikely(entry == NULL || *value_addr == NULL)) {
        return NULL;
    }
#else
#if PYTHON_VERSION < 0x370
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_DictLookupCompact(dict_object, key, hash, &value_addr);
#elif PYTHON_VERSION < 0x3b0
    PyObject *result;
    Py_ssize_t ix = Nuitka_DictLookupCompactResult(dict_object, key, hash, &result);
#elif defined(Py_GIL_DISABLED)
    PyObject *result;
    Py_ssize_t ix = Nuitka_Py_dict_lookup_threadsafe(dict_object, key, hash, &result);
#else
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookup(dict_object, key, hash, &value_addr);
#endif

    if (unlikely(ix < 0)) {
        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x370 || (PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED))
    assert(value_addr != NULL);
    PyObject *result = *value_addr;
#endif
    if (unlikely(result == NULL)) {
        return NULL;
    }

    CHECK_OBJECT(result);
    return result;
#endif
}

PyObject *DICT_GET_ITEM1(PyThreadState *tstate, PyObject *dict, PyObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));

    CHECK_OBJECT(key);

    Py_hash_t hash;

// This variant is uncertain about the hashing.
#if PYTHON_VERSION < 0x300
    if (PyString_CheckExact(key)) {
        hash = ((PyStringObject *)key)->ob_shash;

        if (unlikely(hash == -1)) {
            hash = PyString_Type.tp_hash(key);
        }
    } else {
        hash = HASH_VALUE_WITHOUT_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;
    PyDictEntry *entry = Nuitka_DictLookupLegacy(dict_object, key, hash);

    if (unlikely(entry == NULL || entry->me_value == NULL)) {
        return NULL;
    }

    CHECK_OBJECT(entry->me_value);
    Py_INCREF(entry->me_value);
    return entry->me_value;
#else
    if (PyUnicode_CheckExact(key)) {
        hash = Nuitka_Py_unicode_get_hash(key);

        if (unlikely(hash == -1)) {
            hash = PyUnicode_Type.tp_hash(key);
        }
    } else {
        hash = HASH_VALUE_WITHOUT_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;

#if PYTHON_VERSION < 0x360
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34(dict_object, key, hash, &value_addr);

    if (unlikely(entry == NULL || *value_addr == NULL)) {
        return NULL;
    }
#else
#if PYTHON_VERSION < 0x370
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_DictLookupCompact(dict_object, key, hash, &value_addr);
#elif PYTHON_VERSION < 0x3b0
    PyObject *result;
    Py_ssize_t ix = Nuitka_DictLookupCompactResult(dict_object, key, hash, &result);
#elif defined(Py_GIL_DISABLED)
    PyObject *result;
    Py_ssize_t ix = Nuitka_Py_dict_lookup_threadsafe(dict_object, key, hash, &result);
#else
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookup(dict_object, key, hash, &value_addr);
#endif

    if (unlikely(ix < 0)) {
        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x370 || (PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED))
    assert(value_addr != NULL);
    PyObject *result = *value_addr;
#endif
    if (unlikely(result == NULL)) {
        return NULL;
    }

    CHECK_OBJECT(result);

#if defined(Py_GIL_DISABLED)
    return result;
#else
    Py_INCREF(result);
    return result;
#endif
#endif
}

#if PYTHON_VERSION >= 0x3c0
static PyObject *Nuitka_CreateKeyError(PyThreadState *tstate, PyObject *key) {
    return (PyObject *)Nuitka_BaseExceptionSingleArg_new(tstate, (PyTypeObject *)PyExc_KeyError, key);
}
#endif

void SET_CURRENT_EXCEPTION_KEY_ERROR(PyThreadState *tstate, PyObject *key) {
#if PYTHON_VERSION < 0x3c0
    /* Wrap all kinds of tuples, because normalization will later unwrap
     * it, but then that changes the key for the KeyError, which is not
     * welcome. The check is inexact, as the unwrapping one is too.
     */
    if (PyTuple_Check(key) || key == Py_None) {
        PyObject *tuple = MAKE_TUPLE1(tstate, key);

        SET_CURRENT_EXCEPTION_TYPE0_VALUE1(tstate, PyExc_KeyError, tuple);
    } else {
        SET_CURRENT_EXCEPTION_TYPE0_VALUE0(tstate, PyExc_KeyError, key);
    }
#else
    struct Nuitka_ExceptionPreservationItem exception_state = {Nuitka_CreateKeyError(tstate, key)};

    RESTORE_ERROR_OCCURRED_STATE(tstate, &exception_state);
#endif
}

// TODO: This gives a reference, where would often be one time immediate users
// of the value, forcing temporary variable releases on the outside. We need
// to add indication of how long a value is going to be used, so in case where
// we have the knowledge, we can provide the reference or not. Maybe we can
// also include temporary nature of the key and/or dict releases to be done
// inside of such helper code, possibly in template generation, where also
// the hashing check wouldn't be needed anymore.
PyObject *DICT_GET_ITEM_WITH_ERROR(PyThreadState *tstate, PyObject *dict, PyObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_CheckExact(dict));

    CHECK_OBJECT(key);

    Py_hash_t hash;

// This variant is uncertain about the hashing.
#if PYTHON_VERSION < 0x300
    if (PyString_CheckExact(key)) {
        hash = ((PyStringObject *)key)->ob_shash;

        if (unlikely(hash == -1)) {
            hash = HASH_VALUE_WITHOUT_ERROR(tstate, key);
        }

        if (unlikely(hash == -1)) {
            return NULL;
        }
    } else {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;
    PyDictEntry *entry = Nuitka_DictLookupLegacy(dict_object, key, hash);

    if (unlikely(entry == NULL || entry->me_value == NULL)) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);

        return NULL;
    }

    CHECK_OBJECT(entry->me_value);
    Py_INCREF(entry->me_value);
    return entry->me_value;
#else
    if (!PyUnicode_CheckExact(key) || (hash = Nuitka_Py_unicode_get_hash(key)) == -1) {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);
        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;

#if PYTHON_VERSION < 0x360
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34(dict_object, key, hash, &value_addr);

    if (unlikely(entry == NULL || *value_addr == NULL)) {
        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            return NULL;
        }

        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);

        return NULL;
    }
#else
#if PYTHON_VERSION < 0x370
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_DictLookupCompact(dict_object, key, hash, &value_addr);
#elif PYTHON_VERSION < 0x3b0
    PyObject *result;
    Py_ssize_t ix = Nuitka_DictLookupCompactResult(dict_object, key, hash, &result);
#elif defined(Py_GIL_DISABLED)
    PyObject *result;
    Py_ssize_t ix = Nuitka_Py_dict_lookup_threadsafe(dict_object, key, hash, &result);
#else
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookup(dict_object, key, hash, &value_addr);
#endif

    if (unlikely(ix < 0)) {
        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            return NULL;
        }

        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);

        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x370 || (PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED))
    assert(value_addr != NULL);
    PyObject *result = *value_addr;
#endif

    if (unlikely(result == NULL)) {
        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            return NULL;
        }

        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);

        return NULL;
    }

    CHECK_OBJECT(result);

#if defined(Py_GIL_DISABLED)
    return result;
#else
    Py_INCREF(result);
    return result;
#endif
#endif
}

PyObject *DICT_GET_ITEM_WITH_HASH_ERROR1(PyThreadState *tstate, PyObject *dict, PyObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_CheckExact(dict));

    CHECK_OBJECT(key);

    Py_hash_t hash;

// This variant is uncertain about the hashing.
#if PYTHON_VERSION < 0x300
    if (PyString_CheckExact(key)) {
        hash = ((PyStringObject *)key)->ob_shash;

        if (unlikely(hash == -1)) {
            hash = HASH_VALUE_WITHOUT_ERROR(tstate, key);
        }

        if (unlikely(hash == -1)) {
            return NULL;
        }
    } else {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;
    PyDictEntry *entry = Nuitka_DictLookupLegacy(dict_object, key, hash);

    if (unlikely(entry == NULL || entry->me_value == NULL)) {
        return NULL;
    }

    CHECK_OBJECT(entry->me_value);
    Py_INCREF(entry->me_value);
    return entry->me_value;
#else
    if (!PyUnicode_CheckExact(key) || (hash = Nuitka_Py_unicode_get_hash(key)) == -1) {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);
        if (unlikely(hash == -1)) {
            return NULL;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;

#if PYTHON_VERSION < 0x360
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34(dict_object, key, hash, &value_addr);

    if (unlikely(entry == NULL || *value_addr == NULL)) {
        return NULL;
    }
#else
#if PYTHON_VERSION < 0x370
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_DictLookupCompact(dict_object, key, hash, &value_addr);
#elif PYTHON_VERSION < 0x3b0
    PyObject *result;
    Py_ssize_t ix = Nuitka_DictLookupCompactResult(dict_object, key, hash, &result);
#elif defined(Py_GIL_DISABLED)
    PyObject *result;
    Py_ssize_t ix = Nuitka_Py_dict_lookup_threadsafe(dict_object, key, hash, &result);
#else
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookup(dict_object, key, hash, &value_addr);
#endif

    if (unlikely(ix < 0)) {
        return NULL;
    }
#endif

#if PYTHON_VERSION < 0x370 || (PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED))
    assert(value_addr != NULL);
    PyObject *result = *value_addr;
#endif

    if (unlikely(result == NULL)) {
        return NULL;
    }

    CHECK_OBJECT(result);

#if defined(Py_GIL_DISABLED)
    return result;
#else
    Py_INCREF(result);
    return result;
#endif
#endif
}

int DICT_HAS_ITEM(PyThreadState *tstate, PyObject *dict, PyObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));

    CHECK_OBJECT(key);

    Py_hash_t hash;

// This variant is uncertain about the hashing.
#if PYTHON_VERSION < 0x300
    if (PyString_CheckExact(key)) {
        hash = ((PyStringObject *)key)->ob_shash;

        if (unlikely(hash == -1)) {
            hash = PyString_Type.tp_hash(key);
        }
    } else {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);

        if (unlikely(hash == -1)) {
            return -1;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;
    PyDictEntry *entry = Nuitka_DictLookupLegacy(dict_object, key, hash);

    if (unlikely(entry == NULL)) {
        return -1;
    }

    if (entry->me_value == NULL) {
        return 0;
    }

    return 1;
#else
    if (!PyUnicode_CheckExact(key) || (hash = Nuitka_Py_unicode_get_hash(key)) == -1) {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);
        if (unlikely(hash == -1)) {
            return -1;
        }
    }

    PyDictObject *dict_object = (PyDictObject *)dict;

#if PYTHON_VERSION < 0x360
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34(dict_object, key, hash, &value_addr);

    if (unlikely(entry == NULL)) {
        return -1;
    }

    if (*value_addr == NULL) {
        return 0;
    }

    return 1;
#else
#if PYTHON_VERSION < 0x370
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_DictLookupCompact(dict_object, key, hash, &value_addr);
#elif PYTHON_VERSION < 0x3b0
    PyObject *result;
    Py_ssize_t ix = Nuitka_DictLookupCompactResult(dict_object, key, hash, &result);
#elif defined(Py_GIL_DISABLED)
    PyObject *result;
    Py_ssize_t ix = Nuitka_Py_dict_lookup_threadsafe(dict_object, key, hash, &result);
#else
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookup(dict_object, key, hash, &value_addr);
#endif

    if (unlikely(ix < 0)) {
        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            return -1;
        }

        return 0;
    }

#if defined(Py_GIL_DISABLED)
    if (result == NULL) {
        return 0;
    }

    Py_DECREF(result);
    return 1;
#endif

#if PYTHON_VERSION < 0x370 || (PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED))
    assert(value_addr != NULL);
    PyObject *result = *value_addr;
#endif

    if (unlikely(result == NULL)) {
        return 0;
    }
#endif
    return 1;
#endif
}

#if PYTHON_VERSION < 0x300
PyObject *DICT_ITEMS(PyObject *dict) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));

    PyDictObject *mp = (PyDictObject *)dict;

    PyObject *result;
    Py_ssize_t size;

    /* Preallocate the list of tuples, to avoid allocations during
     * the loop over the items, which could trigger GC, which
     * could resize the dict. :-(
     */
retry:
    size = mp->ma_used;
    result = MAKE_LIST_EMPTY(tstate, size);
    CHECK_OBJECT(result);

    for (Py_ssize_t i = 0; i < size; i++) {
        // Later populated.
        PyObject *item = MAKE_TUPLE_EMPTY(tstate, 2);
        CHECK_OBJECT(item);

        PyList_SET_ITEM(result, i, item);
    }

    if (unlikely(size != mp->ma_used)) {
        // Garbage collection can compactify dictionaries.
        Py_DECREF(result);
        goto retry;
    }

    // Nothing must cause any functions to be called
    PyDictEntry *ep = mp->ma_table;
    Py_ssize_t mask = mp->ma_mask;

    for (Py_ssize_t i = 0, j = 0; i <= mask; i++) {
        PyObject *value = ep[i].me_value;
        if (value != NULL) {
            PyObject *key = ep[i].me_key;
            PyObject *item = PyList_GET_ITEM(result, j);
            PyTuple_SET_ITEM0(item, 0, key);
            PyTuple_SET_ITEM0(item, 1, value);

            j++;
        }
    }

    assert(PyList_GET_SIZE(result) == size);

    return result;
}

#if PYTHON_VERSION < 0x300
PyObject *DICT_KEYS(PyObject *dict) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));

    PyDictObject *mp = (PyDictObject *)dict;

    PyObject *result;
    Py_ssize_t size;

    /* Preallocate the list of tuples, to avoid allocations during
     * the loop over the items, which could trigger GC, which
     * could resize the dict. :-(
     */
retry:
    size = mp->ma_used;
    result = MAKE_LIST_EMPTY(tstate, size);
    CHECK_OBJECT(result);

    if (unlikely(size != mp->ma_used)) {
        // Garbage collection can compactify dictionaries.
        Py_DECREF(result);
        goto retry;
    }

    // Nothing must cause any functions to be called
    PyDictEntry *ep = mp->ma_table;
    Py_ssize_t mask = mp->ma_mask;

    for (Py_ssize_t i = 0, j = 0; i <= mask; i++) {
        PyObject *value = ep[i].me_value;
        if (value != NULL) {
            PyObject *key = ep[i].me_key;
            PyList_SET_ITEM0(result, j, key);

            j++;
        }
    }

    assert(PyList_GET_SIZE(result) == size);

    return result;
}
#endif

#if PYTHON_VERSION < 0x300
PyObject *DICT_VALUES(PyObject *dict) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));

    PyDictObject *mp = (PyDictObject *)dict;

    PyObject *result;
    Py_ssize_t size;

    /* Preallocate the list of tuples, to avoid allocations during
     * the loop over the items, which could trigger GC, which
     * could resize the dict. :-(
     */
retry:
    size = mp->ma_used;
    result = MAKE_LIST_EMPTY(tstate, size);
    CHECK_OBJECT(result);

    if (unlikely(size != mp->ma_used)) {
        // Garbage collection can compactify dictionaries.
        Py_DECREF(result);
        goto retry;
    }

    // Nothing must cause any functions to be called
    PyDictEntry *ep = mp->ma_table;
    Py_ssize_t mask = mp->ma_mask;

    for (Py_ssize_t i = 0, j = 0; i <= mask; i++) {
        PyObject *value = ep[i].me_value;
        if (value != NULL) {
            PyList_SET_ITEM0(result, j, value);

            j++;
        }
    }

    assert(PyList_GET_SIZE(result) == size);

    return result;
}
#endif

#endif

#if PYTHON_VERSION < 0x300
typedef struct {
    PyObject_HEAD PyDictObject *di_dict;
    Py_ssize_t di_used;
    Py_ssize_t di_pos;
    PyObject *di_result;
    Py_ssize_t len;
} dictiterobject;
#endif

#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x350
typedef struct {
    PyObject_HEAD PyDictObject *dv_dict;
} _PyDictViewObject;

#endif

// Generic helper for various dictionary iterations, to be inlined.
static inline PyObject *_MAKE_DICT_ITERATOR(PyThreadState *tstate, PyDictObject *dict, PyTypeObject *type,
                                            bool is_iteritems) {
    CHECK_OBJECT((PyObject *)dict);
    assert(PyDict_CheckExact((PyObject *)dict));

#if PYTHON_VERSION < 0x300
    dictiterobject *di = (dictiterobject *)Nuitka_GC_New(type);
    CHECK_OBJECT(di);
    Py_INCREF(dict);
    di->di_dict = dict;
    di->di_used = dict->ma_used;
    di->di_pos = 0;
    di->len = dict->ma_used;
    if (is_iteritems) {
        // TODO: Have this as faster variants, we do these sometimes.
        di->di_result = MAKE_TUPLE2(tstate, Py_None, Py_None);
        CHECK_OBJECT(di->di_result);
    } else {
        di->di_result = NULL;
    }

    Nuitka_GC_Track(di);
    return (PyObject *)di;
#else
    _PyDictViewObject *dv = (_PyDictViewObject *)Nuitka_GC_New(type);
    CHECK_OBJECT(dv);

    Py_INCREF(dict);
    dv->dv_dict = dict;

    Nuitka_GC_Track(dv);
    return (PyObject *)dv;
#endif
}

PyObject *DICT_ITERITEMS(PyThreadState *tstate, PyObject *dict) {
#if PYTHON_VERSION < 0x270
    static PyTypeObject *dictiteritems_type = NULL;

    if (unlikely(dictiteritems_type == NULL)) {
        dictiteritems_type =
            Py_TYPE(CALL_FUNCTION_NO_ARGS(tstate, PyObject_GetAttrString(const_dict_empty, "iteritems")));
    }

    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, dictiteritems_type, true);
#elif PYTHON_VERSION < 0x300
    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, &PyDictIterItem_Type, true);
#else
    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, &PyDictItems_Type, true);
#endif
}

PyObject *DICT_ITERKEYS(PyThreadState *tstate, PyObject *dict) {
#if PYTHON_VERSION < 0x270
    static PyTypeObject *dictiterkeys_type = NULL;

    if (unlikely(dictiterkeys_type == NULL)) {
        dictiterkeys_type =
            Py_TYPE(CALL_FUNCTION_NO_ARGS(tstate, PyObject_GetAttrString(const_dict_empty, "iterkeys")));
    }

    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, dictiterkeys_type, false);
#elif PYTHON_VERSION < 0x300
    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, &PyDictIterKey_Type, false);
#else
    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, &PyDictKeys_Type, false);
#endif
}

PyObject *DICT_ITERVALUES(PyThreadState *tstate, PyObject *dict) {
#if PYTHON_VERSION < 0x270
    static PyTypeObject *dictitervalues_type = NULL;

    if (unlikely(dictitervalues_type == NULL)) {
        dictitervalues_type =
            Py_TYPE(CALL_FUNCTION_NO_ARGS(tstate, PyObject_GetAttrString(const_dict_empty, "itervalues")));
    }

    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, dictitervalues_type, false);
#elif PYTHON_VERSION < 0x300
    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, &PyDictIterValue_Type, false);
#else
    return _MAKE_DICT_ITERATOR(tstate, (PyDictObject *)dict, &PyDictValues_Type, false);
#endif
}

typedef struct {
    PyObject_HEAD PyDictObject *dv_dict;
} dictviewobject;

static PyObject *_MAKE_DICT_VIEW(PyDictObject *dict, PyTypeObject *type) {
    CHECK_OBJECT((PyObject *)dict);
    assert(PyDict_CheckExact((PyObject *)dict));

    dictviewobject *dv = (dictviewobject *)Nuitka_GC_New(type);

    CHECK_OBJECT(dv);
    Py_INCREF(dict);
    dv->dv_dict = (PyDictObject *)dict;
    Nuitka_GC_Track(dv);
    return (PyObject *)dv;
}

PyObject *DICT_VIEWKEYS(PyObject *dict) {
#if PYTHON_VERSION < 0x270
    static PyTypeObject *dictkeysview_type = NULL;

    if (unlikely(dictkeysview_type)) {
        dictkeysview_type = Py_TYPE(PyObject_GetIter(PyObject_GetAttrString(const_dict_empty, "viewkeys")));
    }

    return _MAKE_DICT_VIEW((PyDictObject *)dict, dictkeysview_type);
#else
    return _MAKE_DICT_VIEW((PyDictObject *)dict, &PyDictKeys_Type);
#endif
}

PyObject *DICT_VIEWVALUES(PyObject *dict) {
#if PYTHON_VERSION < 0x270
    static PyTypeObject *dictvaluesview_type = NULL;

    if (unlikely(dictvaluesview_type)) {
        dictvaluesview_type = Py_TYPE(PyObject_GetIter(PyObject_GetAttrString(const_dict_empty, "viewvalues")));
    }

    return _MAKE_DICT_VIEW((PyDictObject *)dict, dictvaluesview_type);
#else
    return _MAKE_DICT_VIEW((PyDictObject *)dict, &PyDictValues_Type);
#endif
}

PyObject *DICT_VIEWITEMS(PyObject *dict) {
#if PYTHON_VERSION < 0x270
    static PyTypeObject *dictvaluesview_type = NULL;

    if (unlikely(dictvaluesview_type)) {
        dictvaluesview_type = Py_TYPE(PyObject_GetIter(PyObject_GetAttrString(const_dict_empty, "viewitems")));
    }

    return _MAKE_DICT_VIEW((PyDictObject *)dict, dictvaluesview_type);
#else
    return _MAKE_DICT_VIEW((PyDictObject *)dict, &PyDictItems_Type);
#endif
}

#if PYTHON_VERSION >= 0x3e0
static PyDictObject *_Nuitka_AllocatePyDictObjectFresh(void) {
    size_t pre_size = _PyType_PreHeaderSize(&PyDict_Type);
    size_t size = _PyObject_SIZE(&PyDict_Type);

#ifdef Py_GIL_DISABLED
    // Allocate through the type, so that free-threaded builds place the object
    // in the GC heap, where the collector looks for it.
    char *alloc = (char *)_PyObject_MallocWithType(&PyDict_Type, size + pre_size);
#else
    char *alloc = (char *)NuitkaObject_Malloc(size + pre_size);
#endif
    assert(alloc != NULL);

    ((PyObject **)alloc)[0] = NULL;
    ((PyObject **)alloc)[1] = NULL;

    PyObject *obj = (PyObject *)(alloc + pre_size);

    Nuitka_PyObject_GC_Link(obj);
    _PyObject_Init(obj, &PyDict_Type);

    return (PyDictObject *)obj;
}
#endif

#if PYTHON_VERSION >= 0x300 && (NUITKA_DICT_HAS_FREELIST || !_NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT)
static PyDictObject *_Nuitka_AllocatePyDictObject(PyThreadState *tstate) {
    PyDictObject *result_mp;

#if NUITKA_DICT_HAS_FREELIST
#if PYTHON_VERSION < 0x3d0
    // This is the CPython name, spell-checker: ignore numfree
    PyDictObject **items = tstate->interp->dict_state.free_list;
    int *numfree = &tstate->interp->dict_state.numfree;
#elif PYTHON_VERSION < 0x3e0
    struct _Py_object_freelists *freelists = _Nuitka_object_freelists_GET(tstate);
    struct _Py_dict_freelist *state = &freelists->dicts;
    PyDictObject **items = state->items;
    int *numfree = &state->numfree;
#endif

#if PYTHON_VERSION >= 0x3e0
    struct _Py_freelists *freelists = Nuitka_Py_freelists_GET(tstate);

    result_mp = (PyDictObject *)Nuitka_PyFreeList_Pop(&freelists->dicts);

    if (result_mp != NULL) {
        Nuitka_Py_NewReference((PyObject *)result_mp);
    } else {
        result_mp = _Nuitka_AllocatePyDictObjectFresh();
    }
#else
    if (*numfree) {
        (*numfree) -= 1;
        result_mp = items[*numfree];

        Nuitka_Py_NewReference((PyObject *)result_mp);
    } else {
#if PYTHON_VERSION >= 0x3e0
        result_mp = _Nuitka_AllocatePyDictObjectFresh();
#else
        result_mp = (PyDictObject *)Nuitka_GC_New(&PyDict_Type);
#endif
    }
#endif
#else
#if PYTHON_VERSION >= 0x3e0
    result_mp = _Nuitka_AllocatePyDictObjectFresh();
#else
    result_mp = (PyDictObject *)Nuitka_GC_New(&PyDict_Type);
#endif
#endif
#if PYTHON_VERSION >= 0x3e0
    result_mp->_ma_watcher_tag = 0;
#endif

    CHECK_OBJECT(result_mp);
    assert(PyDict_CheckExact((PyObject *)result_mp));
    return result_mp;
}
#endif

#if PYTHON_VERSION >= 0x360
NUITKA_MAY_BE_UNUSED static PyDictKeysObject *_Nuitka_AllocatePyDictKeysObject(PyThreadState *tstate,
                                                                               Py_ssize_t keys_size) {
    // CPython names, spell-checker: ignore dictkeys,numfree
    PyDictKeysObject *dk;

// TODO: Cannot always use cached objects. Need to also consider
// "log2_size == PyDict_LOG_MINSIZE && unicode" as a criterion,
// seems it can only be used for the smallest keys type.
#if NUITKA_DICT_HAS_FREELIST && 0
#if PYTHON_VERSION < 0x3d0
    PyDictKeysObject **items = tstate->interp->dict_state.keys_free_list;
    int *numfree = &tstate->interp->dict_state.keys_numfree;
#else
    struct _Py_object_freelists *freelists = _Nuitka_object_freelists_GET(tstate);
    struct _Py_dictkeys_freelist *state = &freelists->dictkeys;
    PyDictKeysObject **items = state->items;
    int *numfree = &state->numfree;
#endif

    if (*numfree) {
        (*numfree) -= 1;
        dk = items[*numfree];
    } else
#endif
    {
#if PYTHON_VERSION < 0x3d0
        dk = (PyDictKeysObject *)NuitkaObject_Malloc(keys_size);
#else
        dk = (PyDictKeysObject *)NuitkaMem_Malloc(keys_size);
#endif
    }

    return dk;
}
#endif

#if PYTHON_VERSION >= 0x360 && !_NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT

NUITKA_MAY_BE_UNUSED static Py_ssize_t _Nuitka_Py_PyDict_KeysSize(PyDictKeysObject *keys) {
#if PYTHON_VERSION < 0x360
    return sizeof(PyDictKeysObject) + (DK_SIZE(keys) - 1) * sizeof(PyDictKeyEntry);
#elif PYTHON_VERSION < 0x370
    return (sizeof(PyDictKeysObject) - Py_MEMBER_SIZE(PyDictKeysObject, dk_indices) + DK_IXSIZE(keys) * DK_SIZE(keys) +
            DK_USABLE_FRACTION(DK_SIZE(keys)) * sizeof(PyDictKeyEntry));
#elif PYTHON_VERSION < 0x3b0
    return (sizeof(PyDictKeysObject) + DK_IXSIZE(keys) * DK_SIZE(keys) +
            DK_USABLE_FRACTION(DK_SIZE(keys)) * sizeof(PyDictKeyEntry));
#else
    size_t entry_size = keys->dk_kind == DICT_KEYS_GENERAL ? sizeof(PyDictKeyEntry) : sizeof(PyDictUnicodeEntry);
    return (sizeof(PyDictKeysObject) + ((size_t)1 << keys->dk_log2_index_bytes) +
            DK_USABLE_FRACTION(DK_SIZE(keys)) * entry_size);
#endif
}
#endif

static inline PyDictValues *_Nuitka_PyDict_new_values(Py_ssize_t size) {
#if PYTHON_VERSION < 0x3b0
    Py_ssize_t values_size = sizeof(PyObject *) * size;
    PyDictValues *result = (PyDictValues *)NuitkaMem_Malloc(values_size);
    assert(result != NULL);

    return result;
#elif PYTHON_VERSION < 0x3d0
    Py_ssize_t values_size = sizeof(PyObject *) * size;

    // With Python3.11-3.12 a prefix is allocated too.
    size_t prefix_size = _Py_SIZE_ROUND_UP(size + 2, sizeof(PyObject *));
    size_t n = prefix_size + values_size;
    uint8_t *mem = (uint8_t *)NuitkaMem_Malloc(n);
    assert(mem != NULL);

    assert(prefix_size % sizeof(PyObject *) == 0);
    mem[prefix_size - 1] = (uint8_t)prefix_size;

    return (PyDictValues *)(mem + prefix_size);
#else
    assert(size >= 1);
    size_t suffix_size = _Py_SIZE_ROUND_UP(size, sizeof(PyObject *));
    assert(suffix_size < 128);
    assert(suffix_size % sizeof(PyObject *) == 0);
    size_t n = (size + 1) * sizeof(PyObject *) + suffix_size;
    PyDictValues *result = (PyDictValues *)NuitkaMem_Malloc(n);
    assert(result != NULL);

    result->embedded = 0;
    result->size = 0;
    assert(size < 256);
    result->capacity = (uint8_t)size;
    return result;
#endif
}

#if PYTHON_VERSION >= 0x3d0

static PyDictValues *_Nuitka_PyDict_copy_values(PyDictValues *values) {
    PyDictValues *new_values = _Nuitka_PyDict_new_values(values->capacity);

    new_values->size = values->size;

    uint8_t *values_order = get_insertion_order_array(values);
    uint8_t *new_values_order = get_insertion_order_array(new_values);

    memcpy(new_values_order, values_order, values->capacity);

    for (int i = 0; i < values->capacity; i++) {
        new_values->values[i] = values->values[i];
    }
    assert(new_values->embedded == 0);
    return new_values;
}
#endif

#include "HelpersDictionariesGenerated.c"

// Compare two dictionary keys with either the normal type comparison or a
// caller supplied equality function. The function returns a tri-state value so
// exceptions from a custom comparison are propagated like CPython's own
// comparison callbacks.
static inline nuitka_bool Nuitka_DictKeysEqual(PyObject *key1, PyObject *key2, richcmpfunc equal_func) {
    if (likely(equal_func == NULL)) {
        return RICH_COMPARE_EQ_NBOOL_OBJECT_OBJECT(key1, key2);
    }

    PyObject *result = (*equal_func)(key1, key2, Py_EQ);

    if (unlikely(result == NULL)) {
        return NUITKA_BOOL_EXCEPTION;
    }

    nuitka_bool truth = CHECK_IF_TRUE_NBOOL(result);
    Py_DECREF(result);

    return truth;
}

static inline int Nuitka_DictKeysEqualUnicode(PyObject *key1, PyObject *key2, richcmpfunc equal_func) {
    if (unlikely(equal_func != NULL)) {
        return Nuitka_DictKeysEqual(key1, key2, equal_func);
    }

    return RICH_COMPARE_EQ_CBOOL_UNICODE_UNICODE(key1, key2);
}

#if PYTHON_VERSION >= 0x3c0
static char const *Nuitka_DictEventMessage(PyDict_WatchEvent event) {
    switch (event) {
    case PyDict_EVENT_ADDED:
        return "in PyDict_EVENT_ADDED watcher callback";
    case PyDict_EVENT_MODIFIED:
        return "in PyDict_EVENT_MODIFIED watcher callback";
    case PyDict_EVENT_DELETED:
        return "in PyDict_EVENT_DELETED watcher callback";
    case PyDict_EVENT_CLONED:
        return "in PyDict_EVENT_CLONED watcher callback";
    case PyDict_EVENT_CLEARED:
        return "in PyDict_EVENT_CLEARED watcher callback";
    case PyDict_EVENT_DEALLOCATED:
        return "in PyDict_EVENT_DEALLOCATED watcher callback";
    }

    return "in unknown dict watcher callback";
}

static void Nuitka_DictSendEvent(PyThreadState *tstate, int watcher_bits, PyDict_WatchEvent event, PyDictObject *mp,
                                 PyObject *key, PyObject *value) {
    PyInterpreterState *interp = tstate->interp;

    for (int i = 0; i < DICT_MAX_WATCHERS; i++) {
        if (watcher_bits & 1) {
#if PYTHON_VERSION >= 0x3d0
            PyDict_WatchCallback cb = (PyDict_WatchCallback)FT_ATOMIC_LOAD_PTR_ACQUIRE(interp->dict_state.watchers[i]);
#else
            PyDict_WatchCallback cb = interp->dict_state.watchers[i];
#endif

            if (cb && cb(event, (PyObject *)mp, key, value) < 0) {
                Nuitka_WriteUnraisableMsg(tstate, Nuitka_DictEventMessage(event), NULL);
            }
        }

        watcher_bits >>= 1;
    }
}

// Notify dictionary watchers. Mutation helpers send events before changing
// the dictionary and update the version tag afterwards.
static void Nuitka_DictNotifyEvent(PyThreadState *tstate, PyDictObject *mp, PyDict_WatchEvent event, PyObject *key,
                                   PyObject *value) {
    int watcher_bits;

#if PYTHON_VERSION < 0x3d0
    watcher_bits = mp->ma_version_tag & DICT_VERSION_MASK;
#elif PYTHON_VERSION < 0x3e0
    watcher_bits = mp->ma_version_tag & DICT_WATCHER_MASK;
#elif PYTHON_VERSION < 0x3e5
    // CPython 3.14.5 added FT_ATOMIC_LOAD_UINT64_ACQUIRE.
    watcher_bits = mp->_ma_watcher_tag & DICT_WATCHER_MASK;
#else
    watcher_bits = (int)(FT_ATOMIC_LOAD_UINT64_ACQUIRE(mp->_ma_watcher_tag) & DICT_WATCHER_MASK);
#endif

    if (watcher_bits != 0) {
        Nuitka_DictSendEvent(tstate, watcher_bits, event, mp, key, value);
    }
}

#endif

void DICT_CLEAR(PyObject *dict) {
    CHECK_OBJECT(dict);
    assert(PyDict_CheckExact(dict));

    // TODO: Could inline this for enhanced optimization, but it does
    // some pretty sophisticated memory handling.
    PyDict_Clear(dict);
}

#if PYTHON_VERSION >= 0x3b0
static inline int Nuitka_py_get_index_from_order(PyDictObject *mp, Py_ssize_t i) {
    assert(mp->ma_used <= SHARED_KEYS_MAX_SIZE);
#if PYTHON_VERSION < 0x3d0
    assert(i < (((char *)mp->ma_values)[-2]));
    return ((char *)mp->ma_values)[-3 - i];
#else
    assert(i < mp->ma_values->size);
    uint8_t *array = get_insertion_order_array(mp->ma_values);
    return array[i];
#endif
}
#endif

#if PYTHON_VERSION >= 0x3b0

static inline Py_ssize_t Nuitka_Py_dictkeys_get_index(const PyDictKeysObject *keys, Py_ssize_t i) {
    int log2size = DK_LOG_SIZE(keys);
    Py_ssize_t ix;

    if (log2size < 8) {
        ix = LOAD_INDEX(keys, 8, i);

    } else if (log2size < 16) {
        ix = LOAD_INDEX(keys, 16, i);
    }
#if SIZEOF_VOID_P > 4
    else if (log2size >= 32) {
        ix = LOAD_INDEX(keys, 64, i);
    }
#endif
    else {
        ix = LOAD_INDEX(keys, 32, i);
    }

    assert(ix >= DKIX_DUMMY);
    return ix;
}

// From CPython
#define PERTURB_SHIFT 5

// 3.13+
#if PYTHON_VERSION >= 0x3d0

static inline Py_ALWAYS_INLINE
    Py_ssize_t Nuitka_Py_dictkeys_do_lookup(PyDictObject *mp, PyDictKeysObject *dk, PyObject *key, Py_hash_t hash,
                                            int (*check_lookup)(PyDictObject *, PyDictKeysObject *, void *,
                                                                Py_ssize_t ix, PyObject *key, Py_hash_t, richcmpfunc),
                                            richcmpfunc equal_func) {
    void *ep0 = _DK_ENTRIES(dk);
    size_t mask = DK_MASK(dk);
    size_t perturb = hash;
    size_t i = (size_t)hash & mask;
    Py_ssize_t ix;
    for (;;) {
        ix = Nuitka_Py_dictkeys_get_index(dk, i);
        if (ix >= 0) {
            int cmp = check_lookup(mp, dk, ep0, ix, key, hash, equal_func);
            if (cmp < 0) {
                return cmp;
            } else if (cmp) {
                return ix;
            }
        } else if (ix == DKIX_EMPTY) {
            return DKIX_EMPTY;
        }
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);

        // Manual loop unrolling
        ix = Nuitka_Py_dictkeys_get_index(dk, i);
        if (ix >= 0) {
            int cmp = check_lookup(mp, dk, ep0, ix, key, hash, equal_func);
            if (cmp < 0) {
                return cmp;
            } else if (cmp) {
                return ix;
            }
        } else if (ix == DKIX_EMPTY) {
            return DKIX_EMPTY;
        }
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }
    NUITKA_CANNOT_GET_HERE("Nuitka_Py_dictkeys_do_lookup failed");
}

static inline int Nuitka_Py_dictkeys_compare_unicode_generic(PyDictObject *mp, PyDictKeysObject *dk, void *ep0,
                                                             Py_ssize_t ix, PyObject *key, Py_hash_t hash,
                                                             richcmpfunc equal_func) {
    PyDictUnicodeEntry *ep = &((PyDictUnicodeEntry *)ep0)[ix];
    assert(ep->me_key != NULL);
    assert(PyUnicode_CheckExact(ep->me_key));
    assert(!PyUnicode_CheckExact(key));

    if (Nuitka_Py_unicode_get_hash(ep->me_key) == hash) {
        PyObject *startkey = ep->me_key;
        Py_INCREF(startkey);
        nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
        Py_DECREF(startkey);
        if (cmp == NUITKA_BOOL_EXCEPTION) {
            return DKIX_ERROR;
        }
        if (dk == mp->ma_keys && ep->me_key == startkey) {
            return cmp;
        } else {
            /* The dict was mutated, restart */
            return DKIX_KEY_CHANGED;
        }
    }
    return 0;
}

static Py_ssize_t Nuitka_Py_unicodekeys_lookup_genericWithEq(PyDictObject *mp, PyDictKeysObject *dk, PyObject *key,
                                                             Py_hash_t hash, richcmpfunc equal_func) {
    return Nuitka_Py_dictkeys_do_lookup(mp, dk, key, hash, Nuitka_Py_dictkeys_compare_unicode_generic, equal_func);
}

static inline int Nuitka_Py_dictkeys_compare_generic(PyDictObject *mp, PyDictKeysObject *dk, void *ep0, Py_ssize_t ix,
                                                     PyObject *key, Py_hash_t hash, richcmpfunc equal_func) {
    PyDictKeyEntry *ep = &((PyDictKeyEntry *)ep0)[ix];
    assert(ep->me_key != NULL);
    if (ep->me_key == key) {
        return 1;
    }
    if (ep->me_hash == hash) {
        PyObject *startkey = ep->me_key;
        Py_INCREF(startkey);
        nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
        Py_DECREF(startkey);
        if (cmp == NUITKA_BOOL_EXCEPTION) {
            return DKIX_ERROR;
        }
        if (dk == mp->ma_keys && ep->me_key == startkey) {
            return cmp;
        } else {
            /* The dict was mutated, restart */
            return DKIX_KEY_CHANGED;
        }
    }
    return 0;
}

// Search non-Unicode key from Unicode table
static Py_ssize_t Nuitka_Py_dictkeys_generic_lookupWithEq(PyDictObject *mp, PyDictKeysObject *dk, PyObject *key,
                                                          Py_hash_t hash, richcmpfunc equal_func) {
    return Nuitka_Py_dictkeys_do_lookup(mp, dk, key, hash, Nuitka_Py_dictkeys_compare_generic, equal_func);
}

static inline int Nuitka_Py_dictkeys_compare_unicode_unicode(PyDictObject *mp, PyDictKeysObject *dk, void *ep0,
                                                             Py_ssize_t ix, PyObject *key, Py_hash_t hash,
                                                             richcmpfunc equal_func) {
    PyDictUnicodeEntry *ep = &((PyDictUnicodeEntry *)ep0)[ix];
    PyObject *ep_key = FT_ATOMIC_LOAD_PTR_RELAXED(ep->me_key);
    assert(ep_key != NULL);
    assert(PyUnicode_CheckExact(ep_key));
    if (ep_key == key) {
        return 1;
    }
    if (Nuitka_Py_unicode_get_hash(ep_key) == hash) {
        int cmp = Nuitka_DictKeysEqualUnicode(ep_key, key, equal_func);

        if (unlikely(cmp == NUITKA_BOOL_EXCEPTION)) {
            return DKIX_ERROR;
        }

        if (cmp) {
            return 1;
        }
    }
    return 0;
}

Py_ssize_t Nuitka_Py_unicodekeys_lookup_unicodeWithEq(PyDictKeysObject *dk, PyObject *key, Py_hash_t hash,
                                                      richcmpfunc equal_func) {
    return Nuitka_Py_dictkeys_do_lookup(NULL, dk, key, hash, Nuitka_Py_dictkeys_compare_unicode_unicode, equal_func);
}

Py_ssize_t _Py_HOT_FUNCTION Nuitka_Py_unicodekeys_lookup_unicode(PyDictKeysObject *dk, PyObject *key, Py_hash_t hash) {
    return Nuitka_Py_unicodekeys_lookup_unicodeWithEq(dk, key, hash, NULL);
}

#ifdef Py_GIL_DISABLED

static inline int Nuitka_Py_dictkeys_compare_unicode_generic_threadsafe(PyDictObject *mp, PyDictKeysObject *dk,
                                                                        void *ep0, Py_ssize_t ix, PyObject *key,
                                                                        Py_hash_t hash, richcmpfunc equal_func) {
    PyDictUnicodeEntry *ep = &((PyDictUnicodeEntry *)ep0)[ix];
    PyObject *startkey = _Py_atomic_load_ptr_relaxed(&ep->me_key);
    assert(startkey == NULL || PyUnicode_CheckExact(ep->me_key));
    assert(!PyUnicode_CheckExact(key));

    if (startkey != NULL) {
        if (!_Py_TryIncrefCompare(&ep->me_key, startkey)) {
            return DKIX_KEY_CHANGED;
        }

        if (Nuitka_Py_unicode_get_hash(startkey) == hash) {
            nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
            Py_DECREF(startkey);
            if (cmp == NUITKA_BOOL_EXCEPTION) {
                return DKIX_ERROR;
            }
            if (dk == _Py_atomic_load_ptr_relaxed(&mp->ma_keys) &&
                startkey == _Py_atomic_load_ptr_relaxed(&ep->me_key)) {
                return cmp;
            } else {
                /* The dict was mutated, restart */
                return DKIX_KEY_CHANGED;
            }
        } else {
            Py_DECREF(startkey);
        }
    }
    return 0;
}

// Search non-Unicode key from Unicode table
static Py_ssize_t Nuitka_Py_unicodekeys_lookup_generic_threadsafeWithEq(PyDictObject *mp, PyDictKeysObject *dk,
                                                                        PyObject *key, Py_hash_t hash,
                                                                        richcmpfunc equal_func) {
    return Nuitka_Py_dictkeys_do_lookup(mp, dk, key, hash, Nuitka_Py_dictkeys_compare_unicode_generic_threadsafe,
                                        equal_func);
}

static inline int Nuitka_Py_dictkeys_compare_unicode_unicode_threadsafe(PyDictObject *mp, PyDictKeysObject *dk,
                                                                        void *ep0, Py_ssize_t ix, PyObject *key,
                                                                        Py_hash_t hash, richcmpfunc equal_func) {
    PyDictUnicodeEntry *ep = &((PyDictUnicodeEntry *)ep0)[ix];
    PyObject *startkey = _Py_atomic_load_ptr_relaxed(&ep->me_key);
    assert(startkey == NULL || PyUnicode_CheckExact(startkey));
    if (startkey == key) {
        return 1;
    }
    if (startkey != NULL) {
        if (unlikely(equal_func != NULL)) {
            if (_Py_IsImmortal(startkey)) {
                if (Nuitka_Py_unicode_get_hash(startkey) == hash) {
                    nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);

                    if (cmp == NUITKA_BOOL_EXCEPTION) {
                        return DKIX_ERROR;
                    }

                    return cmp == NUITKA_BOOL_TRUE;
                }
            } else {
                if (!_Py_TryIncrefCompare(&ep->me_key, startkey)) {
                    return DKIX_KEY_CHANGED;
                }

                nuitka_bool cmp = NUITKA_BOOL_FALSE;

                if (Nuitka_Py_unicode_get_hash(startkey) == hash) {
                    cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
                }

                Py_DECREF(startkey);

                if (cmp == NUITKA_BOOL_EXCEPTION) {
                    return DKIX_ERROR;
                }

                return cmp == NUITKA_BOOL_TRUE;
            }
        } else if (_Py_IsImmortal(startkey)) {
            return Nuitka_Py_unicode_get_hash(startkey) == hash && RICH_COMPARE_EQ_CBOOL_UNICODE_UNICODE(startkey, key);
        } else {
            if (!_Py_TryIncrefCompare(&ep->me_key, startkey)) {
                return DKIX_KEY_CHANGED;
            }
            if (Nuitka_Py_unicode_get_hash(startkey) == hash && RICH_COMPARE_EQ_CBOOL_UNICODE_UNICODE(startkey, key)) {
                Py_DECREF(startkey);
                return 1;
            }
            Py_DECREF(startkey);
        }
    }
    return 0;
}

static Py_ssize_t _Py_HOT_FUNCTION Nuitka_Py_unicodekeys_lookup_unicode_threadsafeWithEq(PyDictKeysObject *dk,
                                                                                         PyObject *key, Py_hash_t hash,
                                                                                         richcmpfunc equal_func) {
    return Nuitka_Py_dictkeys_do_lookup(NULL, dk, key, hash, Nuitka_Py_dictkeys_compare_unicode_unicode_threadsafe,
                                        equal_func);
}

static inline int Nuitka_Py_dictkeys_compare_generic_threadsafe(PyDictObject *mp, PyDictKeysObject *dk, void *ep0,
                                                                Py_ssize_t ix, PyObject *key, Py_hash_t hash,
                                                                richcmpfunc equal_func) {
    PyDictKeyEntry *ep = &((PyDictKeyEntry *)ep0)[ix];
    PyObject *startkey = _Py_atomic_load_ptr_relaxed(&ep->me_key);
    if (startkey == key) {
        return 1;
    }
    Py_ssize_t ep_hash = _Py_atomic_load_ssize_relaxed(&ep->me_hash);
    if (ep_hash == hash) {
        if (startkey == NULL || !_Py_TryIncrefCompare(&ep->me_key, startkey)) {
            return DKIX_KEY_CHANGED;
        }
        nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
        Py_DECREF(startkey);
        if (cmp == NUITKA_BOOL_EXCEPTION) {
            return DKIX_ERROR;
        }
        if (dk == _Py_atomic_load_ptr_relaxed(&mp->ma_keys) && startkey == _Py_atomic_load_ptr_relaxed(&ep->me_key)) {
            return cmp;
        } else {
            /* The dict was mutated, restart */
            return DKIX_KEY_CHANGED;
        }
    }
    return 0;
}

static Py_ssize_t Nuitka_Py_dictkeys_generic_lookup_threadsafeWithEq(PyDictObject *mp, PyDictKeysObject *dk,
                                                                     PyObject *key, Py_hash_t hash,
                                                                     richcmpfunc equal_func) {
    return Nuitka_Py_dictkeys_do_lookup(mp, dk, key, hash, Nuitka_Py_dictkeys_compare_generic_threadsafe, equal_func);
}

static inline void Nuitka_Py_dict_ensure_shared_on_read(PyDictObject *mp) {
    if (!_Py_IsOwnedByCurrentThread((PyObject *)mp) && !IS_DICT_SHARED(mp)) {
        // The first time we access a dict from a non-owning thread we mark it
        // as shared. This ensures that a concurrent resize operation will
        // delay freeing the old keys or values using QSBR, which is necessary
        // to safely allow concurrent reads without locking...
        Py_BEGIN_CRITICAL_SECTION(mp);
        if (!IS_DICT_SHARED(mp)) {
            SET_DICT_SHARED(mp);
        }
        Py_END_CRITICAL_SECTION();
    }
}

static Py_ssize_t Nuitka_Py_dict_lookup_threadsafeWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                         PyObject **value_addr, richcmpfunc equal_func) {
    PyDictKeysObject *dk;
    DictKeysKind kind;
    Py_ssize_t ix;
    PyObject *value;

    Nuitka_Py_dict_ensure_shared_on_read(mp);

    dk = _Py_atomic_load_ptr(&mp->ma_keys);
    kind = dk->dk_kind;

    if (kind != DICT_KEYS_GENERAL) {
        if (PyUnicode_CheckExact(key)) {
            ix = Nuitka_Py_unicodekeys_lookup_unicode_threadsafeWithEq(dk, key, hash, equal_func);
        } else {
            ix = Nuitka_Py_unicodekeys_lookup_generic_threadsafeWithEq(mp, dk, key, hash, equal_func);
        }
        if (ix == DKIX_KEY_CHANGED) {
            goto read_failed;
        }

        if (ix >= 0) {
            if (kind == DICT_KEYS_SPLIT) {
                PyDictValues *values = _Py_atomic_load_ptr(&mp->ma_values);
                if (values == NULL)
                    goto read_failed;

                uint8_t capacity = _Py_atomic_load_uint8_relaxed(&values->capacity);
                if (ix >= (Py_ssize_t)capacity)
                    goto read_failed;

                value = _Py_TryXGetRef(&values->values[ix]);
                if (value == NULL)
                    goto read_failed;

                if (values != _Py_atomic_load_ptr(&mp->ma_values)) {
                    Py_DECREF(value);
                    goto read_failed;
                }
            } else {
                value = _Py_TryXGetRef(&DK_UNICODE_ENTRIES(dk)[ix].me_value);
                if (value == NULL) {
                    goto read_failed;
                }

                if (dk != _Py_atomic_load_ptr(&mp->ma_keys)) {
                    Py_DECREF(value);
                    goto read_failed;
                }
            }
        } else {
            value = NULL;
        }
    } else {
        ix = Nuitka_Py_dictkeys_generic_lookup_threadsafeWithEq(mp, dk, key, hash, equal_func);
        if (ix == DKIX_KEY_CHANGED) {
            goto read_failed;
        }
        if (ix >= 0) {
            value = _Py_TryXGetRef(&DK_ENTRIES(dk)[ix].me_value);
            if (value == NULL)
                goto read_failed;

            if (dk != _Py_atomic_load_ptr(&mp->ma_keys)) {
                Py_DECREF(value);
                goto read_failed;
            }
        } else {
            value = NULL;
        }
    }

    *value_addr = value;
    return ix;

read_failed:
    // In addition to the normal races of the dict being modified the _Py_TryXGetRef
    // can all fail if they don't yet have a shared ref count.  That can happen here
    // or in the *_lookup_* helper.  In that case we need to take the lock to avoid
    // mutation and do a normal incref which will make them shared.
    Py_BEGIN_CRITICAL_SECTION(mp);
    PyObject **locked_value_addr = NULL;
    ix = Nuitka_PyDictLookupWithEq(mp, key, hash, &locked_value_addr, equal_func);
    value = locked_value_addr == NULL ? NULL : *locked_value_addr;
    *value_addr = value;
    if (value != NULL) {
        assert(ix >= 0);
        _Py_NewRefWithLock(value);
    }
    Py_END_CRITICAL_SECTION();
    return ix;
}

Py_ssize_t Nuitka_Py_dict_lookup_threadsafe(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject **value_addr) {
    return Nuitka_Py_dict_lookup_threadsafeWithEq(mp, key, hash, value_addr, NULL);
}

// Borrowed lookup with the same lifetime rules as CPython's PyDict_GetItem in
// free-threaded builds. Callers must provide external synchronization if the
// dictionary can be mutated concurrently.
static PyObject *Nuitka_Py_dict_lookup_threadsafe_borrowedWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                                 richcmpfunc equal_func) {
    Nuitka_Py_dict_ensure_shared_on_read(mp);

    PyObject *result;

    Py_BEGIN_CRITICAL_SECTION(mp);
    PyObject **value_addr = NULL;
    Py_ssize_t ix = Nuitka_PyDictLookupWithEq(mp, key, hash, &value_addr, equal_func);

    if (ix >= 0 && value_addr != NULL) {
        result = *value_addr;
    } else {
        result = NULL;
    }
    Py_END_CRITICAL_SECTION();

    return result;
}

static PyObject *Nuitka_Py_dict_lookup_threadsafe_borrowed(PyDictObject *mp, PyObject *key, Py_hash_t hash) {
    return Nuitka_Py_dict_lookup_threadsafe_borrowedWithEq(mp, key, hash, NULL);
}

PyObject *GET_STRING_DICT_VALUE1(PyThreadState *tstate, PyDictObject *dict, Nuitka_StringObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_CheckExact(dict));
    CHECK_OBJECT(key);
    assert(Nuitka_String_CheckExact(key));

    Py_hash_t hash = Nuitka_Py_unicode_get_hash((PyObject *)key);

    if (unlikely(hash == -1)) {
        hash = PyUnicode_Type.tp_hash((PyObject *)key);
    }

    PyObject *result;
    Py_ssize_t ix = Nuitka_Py_dict_lookup_threadsafe(dict, (PyObject *)key, hash, &result);

    if (unlikely(ix < 0)) {
        // Non-string keys placed into a module dictionary can raise during
        // general-table key comparisons; string-dict value lookups suppress
        // comparison errors like 'PyDict_GetItem'.
        if (unlikely(ix == DKIX_ERROR)) {
            CLEAR_ERROR_OCCURRED(tstate);
        }

        return NULL;
    }

    CHECK_OBJECT_X(result);
    return result;
}

PyObject *GET_STRING_DICT_VALUE(PyDictObject *dict, Nuitka_StringObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_CheckExact(dict));
    CHECK_OBJECT(key);
    assert(Nuitka_String_CheckExact(key));

    Py_hash_t hash = Nuitka_Py_unicode_get_hash((PyObject *)key);

    if (unlikely(hash == -1)) {
        hash = PyUnicode_Type.tp_hash((PyObject *)key);
    }

#if _NUITKA_GIL_PROTECTED
    if (likely(dict->ma_keys->dk_kind != DICT_KEYS_GENERAL)) {
        PyObject **value_addr = NULL;
        Py_ssize_t ix = Nuitka_PyDictLookupStr(dict, (PyObject *)key, hash, &value_addr);

        if (ix >= 0 && value_addr != NULL) {
            CHECK_OBJECT_X(*value_addr);
            return *value_addr;
        }

        return NULL;
    }
#endif

    Nuitka_Py_dict_ensure_shared_on_read(dict);

    PyObject *result;
    Py_ssize_t ix;

    Py_BEGIN_CRITICAL_SECTION(dict);
    PyObject **value_addr = NULL;
    ix = Nuitka_PyDictLookup(dict, (PyObject *)key, hash, &value_addr);
    if (ix >= 0 && value_addr != NULL) {
        result = *value_addr;
    } else {
        result = NULL;
    }
    Py_END_CRITICAL_SECTION();

    if (unlikely(ix == DKIX_ERROR)) {
        PyThreadState *tstate = PyThreadState_GET();
        CLEAR_ERROR_OCCURRED(tstate);
    }

    CHECK_OBJECT_X(result);
    return result;
}

#else // Py_GIL_DISABLED

Py_ssize_t Nuitka_Py_dict_lookup_threadsafe(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject **value_addr) {
    Py_ssize_t ix = Nuitka_PyDictLookup(mp, key, hash, &value_addr);
    Py_XNewRef(*value_addr);
    return ix;
}

#endif

static Py_ssize_t Nuitka_PyDictLookupWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr,
                                            richcmpfunc equal_func) {
    PyDictKeysObject *dk;
    DictKeysKind kind;
    Py_ssize_t ix;

    _Py_CRITICAL_SECTION_ASSERT_OBJECT_LOCKED(mp);
restart:
    dk = mp->ma_keys;
    kind = (DictKeysKind)dk->dk_kind;

    if (kind != DICT_KEYS_GENERAL) {
        if (PyUnicode_CheckExact(key)) {
#ifdef Py_GIL_DISABLED
            if (kind == DICT_KEYS_SPLIT) {
                ix = Nuitka_Py_unicodekeys_lookup_unicode_threadsafeWithEq(dk, key, hash, equal_func);

                if (ix == DKIX_KEY_CHANGED) {
                    LOCK_KEYS(dk);
                    ix = Nuitka_Py_unicodekeys_lookup_unicodeWithEq(dk, key, hash, equal_func);
                    UNLOCK_KEYS(dk);
                }
            } else
#endif
            {
                ix = Nuitka_Py_unicodekeys_lookup_unicodeWithEq(dk, key, hash, equal_func);
            }
        } else {
            INCREF_KEYS_FT(dk);
            LOCK_KEYS_IF_SPLIT(dk, kind);

            ix = Nuitka_Py_unicodekeys_lookup_genericWithEq(mp, dk, key, hash, equal_func);

            UNLOCK_KEYS_IF_SPLIT(dk, kind);
            DECREF_KEYS_FT(dk, IS_DICT_SHARED(mp));

            // Dictionary lookup changed the dictionary, retry.
            if (ix == DKIX_KEY_CHANGED) {
                goto restart;
            }
        }

        if (ix >= 0) {
            if (kind == DICT_KEYS_SPLIT) {
                *value_addr = &mp->ma_values->values[ix];
            } else {
                *value_addr = &DK_UNICODE_ENTRIES(dk)[ix].me_value;
            }
        } else {
            *value_addr = NULL;
        }
    } else {
        ix = Nuitka_Py_dictkeys_generic_lookupWithEq(mp, dk, key, hash, equal_func);

        // Dictionary lookup changed the dictionary, retry.
        if (ix == DKIX_KEY_CHANGED) {
            goto restart;
        }

        if (ix >= 0) {
            *value_addr = &DK_ENTRIES(dk)[ix].me_value;
        } else {
            *value_addr = NULL;
        }
    }

    return ix;
}

Py_ssize_t Nuitka_PyDictLookup(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr) {
    return Nuitka_PyDictLookupWithEq(mp, key, hash, value_addr, NULL);
}

#else
static Py_ssize_t Nuitka_Py_unicodekeys_lookup_genericWithEq(PyDictObject *mp, PyDictKeysObject *dk, PyObject *key,
                                                             Py_hash_t hash, richcmpfunc equal_func) {
    PyDictUnicodeEntry *ep0 = DK_UNICODE_ENTRIES(dk);

    size_t mask = DK_MASK(dk);
    size_t perturb = hash;
    size_t i = (size_t)hash & mask;

    while (1) {
        Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(dk, i);

        if (ix >= 0) {
            PyDictUnicodeEntry *ep = &ep0[ix];

            assert(ep->me_key != NULL);
            assert(PyUnicode_CheckExact(ep->me_key));

            if (ep->me_key == key) {
                return ix;
            }

            if (Nuitka_Py_unicode_get_hash(ep->me_key) == hash) {
                PyObject *startkey = ep->me_key;
                Py_INCREF(startkey);
                nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
                Py_DECREF(startkey);

                if (unlikely(cmp == NUITKA_BOOL_EXCEPTION)) {
                    return DKIX_ERROR;
                }

                if (dk == mp->ma_keys && ep->me_key == startkey) {
                    if (cmp == NUITKA_BOOL_TRUE) {
                        return ix;
                    }
                } else {
                    // In case of changed dictionary, trigger restart in caller.
                    return DKIX_KEY_CHANGED;
                }
            }
        } else if (ix == DKIX_EMPTY) {
            return DKIX_EMPTY;
        }
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }

    NUITKA_CANNOT_GET_HERE("Nuitka_Py_unicodekeys_lookup_generic failed");
}

Py_ssize_t Nuitka_Py_unicodekeys_lookup_unicodeWithEq(PyDictKeysObject *dk, PyObject *key, Py_hash_t hash,
                                                      richcmpfunc equal_func) {
    assert(PyUnicode_CheckExact(key));
    assert(dk->dk_kind != DICT_KEYS_GENERAL);

    PyDictUnicodeEntry *ep0 = DK_UNICODE_ENTRIES(dk);

    size_t mask = DK_MASK(dk);
    size_t perturb = hash;
    size_t i = (size_t)hash & mask;

    while (true) {
        Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(dk, i);

        // Found it.
        if (ix >= 0) {
            PyDictUnicodeEntry *ep = &ep0[ix];
            assert(ep->me_key != NULL);
            assert(PyUnicode_CheckExact(ep->me_key));

            if (ep->me_key == key) {
                return ix;
            }

            if (Nuitka_Py_unicode_get_hash(ep->me_key) == hash) {
                int cmp = Nuitka_DictKeysEqualUnicode(ep->me_key, key, equal_func);

                if (unlikely(cmp == NUITKA_BOOL_EXCEPTION)) {
                    return DKIX_ERROR;
                }

                if (cmp) {
                    return ix;
                }
            }
        } else if (ix == DKIX_EMPTY) {
            return DKIX_EMPTY;
        }
        perturb >>= PERTURB_SHIFT;

        i = mask & (i * 5 + perturb + 1);
        ix = Nuitka_Py_dictkeys_get_index(dk, i);

        if (ix >= 0) {
            PyDictUnicodeEntry *ep = &ep0[ix];

            assert(ep->me_key != NULL);
            assert(PyUnicode_CheckExact(ep->me_key));

            if (ep->me_key == key) {
                return ix;
            }

            if (Nuitka_Py_unicode_get_hash(ep->me_key) == hash) {
                int cmp = Nuitka_DictKeysEqualUnicode(ep->me_key, key, equal_func);

                if (unlikely(cmp == NUITKA_BOOL_EXCEPTION)) {
                    return DKIX_ERROR;
                }

                if (cmp) {
                    return ix;
                }
            }
        } else if (ix == DKIX_EMPTY) {
            return DKIX_EMPTY;
        }

        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }

    NUITKA_CANNOT_GET_HERE("Nuitka_Py_unicodekeys_lookup_unicode failed");
}

Py_ssize_t Nuitka_Py_unicodekeys_lookup_unicode(PyDictKeysObject *dk, PyObject *key, Py_hash_t hash) {
    return Nuitka_Py_unicodekeys_lookup_unicodeWithEq(dk, key, hash, NULL);
}

// Search key from Generic table.
static Py_ssize_t Nuitka_Py_dictkeys_generic_lookupWithEq(PyDictObject *mp, PyDictKeysObject *dk, PyObject *key,
                                                          Py_hash_t hash, richcmpfunc equal_func) {
    PyDictKeyEntry *ep0 = DK_ENTRIES(dk);

    size_t mask = DK_MASK(dk);
    size_t perturb = hash;
    size_t i = (size_t)hash & mask;

    while (1) {
        Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(dk, i);

        if (ix >= 0) {
            PyDictKeyEntry *ep = &ep0[ix];
            assert(ep->me_key != NULL);
            if (ep->me_key == key) {
                return ix;
            }
            if (ep->me_hash == hash) {
                PyObject *startkey = ep->me_key;
                Py_INCREF(startkey);
                nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
                Py_DECREF(startkey);

                if (unlikely(cmp == NUITKA_BOOL_EXCEPTION)) {
                    return DKIX_ERROR;
                }
                if (dk == mp->ma_keys && ep->me_key == startkey) {
                    if (cmp == NUITKA_BOOL_TRUE) {
                        return ix;
                    }
                } else {
                    // In case of changed dictionary, trigger restart in caller.
                    return DKIX_KEY_CHANGED;
                }
            }
        } else if (ix == DKIX_EMPTY) {
            return DKIX_EMPTY;
        }
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }
}

static Py_ssize_t Nuitka_PyDictLookupWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr,
                                            richcmpfunc equal_func) {
    PyDictKeysObject *dk;
    DictKeysKind kind;
    Py_ssize_t ix;

    _Py_CRITICAL_SECTION_ASSERT_OBJECT_LOCKED(mp);
restart:
    dk = mp->ma_keys;
    kind = (DictKeysKind)dk->dk_kind;

    if (kind != DICT_KEYS_GENERAL) {
        if (PyUnicode_CheckExact(key)) {
#ifdef Py_GIL_DISABLED
            if (kind == DICT_KEYS_SPLIT) {
                ix = Nuitka_Py_unicodekeys_lookup_unicode_threadsafeWithEq(dk, key, hash, equal_func);

                if (ix == DKIX_KEY_CHANGED) {
                    LOCK_KEYS(dk);
                    ix = Nuitka_Py_unicodekeys_lookup_unicodeWithEq(dk, key, hash, equal_func);
                    UNLOCK_KEYS(dk);
                }
            } else
#endif
            {
                ix = Nuitka_Py_unicodekeys_lookup_unicodeWithEq(dk, key, hash, equal_func);
            }
        } else {
            INCREF_KEYS_FT(dk);
            LOCK_KEYS_IF_SPLIT(dk, kind);

            ix = Nuitka_Py_unicodekeys_lookup_genericWithEq(mp, dk, key, hash, equal_func);

            UNLOCK_KEYS_IF_SPLIT(dk, kind);
            DECREF_KEYS_FT(dk, IS_DICT_SHARED(mp));

            // Dictionary lookup changed the dictionary, retry.
            if (ix == DKIX_KEY_CHANGED) {
                goto restart;
            }
        }

        if (ix >= 0) {
            if (kind == DICT_KEYS_SPLIT) {
                *value_addr = &mp->ma_values->values[ix];
            } else {
                *value_addr = &DK_UNICODE_ENTRIES(dk)[ix].me_value;
            }
        } else {
            *value_addr = NULL;
        }
    } else {
        ix = Nuitka_Py_dictkeys_generic_lookupWithEq(mp, dk, key, hash, equal_func);

        // Dictionary lookup changed the dictionary, retry.
        if (ix == DKIX_KEY_CHANGED) {
            goto restart;
        }

        if (ix >= 0) {
            *value_addr = &DK_ENTRIES(dk)[ix].me_value;
        } else {
            *value_addr = NULL;
        }
    }

    return ix;
}

Py_ssize_t Nuitka_PyDictLookup(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr) {
    return Nuitka_PyDictLookupWithEq(mp, key, hash, value_addr, NULL);
}
#endif

Py_ssize_t Nuitka_PyDictLookupStr(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr) {
    assert(PyUnicode_CheckExact(key));

    PyDictKeysObject *dk = mp->ma_keys;
    assert(dk->dk_kind != DICT_KEYS_GENERAL);

    Py_ssize_t ix = Nuitka_Py_unicodekeys_lookup_unicode(dk, key, hash);

    if (ix >= 0) {
        if (dk->dk_kind == DICT_KEYS_SPLIT) {
            *value_addr = &mp->ma_values->values[ix];
        } else {
            *value_addr = &DK_UNICODE_ENTRIES(dk)[ix].me_value;
        }
    } else {
        *value_addr = NULL;
    }

    return ix;
}

#endif

#if defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3d0

#define NUITKA_DICT_FT_MINSIZE 8
#define NUITKA_DICT_FT_LOG_MINSIZE 3

static inline void Nuitka_DictFTEnsureShared(PyDictObject *mp) {
    if (!_Py_IsOwnedByCurrentThread((PyObject *)mp) && !IS_DICT_SHARED(mp)) {
        SET_DICT_SHARED(mp);
    }
}

static bool Nuitka_DictFTKeysIsEmpty(PyDictKeysObject *keys) {
    return FT_ATOMIC_LOAD_SSIZE_RELAXED(keys->dk_usable) == 0 && FT_ATOMIC_LOAD_SSIZE_RELAXED(keys->dk_nentries) == 0;
}

static void Nuitka_DictFTKeysSetIndex(PyDictKeysObject *keys, Py_ssize_t i, Py_ssize_t ix) {
    int log2size = DK_LOG_SIZE(keys);

    if (log2size < 8) {
        STORE_INDEX(keys, 8, i, ix);
    } else if (log2size < 16) {
        STORE_INDEX(keys, 16, i, ix);
    }
#if SIZEOF_VOID_P > 4
    else if (log2size >= 32) {
        STORE_INDEX(keys, 64, i, ix);
    }
#endif
    else {
        STORE_INDEX(keys, 32, i, ix);
    }
}

static uint8_t Nuitka_DictFTCalculateLog2Keysize(Py_ssize_t minsize) {
    uint8_t log2_size;

    for (log2_size = NUITKA_DICT_FT_LOG_MINSIZE;
         log2_size < SIZEOF_SIZE_T * 8 - 1 && (((Py_ssize_t)1) << log2_size) < minsize; log2_size++) {
    }

    return log2_size;
}

static PyDictKeysObject *Nuitka_DictFTNewKeysObject(PyThreadState *tstate, uint8_t log2_size, bool unicode) {
    int log2_bytes;

    if (log2_size < 8) {
        log2_bytes = log2_size;
    } else if (log2_size < 16) {
        log2_bytes = log2_size + 1;
    }
#if SIZEOF_VOID_P > 4
    else if (log2_size >= 32) {
        log2_bytes = log2_size + 3;
    }
#endif
    else {
        log2_bytes = log2_size + 2;
    }

    if (unlikely(log2_bytes >= SIZEOF_SIZE_T * 8 - 1)) {
        PyErr_NoMemory();
        return NULL;
    }

    size_t index_bytes = ((size_t)1) << log2_bytes;
    size_t entry_size = unicode ? sizeof(PyDictUnicodeEntry) : sizeof(PyDictKeyEntry);
    size_t usable = DK_USABLE_FRACTION(((size_t)1) << log2_size);

    if (unlikely(usable > ((size_t)PY_SSIZE_T_MAX - sizeof(PyDictKeysObject) - index_bytes) / entry_size)) {
        PyErr_NoMemory();
        return NULL;
    }

    size_t keys_size = sizeof(PyDictKeysObject) + index_bytes + entry_size * usable;

    PyDictKeysObject *keys = _Nuitka_AllocatePyDictKeysObject(tstate, keys_size);

    if (unlikely(keys == NULL)) {
        PyErr_NoMemory();
        return NULL;
    }

    // Account for the newly allocated keys object, like CPython's new_keys_object().
    Nuitka_Py_IncRefTotal(tstate);

    keys->dk_refcnt = 1;
    keys->dk_log2_size = log2_size;
    keys->dk_log2_index_bytes = (uint8_t)log2_bytes;
    keys->dk_kind = unicode ? DICT_KEYS_UNICODE : DICT_KEYS_GENERAL;
    keys->dk_version = 0;
    keys->dk_usable = (Py_ssize_t)usable;
    keys->dk_nentries = 0;
    keys->dk_mutex = (PyMutex){0};

    memset(&keys->dk_indices[0], 0xff, index_bytes);
    memset(&keys->dk_indices[index_bytes], 0, entry_size * usable);

    return keys;
}

static void Nuitka_DictFTFreeKeysStruct(PyThreadState *tstate, PyDictKeysObject *keys, bool shared) {
    Nuitka_Py_DecRefTotal(tstate);
    Nuitka_Py_dictkeys_free_keys_object(keys, shared);
}

static void Nuitka_DictFTValuesFree(PyDictValues *values, bool shared) {
    if (values == NULL) {
        return;
    }

    if (values->embedded) {
        FT_ATOMIC_STORE_UINT8_RELAXED(values->valid, 0);

        for (int i = 0; i < values->capacity; i++) {
            FT_ATOMIC_STORE_PTR_RELEASE(values->values[i], NULL);
        }

        return;
    }

    if (shared) {
        NuitkaMem_FreeDelayed(values);
    } else {
        NuitkaMem_Free(values);
    }
}

static void Nuitka_DictFTValuesAddToInsertionOrder(PyDictValues *values, Py_ssize_t ix) {
    assert(ix < SHARED_KEYS_MAX_SIZE);

    uint8_t *array = get_insertion_order_array(values);
    array[values->size++] = (uint8_t)ix;
}

static void Nuitka_DictFTValuesDeleteFromInsertionOrder(PyDictValues *values, Py_ssize_t ix) {
    uint8_t *array = get_insertion_order_array(values);
    Py_ssize_t i;

    for (i = 0; i < values->size; i++) {
        if (array[i] == ix) {
            break;
        }
    }

    assert(i < values->size);

    for (; i < values->size - 1; i++) {
        array[i] = array[i + 1];
    }

    values->size--;
}

static Py_ssize_t Nuitka_DictFTFindEmptySlot(PyDictKeysObject *keys, Py_hash_t hash) {
    size_t mask = DK_MASK(keys);
    size_t i = (size_t)hash & mask;
    Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(keys, i);

    // In free-threaded builds dummy slots cannot be recycled, because lock-free
    // readers must not observe a slot being turned back into an active entry.
    for (size_t perturb = hash; ix >= 0 || ix == DKIX_DUMMY;) {
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
        ix = Nuitka_Py_dictkeys_get_index(keys, i);
    }

    return i;
}

static Py_ssize_t Nuitka_DictFTFindIndex(PyDictKeysObject *keys, Py_hash_t hash, Py_ssize_t wanted_ix) {
    size_t mask = DK_MASK(keys);
    size_t i = (size_t)hash & mask;

    for (size_t perturb = hash;;) {
        Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(keys, i);

        if (ix == wanted_ix) {
            return i;
        }

        if (ix == DKIX_EMPTY) {
            break;
        }

        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }

    NUITKA_CANNOT_GET_HERE("Nuitka_DictFTFindIndex failed");
}

static void Nuitka_DictFTBuildIndicesUnicode(PyDictKeysObject *keys, PyDictUnicodeEntry *entries, Py_ssize_t n) {
    size_t mask = DK_MASK(keys);

    for (Py_ssize_t ix = 0; ix != n; ix++, entries++) {
        Py_hash_t hash = Nuitka_Py_unicode_get_hash(entries->me_key);
        assert(hash != -1);

        size_t i = (size_t)hash & mask;

        for (size_t perturb = hash; Nuitka_Py_dictkeys_get_index(keys, i) != DKIX_EMPTY;) {
            perturb >>= PERTURB_SHIFT;
            i = mask & (i * 5 + perturb + 1);
        }

        Nuitka_DictFTKeysSetIndex(keys, i, ix);
    }
}

static void Nuitka_DictFTBuildIndicesGeneral(PyDictKeysObject *keys, PyDictKeyEntry *entries, Py_ssize_t n) {
    size_t mask = DK_MASK(keys);

    for (Py_ssize_t ix = 0; ix != n; ix++, entries++) {
        Py_hash_t hash = entries->me_hash;
        size_t i = (size_t)hash & mask;

        for (size_t perturb = hash; Nuitka_Py_dictkeys_get_index(keys, i) != DKIX_EMPTY;) {
            perturb >>= PERTURB_SHIFT;
            i = mask & (i * 5 + perturb + 1);
        }

        Nuitka_DictFTKeysSetIndex(keys, i, ix);
    }
}

static int Nuitka_DictFTResize(PyThreadState *tstate, PyDictObject *mp, uint8_t log2_new_size, bool unicode) {
    assert(log2_new_size >= NUITKA_DICT_FT_LOG_MINSIZE);

    if (unlikely(log2_new_size >= SIZEOF_SIZE_T * 8)) {
        PyErr_NoMemory();
        return -1;
    }

    PyDictKeysObject *oldkeys = FT_ATOMIC_LOAD_PTR(mp->ma_keys);
    PyDictValues *oldvalues = FT_ATOMIC_LOAD_PTR(mp->ma_values);

    if (!DK_IS_UNICODE(oldkeys)) {
        unicode = false;
    }

    Nuitka_DictFTEnsureShared(mp);

    PyDictKeysObject *newkeys = Nuitka_DictFTNewKeysObject(tstate, log2_new_size, unicode);

    if (unlikely(newkeys == NULL)) {
        return -1;
    }

    Py_ssize_t numentries = FT_ATOMIC_LOAD_SSIZE_RELAXED(mp->ma_used);
    assert(newkeys->dk_usable >= numentries);

    bool shared = IS_DICT_SHARED(mp);

    if (oldvalues != NULL) {
        LOCK_KEYS(oldkeys);

        PyDictUnicodeEntry *oldentries = DK_UNICODE_ENTRIES(oldkeys);

        if (newkeys->dk_kind == DICT_KEYS_GENERAL) {
            PyDictKeyEntry *newentries = DK_ENTRIES(newkeys);

            for (Py_ssize_t i = 0; i < numentries; i++) {
                int index = Nuitka_py_get_index_from_order(mp, i);
                PyDictUnicodeEntry *old_entry = &oldentries[index];

                assert(oldvalues->values[index] != NULL);

                newentries[i].me_key = Py_NewRef(old_entry->me_key);
                newentries[i].me_hash = Nuitka_Py_unicode_get_hash(old_entry->me_key);
                newentries[i].me_value = oldvalues->values[index];
            }

            Nuitka_DictFTBuildIndicesGeneral(newkeys, DK_ENTRIES(newkeys), numentries);
        } else {
            PyDictUnicodeEntry *newentries = DK_UNICODE_ENTRIES(newkeys);

            for (Py_ssize_t i = 0; i < numentries; i++) {
                int index = Nuitka_py_get_index_from_order(mp, i);
                PyDictUnicodeEntry *old_entry = &oldentries[index];

                assert(oldvalues->values[index] != NULL);

                newentries[i].me_key = Py_NewRef(old_entry->me_key);
                newentries[i].me_value = oldvalues->values[index];
            }

            Nuitka_DictFTBuildIndicesUnicode(newkeys, DK_UNICODE_ENTRIES(newkeys), numentries);
        }

        UNLOCK_KEYS(oldkeys);

        FT_ATOMIC_STORE_PTR_RELEASE(mp->ma_keys, newkeys);
        DECREF_KEYS_FT(oldkeys, shared);
        FT_ATOMIC_STORE_PTR_RELEASE(mp->ma_values, NULL);

        if (oldvalues->embedded) {
            assert(oldvalues->valid == 1);
            FT_ATOMIC_STORE_UINT8_RELAXED(oldvalues->valid, 0);
        } else {
            Nuitka_DictFTValuesFree(oldvalues, shared);
        }
    } else {
        if (oldkeys->dk_kind == DICT_KEYS_GENERAL) {
            PyDictKeyEntry *oldentries = DK_ENTRIES(oldkeys);
            PyDictKeyEntry *newentries = DK_ENTRIES(newkeys);

            if (FT_ATOMIC_LOAD_SSIZE_RELAXED(oldkeys->dk_nentries) == numentries) {
                memcpy(newentries, oldentries, (size_t)numentries * sizeof(PyDictKeyEntry));
            } else {
                PyDictKeyEntry *entry = oldentries;

                for (Py_ssize_t i = 0; i < numentries; i++) {
                    while (entry->me_value == NULL) {
                        entry++;
                    }

                    newentries[i] = *entry++;
                }
            }

            Nuitka_DictFTBuildIndicesGeneral(newkeys, DK_ENTRIES(newkeys), numentries);
        } else {
            PyDictUnicodeEntry *oldentries = DK_UNICODE_ENTRIES(oldkeys);

            if (unicode) {
                PyDictUnicodeEntry *newentries = DK_UNICODE_ENTRIES(newkeys);

                if (FT_ATOMIC_LOAD_SSIZE_RELAXED(oldkeys->dk_nentries) == numentries) {
                    memcpy(newentries, oldentries, (size_t)numentries * sizeof(PyDictUnicodeEntry));
                } else {
                    PyDictUnicodeEntry *entry = oldentries;

                    for (Py_ssize_t i = 0; i < numentries; i++) {
                        while (entry->me_value == NULL) {
                            entry++;
                        }

                        newentries[i] = *entry++;
                    }
                }

                Nuitka_DictFTBuildIndicesUnicode(newkeys, DK_UNICODE_ENTRIES(newkeys), numentries);
            } else {
                PyDictKeyEntry *newentries = DK_ENTRIES(newkeys);
                PyDictUnicodeEntry *entry = oldentries;

                for (Py_ssize_t i = 0; i < numentries; i++) {
                    while (entry->me_value == NULL) {
                        entry++;
                    }

                    newentries[i].me_key = entry->me_key;
                    newentries[i].me_hash = Nuitka_Py_unicode_get_hash(entry->me_key);
                    newentries[i].me_value = entry->me_value;
                    entry++;
                }

                Nuitka_DictFTBuildIndicesGeneral(newkeys, DK_ENTRIES(newkeys), numentries);
            }
        }

        FT_ATOMIC_STORE_PTR_RELEASE(mp->ma_keys, newkeys);

        if (!Nuitka_DictFTKeysIsEmpty(oldkeys)) {
            assert(oldkeys->dk_refcnt == 1);
            Nuitka_DictFTFreeKeysStruct(tstate, oldkeys, shared);
        }
    }

    FT_ATOMIC_STORE_SSIZE_RELAXED(newkeys->dk_usable, newkeys->dk_usable - numentries);
    FT_ATOMIC_STORE_SSIZE_RELAXED(newkeys->dk_nentries, numentries);

    return 0;
}

static int Nuitka_DictFTInsertionResize(PyThreadState *tstate, PyDictObject *mp, bool unicode) {
    Py_ssize_t used = FT_ATOMIC_LOAD_SSIZE_RELAXED(mp->ma_used);
    return Nuitka_DictFTResize(tstate, mp, Nuitka_DictFTCalculateLog2Keysize(used * 3), unicode);
}

static Py_ssize_t Nuitka_DictFTInsertSplitKey(PyDictKeysObject *keys, PyObject *key, Py_hash_t hash,
                                              richcmpfunc equal_func) {
    assert(PyUnicode_CheckExact(key));

    Py_ssize_t ix = Nuitka_Py_unicodekeys_lookup_unicode_threadsafeWithEq(keys, key, hash, equal_func);

    if (unlikely(ix == DKIX_ERROR)) {
        return DKIX_ERROR;
    }

    if (ix >= 0) {
        return ix;
    }

    LOCK_KEYS(keys);

    ix = Nuitka_Py_unicodekeys_lookup_unicodeWithEq(keys, key, hash, equal_func);

    if (unlikely(ix == DKIX_ERROR)) {
        UNLOCK_KEYS(keys);
        return DKIX_ERROR;
    }

    if (ix == DKIX_EMPTY && keys->dk_usable > 0) {
        FT_ATOMIC_STORE_UINT32_RELAXED(keys->dk_version, 0);

        Py_ssize_t hashpos = Nuitka_DictFTFindEmptySlot(keys, hash);
        ix = keys->dk_nentries;
        Nuitka_DictFTKeysSetIndex(keys, hashpos, ix);

        PyDictUnicodeEntry *entry = &DK_UNICODE_ENTRIES(keys)[ix];
        STORE_SHARED_KEY(entry->me_key, Py_NewRef(key));

        split_keys_entry_added(keys);
    }

    assert(ix < SHARED_KEYS_MAX_SIZE);

    UNLOCK_KEYS(keys);

    return ix;
}

// TODO: The free-threaded helpers cache keys, values, ix, and old_value, then
// notify watchers. A callback or sys.unraisablehook can mutate the dictionary
// and invalidate that state; revalidate or retry after notification.
static void Nuitka_DictFTInsertSplitValue(PyThreadState *tstate, PyDictObject *mp, PyObject *key, PyObject *value,
                                          Py_ssize_t ix, bool track) {
    ASSERT_DICT_LOCKED(mp);

    if (track) {
        NUITKA_DICT_MAINTAIN_TRACKING(mp, key, value);
    }

    PyDictValues *values = FT_ATOMIC_LOAD_PTR(mp->ma_values);
    PyObject *old_value = FT_ATOMIC_LOAD_PTR(values->values[ix]);

    if (old_value == NULL) {
        if (track) {
            Nuitka_DictNotifyEvent(tstate, mp, PyDict_EVENT_ADDED, key, value);
        }

        FT_ATOMIC_STORE_PTR_RELEASE(values->values[ix], Py_NewRef(value));
        Nuitka_DictFTValuesAddToInsertionOrder(values, ix);
        FT_ATOMIC_STORE_SSIZE_RELAXED(mp->ma_used, FT_ATOMIC_LOAD_SSIZE_RELAXED(mp->ma_used) + 1);

        if (track) {
            NUITKA_DICT_UPDATE_VERSION(tstate, mp);
        }
    } else if (old_value != value) {
        if (track) {
            Nuitka_DictNotifyEvent(tstate, mp, PyDict_EVENT_MODIFIED, key, value);
        }

        FT_ATOMIC_STORE_PTR_RELEASE(values->values[ix], Py_NewRef(value));

        if (track) {
            NUITKA_DICT_UPDATE_VERSION(tstate, mp);
        }

        Py_DECREF(old_value);
    }
}

static int Nuitka_DictFTInsertCombinedDict(PyThreadState *tstate, PyDictObject *mp, Py_hash_t hash, PyObject *key,
                                           PyObject *value, bool track) {
    if (DK_IS_UNICODE((PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys)) && !PyUnicode_CheckExact(key)) {
        if (Nuitka_DictFTInsertionResize(tstate, mp, false) < 0) {
            return -1;
        }

        assert(((PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys))->dk_kind == DICT_KEYS_GENERAL);
    }

    PyDictKeysObject *keys = FT_ATOMIC_LOAD_PTR(mp->ma_keys);

    if (FT_ATOMIC_LOAD_SSIZE_RELAXED(keys->dk_usable) <= 0) {
        if (Nuitka_DictFTInsertionResize(tstate, mp, true) < 0) {
            return -1;
        }

        keys = FT_ATOMIC_LOAD_PTR(mp->ma_keys);
    }

    if (track) {
        Nuitka_DictNotifyEvent(tstate, mp, PyDict_EVENT_ADDED, key, value);
    }

    keys = FT_ATOMIC_LOAD_PTR(mp->ma_keys);
    FT_ATOMIC_STORE_UINT32_RELAXED(keys->dk_version, 0);

    Py_ssize_t hashpos = Nuitka_DictFTFindEmptySlot(keys, hash);
    Py_ssize_t nentries = FT_ATOMIC_LOAD_SSIZE_RELAXED(keys->dk_nentries);

    Nuitka_DictFTKeysSetIndex(keys, hashpos, nentries);

    if (DK_IS_UNICODE(keys)) {
        PyDictUnicodeEntry *entry = &DK_UNICODE_ENTRIES(keys)[nentries];

        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_key, Py_NewRef(key));
        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, Py_NewRef(value));
    } else {
        PyDictKeyEntry *entry = &DK_ENTRIES(keys)[nentries];

        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_key, Py_NewRef(key));
        FT_ATOMIC_STORE_SSIZE_RELAXED(entry->me_hash, hash);
        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, Py_NewRef(value));
    }

    if (track) {
        NUITKA_DICT_UPDATE_VERSION(tstate, mp);
    }

    FT_ATOMIC_STORE_SSIZE_RELAXED(keys->dk_usable, FT_ATOMIC_LOAD_SSIZE_RELAXED(keys->dk_usable) - 1);
    FT_ATOMIC_STORE_SSIZE_RELAXED(keys->dk_nentries, nentries + 1);

    return 0;
}

static int Nuitka_DictFTInsertToEmptyDict(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                          PyObject *value, bool track) {
    assert(Nuitka_DictFTKeysIsEmpty((PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys)));
    ASSERT_DICT_LOCKED(mp);

    bool unicode = PyUnicode_CheckExact(key);
    PyDictKeysObject *newkeys = Nuitka_DictFTNewKeysObject(tstate, NUITKA_DICT_FT_LOG_MINSIZE, unicode);

    if (unlikely(newkeys == NULL)) {
        return -1;
    }

    Nuitka_DictFTEnsureShared(mp);

    assert(FT_ATOMIC_LOAD_PTR(mp->ma_values) == NULL);

    if (track) {
        NUITKA_DICT_MAINTAIN_TRACKING(mp, key, value);
    }

    if (track) {
        Nuitka_DictNotifyEvent(tstate, mp, PyDict_EVENT_ADDED, key, value);
    }

    size_t hashpos = (size_t)hash & (NUITKA_DICT_FT_MINSIZE - 1);
    Nuitka_DictFTKeysSetIndex(newkeys, hashpos, 0);

    if (unicode) {
        PyDictUnicodeEntry *entry = DK_UNICODE_ENTRIES(newkeys);

        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_key, Py_NewRef(key));
        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, Py_NewRef(value));
    } else {
        PyDictKeyEntry *entry = DK_ENTRIES(newkeys);

        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_key, Py_NewRef(key));
        FT_ATOMIC_STORE_SSIZE_RELAXED(entry->me_hash, hash);
        FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, Py_NewRef(value));
    }

    FT_ATOMIC_STORE_SSIZE_RELAXED(mp->ma_used, FT_ATOMIC_LOAD_SSIZE_RELAXED(mp->ma_used) + 1);

    if (track) {
        NUITKA_DICT_UPDATE_VERSION(tstate, mp);
    }

    FT_ATOMIC_STORE_SSIZE_RELAXED(newkeys->dk_usable, newkeys->dk_usable - 1);
    FT_ATOMIC_STORE_SSIZE_RELAXED(newkeys->dk_nentries, 1);

    FT_ATOMIC_STORE_PTR_RELEASE(mp->ma_keys, newkeys);

    return 0;
}

static int Nuitka_DictFTInsertDict(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                   PyObject *value, richcmpfunc equal_func, bool track) {
    ASSERT_DICT_LOCKED(mp);

    if (track) {
        NUITKA_DICT_MAINTAIN_TRACKING(mp, key, value);
    }

    PyObject *old_value = NULL;
    Py_ssize_t ix = DKIX_EMPTY;

    if (FT_ATOMIC_LOAD_PTR(mp->ma_values) != NULL && PyUnicode_CheckExact(key)) {
        ix = Nuitka_DictFTInsertSplitKey(mp->ma_keys, key, hash, equal_func);

        if (unlikely(ix == DKIX_ERROR)) {
            return -1;
        }

        if (ix != DKIX_EMPTY) {
            Nuitka_DictFTInsertSplitValue(tstate, mp, key, value, ix, track);
            return 0;
        }
    } else {
        PyObject **value_addr;
        ix = Nuitka_PyDictLookupWithEq(mp, key, hash, &value_addr, equal_func);

        if (unlikely(ix == DKIX_ERROR)) {
            return -1;
        }

        if (ix >= 0) {
            old_value = *value_addr;
        }
    }

    if (old_value == NULL) {
        if (Nuitka_DictFTInsertCombinedDict(tstate, mp, hash, key, value, track) < 0) {
            return -1;
        }

        FT_ATOMIC_STORE_SSIZE_RELAXED(mp->ma_used, FT_ATOMIC_LOAD_SSIZE_RELAXED(mp->ma_used) + 1);

        return 0;
    }

    if (old_value != value) {
        if (track) {
            Nuitka_DictNotifyEvent(tstate, mp, PyDict_EVENT_MODIFIED, key, value);
        }

        if (FT_ATOMIC_LOAD_PTR(mp->ma_values) != NULL) {
            FT_ATOMIC_STORE_PTR_RELEASE(mp->ma_values->values[ix], Py_NewRef(value));
        } else if (DK_IS_UNICODE((PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys))) {
            PyDictUnicodeEntry *entry = &DK_UNICODE_ENTRIES((PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys))[ix];

            FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, Py_NewRef(value));
        } else {
            PyDictKeyEntry *entry = &DK_ENTRIES((PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys))[ix];

            FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, Py_NewRef(value));
        }

        if (track) {
            NUITKA_DICT_UPDATE_VERSION(tstate, mp);
        }

        Py_DECREF(old_value);
    }

    return 0;
}

static int Nuitka_DictFTDeleteItem(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                   richcmpfunc equal_func) {
    ASSERT_DICT_LOCKED(mp);

    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookupWithEq(mp, key, hash, &value_addr, equal_func);

    if (unlikely(ix == DKIX_ERROR)) {
        return -1;
    }

    if (ix < 0 || *value_addr == NULL) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        return -1;
    }

    PyObject *old_value = *value_addr;

    Nuitka_DictNotifyEvent(tstate, mp, PyDict_EVENT_DELETED, key, NULL);

    FT_ATOMIC_STORE_SSIZE_RELAXED(mp->ma_used, FT_ATOMIC_LOAD_SSIZE_RELAXED(mp->ma_used) - 1);
    NUITKA_DICT_UPDATE_VERSION(tstate, mp);

    if (FT_ATOMIC_LOAD_PTR(mp->ma_values) != NULL) {
        FT_ATOMIC_STORE_PTR_RELEASE(mp->ma_values->values[ix], NULL);
        Nuitka_DictFTValuesDeleteFromInsertionOrder(mp->ma_values, ix);
    } else {
        PyDictKeysObject *keys = FT_ATOMIC_LOAD_PTR(mp->ma_keys);
        Py_ssize_t hashpos = Nuitka_DictFTFindIndex(keys, hash, ix);

        FT_ATOMIC_STORE_UINT32_RELAXED(keys->dk_version, 0);
        Nuitka_DictFTKeysSetIndex(keys, hashpos, DKIX_DUMMY);

        if (DK_IS_UNICODE(keys)) {
            PyDictUnicodeEntry *entry = &DK_UNICODE_ENTRIES(keys)[ix];
            PyObject *old_key = entry->me_key;

            FT_ATOMIC_STORE_PTR_RELEASE(entry->me_key, NULL);
            FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, NULL);

            Py_DECREF(old_key);
        } else {
            PyDictKeyEntry *entry = &DK_ENTRIES(keys)[ix];
            PyObject *old_key = entry->me_key;

            FT_ATOMIC_STORE_PTR_RELEASE(entry->me_key, NULL);
            FT_ATOMIC_STORE_PTR_RELEASE(entry->me_value, NULL);
            FT_ATOMIC_STORE_SSIZE_RELAXED(entry->me_hash, 0);

            Py_DECREF(old_key);
        }
    }

    Py_DECREF(old_value);

    return 0;
}

static bool Nuitka_DictSetItemFreeThreaded(PyThreadState *tstate, PyObject *dict, PyObject *key, Py_hash_t hash,
                                           richcmpfunc equal_func, PyObject *value, bool value_owned, bool track) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(key);
    CHECK_OBJECT(value);
    assert(hash != -1);

    PyDictObject *mp = (PyDictObject *)dict;
    int res;

    Py_BEGIN_CRITICAL_SECTION(dict);

    PyDictKeysObject *keys = (PyDictKeysObject *)FT_ATOMIC_LOAD_PTR(mp->ma_keys);

    if (unlikely(Nuitka_DictFTKeysIsEmpty(keys))) {
        res = Nuitka_DictFTInsertToEmptyDict(tstate, mp, key, hash, value, track);
    } else {
        res = Nuitka_DictFTInsertDict(tstate, mp, key, hash, value, equal_func, track);
    }

    Py_END_CRITICAL_SECTION();

    if (value_owned) {
        Py_DECREF(value);
    }

    return res == 0;
}

static bool Nuitka_DictDeleteItemFreeThreaded(PyThreadState *tstate, PyObject *dict, PyObject *key, Py_hash_t hash,
                                              richcmpfunc equal_func) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(key);
    assert(hash != -1);

    PyDictObject *mp = (PyDictObject *)dict;
    int res;

    Py_BEGIN_CRITICAL_SECTION(dict);
    res = Nuitka_DictFTDeleteItem(tstate, mp, key, hash, equal_func);
    Py_END_CRITICAL_SECTION();

    return res == 0;
}

#endif

// Canonical dictionary access implementation. All direct CPython dictionary
// access APIs in Nuitka-owned code go through this code. The implementation
// works directly on the standard "PyDictObject" state, so dictionaries can be
// freely passed between it and CPython APIs.

NUITKA_MAY_BE_UNUSED static bool Nuitka_DictGetHash(PyThreadState *tstate, PyObject *key, Py_hash_t *hash_ptr) {
    CHECK_OBJECT(key);

    Py_hash_t hash;

#if PYTHON_VERSION < 0x300
    if (PyString_CheckExact(key)) {
        hash = ((PyStringObject *)key)->ob_shash;

        if (unlikely(hash == -1)) {
            hash = HASH_VALUE_WITH_ERROR(tstate, key);
        }
    } else {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);
    }
#else
    if (PyUnicode_CheckExact(key)) {
        hash = Nuitka_Py_unicode_get_hash(key);

        if (unlikely(hash == -1)) {
            hash = HASH_VALUE_WITH_ERROR(tstate, key);
        }
    } else {
        hash = HASH_VALUE_WITH_ERROR(tstate, key);
    }
#endif

    if (unlikely(hash == -1)) {
        return false;
    }

    *hash_ptr = hash;

    return true;
}

#if PYTHON_VERSION < 0x300
typedef PyDictEntry *(*nuitka_dict_lookup_func)(PyDictObject *mp, PyObject *key, long hash);
#endif

#if PYTHON_VERSION < 0x3b0
// Get the "lookdict" function pointer that CPython uses for a dictionary with
// non-string keys. There is no exported way to get it, so a tiny template
// dictionary is used once. This gives compatibility with CPython internals
// that compare "dk_lookup" against their own "lookdict".
static void *Nuitka_GetGenericDictLookup(void) {
    static void *generic_lookup = NULL;

    if (generic_lookup == NULL) {
        PyObject *template_dict = PyDict_New();
        assert(template_dict != NULL);

        PyObject *key = PyLong_FromLong(0);
        assert(key != NULL);

        NUITKA_MAY_BE_UNUSED int res = PyObject_SetItem(template_dict, key, Py_None);
        assert(res == 0);

#if PYTHON_VERSION < 0x300
        generic_lookup = (void *)((PyDictObject *)template_dict)->ma_lookup;
#else
        generic_lookup = (void *)((PyDictObject *)template_dict)->ma_keys->dk_lookup;
#endif

        Py_DECREF(key);
        Py_DECREF(template_dict);

        assert(generic_lookup != NULL);
    }

    return generic_lookup;
}
#endif

#if PYTHON_VERSION < 0x360
static PyObject *Nuitka_GetDictDummy(void) {
    static PyObject *dict_dummy = NULL;

    if (dict_dummy == NULL) {
        PyObject *template_dict = PyDict_New();
        assert(template_dict != NULL);

        PyObject *key = PyLong_FromLong(0);
        assert(key != NULL);

        NUITKA_MAY_BE_UNUSED int res = PyObject_SetItem(template_dict, key, Py_None);
        assert(res == 0);

        res = PyObject_DelItem(template_dict, key);
        assert(res == 0);

        PyDictObject *template_dict_mp = (PyDictObject *)template_dict;

#if PYTHON_VERSION < 0x300
        for (Py_ssize_t i = 0; i <= template_dict_mp->ma_mask; i++) {
            PyDictEntry *entry = &template_dict_mp->ma_table[i];

            if (entry->me_key != NULL && entry->me_value == NULL) {
                dict_dummy = entry->me_key;
                break;
            }
        }
#else
        PyDictKeyEntry *entries = DK_ENTRIES(template_dict_mp->ma_keys);
        Py_ssize_t size = DK_SIZE(template_dict_mp->ma_keys);

        for (Py_ssize_t i = 0; i < size; i++) {
            if (entries[i].me_key != NULL && entries[i].me_value == NULL) {
                dict_dummy = entries[i].me_key;
                break;
            }
        }
#endif

        Py_DECREF(key);
        Py_DECREF(template_dict);

        assert(dict_dummy != NULL);
    }

    return dict_dummy;
}
#endif

#if PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED)

#define NUITKA_DICT_MINSIZE 8
#define NUITKA_DICT_LOG_MINSIZE 3

static PyDictKeysObject *Nuitka_DictGetEmptyKeys(void) { return ((PyDictObject *)const_dict_empty)->ma_keys; }

static bool Nuitka_DictKeysIsEmpty(PyDictKeysObject *keys) {
#if PYTHON_VERSION < 0x360
    return keys->dk_size == 1;
#else
    return keys->dk_usable == 0 && keys->dk_nentries == 0;
#endif
}

static uint8_t Nuitka_DictCalculateLog2Keysize(Py_ssize_t minsize) {
    uint8_t log2_size;

    for (log2_size = NUITKA_DICT_LOG_MINSIZE;
         log2_size < SIZEOF_SIZE_T * 8 - 1 && (((Py_ssize_t)1) << log2_size) < minsize; log2_size++) {
    }

    return log2_size;
}

static void Nuitka_DictKeysSetIndex(PyDictKeysObject *keys, Py_ssize_t i, Py_ssize_t ix) {
    int log2size = DK_LOG_SIZE(keys);

    if (log2size < 8) {
        STORE_INDEX(keys, 8, i, ix);
    } else if (log2size < 16) {
        STORE_INDEX(keys, 16, i, ix);
    }
#if SIZEOF_VOID_P > 4
    else if (log2size >= 32) {
        STORE_INDEX(keys, 64, i, ix);
    }
#endif
    else {
        STORE_INDEX(keys, 32, i, ix);
    }
}

static PyDictKeysObject *Nuitka_DictNewKeysObject(PyThreadState *tstate, uint8_t log2_size, bool unicode) {
    int log2_bytes;

    if (log2_size < 8) {
        log2_bytes = log2_size;
    } else if (log2_size < 16) {
        log2_bytes = log2_size + 1;
    }
#if SIZEOF_VOID_P > 4
    else if (log2_size >= 32) {
        log2_bytes = log2_size + 3;
    }
#endif
    else {
        log2_bytes = log2_size + 2;
    }

    if (unlikely(log2_bytes >= SIZEOF_SIZE_T * 8 - 1)) {
        PyErr_NoMemory();
        return NULL;
    }

    size_t index_bytes = ((size_t)1) << log2_bytes;
    size_t entry_size = unicode ? sizeof(PyDictUnicodeEntry) : sizeof(PyDictKeyEntry);
    size_t usable = DK_USABLE_FRACTION(((size_t)1) << log2_size);

    if (unlikely(usable > ((size_t)PY_SSIZE_T_MAX - sizeof(PyDictKeysObject) - index_bytes) / entry_size)) {
        PyErr_NoMemory();
        return NULL;
    }

    size_t keys_size = sizeof(PyDictKeysObject) + index_bytes + entry_size * usable;

    PyDictKeysObject *keys = _Nuitka_AllocatePyDictKeysObject(tstate, keys_size);

    if (unlikely(keys == NULL)) {
        PyErr_NoMemory();
        return NULL;
    }

    // Account for the newly allocated keys object, like CPython's new_keys_object().
    Nuitka_Py_IncRefTotal(tstate);

    keys->dk_refcnt = 1;
    keys->dk_log2_size = log2_size;
    keys->dk_log2_index_bytes = (uint8_t)log2_bytes;
    keys->dk_kind = unicode ? DICT_KEYS_UNICODE : DICT_KEYS_GENERAL;
    keys->dk_version = 0;
    keys->dk_usable = (Py_ssize_t)usable;
    keys->dk_nentries = 0;

    memset(&keys->dk_indices[0], 0xff, index_bytes);
    memset(&keys->dk_indices[index_bytes], 0, entry_size * usable);

    return keys;
}

static void Nuitka_DictKeysFreeStruct(PyDictKeysObject *keys) {
#if PYTHON_VERSION >= 0x3d0
    NuitkaMem_Free(keys);
#else
    NuitkaObject_Free(keys);
#endif
}

static void Nuitka_DictKeysDecref(PyThreadState *tstate, PyDictKeysObject *keys) {
#if PYTHON_VERSION >= 0x3e0
    // Python 3.14 uses an immortal reference count for the shared empty keys
    // object, which is negative, so "CHECK_OBJECT_X" is not suitable here.
    assert(keys == NULL || keys->dk_refcnt != 0);
#else
    CHECK_OBJECT_X(keys);
#endif

    if (keys == NULL) {
        return;
    }

#if PYTHON_VERSION >= 0x3e0
    // Immortal keys objects, e.g. the empty keys object, are not freed, like
    // CPython's "dictkeys_decref" does it.
    if (keys->dk_refcnt < 0) {
        return;
    }
#endif

#if PYTHON_VERSION < 0x3c0
    // The empty keys object is shared and not immortal before Python 3.12.
    if (keys == Nuitka_DictGetEmptyKeys()) {
        Nuitka_Py_DecRefTotal(tstate);
        keys->dk_refcnt--;
        return;
    }
#endif

    if (Nuitka_DictKeysIsEmpty(keys)) {
        return;
    }

    // Account for the released keys object, like CPython's dictkeys_decref().
    Nuitka_Py_DecRefTotal(tstate);

    assert(keys->dk_refcnt > 0);

    if (--keys->dk_refcnt != 0) {
        return;
    }

    if (DK_IS_UNICODE(keys)) {
        PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
        Py_ssize_t i, n;

        for (i = 0, n = keys->dk_nentries; i < n; i++) {
            Py_XDECREF(entries[i].me_key);
            Py_XDECREF(entries[i].me_value);
        }
    } else {
        PyDictKeyEntry *entries = DK_ENTRIES(keys);
        Py_ssize_t i, n;

        for (i = 0, n = keys->dk_nentries; i < n; i++) {
            Py_XDECREF(entries[i].me_key);
            Py_XDECREF(entries[i].me_value);
        }
    }

    Nuitka_DictKeysFreeStruct(keys);
}

#if PYTHON_VERSION < 0x3d0
static void Nuitka_DictValuesFree(PyDictKeysObject *keys, PyDictValues *values) {
    if (values == NULL || Nuitka_DictKeysIsEmpty(keys)) {
        return;
    }

    size_t prefix_size = ((uint8_t *)values)[-1];

    NuitkaMem_Free((char *)values - prefix_size);
}
#else
static void Nuitka_DictValuesFree(PyDictKeysObject *keys, PyDictValues *values) {
    if (values == NULL || Nuitka_DictKeysIsEmpty(keys)) {
        return;
    }

    if (values->embedded) {
        values->valid = 0;

        for (int i = 0; i < values->capacity; i++) {
            values->values[i] = NULL;
        }

        return;
    }

    NuitkaMem_Free(values);
}
#endif

#if PYTHON_VERSION < 0x3d0
static void Nuitka_DictValuesAddToInsertionOrder(PyDictValues *values, Py_ssize_t ix) {
    assert(ix < SHARED_KEYS_MAX_SIZE);

    uint8_t *size_ptr = ((uint8_t *)values) - 2;
    int size = *size_ptr;
    size++;

    size_ptr[-size] = (uint8_t)ix;
    *size_ptr = (uint8_t)size;
}

static void Nuitka_DictValuesDeleteFromInsertionOrder(PyDictValues *values, Py_ssize_t ix) {
    uint8_t *size_ptr = ((uint8_t *)values) - 2;
    int size = *size_ptr;
    int i;

    for (i = 1; size_ptr[-i] != ix; i++) {
        assert(i <= size);
    }

    assert(i <= size);

    for (; i < size; i++) {
        size_ptr[-i] = size_ptr[-i - 1];
    }

    *size_ptr = (uint8_t)(size - 1);
}
#else
static void Nuitka_DictValuesAddToInsertionOrder(PyDictValues *values, Py_ssize_t ix) {
    assert(ix < SHARED_KEYS_MAX_SIZE);

    uint8_t *array = get_insertion_order_array(values);
    array[values->size++] = (uint8_t)ix;
}

static void Nuitka_DictValuesDeleteFromInsertionOrder(PyDictValues *values, Py_ssize_t ix) {
    uint8_t *array = get_insertion_order_array(values);
    Py_ssize_t i;

    for (i = 0; i < values->size; i++) {
        if (array[i] == ix) {
            break;
        }
    }

    assert(i < values->size);

    for (; i < values->size - 1; i++) {
        array[i] = array[i + 1];
    }

    values->size--;
}
#endif

static Py_ssize_t Nuitka_DictFindEmptySlot(PyDictKeysObject *keys, Py_hash_t hash) {
    size_t mask = DK_MASK(keys);
    size_t i = (size_t)hash & mask;
    Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(keys, i);

    for (size_t perturb = hash; ix >= 0;) {
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
        ix = Nuitka_Py_dictkeys_get_index(keys, i);
    }

    return i;
}

static Py_ssize_t Nuitka_DictFindIndex(PyDictKeysObject *keys, Py_hash_t hash, Py_ssize_t wanted_ix) {
    size_t mask = DK_MASK(keys);
    size_t i = (size_t)hash & mask;

    for (size_t perturb = hash;;) {
        Py_ssize_t ix = Nuitka_Py_dictkeys_get_index(keys, i);

        if (ix == wanted_ix) {
            return i;
        }

        if (ix == DKIX_EMPTY) {
            break;
        }

        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }

    NUITKA_CANNOT_GET_HERE("Nuitka_DictFindIndex failed");
}

static void Nuitka_DictBuildIndicesUnicode(PyDictKeysObject *keys, PyDictUnicodeEntry *entries, Py_ssize_t n) {
    size_t mask = DK_MASK(keys);

    for (Py_ssize_t ix = 0; ix != n; ix++, entries++) {
        Py_hash_t hash = Nuitka_Py_unicode_get_hash(entries->me_key);
        assert(hash != -1);

        size_t i = (size_t)hash & mask;

        for (size_t perturb = hash; Nuitka_Py_dictkeys_get_index(keys, i) != DKIX_EMPTY;) {
            perturb >>= PERTURB_SHIFT;
            i = mask & (i * 5 + perturb + 1);
        }

        Nuitka_DictKeysSetIndex(keys, i, ix);
    }
}

static void Nuitka_DictBuildIndicesGeneral(PyDictKeysObject *keys, PyDictKeyEntry *entries, Py_ssize_t n) {
    size_t mask = DK_MASK(keys);

    for (Py_ssize_t ix = 0; ix != n; ix++, entries++) {
        Py_hash_t hash = entries->me_hash;
        size_t i = (size_t)hash & mask;

        for (size_t perturb = hash; Nuitka_Py_dictkeys_get_index(keys, i) != DKIX_EMPTY;) {
            perturb >>= PERTURB_SHIFT;
            i = mask & (i * 5 + perturb + 1);
        }

        Nuitka_DictKeysSetIndex(keys, i, ix);
    }
}

static int Nuitka_DictResize(PyThreadState *tstate, PyDictObject *mp, uint8_t log2_new_size, bool unicode) {
    assert(log2_new_size >= NUITKA_DICT_LOG_MINSIZE);

    if (unlikely(log2_new_size >= SIZEOF_SIZE_T * 8)) {
        PyErr_NoMemory();
        return -1;
    }

    PyDictKeysObject *oldkeys = mp->ma_keys;
    PyDictValues *oldvalues = mp->ma_values;

    if (!DK_IS_UNICODE(oldkeys)) {
        unicode = false;
    }

    PyDictKeysObject *new_keys = Nuitka_DictNewKeysObject(tstate, log2_new_size, unicode);

    if (unlikely(new_keys == NULL)) {
        return -1;
    }

    Py_ssize_t numentries = mp->ma_used;

    if (oldvalues != NULL) {
        PyDictUnicodeEntry *oldentries = DK_UNICODE_ENTRIES(oldkeys);

        if (new_keys->dk_kind == DICT_KEYS_GENERAL) {
            PyDictKeyEntry *newentries = DK_ENTRIES(new_keys);

            for (Py_ssize_t i = 0; i < numentries; i++) {
                int index = Nuitka_py_get_index_from_order(mp, i);
                PyDictUnicodeEntry *old_entry = &oldentries[index];

                assert(oldvalues->values[index] != NULL);

                newentries[i].me_key = Py_NewRef(old_entry->me_key);
                newentries[i].me_hash = Nuitka_Py_unicode_get_hash(old_entry->me_key);
                newentries[i].me_value = oldvalues->values[index];
            }

            Nuitka_DictBuildIndicesGeneral(new_keys, DK_ENTRIES(new_keys), numentries);
        } else {
            PyDictUnicodeEntry *newentries = DK_UNICODE_ENTRIES(new_keys);

            for (Py_ssize_t i = 0; i < numentries; i++) {
                int index = Nuitka_py_get_index_from_order(mp, i);
                PyDictUnicodeEntry *old_entry = &oldentries[index];

                assert(oldvalues->values[index] != NULL);

                newentries[i].me_key = Py_NewRef(old_entry->me_key);
                newentries[i].me_value = oldvalues->values[index];
            }

            Nuitka_DictBuildIndicesUnicode(new_keys, DK_UNICODE_ENTRIES(new_keys), numentries);
        }

        Nuitka_DictValuesFree(oldkeys, oldvalues);
        Nuitka_DictKeysDecref(tstate, oldkeys);
    } else {
        if (oldkeys->dk_kind == DICT_KEYS_GENERAL) {
            PyDictKeyEntry *oldentries = DK_ENTRIES(oldkeys);
            PyDictKeyEntry *newentries = DK_ENTRIES(new_keys);

            if (oldkeys->dk_nentries == numentries) {
                memcpy(newentries, oldentries, (size_t)numentries * sizeof(PyDictKeyEntry));
            } else {
                PyDictKeyEntry *entry = oldentries;

                for (Py_ssize_t i = 0; i < numentries; i++) {
                    while (entry->me_value == NULL) {
                        entry++;
                    }

                    newentries[i] = *entry++;
                }
            }

            Nuitka_DictBuildIndicesGeneral(new_keys, DK_ENTRIES(new_keys), numentries);
        } else {
            PyDictUnicodeEntry *oldentries = DK_UNICODE_ENTRIES(oldkeys);

            if (unicode) {
                PyDictUnicodeEntry *newentries = DK_UNICODE_ENTRIES(new_keys);

                if (oldkeys->dk_nentries == numentries) {
                    memcpy(newentries, oldentries, (size_t)numentries * sizeof(PyDictUnicodeEntry));
                } else {
                    PyDictUnicodeEntry *entry = oldentries;

                    for (Py_ssize_t i = 0; i < numentries; i++) {
                        while (entry->me_value == NULL) {
                            entry++;
                        }

                        newentries[i] = *entry++;
                    }
                }

                Nuitka_DictBuildIndicesUnicode(new_keys, DK_UNICODE_ENTRIES(new_keys), numentries);
            } else {
                PyDictKeyEntry *newentries = DK_ENTRIES(new_keys);
                PyDictUnicodeEntry *entry = oldentries;

                for (Py_ssize_t i = 0; i < numentries; i++) {
                    while (entry->me_value == NULL) {
                        entry++;
                    }

                    newentries[i].me_key = entry->me_key;
                    newentries[i].me_hash = Nuitka_Py_unicode_get_hash(entry->me_key);
                    newentries[i].me_value = entry->me_value;
                    entry++;
                }

                Nuitka_DictBuildIndicesGeneral(new_keys, DK_ENTRIES(new_keys), numentries);
            }
        }

        if (oldkeys == Nuitka_DictGetEmptyKeys()) {
#if PYTHON_VERSION < 0x3c0
            // Older Python versions release the reference to the empty keys object here.
            Nuitka_Py_DecRefTotal(tstate);
            oldkeys->dk_refcnt--;
#endif
        } else if (Nuitka_DictKeysIsEmpty(oldkeys) == false) {
            assert(oldkeys->dk_refcnt == 1);

            Nuitka_Py_DecRefTotal(tstate);

            Nuitka_DictKeysFreeStruct(oldkeys);
        }
    }

    mp->ma_keys = new_keys;
    mp->ma_values = NULL;

    new_keys->dk_usable -= numentries;
    new_keys->dk_nentries = numentries;

    return 0;
}

static int Nuitka_DictInsertionResize(PyThreadState *tstate, PyDictObject *mp, bool unicode) {
    return Nuitka_DictResize(tstate, mp, Nuitka_DictCalculateLog2Keysize(mp->ma_used * 3), unicode);
}

#if PYTHON_VERSION >= 0x3d0
static Py_ssize_t Nuitka_DictInsertSplitKey(PyDictKeysObject *keys, PyObject *key, Py_hash_t hash,
                                            richcmpfunc equal_func) {
    Py_ssize_t ix = Nuitka_Py_unicodekeys_lookup_unicodeWithEq(keys, key, hash, equal_func);

    if (ix == DKIX_EMPTY && keys->dk_usable > 0) {
        keys->dk_version = 0;

        Py_ssize_t hashpos = Nuitka_DictFindEmptySlot(keys, hash);
        ix = keys->dk_nentries;
        Nuitka_DictKeysSetIndex(keys, hashpos, ix);

        PyDictUnicodeEntry *entry = &DK_UNICODE_ENTRIES(keys)[ix];
        entry->me_key = Py_NewRef(key);

        keys->dk_usable--;
        keys->dk_nentries++;
    }

    assert(ix < SHARED_KEYS_MAX_SIZE);

    return ix;
}

#endif

static int Nuitka_DictDeleteItemCompact(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                        richcmpfunc equal_func) {
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookupWithEq(mp, key, hash, &value_addr, equal_func);

    if (unlikely(ix == DKIX_ERROR)) {
        return -1;
    }

    if (ix < 0 || *value_addr == NULL) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        return -1;
    }

    PyObject *old_value = *value_addr;

    NUITKA_DICT_NOTIFY_EVENT(tstate, mp, PyDict_EVENT_DELETED, key, NULL);

    if (mp->ma_values != NULL) {
        mp->ma_values->values[ix] = NULL;
        Nuitka_DictValuesDeleteFromInsertionOrder(mp->ma_values, ix);
        mp->ma_used--;
        NUITKA_DICT_UPDATE_VERSION(tstate, mp);
        Py_DECREF(old_value);

        return 0;
    }

    Py_ssize_t hashpos = Nuitka_DictFindIndex(mp->ma_keys, hash, ix);
    Nuitka_DictKeysSetIndex(mp->ma_keys, hashpos, DKIX_DUMMY);
    mp->ma_keys->dk_version = 0;

    PyObject *old_key;

    if (DK_IS_UNICODE(mp->ma_keys)) {
        PyDictUnicodeEntry *entry = &DK_UNICODE_ENTRIES(mp->ma_keys)[ix];

        old_key = entry->me_key;
        entry->me_key = NULL;
        entry->me_value = NULL;
    } else {
        PyDictKeyEntry *entry = &DK_ENTRIES(mp->ma_keys)[ix];

        old_key = entry->me_key;
        entry->me_key = NULL;
        entry->me_value = NULL;
        entry->me_hash = 0;
    }

    mp->ma_used--;
    NUITKA_DICT_UPDATE_VERSION(tstate, mp);

    Py_DECREF(old_key);
    Py_DECREF(old_value);

    return 0;
}

#endif

#if PYTHON_VERSION >= 0x360 && PYTHON_VERSION < 0x3b0 && !defined(Py_GIL_DISABLED)

#define NUITKA_DICT_MINSIZE 8

#ifndef PERTURB_SHIFT
#define PERTURB_SHIFT 5
#endif

#ifndef DKIX_EMPTY
#define DKIX_EMPTY (-1)
#define DKIX_DUMMY (-2)
#define DKIX_ERROR (-3)
#endif

#define DKIX_KEY_CHANGED (-4)

#if PYTHON_VERSION < 0x370
#define NUITKA_DICT_INDICES(keys) ((keys)->dk_indices.as_1)
#else
#define NUITKA_DICT_INDICES(keys) ((keys)->dk_indices)
#endif

static PyDictKeysObject *Nuitka_DictGetEmptyKeys(void) { return ((PyDictObject *)const_dict_empty)->ma_keys; }

static bool Nuitka_DictKeysIsEmpty(PyDictKeysObject *keys) { return keys->dk_usable == 0 && keys->dk_nentries == 0; }

static Py_ssize_t Nuitka_DictCalculateKeysize(Py_ssize_t minused) {
    Py_ssize_t new_size;

    for (new_size = NUITKA_DICT_MINSIZE; new_size <= minused && new_size > 0; new_size <<= 1) {
    }

    if (new_size <= 0) {
        new_size = 0;
    }

    return new_size;
}

static Py_ssize_t Nuitka_DictKeysGetIndex(PyDictKeysObject *keys, Py_ssize_t i) {
    size_t size = (size_t)DK_SIZE(keys);

    if (size <= 0xff) {
        return ((int8_t *)NUITKA_DICT_INDICES(keys))[i];
    } else if (size <= 0xffff) {
        return ((int16_t *)NUITKA_DICT_INDICES(keys))[i];
    }
#if SIZEOF_VOID_P > 4
    else if (size <= 0xffffffff) {
        return ((int32_t *)NUITKA_DICT_INDICES(keys))[i];
    } else {
        return ((int64_t *)NUITKA_DICT_INDICES(keys))[i];
    }
#else
    else {
        return ((int32_t *)NUITKA_DICT_INDICES(keys))[i];
    }
#endif
}

static void Nuitka_DictKeysSetIndex(PyDictKeysObject *keys, Py_ssize_t i, Py_ssize_t ix) {
    size_t size = (size_t)DK_SIZE(keys);

    if (size <= 0xff) {
        ((int8_t *)NUITKA_DICT_INDICES(keys))[i] = (int8_t)ix;
    } else if (size <= 0xffff) {
        ((int16_t *)NUITKA_DICT_INDICES(keys))[i] = (int16_t)ix;
    }
#if SIZEOF_VOID_P > 4
    else if (size <= 0xffffffff) {
        ((int32_t *)NUITKA_DICT_INDICES(keys))[i] = (int32_t)ix;
    } else {
        ((int64_t *)NUITKA_DICT_INDICES(keys))[i] = (int64_t)ix;
    }
#else
    else {
        ((int32_t *)NUITKA_DICT_INDICES(keys))[i] = (int32_t)ix;
    }
#endif
}

static PyDictKeysObject *Nuitka_DictNewKeysObject(PyThreadState *tstate, Py_ssize_t size) {
    Py_ssize_t usable = DK_USABLE_FRACTION(size);
    Py_ssize_t es;

    if (size <= 0xff) {
        es = 1;
    } else if (size <= 0xffff) {
        es = 2;
    }
#if SIZEOF_VOID_P > 4
    else if (size <= 0xffffffff) {
        es = 4;
    }
#endif
    else {
        es = sizeof(Py_ssize_t);
    }

    size_t keys_size = sizeof(PyDictKeysObject) + (size_t)es * (size_t)size + sizeof(PyDictKeyEntry) * (size_t)usable;

    PyDictKeysObject *keys = _Nuitka_AllocatePyDictKeysObject(tstate, keys_size);

    if (unlikely(keys == NULL)) {
        PyErr_NoMemory();
        return NULL;
    }

    // Account for the newly allocated keys object, like CPython's new_keys_object().
    Nuitka_Py_IncRefTotal(tstate);

    keys->dk_refcnt = 1;
    keys->dk_size = size;
    keys->dk_usable = usable;
    keys->dk_lookup = (dict_lookup_func)Nuitka_GetGenericDictLookup();
    keys->dk_nentries = 0;

    memset(NUITKA_DICT_INDICES(keys), 0xff, (size_t)es * (size_t)size);
    memset(DK_ENTRIES(keys), 0, sizeof(PyDictKeyEntry) * (size_t)usable);

    return keys;
}

static void Nuitka_DictKeysFreeStruct(PyDictKeysObject *keys) { NuitkaObject_Free(keys); }

static void Nuitka_DictValuesFree(PyDictKeysObject *keys, PyDictValues *values) {
    if (values != NULL && Nuitka_DictKeysIsEmpty(keys) == false) {
        NuitkaMem_Free(values);
    }
}

static void Nuitka_DictKeysDecref(PyThreadState *tstate, PyDictKeysObject *keys) {
    CHECK_OBJECT_X(keys);

    if (keys == NULL) {
        return;
    }

#if PYTHON_VERSION < 0x3c0
    // The empty keys object is shared and not immortal before Python 3.12.
    if (keys == Nuitka_DictGetEmptyKeys()) {
        Nuitka_Py_DecRefTotal(tstate);
        keys->dk_refcnt--;
        return;
    }
#endif

    if (Nuitka_DictKeysIsEmpty(keys)) {
        return;
    }

    // Account for the released keys object, like CPython's dictkeys_decref().
    Nuitka_Py_DecRefTotal(tstate);

    assert(keys->dk_refcnt > 0);

    if (--keys->dk_refcnt != 0) {
        return;
    }

    PyDictKeyEntry *entries = DK_ENTRIES(keys);
    Py_ssize_t i, n;

    for (i = 0, n = keys->dk_nentries; i < n; i++) {
        Py_XDECREF(entries[i].me_key);
        Py_XDECREF(entries[i].me_value);
    }

    Nuitka_DictKeysFreeStruct(keys);
}

static Py_ssize_t Nuitka_DictLookupCompactWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                 PyObject ***value_addr, richcmpfunc equal_func) {
    for (;;) {
        PyDictKeysObject *dk = mp->ma_keys;
        PyDictKeyEntry *entries = DK_ENTRIES(dk);
        size_t mask = (size_t)DK_MASK(dk);
        size_t i = (size_t)hash & mask;

        for (size_t perturb = hash;;) {
            Py_ssize_t ix = Nuitka_DictKeysGetIndex(dk, i);

            if (ix == DKIX_EMPTY) {
                *value_addr = NULL;
                return ix;
            }

            if (ix >= 0) {
                PyDictKeyEntry *entry = &entries[ix];

                if (entry->me_key == key) {
                    *value_addr = mp->ma_values != NULL ? &mp->ma_values[ix] : &entry->me_value;
                    return ix;
                }

                if (entry->me_hash == hash) {
                    PyObject *startkey = entry->me_key;
                    Py_INCREF(startkey);
                    nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
                    Py_DECREF(startkey);

                    if (cmp == NUITKA_BOOL_EXCEPTION) {
                        return DKIX_ERROR;
                    }

                    if (dk != mp->ma_keys) {
                        break;
                    }

                    if (entry->me_key != startkey) {
                        break;
                    }

                    if (cmp == NUITKA_BOOL_TRUE) {
                        *value_addr = mp->ma_values != NULL ? &mp->ma_values[ix] : &entry->me_value;
                        return ix;
                    }
                }
            }

            perturb >>= PERTURB_SHIFT;
            i = mask & (i * 5 + perturb + 1);
        }
    }
}

static Py_ssize_t Nuitka_DictLookupCompact(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr) {
    return Nuitka_DictLookupCompactWithEq(mp, key, hash, value_addr, NULL);
}

#if PYTHON_VERSION >= 0x370
static Py_ssize_t Nuitka_DictLookupCompactResultWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                       PyObject **result, richcmpfunc equal_func) {
    PyObject **value_addr = NULL;
    Py_ssize_t ix = Nuitka_DictLookupCompactWithEq(mp, key, hash, &value_addr, equal_func);

    *result = value_addr != NULL ? *value_addr : NULL;
    return ix;
}

static Py_ssize_t Nuitka_DictLookupCompactResult(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject **result) {
    return Nuitka_DictLookupCompactResultWithEq(mp, key, hash, result, NULL);
}
#endif

static Py_ssize_t Nuitka_DictFindEmptySlot(PyDictKeysObject *keys, Py_hash_t hash) {
    size_t mask = (size_t)DK_MASK(keys);
    size_t i = (size_t)hash & mask;

    for (size_t perturb = hash; Nuitka_DictKeysGetIndex(keys, i) >= 0;) {
        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }

    return i;
}

static Py_ssize_t Nuitka_DictFindIndex(PyDictKeysObject *keys, Py_hash_t hash, Py_ssize_t wanted_ix) {
    size_t mask = (size_t)DK_MASK(keys);
    size_t i = (size_t)hash & mask;

    for (size_t perturb = hash;;) {
        Py_ssize_t ix = Nuitka_DictKeysGetIndex(keys, i);

        if (ix == wanted_ix) {
            return i;
        }

        if (ix == DKIX_EMPTY) {
            break;
        }

        perturb >>= PERTURB_SHIFT;
        i = mask & (i * 5 + perturb + 1);
    }

    NUITKA_CANNOT_GET_HERE("Nuitka_DictFindIndex failed");
}

static void Nuitka_DictBuildIndices(PyDictKeysObject *keys, PyDictKeyEntry *entries, Py_ssize_t n) {
    size_t mask = (size_t)DK_MASK(keys);

    for (Py_ssize_t ix = 0; ix != n; ix++, entries++) {
        Py_hash_t hash = entries->me_hash;
        size_t i = (size_t)hash & mask;

        for (size_t perturb = hash; Nuitka_DictKeysGetIndex(keys, i) != DKIX_EMPTY;) {
            perturb >>= PERTURB_SHIFT;
            i = mask & (i * 5 + perturb + 1);
        }

        Nuitka_DictKeysSetIndex(keys, i, ix);
    }
}

static int Nuitka_DictResize(PyThreadState *tstate, PyDictObject *mp, Py_ssize_t new_size) {
    assert(new_size > 0);
    assert((new_size & (new_size - 1)) == 0);

    PyDictKeysObject *oldkeys = mp->ma_keys;
    PyObject **oldvalues = mp->ma_values;

    PyDictKeysObject *new_keys = Nuitka_DictNewKeysObject(tstate, new_size);

    if (unlikely(new_keys == NULL)) {
        return -1;
    }

    Py_ssize_t numentries = mp->ma_used;

    if (oldvalues != NULL) {
        PyDictKeyEntry *oldentries = DK_ENTRIES(oldkeys);
        PyDictKeyEntry *newentries = DK_ENTRIES(new_keys);

        for (Py_ssize_t i = 0; i < numentries; i++) {
            PyObject *key = oldentries[i].me_key;

            Py_INCREF(key);

            newentries[i].me_key = key;
            newentries[i].me_hash = oldentries[i].me_hash;
            newentries[i].me_value = oldvalues[i];
        }

        Nuitka_DictBuildIndices(new_keys, newentries, numentries);

        Nuitka_DictValuesFree(oldkeys, oldvalues);
        Nuitka_DictKeysDecref(tstate, oldkeys);
    } else {
        PyDictKeyEntry *oldentries = DK_ENTRIES(oldkeys);
        PyDictKeyEntry *newentries = DK_ENTRIES(new_keys);

        if (oldkeys->dk_nentries == numentries) {
            memcpy(newentries, oldentries, (size_t)numentries * sizeof(PyDictKeyEntry));
        } else {
            PyDictKeyEntry *entry = oldentries;

            for (Py_ssize_t i = 0; i < numentries; i++) {
                while (entry->me_value == NULL) {
                    entry++;
                }

                newentries[i] = *entry++;
            }
        }

        Nuitka_DictBuildIndices(new_keys, newentries, numentries);

        if (oldkeys == Nuitka_DictGetEmptyKeys()) {
#if PYTHON_VERSION < 0x3c0
            // Older Python versions release the reference to the empty keys object here.
            Nuitka_Py_DecRefTotal(tstate);
            oldkeys->dk_refcnt--;
#endif
        } else if (Nuitka_DictKeysIsEmpty(oldkeys) == false) {
            assert(oldkeys->dk_refcnt == 1);

            Nuitka_Py_DecRefTotal(tstate);

            Nuitka_DictKeysFreeStruct(oldkeys);
        }
    }

    mp->ma_keys = new_keys;
    mp->ma_values = NULL;

    new_keys->dk_usable -= numentries;
    new_keys->dk_nentries = numentries;

    return 0;
}

static int Nuitka_DictInsertionResize(PyThreadState *tstate, PyDictObject *mp) {
#if PYTHON_VERSION < 0x370
    return Nuitka_DictResize(tstate, mp, Nuitka_DictCalculateKeysize(mp->ma_used * 2 + (DK_SIZE(mp->ma_keys) >> 1)));
#else
    return Nuitka_DictResize(tstate, mp, Nuitka_DictCalculateKeysize(mp->ma_used * 3));
#endif
}

static int Nuitka_DictDeleteItemCompact(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                        richcmpfunc equal_func) {
    PyObject *old_value = NULL;

    PyObject **value_addr = NULL;
    Py_ssize_t ix = Nuitka_DictLookupCompactWithEq(mp, key, hash, &value_addr, equal_func);

    if (unlikely(ix == DKIX_ERROR)) {
        return -1;
    }

    if (value_addr != NULL) {
        old_value = *value_addr;
    }

    if (ix < 0 || old_value == NULL) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        return -1;
    }

    if (mp->ma_values != NULL) {
        if (Nuitka_DictResize(tstate, mp, DK_SIZE(mp->ma_keys)) < 0) {
            return -1;
        }

        ix = Nuitka_DictLookupCompact(mp, key, hash, &value_addr);
        assert(ix >= 0);
    }

    Py_ssize_t found_hashpos = Nuitka_DictFindIndex(mp->ma_keys, hash, ix);
    Nuitka_DictKeysSetIndex(mp->ma_keys, found_hashpos, DKIX_DUMMY);

    mp->ma_keys->dk_lookup = (dict_lookup_func)Nuitka_GetGenericDictLookup();

    PyDictKeyEntry *entry = &DK_ENTRIES(mp->ma_keys)[ix];
    PyObject *old_key = entry->me_key;

    entry->me_key = NULL;
    entry->me_value = NULL;

    mp->ma_used--;
    NUITKA_DICT_NOTIFY_EVENT(tstate, mp, PyDict_EVENT_DELETED, key, NULL);

    Py_DECREF(old_key);
    Py_DECREF(old_value);

    return 0;
}

#endif

#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x360

#ifndef PERTURB_SHIFT
#define PERTURB_SHIFT 5
#endif

#define NUITKA_DICT_MINSIZE 8

static PyDictKeysObject *Nuitka_DictGetEmptyKeys(void) { return ((PyDictObject *)const_dict_empty)->ma_keys; }

static bool Nuitka_DictKeysIsEmpty(PyDictKeysObject *keys) { return keys->dk_size == 1; }

static Py_ssize_t Nuitka_DictCalculateKeysize(Py_ssize_t minused) {
    Py_ssize_t new_size;

    for (new_size = NUITKA_DICT_MINSIZE; new_size <= minused && new_size > 0; new_size <<= 1) {
    }

    if (new_size <= 0) {
        new_size = 0;
    }

    return new_size;
}

static PyDictKeysObject *Nuitka_DictNewKeysObject(PyThreadState *tstate, Py_ssize_t size) {
    assert(size >= NUITKA_DICT_MINSIZE);
    assert((size & (size - 1)) == 0);

    size_t keys_size = sizeof(PyDictKeysObject) + sizeof(PyDictKeyEntry) * ((size_t)size - 1);

    PyDictKeysObject *keys = (PyDictKeysObject *)NuitkaMem_Malloc(keys_size);

    if (unlikely(keys == NULL)) {
        PyErr_NoMemory();
        return NULL;
    }

    // Account for the newly allocated keys object, like CPython's new_keys_object().
    Nuitka_Py_IncRefTotal(tstate);

    keys->dk_refcnt = 1;
    keys->dk_size = size;
    // Python 3.4/3.5 round the usable fraction up, unlike later versions.
    keys->dk_usable = (((size << 1) + 1) / 3);
    keys->dk_lookup = (dict_lookup_func)Nuitka_GetGenericDictLookup();

    PyDictKeyEntry *entries = DK_ENTRIES(keys);

    entries[0].me_hash = 0;

    for (Py_ssize_t i = 0; i < size; i++) {
        entries[i].me_key = NULL;
        entries[i].me_value = NULL;
    }

    return keys;
}

static void Nuitka_DictKeysFreeStruct(PyDictKeysObject *keys) { NuitkaMem_Free(keys); }

static void Nuitka_DictValuesFree(PyDictKeysObject *keys, PyDictValues *values) {
    if (values != NULL && Nuitka_DictKeysIsEmpty(keys) == false) {
        NuitkaMem_Free(values);
    }
}

static void Nuitka_DictKeysDecref(PyThreadState *tstate, PyDictKeysObject *keys) {
    CHECK_OBJECT_X(keys);

    if (keys == NULL) {
        return;
    }

#if PYTHON_VERSION < 0x3c0
    // The empty keys object is shared and not immortal before Python 3.12.
    if (keys == Nuitka_DictGetEmptyKeys()) {
        Nuitka_Py_DecRefTotal(tstate);
        keys->dk_refcnt--;
        return;
    }
#endif

    if (Nuitka_DictKeysIsEmpty(keys)) {
        return;
    }

    // Account for the released keys object, like CPython's dictkeys_decref().
    Nuitka_Py_DecRefTotal(tstate);

    assert(keys->dk_refcnt > 0);

    if (--keys->dk_refcnt != 0) {
        return;
    }

    PyDictKeyEntry *entries = DK_ENTRIES(keys);
    Py_ssize_t size = DK_SIZE(keys);

    for (Py_ssize_t i = 0; i < size; i++) {
        Py_XDECREF(entries[i].me_key);
        Py_XDECREF(entries[i].me_value);
    }

    Nuitka_DictKeysFreeStruct(keys);
}

static PyDictKeyEntry *Nuitka_DictLookup34WithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                 PyObject ***value_addr, richcmpfunc equal_func) {
    PyObject *dict_dummy = Nuitka_GetDictDummy();

    for (;;) {
        PyDictKeysObject *keys = mp->ma_keys;
        size_t mask = (size_t)DK_SIZE(keys) - 1;
        PyDictKeyEntry *entries = DK_ENTRIES(keys);
        size_t i = (size_t)hash & mask;
        PyDictKeyEntry *freeslot = NULL;

        for (size_t perturb = hash;; perturb >>= PERTURB_SHIFT) {
            PyDictKeyEntry *entry = &entries[i & mask];

            if (entry->me_key == NULL) {
                if (freeslot != NULL) {
                    entry = freeslot;
                }

                *value_addr = mp->ma_values != NULL ? &mp->ma_values[entry - entries] : &entry->me_value;
                return entry;
            }

            if (entry->me_key == key) {
                *value_addr = mp->ma_values != NULL ? &mp->ma_values[entry - entries] : &entry->me_value;
                return entry;
            }

            if (entry->me_key == dict_dummy) {
                if (freeslot == NULL) {
                    freeslot = entry;
                }
            } else if (entry->me_hash == hash) {
                PyObject *startkey = entry->me_key;
                Py_INCREF(startkey);
                nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
                Py_DECREF(startkey);

                if (cmp == NUITKA_BOOL_EXCEPTION) {
                    return NULL;
                }

                if (keys != mp->ma_keys) {
                    break;
                }

                if (entry->me_key != startkey) {
                    break;
                }

                if (cmp == NUITKA_BOOL_TRUE) {
                    *value_addr = mp->ma_values != NULL ? &mp->ma_values[entry - entries] : &entry->me_value;
                    return entry;
                }
            }

            i = ((i << 2) + i + perturb + 1) & mask;
        }
    }
}

static PyDictKeyEntry *Nuitka_DictLookup34(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject ***value_addr) {
    return Nuitka_DictLookup34WithEq(mp, key, hash, value_addr, NULL);
}

static PyDictKeyEntry *Nuitka_DictFindEmptySlot(PyDictObject *mp, Py_hash_t hash, PyObject ***value_addr) {
    PyDictKeysObject *keys = mp->ma_keys;
    size_t mask = (size_t)DK_SIZE(keys) - 1;
    PyDictKeyEntry *entries = DK_ENTRIES(keys);
    size_t i = (size_t)hash & mask;
    PyDictKeyEntry *entry = &entries[i];

    for (size_t perturb = hash; entry->me_key != NULL; perturb >>= PERTURB_SHIFT) {
        i = (i << 2) + i + perturb + 1;
        entry = &entries[i & mask];
    }

    if (mp->ma_values != NULL) {
        *value_addr = &mp->ma_values[i & mask];
    } else {
        *value_addr = &entry->me_value;
    }

    return entry;
}

static void Nuitka_DictInsertDictClean(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject *value) {
    PyDictKeysObject *keys = mp->ma_keys;
    size_t mask = (size_t)DK_SIZE(keys) - 1;
    PyDictKeyEntry *entries = DK_ENTRIES(keys);
    size_t i = (size_t)hash & mask;
    PyDictKeyEntry *entry = &entries[i];

    for (size_t perturb = hash; entry->me_key != NULL; perturb >>= PERTURB_SHIFT) {
        i = (i << 2) + i + perturb + 1;
        entry = &entries[i & mask];
    }

    assert(entry->me_value == NULL);

    entry->me_key = key;
    entry->me_hash = hash;
    entry->me_value = value;
}

static int Nuitka_DictResize(PyThreadState *tstate, PyDictObject *mp, Py_ssize_t minused) {
    Py_ssize_t new_size = Nuitka_DictCalculateKeysize(minused);

    if (unlikely(new_size <= 0)) {
        PyErr_NoMemory();
        return -1;
    }

    PyDictKeysObject *oldkeys = mp->ma_keys;
    PyObject **oldvalues = mp->ma_values;
    Py_ssize_t oldsize = DK_SIZE(oldkeys);

    PyDictKeysObject *new_keys = Nuitka_DictNewKeysObject(tstate, new_size);

    if (unlikely(new_keys == NULL)) {
        return -1;
    }

    Py_ssize_t numentries = mp->ma_used;

    mp->ma_keys = new_keys;
    mp->ma_values = NULL;

    if (oldvalues != NULL) {
        for (Py_ssize_t i = 0; i < oldsize; i++) {
            if (oldvalues[i] != NULL) {
                Py_INCREF(DK_ENTRIES(oldkeys)[i].me_key);
                DK_ENTRIES(oldkeys)[i].me_value = oldvalues[i];
            }
        }
    }

    for (Py_ssize_t i = 0; i < oldsize; i++) {
        PyDictKeyEntry *entry = &DK_ENTRIES(oldkeys)[i];

        if (entry->me_value != NULL) {
            assert(entry->me_key != Nuitka_GetDictDummy());

            Nuitka_DictInsertDictClean(mp, entry->me_key, entry->me_hash, entry->me_value);
        }
    }

    new_keys->dk_usable -= numentries;

    if (oldvalues != NULL) {
        for (Py_ssize_t i = 0; i < oldsize; i++) {
            DK_ENTRIES(oldkeys)[i].me_value = NULL;
        }

        Nuitka_DictValuesFree(oldkeys, oldvalues);
        Nuitka_DictKeysDecref(tstate, oldkeys);
    } else {
        if (oldkeys == Nuitka_DictGetEmptyKeys()) {
#if PYTHON_VERSION < 0x3c0
            // Older Python versions release the reference to the empty keys object here.
            Nuitka_Py_DecRefTotal(tstate);
            oldkeys->dk_refcnt--;
#endif
        } else if (Nuitka_DictKeysIsEmpty(oldkeys) == false) {
            assert(oldkeys->dk_refcnt == 1);

            Nuitka_Py_DecRefTotal(tstate);

            Nuitka_DictKeysFreeStruct(oldkeys);
        }
    }

    return 0;
}

static Py_ssize_t Nuitka_DictGrowthRate(PyDictObject *mp) { return mp->ma_used * 2 + (DK_SIZE(mp->ma_keys) >> 1); }

static int Nuitka_DictDeleteItemCompact(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                        richcmpfunc equal_func) {
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34WithEq(mp, key, hash, &value_addr, equal_func);

    if (unlikely(entry == NULL)) {
        return -1;
    }

    PyObject *old_value = *value_addr;

    if (old_value == NULL) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        return -1;
    }

    *value_addr = NULL;
    mp->ma_used--;
    NUITKA_DICT_NOTIFY_EVENT(tstate, mp, PyDict_EVENT_DELETED, key, NULL);

    if (mp->ma_values == NULL) {
        mp->ma_keys->dk_lookup = (dict_lookup_func)Nuitka_GetGenericDictLookup();

        PyObject *old_key = entry->me_key;
        PyObject *dict_dummy = Nuitka_GetDictDummy();

        Py_INCREF(dict_dummy);
        entry->me_key = dict_dummy;
        Py_DECREF(old_key);
    }

    Py_DECREF(old_value);

    return 0;
}

#endif

#if PYTHON_VERSION < 0x300

#define NUITKA_DICT_MINSIZE 8

#ifndef PERTURB_SHIFT
#define PERTURB_SHIFT 5
#endif

static PyDictEntry *Nuitka_DictLookupLegacyWithEq(PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                                  richcmpfunc equal_func) {
    if (!PyString_CheckExact(key) && mp->ma_lookup != (nuitka_dict_lookup_func)Nuitka_GetGenericDictLookup()) {
        mp->ma_lookup = (nuitka_dict_lookup_func)Nuitka_GetGenericDictLookup();
    }

    PyDictEntry *entries = mp->ma_table;
    size_t mask = (size_t)mp->ma_mask;
    size_t i = (size_t)hash & mask;
    PyDictEntry *freeslot = NULL;

    for (size_t perturb = hash;; perturb >>= PERTURB_SHIFT) {
        PyDictEntry *entry = &entries[i];

        if (entry->me_key == NULL) {
            return freeslot != NULL ? freeslot : entry;
        }

        if (entry->me_key == key) {
            return entry;
        }

        if (entry->me_key != NULL && entry->me_value == NULL) {
            if (freeslot == NULL) {
                freeslot = entry;
            }
        } else if (entry->me_hash == hash) {
            PyObject *startkey = entry->me_key;
            Py_INCREF(startkey);
            nuitka_bool cmp = Nuitka_DictKeysEqual(startkey, key, equal_func);
            Py_DECREF(startkey);

            if (cmp == NUITKA_BOOL_EXCEPTION) {
                return NULL;
            }

            if (cmp == NUITKA_BOOL_TRUE) {
                return entry;
            }
        }

        i = ((i << 2) + i + perturb + 1) & mask;
    }
}

static PyDictEntry *Nuitka_DictLookupLegacy(PyDictObject *mp, PyObject *key, Py_hash_t hash) {
    return Nuitka_DictLookupLegacyWithEq(mp, key, hash, NULL);
}

static void Nuitka_DictInsertDictClean(PyDictObject *mp, PyObject *key, Py_hash_t hash, PyObject *value) {
    size_t mask = (size_t)mp->ma_mask;
    PyDictEntry *entries = mp->ma_table;
    size_t i = (size_t)hash & mask;
    PyDictEntry *entry = &entries[i];

    for (size_t perturb = hash; entry->me_key != NULL; perturb >>= PERTURB_SHIFT) {
        i = (i << 2) + i + perturb + 1;
        entry = &entries[i & mask];
    }

    assert(entry->me_value == NULL);

    mp->ma_fill++;

    entry->me_key = key;
    entry->me_hash = (Py_ssize_t)hash;
    entry->me_value = value;

    mp->ma_used++;
}

static int Nuitka_DictResizeLegacy(PyDictObject *mp, Py_ssize_t minused) {
    Py_ssize_t new_size;
    size_t new_size_bytes;
    PyDictEntry *oldtable, *new_table, *entry;
    Py_ssize_t i;
    int is_oldtable_malloced;
    PyDictEntry small_copy[NUITKA_DICT_MINSIZE];

    assert(minused >= 0);

    for (new_size = NUITKA_DICT_MINSIZE; new_size <= minused && new_size > 0; new_size <<= 1) {
    }

    if (unlikely(new_size <= 0)) {
        PyErr_NoMemory();
        return -1;
    }

    new_size_bytes = sizeof(PyDictEntry) * (size_t)new_size;

    oldtable = mp->ma_table;
    assert(oldtable != NULL);
    is_oldtable_malloced = oldtable != mp->ma_smalltable;

    if (new_size == NUITKA_DICT_MINSIZE) {
        new_table = mp->ma_smalltable;

        if (new_table == oldtable) {
            if (mp->ma_fill == mp->ma_used) {
                return 0;
            }

            assert(mp->ma_fill > mp->ma_used);
            memcpy(small_copy, oldtable, sizeof(small_copy));
            oldtable = small_copy;
        }
    } else {
        new_table = (PyDictEntry *)NuitkaMem_Malloc(new_size_bytes);

        if (unlikely(new_table == NULL)) {
            PyErr_NoMemory();
            return -1;
        }
    }

    assert(new_table != oldtable);
    mp->ma_table = new_table;
    mp->ma_mask = new_size - 1;
    memset(new_table, 0, new_size_bytes);
    mp->ma_used = 0;
    i = mp->ma_fill;
    mp->ma_fill = 0;

    for (entry = oldtable; i > 0; entry++) {
        if (entry->me_value != NULL) {
            --i;
            Nuitka_DictInsertDictClean(mp, entry->me_key, (Py_hash_t)entry->me_hash, entry->me_value);
        } else if (entry->me_key != NULL) {
            --i;
            assert(entry->me_key == Nuitka_GetDictDummy());
            Py_DECREF(entry->me_key);
        }
    }

    if (is_oldtable_malloced) {
        NuitkaMem_Free(oldtable);
    }

    return 0;
}

#endif

#if PYTHON_VERSION < 0x300
static int Nuitka_DictDeleteItemLegacy(PyThreadState *tstate, PyDictObject *mp, PyObject *key, Py_hash_t hash,
                                       richcmpfunc equal_func) {
    PyDictEntry *entry = Nuitka_DictLookupLegacyWithEq(mp, key, hash, equal_func);

    if (unlikely(entry == NULL)) {
        return -1;
    }

    if (entry->me_value == NULL) {
        SET_CURRENT_EXCEPTION_KEY_ERROR(tstate, key);
        return -1;
    }

    PyObject *old_key = entry->me_key;
    PyObject *old_value = entry->me_value;
    PyObject *dict_dummy = Nuitka_GetDictDummy();

    Py_INCREF(dict_dummy);
    entry->me_key = dict_dummy;
    entry->me_value = NULL;
    mp->ma_used--;

    Py_DECREF(old_value);
    Py_DECREF(old_key);

    return 0;
}
#endif

static PyObject *Nuitka_DictGetItemWithHash(PyThreadState *tstate, PyObject *dict, PyObject *key, Py_hash_t hash,
                                            richcmpfunc equal_func) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(key);
    assert(hash != -1);

    NUITKA_UNREFERENCED_PARAMETER(tstate);

    PyDictObject *dict_object = (PyDictObject *)dict;

#if defined(Py_GIL_DISABLED)
    return Nuitka_Py_dict_lookup_threadsafe_borrowedWithEq(dict_object, key, hash, equal_func);
#else
#if PYTHON_VERSION < 0x300
    PyDictEntry *entry = Nuitka_DictLookupLegacyWithEq(dict_object, key, hash, equal_func);

    if (unlikely(entry == NULL || entry->me_value == NULL)) {
        return NULL;
    }

    PyObject *result = entry->me_value;
#elif PYTHON_VERSION < 0x360
    PyObject **value_addr;
    PyDictKeyEntry *entry = Nuitka_DictLookup34WithEq(dict_object, key, hash, &value_addr, equal_func);

    if (unlikely(entry == NULL || *value_addr == NULL)) {
        return NULL;
    }

    PyObject *result = *value_addr;
#elif PYTHON_VERSION < 0x370
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_DictLookupCompactWithEq(dict_object, key, hash, &value_addr, equal_func);

    if (unlikely(ix < 0 || value_addr == NULL || *value_addr == NULL)) {
        return NULL;
    }

    PyObject *result = *value_addr;
#elif PYTHON_VERSION < 0x3b0
    PyObject *result;
    Py_ssize_t ix = Nuitka_DictLookupCompactResultWithEq(dict_object, key, hash, &result, equal_func);

    if (unlikely(ix < 0 || result == NULL)) {
        return NULL;
    }
#else
    PyObject **value_addr;
    Py_ssize_t ix = Nuitka_PyDictLookupWithEq(dict_object, key, hash, &value_addr, equal_func);

    if (unlikely(ix < 0 || value_addr == NULL || *value_addr == NULL)) {
        return NULL;
    }

    PyObject *result = *value_addr;
#endif

    return result;
#endif
}

PyObject *DICT_GET_ITEM0_WITH_HASH_AND_EQ(PyThreadState *tstate, PyObject *dict, PyObject *key, Py_hash_t hash,
                                          richcmpfunc equal_func) {
    return Nuitka_DictGetItemWithHash(tstate, dict, key, hash, equal_func);
}

bool Nuitka_DictNext(PyObject *dict, Py_ssize_t *pos, PyObject **key_ptr, PyObject **value_ptr) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    assert(key_ptr != NULL);
    assert(value_ptr != NULL);

#if PYTHON_VERSION < 0x300
    Py_ssize_t i = *pos;

    PyDictEntry *ep = ((PyDictObject *)dict)->ma_table;
    Py_ssize_t mask = ((PyDictObject *)dict)->ma_mask;

    while (i <= mask && ep[i].me_value == NULL) {
        i++;
    }

    *pos = i + 1;

    if (i > mask) {
        return false;
    }

    *key_ptr = ep[i].me_key;
    *value_ptr = ep[i].me_value;

    return true;

#elif PYTHON_VERSION < 0x360
    PyDictObject *mp = (PyDictObject *)dict;
    PyObject **dict_value_ptr;
    Py_ssize_t offset;

    Py_ssize_t i = *pos;
    assert(i >= 0);

    if (mp->ma_values) {
        dict_value_ptr = &mp->ma_values[i];
        offset = sizeof(PyObject *);
    } else {
        dict_value_ptr = &mp->ma_keys->dk_entries[i].me_value;
        offset = sizeof(PyDictKeyEntry);
    }

    Py_ssize_t mask = DK_MASK(mp->ma_keys);

    while ((i <= mask) && (*dict_value_ptr == NULL)) {
        dict_value_ptr = (PyObject **)(((char *)dict_value_ptr) + offset);
        i++;
    }

    if (i > mask) {
        return false;
    }

    *key_ptr = mp->ma_keys->dk_entries[i].me_key;
    *value_ptr = *dict_value_ptr;
    *pos = i + 1;

    return true;

#elif PYTHON_VERSION < 0x3b0
    PyDictObject *mp = (PyDictObject *)dict;
    PyDictKeyEntry *entry;
    PyObject *value;

    Py_ssize_t i = *pos;
    assert(i >= 0);

    if (mp->ma_values) {
        if (i >= mp->ma_used) {
            return false;
        }

        entry = &DK_ENTRIES(mp->ma_keys)[i];
        value = DK_VALUE(mp, i);

        assert(value != NULL);
    } else {
        Py_ssize_t n = mp->ma_keys->dk_nentries;

        if (i >= n) {
            return false;
        }

        entry = &DK_ENTRIES(mp->ma_keys)[i];

        while (i < n && entry->me_value == NULL) {
            entry += 1;
            i += 1;
        }

        if (i >= n) {
            return false;
        }

        value = entry->me_value;
    }

    *pos = i + 1;

    *key_ptr = entry->me_key;
    *value_ptr = value;

    return true;
#else
    PyDictObject *mp = (PyDictObject *)dict;
    Py_ssize_t i = *pos;
    PyObject *key, *value;

    if (mp->ma_values) {
        // Shared keys dictionary.
        assert(mp->ma_used <= SHARED_KEYS_MAX_SIZE);

        if (i >= mp->ma_used) {
            return false;
        }

        int index = Nuitka_py_get_index_from_order(mp, i);
        value = mp->ma_values->values[index];

        key = DK_UNICODE_ENTRIES(mp->ma_keys)[index].me_key;

        assert(value != NULL);
    } else {
        Py_ssize_t n = mp->ma_keys->dk_nentries;

        if (i >= n) {
            return false;
        }

        // Unicode keys or general keys have different sizes, make sure to index
        // the right type, the algorithm is the same however.
        if (DK_IS_UNICODE(mp->ma_keys)) {
            PyDictUnicodeEntry *entry_ptr = &DK_UNICODE_ENTRIES(mp->ma_keys)[i];

            while (i < n && entry_ptr->me_value == NULL) {
                entry_ptr++;
                i++;
            }

            if (i >= n) {
                return false;
            }

            key = entry_ptr->me_key;
            value = entry_ptr->me_value;
        } else {
            PyDictKeyEntry *entry_ptr = &DK_ENTRIES(mp->ma_keys)[i];

            while (i < n && entry_ptr->me_value == NULL) {
                entry_ptr++;
                i++;
            }

            if (i >= n) {
                return false;
            }

            key = entry_ptr->me_key;
            value = entry_ptr->me_value;
        }
    }

    *pos = i + 1;

    *key_ptr = key;
    *value_ptr = value;

    return true;
#endif
}

#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3d0
void Nuitka_DictMaybeUntrack(PyObject *op) {
    CHECK_OBJECT(op);
    assert(PyDict_CheckExact(op));

    if (!_PyObject_GC_IS_TRACKED(op)) {
        return;
    }

    PyDictObject *mp = (PyDictObject *)op;
    Py_ssize_t numentries = mp->ma_keys->dk_nentries;

    if (mp->ma_values != NULL) {
        for (Py_ssize_t i = 0; i < numentries; i++) {
            PyObject *value = mp->ma_values->values[i];

            if (value != NULL && _PyObject_GC_MAY_BE_TRACKED(value)) {
                return;
            }
        }
    } else if (DK_IS_UNICODE(mp->ma_keys)) {
        PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(mp->ma_keys);

        for (Py_ssize_t i = 0; i < numentries; i++) {
            PyObject *value = entries[i].me_value;

            if (value != NULL && _PyObject_GC_MAY_BE_TRACKED(value)) {
                return;
            }
        }
    } else {
        PyDictKeyEntry *entries = DK_ENTRIES(mp->ma_keys);

        for (Py_ssize_t i = 0; i < numentries; i++) {
            PyObject *value = entries[i].me_value;

            if (value == NULL) {
                continue;
            }

            if (_PyObject_GC_MAY_BE_TRACKED(value) || _PyObject_GC_MAY_BE_TRACKED(entries[i].me_key)) {
                return;
            }
        }
    }

    Nuitka_GC_UnTrack(op);
}
#endif

#if PYTHON_VERSION >= 0x3f0
bool Nuitka_FrozenDictNext(PyObject *frozendict, Py_ssize_t *pos, PyObject **key_ptr, PyObject **value_ptr) {
    CHECK_OBJECT(frozendict);
    assert(PyFrozenDict_CheckExact(frozendict));
    assert(key_ptr != NULL);
    assert(value_ptr != NULL);

    PyDictObject *mp = (PyDictObject *)frozendict;

    // Frozens are always combined dictionaries, there is no split table.
    assert(mp->ma_values == NULL);

    Py_ssize_t i = *pos;
    assert(i >= 0);
    Py_ssize_t n = mp->ma_keys->dk_nentries;

    if (i >= n) {
        return false;
    }

    PyObject *key, *value;

    // Unicode keys or general keys have different sizes, make sure to index
    // the right type, the algorithm is the same however.
    if (DK_IS_UNICODE(mp->ma_keys)) {
        PyDictUnicodeEntry *entry_ptr = &DK_UNICODE_ENTRIES(mp->ma_keys)[i];

        while (i < n && entry_ptr->me_value == NULL) {
            entry_ptr++;
            i++;
        }

        if (i >= n) {
            return false;
        }

        key = entry_ptr->me_key;
        value = entry_ptr->me_value;
    } else {
        PyDictKeyEntry *entry_ptr = &DK_ENTRIES(mp->ma_keys)[i];

        while (i < n && entry_ptr->me_value == NULL) {
            entry_ptr++;
            i++;
        }

        if (i >= n) {
            return false;
        }

        key = entry_ptr->me_key;
        value = entry_ptr->me_value;
    }

    *pos = i + 1;

    *key_ptr = key;
    *value_ptr = value;

    return true;
}
#endif

PyObject *TO_DICT(PyThreadState *tstate, PyObject *seq_obj, PyObject *dict_obj) {
    PyObject *result;

    if (seq_obj != NULL) {
        CHECK_OBJECT(seq_obj);

        // Fast path for dictionaries.
        if (PyDict_CheckExact(seq_obj)) {
            result = DICT_COPY(tstate, seq_obj);
        } else {
            result = MAKE_DICT_EMPTY(tstate);

            Py_INCREF(seq_obj);

#if PYTHON_VERSION >= 0x300
            int res = HAS_ATTR_BOOL2(tstate, seq_obj, const_str_plain_keys);

            if (unlikely(res == -1)) {
                Py_DECREF(seq_obj);
                return NULL;
            }
#else
            int res = HAS_ATTR_BOOL(tstate, seq_obj, const_str_plain_keys) ? 1 : 0;
#endif

            if (res) {
                res = DICT_UPDATE_FROM(tstate, result, seq_obj);
            } else {
                res = DICT_UPDATE_FROM_SEQ(tstate, result, seq_obj);
            }

            Py_DECREF(seq_obj);

            if (unlikely(res == -1)) {
                return NULL;
            }
        }
    } else {
        result = MAKE_DICT_EMPTY(tstate);
    }

    // TODO: Should specialize for dict_obj/seq_obj presence to save a bit of time
    // and complexity.
    if (dict_obj != NULL) {
        CHECK_OBJECT(dict_obj);

        int res = DICT_UPDATE_FROM(tstate, result, dict_obj);

        if (unlikely(res == -1)) {
            return NULL;
        }
    }

    return result;
}

#include "HelpersDictionariesSetGenerated.c"

bool DICT_SET_ITEM_STRING(PyThreadState *tstate, PyObject *dict, char const *key, PyObject *value) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(value);
    assert(key != NULL);

#if _NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT || _NUITKA_EXPERIMENTAL_DISABLE_DICT_ACCESS_OPT
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    return PyDict_SetItemString(dict, key, value) == 0;
#else
    PyObject *key_object = Nuitka_String_FromString(key);

    if (unlikely(key_object == NULL)) {
        return false;
    }

    bool result = DICT_SET_ITEM(tstate, dict, key_object, value);

    Py_DECREF(key_object);

    return result;
#endif
}

static bool Nuitka_DictRemoveItemWithHash(PyThreadState *tstate, PyObject *dict, PyObject *key, Py_hash_t hash,
                                          richcmpfunc equal_func) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(key);
    assert(hash != -1);

    NUITKA_UNREFERENCED_PARAMETER(hash);
    NUITKA_UNREFERENCED_PARAMETER(equal_func);

#if _NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT || _NUITKA_EXPERIMENTAL_DISABLE_DICT_ACCESS_OPT
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    return PyDict_DelItem(dict, key) == 0;
#elif PYTHON_VERSION >= 0x300 && !defined(Py_GIL_DISABLED)
    return Nuitka_DictDeleteItemCompact(tstate, (PyDictObject *)dict, key, hash, equal_func) == 0;
#elif defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3d0
    return Nuitka_DictDeleteItemFreeThreaded(tstate, dict, key, hash, equal_func);
#elif PYTHON_VERSION < 0x300
    return Nuitka_DictDeleteItemLegacy(tstate, (PyDictObject *)dict, key, hash, equal_func) == 0;
#else
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    return PyDict_Type.tp_as_mapping->mp_ass_subscript(dict, key, NULL) == 0;
#endif
}

bool DICT_REMOVE_ITEM(PyThreadState *tstate, PyObject *dict, PyObject *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(key);

#if _NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT || _NUITKA_EXPERIMENTAL_DISABLE_DICT_ACCESS_OPT ||                           \
    (defined(Py_GIL_DISABLED) && PYTHON_VERSION < 0x3d0)
    return Nuitka_DictRemoveItemWithHash(tstate, dict, key, 0, NULL);
#else
    Py_hash_t hash;

    if (unlikely(Nuitka_DictGetHash(tstate, key, &hash) == false)) {
        return false;
    }

    return Nuitka_DictRemoveItemWithHash(tstate, dict, key, hash, NULL);
#endif
}

bool DICT_REMOVE_ITEM_STRING(PyThreadState *tstate, PyObject *dict, char const *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    assert(key != NULL);

#if _NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT || _NUITKA_EXPERIMENTAL_DISABLE_DICT_ACCESS_OPT
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    return PyDict_DelItemString(dict, key) == 0;
#else
    PyObject *key_object = Nuitka_String_FromString(key);

    if (unlikely(key_object == NULL)) {
        return false;
    }

    bool result = DICT_REMOVE_ITEM(tstate, dict, key_object);

    Py_DECREF(key_object);

    return result;
#endif
}

PyObject *DICT_GET_ITEM_STRING(PyThreadState *tstate, PyObject *dict, char const *key) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    assert(key != NULL);

#if _NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT || _NUITKA_EXPERIMENTAL_DISABLE_DICT_ACCESS_OPT
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    return PyDict_GetItemString(dict, key);
#else
    PyObject *key_object = Nuitka_String_FromString(key);

    if (unlikely(key_object == NULL)) {
        return NULL;
    }

    PyObject *result = DICT_GET_ITEM0(tstate, dict, key_object);

    Py_DECREF(key_object);

    return result;
#endif
}

#if !_NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT && PYTHON_VERSION >= 0x3a0 && !defined(Py_GIL_DISABLED)
static bool Nuitka_DictCopyWorthy(PyDictObject *mp) {
    PyDictKeysObject *keys = mp->ma_keys;

    if (mp->ma_values != NULL) {
        return false;
    }

    if (mp->ma_used != keys->dk_nentries) {
        return false;
    }

    if (DK_SIZE(keys) == 8) {
        return true;
    }

    return DK_USABLE_FRACTION(DK_SIZE(keys) / 2) < mp->ma_used;
}

static bool DICT_CLONE_INTO(PyThreadState *tstate, PyObject *target, PyObject *dict_value) {
    CHECK_OBJECT(target);
    assert(PyDict_CheckExact(target));
    CHECK_OBJECT(dict_value);
    assert(PyDict_CheckExact(dict_value));

    PyDictObject *result_mp = (PyDictObject *)target;
    PyDictObject *dict_mp = (PyDictObject *)dict_value;

    assert(result_mp->ma_used == 0);
    assert(dict_mp->ma_values == NULL);
    assert(IS_COMPACT(dict_mp));
    assert(dict_mp->ma_keys->dk_refcnt == 1);

#if PYTHON_VERSION >= 0x3c0
    NUITKA_DICT_NOTIFY_EVENT(tstate, result_mp, PyDict_EVENT_CLONED, dict_value, NULL);
#endif

    if (unlikely(result_mp->ma_used != 0 || dict_mp->ma_used == 0 || dict_mp->ma_values != NULL ||
                 !Nuitka_DictCopyWorthy(dict_mp) || dict_mp->ma_keys->dk_refcnt != 1)) {
        return false;
    }

    Nuitka_DictValuesFree(result_mp->ma_keys, result_mp->ma_values);
    Nuitka_DictKeysDecref(tstate, result_mp->ma_keys);

    result_mp->ma_values = NULL;
    result_mp->ma_used = dict_mp->ma_used;

    Py_ssize_t keys_size = _Nuitka_Py_PyDict_KeysSize(dict_mp->ma_keys);
    result_mp->ma_keys = _Nuitka_AllocatePyDictKeysObject(tstate, keys_size);
    assert(result_mp->ma_keys);

    memcpy(result_mp->ma_keys, dict_mp->ma_keys, keys_size);

    result_mp->ma_keys->dk_refcnt = 1;
#if PYTHON_VERSION >= 0x3b0
    result_mp->ma_keys->dk_version = 0;
#endif

    // Take reference of all keys and values.
#if PYTHON_VERSION < 0x3b0
    PyDictKeyEntry *entries = DK_ENTRIES(result_mp->ma_keys);
    Py_ssize_t size = DK_ENTRIES_SIZE(result_mp->ma_keys);

    for (Py_ssize_t i = 0; i < size; i++) {
        PyDictKeyEntry *entry = &entries[i];
        PyObject *value = entry->me_value;

        if (value != NULL) {
            Py_INCREF(entry->me_key);
            Py_INCREF(value);
        }
    }
#else
    PyObject **key_ptr, **value_ptr;
    size_t entry_size;

    bool is_unicode = DK_IS_UNICODE(result_mp->ma_keys);

    if (is_unicode) {
        PyDictUnicodeEntry *ep0 = DK_UNICODE_ENTRIES(result_mp->ma_keys);

        key_ptr = &ep0->me_key;
        value_ptr = &ep0->me_value;
        entry_size = sizeof(PyDictUnicodeEntry) / sizeof(PyObject *);
    } else {
        PyDictKeyEntry *ep0 = DK_ENTRIES(result_mp->ma_keys);

        key_ptr = &ep0->me_key;
        value_ptr = &ep0->me_value;
        entry_size = sizeof(PyDictKeyEntry) / sizeof(PyObject *);
    }

    Py_ssize_t size = DK_ENTRIES_SIZE(result_mp->ma_keys);

    for (Py_ssize_t i = 0; i < size; i++) {
        PyObject *value = *value_ptr;

        if (value != NULL) {
            Py_INCREF(value);
            Py_INCREF(*key_ptr);
        }

        value_ptr += entry_size;
        key_ptr += entry_size;
    }
#endif

    // Account for the newly allocated keys object, like CPython's new_keys_object().
    Nuitka_Py_IncRefTotal(tstate);

    if (_PyObject_GC_IS_TRACKED(dict_mp) && !_PyObject_GC_IS_TRACKED(result_mp)) {
        Nuitka_GC_Track(result_mp);
    }

#if PYTHON_VERSION >= 0x3c0
    NUITKA_DICT_UPDATE_VERSION(tstate, result_mp);
#else
    NUITKA_DICT_NEXT_VERSION(result_mp);
#endif

    return true;
}
#endif

static int _DICT_UPDATE_FROM(PyThreadState *tstate, PyObject *dict, PyObject *other, bool for_unpack) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(other);

#if defined(Py_GIL_DISABLED)
    // CPython locks both dictionaries for the merge and holds references to
    // the items it copies, which other threads could release otherwise. Its
    // check for an empty dictionary is done with the locks held too.
    if (PyDict_Check(other) && Py_TYPE(other)->tp_iter == PyDict_Type.tp_iter) {
        if (other == dict) {
            return 0;
        }

        return PyDict_Update(dict, other);
    }
#else
#if PYTHON_VERSION < 0x300
    if (PyDict_Check(other)) {
        if (other == dict) {
            return 0;
        }

        if (((PyDictObject *)other)->ma_used == 0) {
            return 0;
        }
#else
    if (PyDict_Check(other) && Py_TYPE(other)->tp_iter == PyDict_Type.tp_iter) {
        if (other == dict) {
            return 0;
        }

        if (((PyDictObject *)other)->ma_used == 0) {
            return 0;
        }

        PyDictObject *other_mp = (PyDictObject *)other;
#endif

#if !_NUITKA_EXPERIMENTAL_DISABLE_DICT_OPT && PYTHON_VERSION >= 0x3a0
        PyDictObject *target_mp = (PyDictObject *)dict;

        if (PyDict_CheckExact(dict) && target_mp->ma_used == 0 &&
            (target_mp->ma_values == NULL || target_mp->ma_keys == Nuitka_DictGetEmptyKeys()) &&
            PyDict_CheckExact(other) && Nuitka_DictCopyWorthy(other_mp) && DICT_CLONE_INTO(tstate, dict, other)) {
            return 0;
        }
#endif

#if PYTHON_VERSION >= 0x300
#if PYTHON_VERSION < 0x360
        PyDictObject *target_mp = (PyDictObject *)dict;
        Py_ssize_t orig_size = DK_SIZE(other_mp->ma_keys);

        // Match CPython's one big upfront resize in PyDict_Merge().
        if (target_mp->ma_keys->dk_usable * 3 < other_mp->ma_used * 2) {
            if (Nuitka_DictResize(tstate, target_mp, (target_mp->ma_used + other_mp->ma_used) * 2) < 0) {
                return -1;
            }
        }
#elif PYTHON_VERSION < 0x3d6
        // Python 3.13.6 changed the mutation check from the keys entry count to
        // the used count.
        Py_ssize_t orig_size = other_mp->ma_keys->dk_nentries;
#else
        Py_ssize_t orig_size = other_mp->ma_used;
#endif
#endif
        Py_ssize_t pos = 0;
        PyObject *key, *value;

        while (Nuitka_DictNext(other, &pos, &key, &value)) {
            Py_INCREF(key);
            Py_INCREF(value);

            if (DICT_SET_ITEM(tstate, dict, key, value) == false) {
                Py_DECREF(key);
                Py_DECREF(value);
                return -1;
            }

            Py_DECREF(key);
            Py_DECREF(value);

#if PYTHON_VERSION >= 0x300
#if PYTHON_VERSION < 0x360
            if (orig_size != DK_SIZE(other_mp->ma_keys)) {
#elif PYTHON_VERSION < 0x3d6
            if (orig_size != other_mp->ma_keys->dk_nentries) {
#else
            if (orig_size != other_mp->ma_used) {
#endif
                PyErr_SetString(PyExc_RuntimeError, "dict mutated during update");
                return -1;
            }
#endif
        }

        if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
            return -1;
        }

        return 0;
    }
#endif

    PyObject *keys;
#if PYTHON_VERSION >= 0x3f0
    if (for_unpack) {
        PyObject *keys_func = LOOKUP_ATTRIBUTE(tstate, other, const_str_plain_keys);

        if (unlikely(keys_func == NULL)) {
            if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
                SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED("'%s' object is not a mapping", other);
            }

            return -1;
        }

        PyObject *keys_iterable = CALL_FUNCTION_NO_ARGS(tstate, keys_func);
        Py_DECREF(keys_func);

        if (unlikely(keys_iterable == NULL)) {
            return -1;
        }

        if (PyList_CheckExact(keys_iterable) || PyTuple_CheckExact(keys_iterable)) {
            keys = keys_iterable;
        } else {
            PyObject *keys_iter = MAKE_ITERATOR(tstate, keys_iterable);

            if (unlikely(keys_iter == NULL)) {
                if (CHECK_AND_CLEAR_TYPE_ERROR_OCCURRED(tstate)) {
                    SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED2("%s.keys() must return an iterable, not %s", other,
                                                                    keys_iterable);
                }

                Py_DECREF(keys_iterable);
                return -1;
            }

            Py_DECREF(keys_iterable);

            keys = PySequence_List(keys_iter);
            Py_DECREF(keys_iter);

            if (unlikely(keys == NULL)) {
                return -1;
            }
        }
    } else
#else
    NUITKA_UNREFERENCED_PARAMETER(for_unpack);
#endif
    {
        keys = Nuitka_Mapping_Keys(tstate, other);

        if (keys == NULL) {
            return -1;
        }
    }

    PyObject *iter = MAKE_ITERATOR(tstate, keys);

    if (unlikely(iter == NULL)) {
#if PYTHON_VERSION >= 0x340
        if (CHECK_AND_CLEAR_TYPE_ERROR_OCCURRED(tstate)) {
#if PYTHON_VERSION >= 0x3f0
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED2("%s.keys() must return an iterable, not %s", other, keys);
#elif PYTHON_VERSION >= 0x370
            SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError, "%s.keys() returned a non-iterable (type %s)",
                                                Py_TYPE(other)->tp_name, Py_TYPE(keys)->tp_name);
#else
            SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "o.keys() are not iterable");
#endif
        }
#endif

        Py_DECREF(keys);
        return -1;
    }

    Py_DECREF(keys);

    PyObject *key;

    while ((key = ITERATOR_NEXT(iter)) != NULL) {
        PyObject *value = LOOKUP_SUBSCRIPT(tstate, other, key);

        if (value == NULL) {
            Py_DECREF(key);
            Py_DECREF(iter);
            return -1;
        }

        bool status = DICT_SET_ITEM(tstate, dict, key, value);

        Py_DECREF(key);
        Py_DECREF(value);

        if (unlikely(status == false)) {
            Py_DECREF(iter);
            return -1;
        }
    }

    Py_DECREF(iter);

    if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
        if (!CHECK_AND_CLEAR_STOP_ITERATION_OCCURRED(tstate)) {
            return -1;
        }
    }

    return 0;
}

int DICT_UPDATE_FROM(PyThreadState *tstate, PyObject *dict, PyObject *other) {
    return _DICT_UPDATE_FROM(tstate, dict, other, false);
}

int DICT_UNPACK_FROM(PyThreadState *tstate, PyObject *dict, PyObject *other) {
    int res = _DICT_UPDATE_FROM(tstate, dict, other, true);

#if PYTHON_VERSION < 0x3f0
    if (unlikely(res == -1)) {
        if (CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate)) {
            SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("'%s' object is not a mapping", other);
        }
    }
#endif

    return res;
}

int DICT_UPDATE_FROM_SEQ(PyThreadState *tstate, PyObject *dict, PyObject *seq) {
    CHECK_OBJECT(dict);
    assert(PyDict_Check(dict));
    CHECK_OBJECT(seq);

    PyObject *iter = MAKE_ITERATOR(tstate, seq);

    if (iter == NULL) {
        return -1;
    }

    Py_ssize_t i = 0;

    for (;; i++) {
        PyObject *item = ITERATOR_NEXT(iter);

        if (item == NULL) {
            if (unlikely(HAS_ERROR_OCCURRED(tstate))) {
                if (CHECK_AND_CLEAR_STOP_ITERATION_OCCURRED(tstate)) {
                    break;
                }

                Py_DECREF(iter);
                return -1;
            }

            break;
        }

        PyObject *fast = PySequence_Fast(item, "");

        if (fast == NULL) {
            if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, GET_ERROR_OCCURRED(tstate), PyExc_TypeError)) {
                PyErr_Format(PyExc_TypeError, "cannot convert dictionary update sequence element #%zd to a sequence",
                             i);
            }

            Py_DECREF(item);
            Py_DECREF(iter);
            return -1;
        }

        Py_ssize_t n = PySequence_Fast_GET_SIZE(fast);

        if (n != 2) {
            PyErr_Format(PyExc_ValueError, "dictionary update sequence element #%zd has length %zd; 2 is required", i,
                         n);
            Py_DECREF(fast);
            Py_DECREF(item);
            Py_DECREF(iter);
            return -1;
        }

        PyObject *key = PySequence_Fast_GET_ITEM(fast, 0);
        PyObject *value = PySequence_Fast_GET_ITEM(fast, 1);

        Py_INCREF(key);
        Py_INCREF(value);

        bool status = DICT_SET_ITEM(tstate, dict, key, value);

        Py_DECREF(key);
        Py_DECREF(value);
        Py_DECREF(fast);
        Py_DECREF(item);

        if (unlikely(status == false)) {
            Py_DECREF(iter);
            return -1;
        }
    }

    Py_DECREF(iter);

    return 0;
}

#if _NUITKA_MAINTAIN_DICT_VERSION_TAG
uint64_t nuitka_dict_version_tag_counter = ((uint64_t)1) << 32;
#endif

#if NUITKA_DICT_HAS_FREELIST
static inline PyObject *_MAKE_DICT_EMPTY_UNTRACKED(PyThreadState *tstate) {
    assert(const_dict_empty != NULL);

    PyDictObject *empty_dict_mp = (PyDictObject *)const_dict_empty;

#if PYTHON_VERSION < 0x3c0
    empty_dict_mp->ma_keys->dk_refcnt++;
#endif

    PyDictObject *result_mp = _Nuitka_AllocatePyDictObject(tstate);

    result_mp->ma_keys = empty_dict_mp->ma_keys;
#if PYTHON_VERSION < 0x3b0
    result_mp->ma_values = empty_dict_mp->ma_values;
#else
    assert(empty_dict_mp->ma_values == NULL);
    result_mp->ma_values = NULL;
#endif
    result_mp->ma_used = 0;
#if PYTHON_VERSION >= 0x3c0 && PYTHON_VERSION < 0x3e0
    result_mp->ma_version_tag = DICT_NEXT_VERSION(_PyInterpreterState_GET());
#elif PYTHON_VERSION >= 0x360 && PYTHON_VERSION < 0x3e0
    result_mp->ma_version_tag = 1;
#endif

    // Key reference needs to be counted on older Python
#if PYTHON_VERSION < 0x3c0
    Nuitka_Py_IncRefTotal(tstate);
#endif

    return (PyObject *)result_mp;
}

PyObject *MAKE_DICT_EMPTY(PyThreadState *tstate) {
    PyObject *result = _MAKE_DICT_EMPTY_UNTRACKED(tstate);

    // Python 3.14 tracks even empty dicts, older versions did not.
#if PYTHON_VERSION >= 0x3e0
    Nuitka_GC_Track(result);
#endif

    return result;
}

#if PYTHON_VERSION >= 0x3e0
PyObject *MAKE_DICT_EMPTY_UNTRACKED(PyThreadState *tstate) {
    PyObject *result = _MAKE_DICT_EMPTY_UNTRACKED(tstate);
    assert(!_PyObject_GC_IS_TRACKED(result));

    return result;
}
#endif
#endif

PyObject *MAKE_DICT_PRESIZED(PyThreadState *tstate, Py_ssize_t size) {
    PyObject *result = MAKE_DICT_EMPTY(tstate);

#if !defined(Py_GIL_DISABLED)
    // Match CPython's "_PyDict_NewPresized", which only pre-sizes beyond 5
    // entries.
    if (size > 5) {
        NUITKA_MAY_BE_UNUSED int res;

#if PYTHON_VERSION >= 0x3b0
        res = Nuitka_DictResize(tstate, (PyDictObject *)result, Nuitka_DictCalculateLog2Keysize((size * 3 + 1) / 2),
                                false);
#elif PYTHON_VERSION >= 0x360
        // This variant expects a power of two size already.
        res = Nuitka_DictResize(tstate, (PyDictObject *)result, Nuitka_DictCalculateKeysize((size * 3 + 1) / 2));
#elif PYTHON_VERSION >= 0x300
        // Account for only about 2/3 of the keys table being usable.
        res = Nuitka_DictResize(tstate, (PyDictObject *)result, (size * 3 + 1) / 2);
#else
        res = Nuitka_DictResizeLegacy((PyDictObject *)result, (size * 3 + 1) / 2);
#endif

        assert(res == 0);
    }
#else
    NUITKA_UNREFERENCED_PARAMETER(size);
#endif

    return result;
}

PyObject *MAKE_DICT_PRESIZED_UNICODE(PyThreadState *tstate, Py_ssize_t size) {
#if PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED)
    if (size <= 0) {
        return MAKE_DICT_EMPTY(tstate);
    }

    PyDictObject *result_mp = (PyDictObject *)MAKE_DICT_EMPTY(tstate);

    // For small dictionaries the minimum size is enough, but it still pays
    // to use the unicode-only keys object.
    Py_ssize_t minused = size > 5 ? (size * 3 + 1) / 2 : size;

    PyDictKeysObject *keys = Nuitka_DictNewKeysObject(tstate, Nuitka_DictCalculateLog2Keysize(minused), true);
    assert(keys != NULL);

    Nuitka_DictKeysDecref(tstate, result_mp->ma_keys);

    result_mp->ma_keys = keys;
    result_mp->ma_values = NULL;
    result_mp->ma_used = 0;

    assert(result_mp->ma_keys->dk_kind == DICT_KEYS_UNICODE);

    return (PyObject *)result_mp;
#else
    return MAKE_DICT_PRESIZED(tstate, size);
#endif
}

PyObject *MAKE_DICT_FROM_KWARGS(PyThreadState *tstate, PyObject *kw_names, PyObject *const *kw_values) {
    CHECK_OBJECT(kw_names);
    assert(PyTuple_CheckExact(kw_names));

    Py_ssize_t kwargs_count = PyTuple_GET_SIZE(kw_names);

    PyObject *result = MAKE_DICT_PRESIZED_UNICODE(tstate, kwargs_count);

    for (Py_ssize_t i = 0; i < kwargs_count; i++) {
        PyObject *key = PyTuple_GET_ITEM(kw_names, i);
        PyObject *value = kw_values[i];

        CHECK_OBJECT(key);
        CHECK_OBJECT(value);

        DICT_SET_ITEM_INFALLIBLE(tstate, result, key, value);
    }

    return result;
}

static PyObject *_MAKE_DICT(PyThreadState *tstate, PyObject **pairs, Py_ssize_t size, bool unicode_keys) {
    PyObject *result;

    if (unicode_keys) {
        result = MAKE_DICT_PRESIZED_UNICODE(tstate, size);
    } else {
        result = MAKE_DICT_PRESIZED(tstate, size);
    }

    // Reject usage like this.
    assert(size > 0);
    for (Py_ssize_t i = 0; i < size; i++) {
        PyObject *key = pairs[i * 2];
        PyObject *value = pairs[i * 2 + 1];

        DICT_SET_ITEM_INFALLIBLE(tstate, result, key, value);
    }

    return result;
}

PyObject *MAKE_DICT_UNICODE(PyThreadState *tstate, PyObject **pairs, Py_ssize_t size) {
    return _MAKE_DICT(tstate, pairs, size, true);
}

static PyObject *_MAKE_DICT_X(PyThreadState *tstate, PyObject **pairs, Py_ssize_t size, bool unicode_keys) {
    PyObject *result;

    if (unicode_keys) {
        result = MAKE_DICT_PRESIZED_UNICODE(tstate, size);
    } else {
        result = MAKE_DICT_PRESIZED(tstate, size);
    }

    // Reject usage like this.
    assert(size > 0);
    for (Py_ssize_t i = 0; i < size; i++) {
        PyObject *value = pairs[i * 2 + 1];

        if (value != NULL) {
            PyObject *key = pairs[i * 2];
            CHECK_OBJECT(key);
            CHECK_OBJECT(value);

            DICT_SET_ITEM_INFALLIBLE(tstate, result, key, value);
        }
    }

    return result;
}

PyObject *MAKE_DICT_UNICODE_X(PyThreadState *tstate, PyObject **pairs, Py_ssize_t size) {
    return _MAKE_DICT_X(tstate, pairs, size, true);
}

PyObject *MAKE_DICT_CSTR_X(PyThreadState *tstate, char const **keys, PyObject **values, Py_ssize_t size) {
    PyObject *result = MAKE_DICT_PRESIZED_UNICODE(tstate, size);

    // Reject usage like this.
    assert(size > 0);
    for (Py_ssize_t i = 0; i < size; i++) {
        PyObject *value = values[i];

        if (value != NULL) {
            CHECK_OBJECT(value);

            bool res = DICT_SET_ITEM_STRING(tstate, result, keys[i], value);

            if (unlikely(res == false)) {
                Py_DECREF(result);
                return NULL;
            }
        }
    }

    return result;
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
