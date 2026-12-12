//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_ALLOCATOR_H__
#define __NUITKA_ALLOCATOR_H__

/* This file is included from another C file, help IDEs to still parse it on its own. */
#ifdef __IDE_ONLY__
#include "nuitka/cpython_api_compat.h"

#include "internal/pycore_dict.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp.h"
#include "internal/pycore_object.h"
#include "internal/pycore_pystate.h"
#include "internal/pycore_runtime.h"

#if defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3d0
#include "internal/pycore_object_alloc.h"
#endif

#include "nuitka/defines.h"
#include "nuitka/gc_runtime.h"
#endif

// For pre-3.13, lets allow ourselves to use them as well, these do play
// nice with no-GIL Python.
#if PYTHON_VERSION < 0x3d0
#define FT_ATOMIC_LOAD_PTR(value) value
#define FT_ATOMIC_STORE_PTR(value, new_value) value = new_value
#define FT_ATOMIC_LOAD_SSIZE(value) value
#define FT_ATOMIC_LOAD_SSIZE_ACQUIRE(value) value
#define FT_ATOMIC_LOAD_SSIZE_RELAXED(value) value
#define FT_ATOMIC_LOAD_PTR_ACQUIRE(value) value
#define FT_ATOMIC_LOAD_UINTPTR_ACQUIRE(value) value
#define FT_ATOMIC_LOAD_PTR_RELAXED(value) value
#define FT_ATOMIC_LOAD_UINT8(value) value
#define FT_ATOMIC_STORE_UINT8(value, new_value) value = new_value
#define FT_ATOMIC_LOAD_UINT8_RELAXED(value) value
#define FT_ATOMIC_LOAD_UINT16_RELAXED(value) value
#define FT_ATOMIC_LOAD_UINT32_RELAXED(value) value
#define FT_ATOMIC_LOAD_ULONG_RELAXED(value) value
#define FT_ATOMIC_STORE_PTR_RELAXED(value, new_value) value = new_value
#define FT_ATOMIC_STORE_PTR_RELEASE(value, new_value) value = new_value
#define FT_ATOMIC_STORE_UINTPTR_RELEASE(value, new_value) value = new_value
#define FT_ATOMIC_STORE_SSIZE_RELAXED(value, new_value) value = new_value
#define FT_ATOMIC_STORE_UINT8_RELAXED(value, new_value) value = new_value
#define FT_ATOMIC_STORE_UINT16_RELAXED(value, new_value) value = new_value
#define FT_ATOMIC_STORE_UINT32_RELAXED(value, new_value) value = new_value

#define Py_BEGIN_CRITICAL_SECTION(mut) {
#define Py_BEGIN_CRITICAL_SECTION2(m1, m2) {
#define Py_BEGIN_CRITICAL_SECTION_MUT(mut) {
#define Py_BEGIN_CRITICAL_SECTION2_MUT(m1, m2) {
#define Py_END_CRITICAL_SECTION() }

#define Py_BEGIN_CRITICAL_SECTION_SEQUENCE_FAST(original) {
#define Py_END_CRITICAL_SECTION_SEQUENCE_FAST() }
#define _Py_CRITICAL_SECTION_ASSERT_MUTEX_LOCKED(mutex)
#define _Py_CRITICAL_SECTION_ASSERT_OBJECT_LOCKED(op)

#endif

// '_PyObject_IsUniquelyReferenced' was only added in Python 3.13.4.
#if PYTHON_VERSION < 0x3d4
static inline int Nuitka_PyObject_IsUniquelyReferenced(PyObject *ob) {
#if !defined(Py_GIL_DISABLED)
    return Py_REFCNT(ob) == 1;
#else
    return _Py_IsOwnedByCurrentThread(ob) && _Py_atomic_load_uint32_relaxed(&ob->ob_ref_local) == 1 &&
           _Py_atomic_load_ssize_relaxed(&ob->ob_ref_shared) == 0;
#endif
}
#define _PyObject_IsUniquelyReferenced(ob) Nuitka_PyObject_IsUniquelyReferenced(ob)
#endif

// CPython 3.14 changed _gc_runtime_state layout and young-generation accounting
// across point releases (3.14.0, 3.14.1, and 3.14.5), so module mode dispatches
// on the runtime patch version.
#if _NUITKA_MODULE_MODE && PYTHON_VERSION >= 0x3e0 && PYTHON_VERSION < 0x3f0 && !defined(Py_GIL_DISABLED)
typedef struct {
    PyObject *trash_delete_later;
    int trash_delete_nesting;
    int enabled;
    int debug;
    struct gc_generation young;
    struct gc_generation old[2];
    struct gc_generation permanent_generation;
    struct gc_generation_stats generation_stats[NUM_GENERATIONS];
    int collecting;
    PyObject *garbage;
    PyObject *callbacks;
    Py_ssize_t heap_size;
    Py_ssize_t work_to_do;
    int visited_space;
    int phase;
} Nuitka_GCStateIncremental;

typedef struct {
    PyObject *trash_delete_later;
    int trash_delete_nesting;
    int enabled;
    int debug;
    struct gc_generation generations[NUM_GENERATIONS];
    struct gc_generation permanent_generation;
    struct gc_generation_stats generation_stats[NUM_GENERATIONS];
    int collecting;
    PyObject *garbage;
    PyObject *callbacks;
    Py_ssize_t heap_size;
    Py_ssize_t dummy1;
    int dummy2;
    int dummy3;
    Py_ssize_t long_lived_total;
    Py_ssize_t long_lived_pending;
    PyGC_Head *generation0;
} Nuitka_GCStateGenerational;

static inline Nuitka_GCStateIncremental *Nuitka_GC_GetIncrementalState(struct _gc_runtime_state *gcstate) {
    return (Nuitka_GCStateIncremental *)gcstate;
}

static inline Nuitka_GCStateGenerational *Nuitka_GC_GetGenerationalState(struct _gc_runtime_state *gcstate) {
    return (Nuitka_GCStateGenerational *)gcstate;
}

static inline PyGC_Head *Nuitka_GCHead_NEXT(PyGC_Head *gc) {
    if (Nuitka_GC_UsesGeneration0List()) {
        return (PyGC_Head *)gc->_gc_next;
    } else {
        uintptr_t next = gc->_gc_next & _PyGC_PREV_MASK;
        return (PyGC_Head *)next;
    }
}

static inline void Nuitka_GCHead_SET_NEXT(PyGC_Head *gc, PyGC_Head *next) {
    if (Nuitka_GC_UsesGeneration0List()) {
        gc->_gc_next = (uintptr_t)next;
    } else {
        uintptr_t unext = (uintptr_t)next;
        assert((unext & ~_PyGC_PREV_MASK) == 0);
        gc->_gc_next = (gc->_gc_next & ~_PyGC_PREV_MASK) | unext;
    }
}

#define _PyGCHead_NEXT Nuitka_GCHead_NEXT
#define _PyGCHead_SET_NEXT Nuitka_GCHead_SET_NEXT

static inline bool Nuitka_GC_TrackOwnsAccounting(void) {
    static int owns_accounting = -1;

    if (owns_accounting == -1) {
        int runtime_version = Nuitka_GetRuntimeVersion();
        owns_accounting = runtime_version >= 0x3e1 && runtime_version < 0x3e5;
    }

    return owns_accounting != 0;
}

#undef Nuitka_GC_Track
static inline void Nuitka_GC_Track(void *raw_op) {
    PyObject *op = (PyObject *)raw_op;
    PyGC_Head *gc = _Py_AS_GC(op);
    struct _gc_runtime_state *gcstate = &_PyInterpreterState_GET()->gc;

    if (Nuitka_GC_UsesGeneration0List()) {
        Nuitka_GCStateGenerational *gcstate_generational = Nuitka_GC_GetGenerationalState(gcstate);
        PyGC_Head *generation0 = gcstate_generational->generation0;
        PyGC_Head *last = (PyGC_Head *)(generation0->_gc_prev);

        _PyGCHead_SET_NEXT(last, gc);
        _PyGCHead_SET_PREV(gc, last);
        _PyGCHead_SET_NEXT(gc, generation0);
        generation0->_gc_prev = (uintptr_t)gc;

        gcstate_generational->heap_size++;
    } else {
        Nuitka_GCStateIncremental *gcstate_incremental = Nuitka_GC_GetIncrementalState(gcstate);
        PyGC_Head *generation0 = &gcstate_incremental->young.head;
        PyGC_Head *last = (PyGC_Head *)(generation0->_gc_prev);

        _PyGCHead_SET_NEXT(last, gc);
        _PyGCHead_SET_PREV(gc, last);

        {
            uintptr_t not_visited = 1 ^ gcstate_incremental->visited_space;
            gc->_gc_next = ((uintptr_t)generation0) | not_visited;
        }

        generation0->_gc_prev = (uintptr_t)gc;

        if (Nuitka_GC_TrackOwnsAccounting()) {
            gcstate_incremental->young.count++;
            gcstate_incremental->heap_size++;

            if (gcstate_incremental->young.count > gcstate_incremental->young.threshold) {
                if (gcstate_incremental->enabled && gcstate_incremental->young.threshold &&
                    !_Py_atomic_load_int_relaxed(&gcstate_incremental->collecting) &&
                    !_PyErr_Occurred(_PyThreadState_GET())) {
                    Nuitka_Py_ScheduleGC(_PyThreadState_GET());
                }
            }
        }
    }
}

// TODO: Does this code have to be in the header really? spell-checker: ignore gcstate
#undef Nuitka_GC_UnTrack
static inline void Nuitka_GC_UnTrack(void *raw_op) {
    PyObject *op = (PyObject *)raw_op;
    PyGC_Head *gc = _Py_AS_GC(op);
    PyGC_Head *prev = _PyGCHead_PREV(gc);
    PyGC_Head *next = _PyGCHead_NEXT(gc);

    _PyGCHead_SET_NEXT(prev, next);
    _PyGCHead_SET_PREV(next, prev);
    gc->_gc_next = 0;
    gc->_gc_prev &= _PyGC_PREV_MASK_FINALIZED;

    if (Nuitka_GC_UsesGeneration0List()) {
        struct _gc_runtime_state *gcstate = &_PyInterpreterState_GET()->gc;
        gcstate->heap_size--;
    } else if (Nuitka_GC_TrackOwnsAccounting()) {
        Nuitka_GCStateIncremental *gcstate_incremental = Nuitka_GC_GetIncrementalState(&_PyInterpreterState_GET()->gc);

        if (gcstate_incremental->young.count > 0) {
            gcstate_incremental->young.count--;
        }

        gcstate_incremental->heap_size--;
    }
}

#undef _PyObject_GC_TRACK
#undef _PyObject_GC_UNTRACK
#elif (PYTHON_VERSION >= 0x3e0 && !defined(Py_GIL_DISABLED)) && (PYTHON_VERSION < 0x3e5)

static inline bool Nuitka_GC_TrackOwnsAccounting(void) {
#if _NUITKA_MODULE_MODE
    static int owns_accounting = -1;

    if (owns_accounting == -1) {
        owns_accounting = Nuitka_GetRuntimeVersion() >= 0x3e1;
    }

    return owns_accounting != 0;
#else
    return PYTHON_VERSION >= 0x3e1;
#endif
}

#undef Nuitka_GC_Track
static inline void Nuitka_GC_Track(void *raw_op) {
    PyObject *op = (PyObject *)raw_op;
    PyGC_Head *gc = _Py_AS_GC(op);

    struct _gc_runtime_state *gcstate = &_PyInterpreterState_GET()->gc;
    PyGC_Head *generation0 = &gcstate->young.head;
    PyGC_Head *last = (PyGC_Head *)(generation0->_gc_prev);
    _PyGCHead_SET_NEXT(last, gc);
    _PyGCHead_SET_PREV(gc, last);
    {
        uintptr_t not_visited = 1 ^ gcstate->visited_space;
        gc->_gc_next = ((uintptr_t)generation0) | not_visited;
    }
    generation0->_gc_prev = (uintptr_t)gc;

    if (Nuitka_GC_TrackOwnsAccounting()) {
        gcstate->young.count++;
        gcstate->heap_size++;

        if (gcstate->young.count > gcstate->young.threshold) {
            if (gcstate->enabled && gcstate->young.threshold && !_Py_atomic_load_int_relaxed(&gcstate->collecting) &&
                !_PyErr_Occurred(_PyThreadState_GET())) {
                Nuitka_Py_ScheduleGC(_PyThreadState_GET());
            }
        }
    }
}

// TODO: Does this code have to be in the header really? spell-checker: ignore gcstate
#undef Nuitka_GC_UnTrack
static inline void Nuitka_GC_UnTrack(void *raw_op) {
    PyObject *op = (PyObject *)raw_op;
    PyGC_Head *gc = _Py_AS_GC(op);
    PyGC_Head *prev = _PyGCHead_PREV(gc);
    PyGC_Head *next = _PyGCHead_NEXT(gc);
    _PyGCHead_SET_NEXT(prev, next);
    _PyGCHead_SET_PREV(next, prev);
    gc->_gc_next = 0;
    gc->_gc_prev &= _PyGC_PREV_MASK_FINALIZED;
}

#undef _PyObject_GC_TRACK
#undef _PyObject_GC_UNTRACK
// Before Python 3.8, symbols referenced by _PyObject_GC_TRACK were not exported
// from the Windows Python DLL, and CPython 3.7.0 / 3.7.3->3.7.4 changed ABI on
// Linux as well, requiring the exported C-API functions instead.
#elif (defined(_WIN32) || defined(__MSYS__) || defined(__CYGWIN__)) && PYTHON_VERSION < 0x380
#define Nuitka_GC_Track PyObject_GC_Track
#define Nuitka_GC_UnTrack PyObject_GC_UnTrack
#undef _PyObject_GC_TRACK
#undef _PyObject_GC_UNTRACK
#elif PYTHON_VERSION == 0x370
#define Nuitka_GC_Track PyObject_GC_Track
#define Nuitka_GC_UnTrack PyObject_GC_UnTrack
#undef _PyObject_GC_TRACK
#undef _PyObject_GC_UNTRACK
#elif _NUITKA_MODULE_MODE && PYTHON_VERSION >= 0x370 && PYTHON_VERSION < 0x380
#define Nuitka_GC_Track PyObject_GC_Track
#define Nuitka_GC_UnTrack PyObject_GC_UnTrack
#undef _PyObject_GC_TRACK
#undef _PyObject_GC_UNTRACK
#undef PyThreadState_GET
#define PyThreadState_GET PyThreadState_Get
#else
#define Nuitka_GC_Track _PyObject_GC_TRACK
#define Nuitka_GC_UnTrack _PyObject_GC_UNTRACK
#endif

#if PYTHON_VERSION >= 0x3e0 && PYTHON_VERSION < 0x3f0 && !defined(Py_GIL_DISABLED) &&                                  \
    (_NUITKA_MODULE_MODE || PYTHON_VERSION < 0x3e5)
// CPython 3.14 gives '_PyObject_GC_TRACK' and '_PyObject_GC_UNTRACK' file and
// line arguments unless NDEBUG is defined, so headers that still call them
// must reach the Nuitka replacements instead of the inline functions.
#define _PyObject_GC_TRACK(op) Nuitka_GC_Track(_PyObject_CAST(op))
#define _PyObject_GC_UNTRACK(op) Nuitka_GC_UnTrack(_PyObject_CAST(op))
#endif

// Python2.6 does not provide "_PyObject_GC_IS_TRACKED" or
// "_PyObject_GC_MAY_BE_TRACKED" yet, but we want to use it.
#if PYTHON_VERSION < 0x270 && !defined(_PyObject_GC_IS_TRACKED)
NUITKA_MAY_BE_UNUSED static inline int Nuitka_PyObject_GC_IsTracked(PyObject *obj) {
    return PyObject_IS_GC(obj) && ((_Py_AS_GC(obj))->gc.gc_refs != _PyGC_REFS_UNTRACKED);
}

#define _PyObject_GC_IS_TRACKED(obj) Nuitka_PyObject_GC_IsTracked((PyObject *)(obj))
#endif

#if PYTHON_VERSION < 0x270 && !defined(_PyObject_GC_MAY_BE_TRACKED)
#define _PyObject_GC_MAY_BE_TRACKED(obj)                                                                               \
    (PyObject_IS_GC(obj) && (!PyTuple_CheckExact(obj) || _PyObject_GC_IS_TRACKED(obj)))
#endif

// The full API is available for Python 3.5 only
#if PYTHON_VERSION >= 0x350 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_ALLOCATORS)
extern void *(*python_obj_malloc)(void *ctx, size_t size);
extern void *(*python_obj_realloc)(void *ctx, void *ptr, size_t new_size);
extern void (*python_obj_free)(void *ctx, void *ptr);
extern void *(*python_mem_malloc)(void *ctx, size_t size);
extern void *(*python_mem_calloc)(void *ctx, size_t nelem, size_t elsize);
#ifndef Py_GIL_DISABLED
extern void *(*python_mem_realloc)(void *ctx, void *ptr, size_t new_size);
#endif
extern void (*python_mem_free)(void *ctx, void *ptr);

extern void initNuitkaAllocators(void);

// The default allocators do not use a context; hook allocators are routed
// through CPython's public allocator API instead.
NUITKA_MAY_BE_UNUSED static void *NuitkaObject_Malloc(size_t size) {
    assert(python_obj_malloc != NULL);
    return python_obj_malloc(NULL, size);
}

NUITKA_MAY_BE_UNUSED static void *NuitkaObject_Realloc(void *ptr, size_t new_size) {
    assert(python_obj_realloc != NULL);
    return python_obj_realloc(NULL, ptr, new_size);
}

NUITKA_MAY_BE_UNUSED static void NuitkaObject_Free(void *ptr) {
    assert(python_obj_free != NULL);
    python_obj_free(NULL, ptr);
}

NUITKA_MAY_BE_UNUSED static void *NuitkaMem_Malloc(size_t size) {
    assert(python_mem_malloc != NULL);
    return python_mem_malloc(NULL, size);
}

NUITKA_MAY_BE_UNUSED static void *NuitkaMem_Calloc(size_t nelem, size_t elsize) {
    assert(python_mem_calloc != NULL);
    return python_mem_calloc(NULL, nelem, elsize);
}

#ifndef Py_GIL_DISABLED
NUITKA_MAY_BE_UNUSED static void *NuitkaMem_Realloc(void *ptr, size_t new_size) {
    assert(python_mem_realloc != NULL);
    return python_mem_realloc(NULL, ptr, new_size);
}
#endif

NUITKA_MAY_BE_UNUSED static void NuitkaMem_Free(void *ptr) {
    assert(python_mem_free != NULL);
    python_mem_free(NULL, ptr);
}

#else
#if defined(_WIN32)
// On Windows, mixing different runtime DLLs can cause issues at
// release, so we need to go through the API to get the proper
// DLL runtime.
#define NuitkaObject_Malloc(size) PyObject_Malloc(size)
#define NuitkaObject_Realloc(ptr, new_size) PyObject_Realloc(ptr, new_size)
#define NuitkaObject_Free(ptr) PyObject_Free(ptr)
#define NuitkaMem_Malloc(size) PyMem_Malloc(size)
#ifndef Py_GIL_DISABLED
#define NuitkaMem_Realloc(ptr, new_size) PyMem_Realloc(ptr, new_size)
#endif
#define NuitkaMem_Free(ptr) PyMem_Free(ptr)
#else
#define NuitkaObject_Malloc(size) PyObject_MALLOC(size)
#define NuitkaObject_Realloc(ptr, new_size) PyObject_REALLOC(ptr, new_size)
#define NuitkaObject_Free(ptr) PyObject_FREE(ptr)
#define NuitkaMem_Malloc(size) PyMem_MALLOC(size)
#ifndef Py_GIL_DISABLED
#define NuitkaMem_Realloc(ptr, new_size) PyMem_REALLOC(ptr, new_size)
#endif
#define NuitkaMem_Free(ptr) PyMem_FREE(ptr)
#endif

#if PYTHON_VERSION >= 0x350
#define NuitkaMem_Calloc(nelem, elsize) PyMem_Calloc(nelem, elsize)
#else
// PyMem_Calloc was only added in Python 3.5.
NUITKA_MAY_BE_UNUSED static void *NuitkaMem_Calloc(size_t nelem, size_t elsize) {
    if (elsize != 0 && unlikely(nelem > ((size_t)-1) / elsize)) {
        return NULL;
    }

    size_t total_size = nelem * elsize;
    void *result = NuitkaMem_Malloc(total_size);

    if (likely(result != NULL) && total_size > 0) {
        memset(result, 0, total_size);
    }

    return result;
}
#endif
#endif

#ifdef Py_REF_DEBUG
static inline void Nuitka_Py_IncRefTotal(PyThreadState *tstate) {
#if PYTHON_VERSION < 0x3c0
    _Py_RefTotal++;
#elif _NUITKA_MODULE_MODE && PYTHON_VERSION >= 0x3e0 && PYTHON_VERSION < 0x3f0
    _Py_IncRefTotal(tstate);
#else
    // Refcounts are now in the interpreter state, spell-checker: ignore reftotal
    tstate->interp->object_state.reftotal++;
#endif
}

static inline void Nuitka_Py_DecRefTotal(PyThreadState *tstate) {
#if PYTHON_VERSION < 0x3c0
    _Py_RefTotal--;
#elif _NUITKA_MODULE_MODE && PYTHON_VERSION >= 0x3e0 && PYTHON_VERSION < 0x3f0
    _Py_DecRefTotal(tstate);
#else
    // Refcounts are now in the interpreter state, spell-checker: ignore reftotal
    tstate->interp->object_state.reftotal--;
#endif
}
#else
#define Nuitka_Py_IncRefTotal(tstate)
#define Nuitka_Py_DecRefTotal(tstate)
#endif

#if PYTHON_VERSION >= 0x380 && PYTHON_VERSION < 0x3c0
// Need to make Py_DECREF a macro again that doesn't call an API
static inline void _Nuitka_Py_DECREF(PyObject *ob) {
    assert(ob != NULL && ob->ob_refcnt >= 0);

    // Non-limited C API and limited C API for Python 3.9 and older access
    // directly PyObject.ob_refcnt.
    Nuitka_Py_DecRefTotal(_PyThreadState_GET());
    if (--ob->ob_refcnt == 0) {
        destructor dealloc = Py_TYPE(ob)->tp_dealloc;
#ifdef Py_TRACE_REFS
        _Py_ForgetReference(ob);
#endif
        (*dealloc)(ob);
    }
}

#undef Py_DECREF
#define Py_DECREF(ob) _Nuitka_Py_DECREF((PyObject *)(ob))

// Need to make Py_XDECREF a macro again that doesn't call an API
static inline void _Nuitka_Py_XDECREF(PyObject *ob) {
    if (ob != NULL) {
        assert(ob->ob_refcnt >= 0);

        // Non-limited C API and limited C API for Python 3.9 and older access
        // directly PyObject.ob_refcnt.
        Nuitka_Py_DecRefTotal(_PyThreadState_GET());
        if (--ob->ob_refcnt == 0) {
            destructor dealloc = Py_TYPE(ob)->tp_dealloc;
#ifdef Py_TRACE_REFS
            _Py_ForgetReference(ob);
#endif
            (*dealloc)(ob);
        }
    }
}

#undef Py_XDECREF
#define Py_XDECREF(ob) _Nuitka_Py_XDECREF((PyObject *)(ob))

// Make Py_CLEAR use our Py_DECREF override.
#undef Py_CLEAR
#define Py_CLEAR(op)                                                                                                   \
    do {                                                                                                               \
        PyObject *_py_tmp = (PyObject *)(op);                                                                          \
        if (_py_tmp != NULL) {                                                                                         \
            (op) = NULL;                                                                                               \
            Py_DECREF(_py_tmp);                                                                                        \
        }                                                                                                              \
    } while (0)

#elif PYTHON_VERSION >= 0x3c0 && defined(_WIN32) && !defined(Py_DEBUG) && !defined(Py_TRACE_REFS) &&                   \
    !defined(Py_GIL_DISABLED) && !defined(_NUITKA_EXPERIMENTAL_DISABLE_PY_DECREF_OVERRIDE)

#undef Py_DECREF
#define Py_DECREF(arg)                                                                                                 \
    do {                                                                                                               \
        PyObject *op = _PyObject_CAST(arg);                                                                            \
        if (_Py_IsImmortal(op)) {                                                                                      \
            break;                                                                                                     \
        }                                                                                                              \
        _Py_DECREF_STAT_INC();                                                                                         \
        if (--op->ob_refcnt == 0) {                                                                                    \
            destructor dealloc = Py_TYPE(op)->tp_dealloc;                                                              \
            (*dealloc)(op);                                                                                            \
        }                                                                                                              \
    } while (0)

#undef Py_XDECREF
#define Py_XDECREF(arg)                                                                                                \
    do {                                                                                                               \
        PyObject *xop = _PyObject_CAST(arg);                                                                           \
        if (xop != NULL) {                                                                                             \
            Py_DECREF(xop);                                                                                            \
        }                                                                                                              \
    } while (0)

#undef Py_IS_TYPE
#define Py_IS_TYPE(ob, type) (_PyObject_CAST(ob)->ob_type == (type))

#undef _Py_DECREF_SPECIALIZED
#define _Py_DECREF_SPECIALIZED(arg, dealloc)                                                                           \
    do {                                                                                                               \
        PyObject *op = _PyObject_CAST(arg);                                                                            \
        if (_Py_IsImmortal(op)) {                                                                                      \
            break;                                                                                                     \
        }                                                                                                              \
        _Py_DECREF_STAT_INC();                                                                                         \
        if (--op->ob_refcnt == 0) {                                                                                    \
            destructor d = (destructor)(dealloc);                                                                      \
            d(op);                                                                                                     \
        }                                                                                                              \
    } while (0)
#endif

// Note: The value should be used >= for checking immortality.
#if PYTHON_VERSION < 0x3e0
#define _Py_IMMORTAL_INITIAL_REFCNT _Py_IMMORTAL_REFCNT
#endif

// For Python3.12, avoid reference management if value is known to be immortal.
#if PYTHON_VERSION < 0x3c0
#define Py_INCREF_IMMORTAL(value) Py_INCREF(value)
#define Py_DECREF_IMMORTAL(value) Py_DECREF(value)
#elif defined(_NUITKA_DEBUG_DEBUG_IMMORTAL)
// We strive for Nuitka to never harm these, the assertion is going to fail with
// third party extension modules.
#define Py_INCREF_IMMORTAL(value) assert(_Py_IsImmortal(value))
#define Py_DECREF_IMMORTAL(value) assert(_Py_IsImmortal(value))
#else
#define Py_INCREF_IMMORTAL(value)
#define Py_DECREF_IMMORTAL(value)
#endif

NUITKA_MAY_BE_UNUSED static inline PyObject *_Py_NewRef_Immortal(PyObject *value) {
    Py_INCREF_IMMORTAL(value);
    return value;
}
#define Py_NewRef_IMMORTAL(value) _Py_NewRef_Immortal((PyObject *)(value))

// Macro introduced with Python3.9 or higher, make it generally available.
#ifndef Py_SET_TYPE
static inline void _Py_SET_TYPE(PyObject *ob, PyTypeObject *type) { ob->ob_type = type; }
#define Py_SET_TYPE(ob, type) _Py_SET_TYPE((PyObject *)(ob), type)
#endif

// After Python 3.9 this was moved into the DLL potentially, making
// it expensive to call.
#if PYTHON_VERSION >= 0x390
static inline void Nuitka_Py_NewReferenceNoTotal(PyObject *op) {
    Py_SET_REFCNT(op, 1);

#if PYTHON_VERSION >= 0x3e0 && defined(Py_REF_DEBUG)
    _PyReftracerTrack(op, PyRefTracer_CREATE);
#endif
}
static inline void Nuitka_Py_NewReference(PyObject *op) {
    Nuitka_Py_IncRefTotal(_PyThreadState_GET());
#if !defined(Py_GIL_DISABLED)

#if PYTHON_VERSION < 0x3e0
    op->ob_refcnt = 1;
#else
#if SIZEOF_VOID_P > 4
    op->ob_refcnt_full = 1;
    assert(op->ob_refcnt == 1);
    assert(op->ob_flags == 0);
#else
    op->ob_refcnt = 1;
#endif
#endif
#else
    op->ob_tid = _Py_ThreadId();
#if PYTHON_VERSION >= 0x3e0
    op->ob_flags = 0;
#else
    op->_padding = 0;
#endif
    op->ob_mutex = (PyMutex){0};
    op->ob_gc_bits = 0;
    op->ob_ref_local = 1;
    op->ob_ref_shared = 0;
#endif

    Nuitka_Py_NewReferenceNoTotal(op);
}
#else
#define Nuitka_Py_NewReferenceNoTotal(op) _Py_NewReferenceNoTotal(op)
#define Nuitka_Py_NewReference(op) _Py_NewReference(op)
#endif

static inline int Nuitka_PyType_HasFeature(PyTypeObject *type, unsigned long feature) {
    return ((type->tp_flags & feature) != 0);
}

#if PYTHON_VERSION >= 0x3b0 && PYTHON_VERSION < 0x3d0

static inline Py_ssize_t Nuitka_shared_keys_usable_size(PyDictKeysObject *keys) {
    return keys->dk_nentries + keys->dk_usable;
}

// Initialize managed dict inline values for Python 3.11/3.12.
// This follows CPython's init_inline_values() from Objects/dictobject.c.
static inline int Nuitka_PyObject_InitInlineValuesLegacy(PyObject *obj, PyTypeObject *tp) {
    if (tp->tp_dictoffset == 0) {
        return 0;
    }

    if (!Nuitka_PyType_HasFeature(tp, Py_TPFLAGS_MANAGED_DICT)) {
        return 0;
    }

    // GCC 11+ can still emit a false-positive "-Warray-bounds" for the
    // PyHeapTypeObject cast after the heap type check above.
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Warray-bounds"
#endif
    PyDictKeysObject *keys = ((PyHeapTypeObject *)tp)->ht_cached_keys;
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic pop
#endif
    assert(keys != NULL);

    if (keys->dk_usable > 1) {
        keys->dk_usable--;
    }

    Py_ssize_t size = Nuitka_shared_keys_usable_size(keys);
    assert(size > 0);

    Py_ssize_t values_size = sizeof(PyObject *) * size;

    size_t prefix_size = _Py_SIZE_ROUND_UP(size + 2, sizeof(PyObject *));
    size_t n = prefix_size + values_size;
    uint8_t *mem = (uint8_t *)NuitkaMem_Malloc(n);
    if (mem == NULL) {
        return -1;
    }

    assert(prefix_size % sizeof(PyObject *) == 0);
    mem[prefix_size - 1] = (uint8_t)prefix_size;

    PyDictValues *values = (PyDictValues *)(mem + prefix_size);

    for (Py_ssize_t i = 0; i < size; i++) {
        values->values[i] = NULL;
    }

    // Initialize the insertion order counter.
    ((uint8_t *)values)[-2] = 0;

#if PYTHON_VERSION >= 0x3c0
    // Python 3.12+: tagged pointer through PyDictOrValues
    _PyDictOrValues_SetValues((PyDictOrValues *)_PyObject_DictOrValuesPointer(obj), values);
#else
    // Python 3.11: direct pointer
    *_PyObject_ValuesPointer(obj) = values;
#endif

    return 0;
}

#endif

#if PYTHON_VERSION >= 0x3d0

static inline bool Nuitka_PyType_HasInlineValues(PyTypeObject *tp) {
    // Inline values are stored via heap type cached keys.
    return Nuitka_PyType_HasFeature(tp, Py_TPFLAGS_HEAPTYPE) && Nuitka_PyType_HasFeature(tp, Py_TPFLAGS_INLINE_VALUES);
}

static inline size_t Nuitka_PyType_InlineValuesSize(PyTypeObject *tp) {
    if (!Nuitka_PyType_HasInlineValues(tp)) {
        return 0;
    }

    // GCC 11+ can still emit a false-positive "-Warray-bounds" for the
    // PyHeapTypeObject cast in '_PyInlineValuesSize' after the heap type
    // check above. CPython applies the same workaround elsewhere.
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Warray-bounds"
#endif
    size_t result = _PyInlineValuesSize(tp);
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic pop
#endif
    return result;
}

static inline void Nuitka_PyObject_InitInlineValues(PyObject *obj, PyTypeObject *tp) {
    if (!Nuitka_PyType_HasInlineValues(tp)) {
        return;
    }

    // GCC 11+ can still emit a false-positive "-Warray-bounds" for the
    // PyHeapTypeObject cast after the heap type check above. CPython applies
    // the same workaround elsewhere.
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Warray-bounds"
#endif
    PyDictKeysObject *keys = ((PyHeapTypeObject *)tp)->ht_cached_keys;
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic pop
#endif
    assert(keys != NULL);

#ifdef Py_GIL_DISABLED
    Py_ssize_t usable = _Py_atomic_load_ssize_relaxed(&keys->dk_usable);
    if (usable > 1) {
        LOCK_KEYS(keys);
        if (keys->dk_usable > 1) {
            _Py_atomic_store_ssize(&keys->dk_usable, keys->dk_usable - 1);
        }
        UNLOCK_KEYS(keys);
    }
#else
    if (keys->dk_usable > 1) {
        keys->dk_usable--;
    }
#endif

    size_t size = shared_keys_usable_size(keys);
    PyDictValues *values = _PyObject_InlineValues(obj);

    assert(size < 256);
    values->capacity = (uint8_t)size;
    values->size = 0;
    values->embedded = 1;
    values->valid = 1;
    for (size_t i = 0; i < size; i++) {
        values->values[i] = NULL;
    }

    _PyObject_ManagedDictPointer(obj)->dict = NULL;
}
#endif

#if PYTHON_VERSION >= 0x3b0

extern void Nuitka_PyObject_GC_Link(PyObject *op);

static PyObject *Nuitka_PyType_AllocNoTrackVar(PyTypeObject *type, Py_ssize_t nitems) {
    // There is always a sentinel now, therefore add one
    const size_t size = _PyObject_VAR_SIZE(type, nitems + 1);

    // TODO: This ought to be static for all our types, so remove it as a call.
    size_t pre_size = _PyType_PreHeaderSize(type);
    size_t inline_values_size = 0;

#if PYTHON_VERSION >= 0x3d0
    inline_values_size = Nuitka_PyType_InlineValuesSize(type);
#endif

#ifdef Py_GIL_DISABLED
    char *alloc = (char *)_PyObject_MallocWithType(type, size + pre_size + inline_values_size);
#else
    char *alloc = (char *)NuitkaObject_Malloc(size + pre_size + inline_values_size);
#endif
    assert(alloc);
    PyObject *obj = (PyObject *)(alloc + pre_size);

#ifdef Py_GIL_DISABLED
    if (pre_size) {
        ((PyObject **)alloc)[0] = NULL;
        ((PyObject **)alloc)[1] = NULL;

        Nuitka_PyObject_GC_Link(obj);
    }
#else
    assert(pre_size != 0);
    ((PyObject **)alloc)[0] = NULL;
    ((PyObject **)alloc)[1] = NULL;

    Nuitka_PyObject_GC_Link(obj);
#endif

    // We might be able to avoid this, but it's unclear what e.g. the sentinel
    // is supposed to be.
    memset(obj, 0, size);

    assert(type->tp_itemsize != 0);
#if PYTHON_VERSION >= 0x3e0
    _PyObject_InitVar((PyVarObject *)obj, type, nitems);
#else
    Py_SET_SIZE((PyVarObject *)obj, nitems);

    Py_SET_TYPE(obj, type);
    if (Nuitka_PyType_HasFeature(type, Py_TPFLAGS_HEAPTYPE)) {
        Py_INCREF(type);
    }
#endif

#if PYTHON_VERSION >= 0x3d0
    Nuitka_PyObject_InitInlineValues(obj, type);
#endif

#if PYTHON_VERSION < 0x3e0
    Nuitka_Py_NewReference(obj);
#endif

    return obj;
}

static PyObject *Nuitka_PyType_AllocNoTrack(PyTypeObject *type) {
    // TODO: This ought to be static for all our types, so remove it as a call.
    size_t pre_size = _PyType_PreHeaderSize(type);
    size_t size = _PyObject_SIZE(type);

#if PYTHON_VERSION >= 0x3d0
    size += Nuitka_PyType_InlineValuesSize(type);
#endif

#ifdef Py_GIL_DISABLED
    char *alloc = (char *)_PyObject_MallocWithType(type, size + pre_size);
#else
    char *alloc = (char *)NuitkaObject_Malloc(size + pre_size);
#endif
    assert(alloc);
    PyObject *obj = (PyObject *)(alloc + pre_size);

#ifdef Py_GIL_DISABLED
    if (pre_size) {
        ((PyObject **)alloc)[0] = NULL;
        ((PyObject **)alloc)[1] = NULL;

        Nuitka_PyObject_GC_Link(obj);
    }
#else
    assert(pre_size != 0);
    ((PyObject **)alloc)[0] = NULL;
    ((PyObject **)alloc)[1] = NULL;

    Nuitka_PyObject_GC_Link(obj);
#endif

#if PYTHON_VERSION >= 0x3e0
    _PyObject_Init(obj, type);
#else
    Py_SET_TYPE(obj, type);
    if (Nuitka_PyType_HasFeature(type, Py_TPFLAGS_HEAPTYPE)) {
        Py_INCREF(type);
    }
#endif
#if PYTHON_VERSION >= 0x3d0
    Nuitka_PyObject_InitInlineValues(obj, type);
#endif

#if PYTHON_VERSION < 0x3e0
    Nuitka_Py_NewReference(obj);
#endif

    return obj;
}
#endif

NUITKA_MAY_BE_UNUSED static void *Nuitka_GC_NewVar(PyTypeObject *type, Py_ssize_t nitems) {
    assert(nitems >= 0);

#if PYTHON_VERSION < 0x3b0
    size_t size = _PyObject_VAR_SIZE(type, nitems);
    PyVarObject *op = (PyVarObject *)_PyObject_GC_Malloc(size);
    assert(op != NULL);

    Py_SIZE(op) = nitems;
    Py_SET_TYPE(op, type);

#if PYTHON_VERSION >= 0x380
    // TODO: Might have two variants, or more sure this is also false for all of our types,
    // we are just wasting time for compiled times here.
    if (Nuitka_PyType_HasFeature(type, Py_TPFLAGS_HEAPTYPE)) {
        Py_INCREF(type);
    }
#endif

    Nuitka_Py_NewReference((PyObject *)op);

    return op;
#else
    // TODO: We ought to inline this probably too, no point as a separate function.
    PyObject *op = Nuitka_PyType_AllocNoTrackVar(type, nitems);
#endif
    assert(Py_SIZE(op) == nitems);
    return op;
}

NUITKA_MAY_BE_UNUSED static void *Nuitka_GC_New(PyTypeObject *type) {
#if PYTHON_VERSION < 0x3b0
    size_t size = _PyObject_SIZE(type);

    PyVarObject *op = (PyVarObject *)_PyObject_GC_Malloc(size);
    assert(op != NULL);

    Py_SET_TYPE(op, type);

#if PYTHON_VERSION >= 0x380
    // TODO: Might have two variants, or more sure this is also false for all of our types,
    // we are just wasting time for compiled times here.
    if (Nuitka_PyType_HasFeature(type, Py_TPFLAGS_HEAPTYPE)) {
        Py_INCREF(type);
    }
#endif

    Nuitka_Py_NewReference((PyObject *)op);
#else
    // TODO: We ought to inline this probably too, no point as a separate function.
    PyObject *op = Nuitka_PyType_AllocNoTrack(type);
#endif
    return op;
}

static inline bool Nuitka_GC_IS_TRACKED_X(PyObject *obj) { return obj == NULL || _PyObject_GC_IS_TRACKED(obj); }

// To allow us marking some of our own values as immortal.
#if PYTHON_VERSION >= 0x3c0
static inline void Py_SET_REFCNT_IMMORTAL(PyObject *obj) {
    assert(obj != NULL);

    // Normally done only with 3.13, but it makes sense to do this.
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Warray-bounds"
#endif
    if (_PyObject_IS_GC(obj) && _PyObject_GC_IS_TRACKED(obj)) {
        Nuitka_GC_UnTrack(obj);
    }
#if defined(__GNUC__) && __GNUC__ >= 11
#pragma GCC diagnostic pop
#endif

    // Check if already immortal to avoid degrading from static immortal to
    // plain immortal, which would e.g. change the "sys.getrefcount" value.
    if (_Py_IsImmortal(obj)) {
        return;
    }

#ifdef Py_GIL_DISABLED
    obj->ob_tid = _Py_UNOWNED_TID;
#if PYTHON_VERSION >= 0x3e0
    obj->ob_ref_local = _Py_IMMORTAL_REFCNT_LOCAL;
#else
    obj->ob_ref_local = _Py_IMMORTAL_INITIAL_REFCNT;
#endif
    obj->ob_ref_shared = 0;
#if PYTHON_VERSION >= 0x3e0
    _Py_atomic_or_uint8(&obj->ob_gc_bits, _PyGC_BITS_DEFERRED);
#endif

#else

#if (PYTHON_VERSION >= 0x3e0) && (SIZEOF_VOID_P > 4)
    obj->ob_flags = _Py_IMMORTAL_FLAGS;
    obj->ob_refcnt = _Py_IMMORTAL_INITIAL_REFCNT;
#else
    obj->ob_refcnt = _Py_IMMORTAL_INITIAL_REFCNT;
#endif

#endif
}
#else
#define Py_SET_REFCNT_IMMORTAL(object)
#endif

// Have these defines from newer Python for all Python versions available
#ifndef _Py_CAST
#define _Py_CAST(type, expr) ((type)(expr))
#endif

#ifndef _PyObject_CAST
#define _PyObject_CAST(op) _Py_CAST(PyObject *, (op))
#endif

#ifndef Py_SETREF
#ifdef _Py_TYPEOF
#define Py_SETREF(dst, src)                                                                                            \
    do {                                                                                                               \
        _Py_TYPEOF(dst) *_tmp_dst_ptr = &(dst);                                                                        \
        _Py_TYPEOF(dst) _tmp_old_dst = (*_tmp_dst_ptr);                                                                \
        *_tmp_dst_ptr = (src);                                                                                         \
        Py_DECREF(_tmp_old_dst);                                                                                       \
    } while (0)
#else
#define Py_SETREF(dst, src)                                                                                            \
    do {                                                                                                               \
        PyObject **_tmp_dst_ptr = _Py_CAST(PyObject **, &(dst));                                                       \
        PyObject *_tmp_old_dst = (*_tmp_dst_ptr);                                                                      \
        PyObject *_tmp_src = _PyObject_CAST(src);                                                                      \
        memcpy(_tmp_dst_ptr, &_tmp_src, sizeof(PyObject *));                                                           \
        Py_DECREF(_tmp_old_dst);                                                                                       \
    } while (0)
#endif
#endif

#ifndef Py_XSETREF
#ifdef _Py_TYPEOF
#define Py_XSETREF(dst, src)                                                                                           \
    do {                                                                                                               \
        _Py_TYPEOF(dst) *_tmp_dst_ptr = &(dst);                                                                        \
        _Py_TYPEOF(dst) _tmp_old_dst = (*_tmp_dst_ptr);                                                                \
        *_tmp_dst_ptr = (src);                                                                                         \
        Py_XDECREF(_tmp_old_dst);                                                                                      \
    } while (0)
#else
#define Py_XSETREF(dst, src)                                                                                           \
    do {                                                                                                               \
        PyObject **_tmp_dst_ptr = _Py_CAST(PyObject **, &(dst));                                                       \
        PyObject *_tmp_old_dst = (*_tmp_dst_ptr);                                                                      \
        PyObject *_tmp_src = _PyObject_CAST(src);                                                                      \
        memcpy(_tmp_dst_ptr, &_tmp_src, sizeof(PyObject *));                                                           \
        Py_XDECREF(_tmp_old_dst);                                                                                      \
    } while (0)
#endif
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
