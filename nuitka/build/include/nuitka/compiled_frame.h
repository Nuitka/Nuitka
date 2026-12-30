//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_COMPILED_FRAME_H__
#define __NUITKA_COMPILED_FRAME_H__

/* This file is included from another C file, help IDEs to still parse it on its own. */
#ifdef __IDE_ONLY__
#include "nuitka/allocator.h"
#include "nuitka/cpython_api_compat.h"

#include "internal/pycore_frame.h"
#include "internal/pycore_object.h"

#if PYTHON_VERSION >= 0x3e0
#include "internal/pycore_interpframe.h"
#endif

#include "nuitka/checkers.h"
#include "nuitka/defines.h"
#include "nuitka/exceptions.h"
#include "nuitka/helper/boolean.h"
#include "nuitka/helper/ints.h"
#endif

#include "nuitka/constants_blob_spec.h"

// Removed flag in 3.11, but we keep code compatible for now. We do not use old
// value, but 0 because it might get reused. TODO: Probably better to #ifdef
// usages of it away.
#if PYTHON_VERSION >= 0x3b0
#define CO_NOFREE 0
#endif

// With Python 3.11 or higher, a lightweight object needs to be put into thread
// state, rather than the full blown frame, that is more similar to current
// Nuitka frames.
#if PYTHON_VERSION < 0x3b0
typedef PyFrameObject Nuitka_ThreadStateFrameType;
#else
typedef _PyInterpreterFrame Nuitka_ThreadStateFrameType;
#endif

#if _DEBUG_FRAME
extern void PRINT_TOP_FRAME(char const *prefix);
extern void PRINT_PYTHON_FRAME(char const *prefix, PyFrameObject *frame);
extern void PRINT_COMPILED_FRAME(char const *prefix, struct Nuitka_FrameObject *frame);
extern void PRINT_INTERPRETER_FRAME(char const *prefix, Nuitka_ThreadStateFrameType *frame);
#else
#define PRINT_TOP_FRAME(prefix)
#define PRINT_PYTHON_FRAME(prefix, frame)
#define PRINT_COMPILED_FRAME(prefix, frame)
#define PRINT_INTERPRETER_FRAME(prefix, frame)
#endif

extern struct Nuitka_FrameObject *MAKE_MODULE_FRAME(PyCodeObject *code, PyObject *module);
extern struct Nuitka_FrameObject *MAKE_FUNCTION_FRAME(PyThreadState *tstate, PyCodeObject *code, PyObject *module,
                                                      Py_ssize_t locals_size, char const *type_description);
extern struct Nuitka_FrameObject *MAKE_CLASS_FRAME(PyThreadState *tstate, PyCodeObject *code, PyObject *module,
                                                   PyObject *f_locals, Py_ssize_t locals_size,
                                                   char const *type_description);
extern void Nuitka_Frame_AssignLocals(struct Nuitka_FrameObject *frame_object, PyObject *locals_value);
extern void Nuitka_Frame_ClearLocals(struct Nuitka_FrameObject *frame_object);
extern void Nuitka_Frame_AttachLocalsCopied(struct Nuitka_FrameObject *frame_object, char const *type_description);

// Format an UnboundLocalError for the local variable at the given index of the
// frame code object's variable names, and chain the exception as needed.
extern void Nuitka_Frame_FormatUnboundLocalError(PyThreadState *tstate,
                                                 struct Nuitka_ExceptionPreservationItem *exception_state,
                                                 struct Nuitka_ExceptionPreservationItem *keeper_exception_state,
                                                 struct Nuitka_FrameObject *frame_object, int variable_index);

// Format an UnboundLocalError for the given variable name, used by frame-less
// outline code, and chain the exception as needed.
extern void Nuitka_FormatUnboundLocalError(PyThreadState *tstate,
                                           struct Nuitka_ExceptionPreservationItem *exception_state,
                                           struct Nuitka_ExceptionPreservationItem *keeper_exception_state,
                                           PyObject *variable_name);

// Format a NameError for the free variable at the given index of the frame code
// object's free variables, and chain the exception as needed.
extern void Nuitka_Frame_FormatUnboundClosureError(PyThreadState *tstate,
                                                   struct Nuitka_ExceptionPreservationItem *exception_state,
                                                   struct Nuitka_ExceptionPreservationItem *keeper_exception_state,
                                                   struct Nuitka_FrameObject *frame_object, int variable_index);

#if PYTHON_VERSION < 0x300
#define MAKE_CODE_OBJECT(filename, line, flags, function_name, function_qualname, arg_names, free_vars, arg_count,     \
                         kw_only_count, pos_only_count)                                                                \
    makeCodeObject(filename, line, flags, function_name, arg_names, free_vars, arg_count)
extern PyCodeObject *makeCodeObject(PyObject *filename, int line, int flags, PyObject *function_name,
                                    PyObject *arg_names, PyObject *free_vars, int arg_count);
#elif PYTHON_VERSION < 0x380
#define MAKE_CODE_OBJECT(filename, line, flags, function_name, function_qualname, arg_names, free_vars, arg_count,     \
                         kw_only_count, pos_only_count)                                                                \
    makeCodeObject(filename, line, flags, function_name, arg_names, free_vars, arg_count, kw_only_count)
extern PyCodeObject *makeCodeObject(PyObject *filename, int line, int flags, PyObject *function_name,
                                    PyObject *arg_names, PyObject *free_vars, int arg_count, int kw_only_count);
#elif PYTHON_VERSION < 0x3b0
#define MAKE_CODE_OBJECT(filename, line, flags, function_name, function_qualname, arg_names, free_vars, arg_count,     \
                         kw_only_count, pos_only_count)                                                                \
    makeCodeObject(filename, line, flags, function_name, arg_names, free_vars, arg_count, kw_only_count, pos_only_count)
extern PyCodeObject *makeCodeObject(PyObject *filename, int line, int flags, PyObject *function_name,
                                    PyObject *arg_names, PyObject *free_vars, int arg_count, int kw_only_count,
                                    int pos_only_count);
#else
#define MAKE_CODE_OBJECT(filename, line, flags, function_name, function_qualname, arg_names, free_vars, arg_count,     \
                         kw_only_count, pos_only_count)                                                                \
    makeCodeObject(filename, line, flags, function_name, function_qualname, arg_names, free_vars, arg_count,           \
                   kw_only_count, pos_only_count)
extern PyCodeObject *makeCodeObject(PyObject *filename, int line, int flags, PyObject *function_name,
                                    PyObject *function_qualname, PyObject *arg_names, PyObject *free_vars,
                                    int arg_count, int kw_only_count, int pos_only_count);
#endif

NUITKA_MAY_BE_UNUSED static inline bool isFakeCodeObject(PyCodeObject *code) {
#if PYTHON_VERSION < 0x300
    return code->co_code == const_str_empty;
#elif PYTHON_VERSION < 0x3b0
    return code->co_code == const_bytes_empty;
#else
    // Starting for Python3.11, we just proper bytecode that raises
    // "RuntimeError" itself, so this function is only used to
    // optimize checks away.
    return false;
#endif
}

// Prepare code object for use, patching up its filename.
extern PyCodeObject *USE_CODE_OBJECT(PyThreadState *tstate, PyObject *code_object, PyObject *module_filename_obj);

// Prepare bytecode code object for use, patching up its filename and first line number.
extern PyCodeObject *USE_CODE_OBJECT_WITH_LINE(PyObject *code_object, PyObject *module_filename_obj, int first_lineno);

extern PyTypeObject Nuitka_Frame_Type;

static inline bool Nuitka_Frame_CheckExact(PyObject *obj) {
    CHECK_OBJECT(obj);
    return Py_TYPE(obj) == &Nuitka_Frame_Type;
}

static inline bool Nuitka_Frame_Check(PyObject *obj) {
    assert(obj);

    if (!_PyObject_GC_IS_TRACKED(obj)) {
        return false;
    }

    CHECK_OBJECT(obj);

    if (Nuitka_Frame_CheckExact(obj)) {
        return true;
    }

    return strcmp(Py_TYPE(obj)->tp_name, "compiled_frame") == 0;
}

struct Nuitka_FrameObject;

struct Nuitka_FrameCacheHandle {
    struct Nuitka_FrameObject *frame;
    uint8_t in_use;
};

struct Nuitka_FrameObject {
    PyFrameObject m_frame;

#if PYTHON_VERSION >= 0x3b0
    PyObject *m_generator;
    PyFrameState m_frame_state;

    // In Python 3.11, the frame object is no longer variable size, and as such
    // we inherit the wrong kind of header, not PyVarObject, leading to f_back
    // on PyFrameObject and ob_size aliasing, which is not good, but we
    // want to expose the same binary interface, while still being variable size,
    // so what we do is to preserve the size in this field instead.
    Py_ssize_t m_ob_size;

#endif

    // Whether the locals storage is writable (the stack struct), or only a
    // snapshot copy made when an exception was raised. Kept before the
    // pointers, so that the pre-3.11 "m_locals_storage" below stays aligned.
    unsigned char m_locals_writable;

    char const *m_type_description;
    // Pointer to the current locals storage: stack context struct while alive,
    // or the frame's heap buffer after copy-with-INCREF detach.
    void *m_locals_ptr;
    // Static cache slot owning this frame while claimed or idle, NULL when the
    // frame is uncached.
    struct Nuitka_FrameCacheHandle *m_frame_cache;
#if PYTHON_VERSION >= 0x3b0
    _PyInterpreterFrame m_interpreter_frame;
#else
    // Storage for the locals struct; must be pointer aligned for the walkers.
    char m_locals_storage[1];
#endif
};

// TODO: We ought to start using the localsplus slots directly for storing Nuitka's
// compiled local variables in the future, rather than having a separate shift-based
// storage offset, which will make them automatically visible to CPython stack-walking.
#if PYTHON_VERSION >= 0x3b0
#define NUITKA_FRAME_LOCALS_STORAGE(frame)                                                                             \
    ((char *)&(frame)->m_interpreter_frame.localsplus[Nuitka_GetFrameCodeObject(frame)->co_nlocalsplus])
#else
#define NUITKA_FRAME_LOCALS_STORAGE(frame) ((frame)->m_locals_storage)
#endif

enum { NUITKA_TRACEBACK_ALWAYS = 0, NUITKA_TRACEBACK_SKIP_SAME_FRAME = 1, NUITKA_TRACEBACK_SKIP_RERAISE = 2 };

NUITKA_MAY_BE_UNUSED static void Nuitka_Frame_AddTraceback(struct Nuitka_ExceptionPreservationItem *exception_state,
                                                           struct Nuitka_FrameObject *frame, int lineno, int flags) {
    // Another thread can replace __traceback__ while we inspect it or allocate a frame entry.
    PyTracebackObject *previous = Nuitka_ExceptionState_GetTracebackRef(exception_state);
    if (previous != NULL && (((flags & NUITKA_TRACEBACK_SKIP_RERAISE) && lineno == 0) ||
                             ((flags & NUITKA_TRACEBACK_SKIP_SAME_FRAME) && previous->tb_frame == &frame->m_frame))) {
        Py_DECREF(previous);
        return;
    }

    PyTracebackObject *traceback = MAKE_TRACEBACK(frame, lineno);
    traceback->tb_next = previous;
    SET_EXCEPTION_STATE_TRACEBACK(exception_state, traceback);
}

NUITKA_MAY_BE_UNUSED static void
Nuitka_Frame_RestoreExceptionLine(struct Nuitka_FrameObject *frame,
                                  struct Nuitka_ExceptionPreservationItem *exception_state) {
    PyTracebackObject *traceback = Nuitka_ExceptionState_GetTracebackRef(exception_state);
    if (traceback != NULL) {
        if (traceback->tb_frame == &frame->m_frame) {
            frame->m_frame.f_lineno = traceback->tb_lineno;
        }
        Py_DECREF(traceback);
    }
}

inline static void CHECK_CODE_OBJECT(PyCodeObject *code_object) { CHECK_OBJECT(code_object); }

NUITKA_MAY_BE_UNUSED static inline bool isFrameUnusable(struct Nuitka_FrameObject *frame_object) {
    CHECK_OBJECT_X(frame_object);

    bool result = frame_object == NULL || Py_REFCNT(frame_object) > 1 ||
#if PYTHON_VERSION < 0x300
                  // Last used by another thread (TODO: Could just set it when reusing)
                  frame_object->m_frame.f_tstate != PyThreadState_GET() ||
#endif
                  frame_object->m_frame.f_back != NULL;

#if _DEBUG_REFRAME
    if (result && frame_object != NULL) {
        PRINT_COMPILED_FRAME("NOT REUSING FRAME:", frame_object);
    }
#endif

    return result;
}

#if _DEBUG_REFCOUNTS
extern int count_active_frame_cache_instances;
extern int count_allocated_frame_cache_instances;
extern int count_released_frame_cache_instances;
extern int count_hit_frame_cache_instances;
#endif

#if _DEBUG_FRAME
extern void dumpFrameStack(void);
#endif

#if PYTHON_VERSION >= 0x3b0
inline static PyCodeObject *Nuitka_InterpreterFrame_GetCodeObject(_PyInterpreterFrame *frame) {
#if PYTHON_VERSION < 0x3d0
    PyCodeObject *result = frame->f_code;
#elif PYTHON_VERSION < 0x3e0
    PyCodeObject *result = (PyCodeObject *)frame->f_executable;
#else
    assert(!PyStackRef_IsNull(frame->f_executable));
    PyCodeObject *result = (PyCodeObject *)PyStackRef_AsPyObjectBorrow(frame->f_executable);
    CHECK_CODE_OBJECT(result);
#endif
    assert(result == (PyCodeObject *)Py_None || PyCode_Check(result));
    return result;
}
#endif

inline static PyCodeObject *Nuitka_Frame_GetCodeObject(PyFrameObject *frame) {
#if PYTHON_VERSION >= 0x3b0
    assert(frame->f_frame);
    return Nuitka_InterpreterFrame_GetCodeObject(frame->f_frame);
#else
    return frame->f_code;
#endif
}

inline static void assertPythonFrameObject(PyFrameObject *frame_object) {
    // TODO: Need to do this manually, as this is making frame caching code
    // vulnerable to mistakes, but so far the compiled frame type is private.
    // assert(PyObject_IsInstance((PyObject *)frame_object, (PyObject *)&PyFrame_Type));
    CHECK_OBJECT(frame_object);

    CHECK_CODE_OBJECT(Nuitka_Frame_GetCodeObject(frame_object));
}

inline static void assertFrameObject(struct Nuitka_FrameObject *frame_object) {
    CHECK_OBJECT(frame_object);

    // TODO: Need to do this manually, as this is making frame caching code
    // vulnerable to mistakes, but so far the compiled frame type is private.
    // assert(PyObject_IsInstance((PyObject *)frame_object, (PyObject *)&PyFrame_Type));

    assertPythonFrameObject(&frame_object->m_frame);
}

inline static void assertThreadFrameObject(Nuitka_ThreadStateFrameType *frame) {
#if PYTHON_VERSION < 0x3b0
    assertPythonFrameObject(frame);
#else
    // For uncompiled frames of Python 3.11 these often do not exist. TODO: Figure
    // out what to check or how to know it's a compiled one.
    if (frame->frame_obj) {
        assertPythonFrameObject(frame->frame_obj);
    }
#endif
}

// Python 3+ tracks frame execution state to guard frame.clear() and generator close.
#if PYTHON_VERSION >= 0x300

#if PYTHON_VERSION < 0x3b0

static inline void Nuitka_PythonFrame_MarkAsExecuting(PyFrameObject *frame) {
#if PYTHON_VERSION >= 0x3a0
    frame->f_state = FRAME_EXECUTING;
#else
    frame->f_executing = 1;
#endif
}

#endif

static inline void Nuitka_Frame_MarkAsExecuting(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);
#if PYTHON_VERSION >= 0x3b0
    frame->m_frame_state = FRAME_EXECUTING;
#elif PYTHON_VERSION >= 0x3a0
    frame->m_frame.f_state = FRAME_EXECUTING;
#else
    frame->m_frame.f_executing = 1;
#endif
}
#else
#define Nuitka_Frame_MarkAsExecuting(frame) ;
#endif

#if PYTHON_VERSION >= 0x300
static inline void Nuitka_Frame_MarkAsNotExecuting(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);
#if PYTHON_VERSION >= 0x3b0
    frame->m_frame_state = FRAME_SUSPENDED;
#elif PYTHON_VERSION >= 0x3a0
    frame->m_frame.f_state = FRAME_SUSPENDED;
#else
    frame->m_frame.f_executing = 0;
#endif
}
#else
#define Nuitka_Frame_MarkAsNotExecuting(frame) ;
#define Nuitka_PythonFrame_MarkAsExecuting(frame) ;
#endif

#if PYTHON_VERSION >= 0x300
static inline bool Nuitka_Frame_IsExecuting(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);
#if PYTHON_VERSION >= 0x3b0
    return frame->m_frame_state == FRAME_EXECUTING;
#elif PYTHON_VERSION >= 0x3a0
    return frame->m_frame.f_state == FRAME_EXECUTING;
#else
    return frame->m_frame.f_executing == 1;
#endif
}
#endif

#if PYTHON_VERSION >= 0x3d0
static inline bool Nuitka_Frame_IsSuspended(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);
    return frame->m_frame_state == FRAME_SUSPENDED;
}
#endif

#if PYTHON_VERSION >= 0x3b0

#if PYTHON_VERSION < 0x3d0
#define CURRENT_TSTATE_INTERPRETER_FRAME(tstate) tstate->cframe->current_frame
#else
#define CURRENT_TSTATE_INTERPRETER_FRAME(tstate) tstate->current_frame
#endif

NUITKA_MAY_BE_UNUSED inline static void pushFrameStackInterpreterFrame(PyThreadState *tstate,
                                                                       _PyInterpreterFrame *interpreter_frame) {
    _PyInterpreterFrame *old = CURRENT_TSTATE_INTERPRETER_FRAME(tstate);
    interpreter_frame->previous = old;
    CURRENT_TSTATE_INTERPRETER_FRAME(tstate) = interpreter_frame;

    if (old != NULL && !_PyFrame_IsIncomplete(old) && interpreter_frame->frame_obj) {
        interpreter_frame->frame_obj->f_back = old->frame_obj;
        CHECK_OBJECT_X(old->frame_obj);

        Py_XINCREF(old->frame_obj);
    }
}
#else
NUITKA_MAY_BE_UNUSED inline static void pushFrameStackPythonFrame(PyThreadState *tstate, PyFrameObject *frame_object) {
    PRINT_TOP_FRAME("Normal push entry top frame:");
    PRINT_PYTHON_FRAME("Pushing:", frame_object);

    assertPythonFrameObject(frame_object);

    PyFrameObject *old = tstate->frame;
    CHECK_OBJECT_X(old);

    if (old) {
        assertPythonFrameObject(old);
        CHECK_CODE_OBJECT(Nuitka_Frame_GetCodeObject(old));
    }

    assert(old != frame_object);

    tstate->frame = frame_object;

    // Transfer ownership of old frame to f_back without changing its refcount.
    if (old != NULL) {
        frame_object->f_back = old;
    }

    Nuitka_PythonFrame_MarkAsExecuting(frame_object);
    Py_INCREF(frame_object);

    PRINT_TOP_FRAME("Normal push exit top frame:");
}
#endif

NUITKA_MAY_BE_UNUSED inline static void pushFrameStackCompiledFrame(PyThreadState *tstate,
                                                                    struct Nuitka_FrameObject *frame_object) {
#if PYTHON_VERSION < 0x3b0
    pushFrameStackPythonFrame(tstate, &frame_object->m_frame);
#else
    pushFrameStackInterpreterFrame(tstate, &frame_object->m_interpreter_frame);

    Nuitka_Frame_MarkAsExecuting(frame_object);
    Py_INCREF(frame_object);
#endif
}

NUITKA_MAY_BE_UNUSED inline static void popFrameStack(PyThreadState *tstate) {
#if _DEBUG_FRAME
    PRINT_TOP_FRAME("Normal pop entry top frame:");
#endif

#if PYTHON_VERSION < 0x3b0
    struct Nuitka_FrameObject *frame_object = (struct Nuitka_FrameObject *)(tstate->frame);
    CHECK_OBJECT(frame_object);

#if _DEBUG_FRAME
    printf("Taking off frame %s %s\n", Nuitka_String_AsString(BUILTIN_STR_OR_UNICODE1((PyObject *)frame_object)),
           Nuitka_String_AsString(PyObject_Repr((PyObject *)Nuitka_Frame_GetCodeObject(&frame_object->m_frame))));
#endif

    tstate->frame = frame_object->m_frame.f_back;
    frame_object->m_frame.f_back = NULL;

    Nuitka_Frame_MarkAsNotExecuting(frame_object);
    Py_DECREF(frame_object);
#else
    assert(CURRENT_TSTATE_INTERPRETER_FRAME(tstate));

    struct Nuitka_FrameObject *frame_object =
        (struct Nuitka_FrameObject *)CURRENT_TSTATE_INTERPRETER_FRAME(tstate)->frame_obj;
    CHECK_OBJECT(frame_object);

    CURRENT_TSTATE_INTERPRETER_FRAME(tstate) = CURRENT_TSTATE_INTERPRETER_FRAME(tstate)->previous;

    Nuitka_Frame_MarkAsNotExecuting(frame_object);

    CHECK_OBJECT_X(frame_object->m_frame.f_back);
    Py_CLEAR(frame_object->m_frame.f_back);

    frame_object->m_interpreter_frame.previous = NULL;

    Py_DECREF(frame_object);
#endif

#if _DEBUG_FRAME
    PRINT_TOP_FRAME("Normal pop exit top frame:");
#endif
}

#if PYTHON_VERSION >= 0x300
NUITKA_MAY_BE_UNUSED static void Nuitka_SetFrameGenerator(struct Nuitka_FrameObject *nuitka_frame,
                                                          PyObject *generator) {
#if PYTHON_VERSION < 0x3b0
    nuitka_frame->m_frame.f_gen = generator;
#else
    nuitka_frame->m_generator = generator;
#endif

    if (generator) {
        Nuitka_Frame_MarkAsExecuting(nuitka_frame);
    }
}
#endif

NUITKA_MAY_BE_UNUSED static inline void Nuitka_Frame_EnsureTracked(struct Nuitka_FrameObject *frame_object) {
    CHECK_OBJECT(frame_object);

    if (!_PyObject_GC_IS_TRACKED(frame_object)) {
        Nuitka_GC_Track(frame_object);
    }
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_Frame_ClearHiddenState(struct Nuitka_FrameObject *frame_object) {
    assert(Nuitka_Frame_CheckExact((PyObject *)frame_object));
    CHECK_OBJECT(frame_object);

#if PYTHON_VERSION < 0x3b0
    PyFrameObject *locals_owner = &frame_object->m_frame;
#else
    _PyInterpreterFrame *locals_owner = &frame_object->m_interpreter_frame;
#endif

    Py_CLEAR(locals_owner->f_locals);

#if PYTHON_VERSION >= 0x3d0
    Py_CLEAR(frame_object->m_frame.f_extra_locals);
    Py_CLEAR(frame_object->m_frame.f_locals_cache);
#endif
#if PYTHON_VERSION >= 0x3e0
    Py_CLEAR(frame_object->m_frame.f_overwritten_fast_locals);
#endif
#if PYTHON_VERSION < 0x370
    Py_CLEAR(frame_object->m_frame.f_exc_type);
    Py_CLEAR(frame_object->m_frame.f_exc_value);
    Py_CLEAR(frame_object->m_frame.f_exc_traceback);
#endif
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_Frame_MarkAsIdle(struct Nuitka_FrameObject *frame_object) {
    CHECK_OBJECT(frame_object);

    assert(frame_object->m_frame.f_back == NULL);
#if PYTHON_VERSION >= 0x3b0
    assert(frame_object->m_generator == NULL);
#elif PYTHON_VERSION >= 0x300
    assert(frame_object->m_frame.f_gen == NULL);
#endif
#if PYTHON_VERSION >= 0x300
    assert(!Nuitka_Frame_IsExecuting(frame_object));
#endif

    Nuitka_Frame_ClearHiddenState(frame_object);

    if (_PyObject_GC_IS_TRACKED(frame_object)) {
        Nuitka_GC_UnTrack(frame_object);
    }
}

NUITKA_MAY_BE_UNUSED static inline bool Nuitka_FrameCache_IsClaimed(struct Nuitka_FrameCacheHandle *cache) {
    assert(cache != NULL);

#ifdef Py_GIL_DISABLED
    return _Py_atomic_load_uint8_relaxed(&cache->in_use) != 0;
#else
    return cache->in_use != 0;
#endif
}

NUITKA_MAY_BE_UNUSED static inline bool Nuitka_FrameCache_Claim(struct Nuitka_FrameCacheHandle *cache) {
    assert(cache != NULL);

#ifdef Py_GIL_DISABLED
    uint8_t expected = 0;
    return _Py_atomic_compare_exchange_uint8(&cache->in_use, &expected, 1);
#else
    if (cache->in_use != 0) {
        return false;
    }

    cache->in_use = 1;
    return true;
#endif
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_FrameCache_Release(struct Nuitka_FrameCacheHandle *cache) {
    assert(cache != NULL);
    assert(Nuitka_FrameCache_IsClaimed(cache));

#ifdef Py_GIL_DISABLED
    _Py_atomic_store_uint8(&cache->in_use, 0);
#else
    cache->in_use = 0;
#endif
}

NUITKA_MAY_BE_UNUSED static inline struct Nuitka_FrameCacheHandle *
Nuitka_FrameCache_Take(struct Nuitka_FrameCacheHandle *cache, struct Nuitka_FrameObject **frame,
                       PyObject *expected_globals) {
    assert(cache != NULL);
    assert(frame != NULL);

    *frame = NULL;

    if (!Nuitka_FrameCache_Claim(cache)) {
        return NULL;
    }

    struct Nuitka_FrameObject *cached_frame = cache->frame;

    if (cached_frame == NULL) {
#if _DEBUG_REFCOUNTS
        count_active_frame_cache_instances += 1;
        count_allocated_frame_cache_instances += 1;
#endif

        return cache;
    }

    // A module may be executed again in a new module object, e.g. after
    // removing its previous instance from sys.modules. A cached frame still
    // owns the old globals dictionary; it must not be used for the new one.
#if PYTHON_VERSION < 0x3b0
    PyObject *cached_globals = cached_frame->m_frame.f_globals;
#else
    PyObject *cached_globals = cached_frame->m_interpreter_frame.f_globals;
#endif

    if (isFrameUnusable(cached_frame) || cached_globals != expected_globals) {
        cache->frame = NULL;
        cached_frame->m_frame_cache = NULL;

#if _DEBUG_REFCOUNTS
        count_released_frame_cache_instances += 1;
        count_allocated_frame_cache_instances += 1;
#endif

        Py_DECREF(cached_frame);

        return cache;
    }

    // A frame can be left in the cache while still tracked when it had
    // external references at return time. With a refcount of one, those are
    // gone now, so its hidden locals can be dropped before reuse.
    if (_PyObject_GC_IS_TRACKED(cached_frame)) {
        Nuitka_Frame_ClearHiddenState(cached_frame);
    }

    Nuitka_Frame_EnsureTracked(cached_frame);
    cached_frame->m_frame_cache = cache;

#if _DEBUG_REFCOUNTS
    count_hit_frame_cache_instances += 1;
#endif

    *frame = cached_frame;

    return cache;
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_FrameCache_Attach(struct Nuitka_FrameCacheHandle *cache,
                                                                 struct Nuitka_FrameObject *frame) {
    assert(cache != NULL);
    assert(frame != NULL);
    assert(Nuitka_FrameCache_IsClaimed(cache));
    assert(cache->frame == NULL);
    assert(frame->m_frame_cache == NULL);

    cache->frame = frame;
    frame->m_frame_cache = cache;
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_FrameCache_Return(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);

    struct Nuitka_FrameCacheHandle *cache = frame->m_frame_cache;

    if (cache == NULL) {
        Py_DECREF(frame);

        return;
    }

    assert(cache->frame == frame);
    assert(Nuitka_FrameCache_IsClaimed(cache));
    assert(Py_REFCNT(frame) >= 1);

    if (Py_REFCNT(frame) == 1) {
        Nuitka_Frame_MarkAsIdle(frame);
    }

    Nuitka_FrameCache_Release(cache);
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_FrameCache_DropCall(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);

    struct Nuitka_FrameCacheHandle *cache = frame->m_frame_cache;

    if (cache == NULL) {
        Py_DECREF(frame);

        return;
    }

    assert(cache->frame == frame);
    assert(Nuitka_FrameCache_IsClaimed(cache));

    cache->frame = NULL;
    frame->m_frame_cache = NULL;

#if _DEBUG_REFCOUNTS
    count_active_frame_cache_instances -= 1;
    count_released_frame_cache_instances += 1;
#endif

    Py_DECREF(frame);
    Nuitka_FrameCache_Release(cache);
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_FrameCache_DropCache(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);

    struct Nuitka_FrameCacheHandle *cache = frame->m_frame_cache;

    if (cache == NULL) {
        return;
    }

    assert(cache->frame == frame);
    assert(Nuitka_FrameCache_IsClaimed(cache));

    cache->frame = NULL;
    frame->m_frame_cache = NULL;

#if _DEBUG_REFCOUNTS
    count_active_frame_cache_instances -= 1;
    count_released_frame_cache_instances += 1;
#endif

    Py_DECREF(frame);
    Nuitka_FrameCache_Release(cache);
}

NUITKA_MAY_BE_UNUSED static inline void Nuitka_FrameCache_ReleaseGeneratorFrame(struct Nuitka_FrameObject *frame) {
    CHECK_OBJECT(frame);

    struct Nuitka_FrameCacheHandle *cache = frame->m_frame_cache;

    if (cache == NULL) {
        Py_DECREF(frame);

        return;
    }

    assert(cache->frame == frame);
    assert(Nuitka_FrameCache_IsClaimed(cache));
    assert(Py_REFCNT(frame) >= 2);

    // Release the generator's own reference, then let the cache decide whether
    // the frame becomes idle or stays tracked for external references.
    Py_DECREF(frame);
    Nuitka_FrameCache_Return(frame);
}

NUITKA_MAY_BE_UNUSED static PyCodeObject *Nuitka_GetFrameCodeObject(struct Nuitka_FrameObject *nuitka_frame) {
#if PYTHON_VERSION < 0x3b0
    return nuitka_frame->m_frame.f_code;
#else
    return Nuitka_InterpreterFrame_GetCodeObject(&nuitka_frame->m_interpreter_frame);
#endif
}

NUITKA_MAY_BE_UNUSED static int Nuitka_GetFrameLineNumber(struct Nuitka_FrameObject *nuitka_frame) {
    return nuitka_frame->m_frame.f_lineno;
}

NUITKA_MAY_BE_UNUSED static PyObject **Nuitka_GetCodeVarNames(PyCodeObject *code_object) {
#if PYTHON_VERSION < 0x3b0
    return &PyTuple_GET_ITEM(code_object->co_varnames, 0);
#else
    // TODO: Might get away with co_names which will be much faster, than functions
    // that build a new tuple, that we would have to keep around, but it might be
    // merged with closure variable names, etc. and as such might become wrong.
    return &PyTuple_GET_ITEM(code_object->co_localsplusnames, 0);
#endif
}

// TODO: Upper case, this is for generated code only.
extern void Nuitka_Frame_AttachLocals(struct Nuitka_FrameObject *frame);

NUITKA_MAY_BE_UNUSED static Nuitka_ThreadStateFrameType *_Nuitka_GetThreadStateFrame(PyThreadState *tstate) {
#if PYTHON_VERSION < 0x3b0
    return tstate->frame;
#else
    return CURRENT_TSTATE_INTERPRETER_FRAME(tstate);
#endif
}

NUITKA_MAY_BE_UNUSED static PyObject *_Nuitka_GetThreadStateFrameGlobals(PyThreadState *tstate) {
#if PYTHON_VERSION < 0x3b0
    PyFrameObject *frame = tstate->frame;

    if (frame == NULL) {
        return NULL;
    }

    return frame->f_globals;
#else
    _PyInterpreterFrame *frame = CURRENT_TSTATE_INTERPRETER_FRAME(tstate);

    while (frame != NULL && _PyFrame_IsIncomplete(frame)) {
        frame = frame->previous;
    }

    if (frame == NULL) {
        return NULL;
    }

    return frame->f_globals;
#endif
}

NUITKA_MAY_BE_UNUSED inline static void pushFrameStackGenerator(PyThreadState *tstate,
                                                                Nuitka_ThreadStateFrameType *frame_object) {
#if PYTHON_VERSION < 0x3b0
    Nuitka_ThreadStateFrameType *return_frame = _Nuitka_GetThreadStateFrame(tstate);

    Py_XINCREF(return_frame);
    pushFrameStackPythonFrame(tstate, frame_object);
    Py_DECREF(frame_object);
#else
    pushFrameStackInterpreterFrame(tstate, frame_object);
#endif
}

NUITKA_MAY_BE_UNUSED inline static void pushFrameStackGeneratorCompiledFrame(PyThreadState *tstate,
                                                                             struct Nuitka_FrameObject *frame_object) {
#if PYTHON_VERSION < 0x3b0
    pushFrameStackGenerator(tstate, &frame_object->m_frame);
#else
    pushFrameStackGenerator(tstate, &frame_object->m_interpreter_frame);
#endif
}

// The "NUITKA_TYPE_DESCRIPTION_*" indicator byte values alias the
// "NUITKA_FRAME_LOCALS_TYPE_*" macros of the "constants_blob_spec.h" file,
// so the actual values are only defined in one place.
#define NUITKA_TYPE_DESCRIPTION_NULL NUITKA_FRAME_LOCALS_TYPE_NULL
#define NUITKA_TYPE_DESCRIPTION_CELL NUITKA_FRAME_LOCALS_TYPE_CELL
#define NUITKA_TYPE_DESCRIPTION_OBJECT NUITKA_FRAME_LOCALS_TYPE_OBJECT
#define NUITKA_TYPE_DESCRIPTION_OBJECT_PTR NUITKA_FRAME_LOCALS_TYPE_OBJECT_PTR
#define NUITKA_TYPE_DESCRIPTION_BOOL NUITKA_FRAME_LOCALS_TYPE_BOOL
#define NUITKA_TYPE_DESCRIPTION_NILONG NUITKA_FRAME_LOCALS_TYPE_NILONG

// The type_description has one indicator byte per frame variable (in
// co_varnames order). In debug builds it gets a trailing NUL that the
// assertions rely on. The frame-locals walkers derive each member's size and
// alignment from these functions, so member offsets (including alignment
// padding) are computed at C compile time and stay correct independent of the
// target ABI.
NUITKA_MAY_BE_UNUSED static inline size_t Nuitka_FrameLocals_Size(int type) {
    switch (type) {
    case NUITKA_TYPE_DESCRIPTION_OBJECT:
    case NUITKA_TYPE_DESCRIPTION_OBJECT_PTR:
    case NUITKA_TYPE_DESCRIPTION_CELL:
        return sizeof(PyObject *);
    case NUITKA_TYPE_DESCRIPTION_NILONG:
        return sizeof(nuitka_ilong);
    case NUITKA_TYPE_DESCRIPTION_BOOL:
        return sizeof(nuitka_bool);
    case NUITKA_TYPE_DESCRIPTION_NULL:
        return 0;
    default:
        NUITKA_CANNOT_GET_HERE("invalid frame locals type indicator");
        return 0;
    }
}

NUITKA_MAY_BE_UNUSED static inline size_t Nuitka_FrameLocals_Align(int type) {
    switch (type) {
    case NUITKA_TYPE_DESCRIPTION_OBJECT:
    case NUITKA_TYPE_DESCRIPTION_OBJECT_PTR:
    case NUITKA_TYPE_DESCRIPTION_CELL:
    case NUITKA_TYPE_DESCRIPTION_NILONG:
        // All of these members contain (or are) a pointer, so their alignment
        // equals the pointer size on every supported ABI.
        return sizeof(PyObject *);
    case NUITKA_TYPE_DESCRIPTION_BOOL:
        return sizeof(nuitka_bool);
    case NUITKA_TYPE_DESCRIPTION_NULL:
        return 1;
    default:
        NUITKA_CANNOT_GET_HERE("invalid frame locals type indicator");
        return 1;
    }
}

NUITKA_MAY_BE_UNUSED static inline size_t Nuitka_FrameLocals_AlignUp(size_t value, size_t align) {
    return (value + align - 1) / align * align;
}

NUITKA_MAY_BE_UNUSED static inline bool Nuitka_FrameLocals_NilongActive(nuitka_ilong const *value) {
    return IS_NILONG_OBJECT_VALUE_VALID(value) || IS_NILONG_C_VALUE_VALID(value);
}

#if _DEBUG_REFCOUNTS
extern int count_active_Nuitka_Frame_Type;
extern int count_allocated_Nuitka_Frame_Type;
extern int count_released_Nuitka_Frame_Type;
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
