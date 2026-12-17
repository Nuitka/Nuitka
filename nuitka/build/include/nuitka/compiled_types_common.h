//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_COMPILED_TYPES_COMMON_H__
#define __NUITKA_COMPILED_TYPES_COMMON_H__

/* Shared helpers used across the compiled generator/coroutine/asyncgen/frame
 * implementation files. Those are all chained into one compilation unit, and
 * therefore the helpers are "static" to it.
 *
 * This file is included from that compilation unit, and from the individual
 * files on their own, to help IDEs to parse them.
 */
#ifdef __IDE_ONLY__
#include "nuitka/compiled_frame.h"
#include "nuitka/compiled_generator.h"
#include "nuitka/cpython_api_compat.h"

#include "internal/pycore_gc.h"
#include "nuitka/defines.h"
#include "nuitka/exceptions.h"
#endif

struct Nuitka_GeneratorObject;
struct Nuitka_CoroutineObject;
struct Nuitka_AsyncgenObject;
struct Nuitka_AsyncgenAsendObject;

#if PYTHON_VERSION >= 0x3f0
static inline PyObject *Nuitka_GeneratorStateName(uint8_t state, PyObject *created, PyObject *running,
                                                  PyObject *suspended, PyObject *closed) {
    switch (state) {
    case status_Unused:
        return Py_NewRef(created);
    case status_Executing:
        return Py_NewRef(running);
    case status_Suspended:
        return Py_NewRef(suspended);
    case status_Finished:
        return Py_NewRef(closed);
    default:
        NUITKA_CANNOT_GET_HERE("invalid generator state");
    }
}
#endif

static inline PyObject *Nuitka_Generator_GetNameRef(PyObject *self, PyObject *const *field) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = Py_NewRef(*field);
    Py_END_CRITICAL_SECTION();
    return result;
}

#if PYTHON_VERSION >= 0x350
static inline int Nuitka_Generator_SetName(PyObject *self, PyObject **field, PyObject *value, char const *error) {
    if (unlikely(value == NULL || !PyUnicode_Check(value))) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(PyThreadState_GET(), PyExc_TypeError, error);
        return -1;
    }

    PyObject *old;
    Py_INCREF(value);
    Py_BEGIN_CRITICAL_SECTION(self);
    old = *field;
    *field = value;
    Py_END_CRITICAL_SECTION();

    // A str subclass can run a finalizer that renames the generator.
    Py_DECREF(old);
    return 0;
}

static inline PyObject *Nuitka_Generator_FormatRepr(PyObject *owner, PyObject *const *field, char const *format,
                                                    PyObject *self) {
#ifdef Py_GIL_DISABLED
    PyObject *qualname = Nuitka_Generator_GetNameRef(owner, field);
    PyObject *result = Nuitka_String_FromFormat(format, qualname, self);
    Py_DECREF(qualname);
    return result;
#else
    NUITKA_UNREFERENCED_PARAMETER(owner);
    return Nuitka_String_FromFormat(format, *field, self);
#endif
}
#endif

static inline void Nuitka_Generator_ReleaseClosure(struct Nuitka_CellObject **closure, Py_ssize_t *count) {
    // A cell finalizer can trigger GC traversal of the owner.
    Py_ssize_t size = *count;
    *count = 0;
    for (Py_ssize_t i = 0; i < size; i++) {
        CHECK_OBJECT(closure[i]);
        Py_DECREF(closure[i]);
    }
}

// A critical section can be suspended while the owner calls Python. Only
// the caller that claimed the frame may resume it or publish its next state.
static inline uint8_t Nuitka_TryEnterGenerator(uint8_t *status, bool allow_finished) {
    uint8_t state = FT_ATOMIC_LOAD_UINT8(*status);
    while (state != status_Executing && (allow_finished || state != status_Finished)) {
#ifdef Py_GIL_DISABLED
        if (_Py_atomic_compare_exchange_uint8(status, &state, status_Executing)) {
            break;
        }
#else
        *status = status_Executing;
        break;
#endif
    }

    return state;
}

static inline PyObject *Nuitka_GetGeneratorFrame(PyObject *owner, struct Nuitka_FrameObject **slot) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(owner);
    result = Py_XNewRef((PyObject *)*slot);
    Py_END_CRITICAL_SECTION();
    return result != NULL ? result : Py_NewRef_IMMORTAL(Py_None);
}

// Python reserves a hash of -1 for errors.
static inline Nuitka_ObjectCounter_t Nuitka_NextObjectCounter(Nuitka_ObjectCounter_t *counter) {
#ifdef Py_GIL_DISABLED
    return _Py_atomic_add_uintptr(counter, 1) & PY_SSIZE_T_MAX;
#else
    Nuitka_ObjectCounter_t value = *counter;
    *counter = value == LONG_MAX ? 0 : value + 1;
    return value;
#endif
}

// Need to integrate with garbage collector to undo finalization.
#if PYTHON_VERSION >= 0x300

#if PYTHON_VERSION < 0x380
#define _PyGC_CLEAR_FINALIZED(o) _PyGC_SET_FINALIZED(o, 0)
#elif PYTHON_VERSION < 0x3d0
#define _PyGCHead_SET_UNFINALIZED(g) ((g)->_gc_prev &= (~_PyGC_PREV_MASK_FINALIZED))
#define _PyGC_CLEAR_FINALIZED(o) _PyGCHead_SET_UNFINALIZED(_Py_AS_GC(o))
#endif
#endif

#if !defined(_PyGC_FINALIZED) && PYTHON_VERSION < 0x3d0
#define _PyGC_FINALIZED(o) _PyGCHead_FINALIZED(_Py_AS_GC(o))
#endif
#if !defined(_PyType_IS_GC) && PYTHON_VERSION < 0x3d0
#define _PyType_IS_GC(t) PyType_HasFeature((t), Py_TPFLAGS_HAVE_GC)
#endif

#if PYTHON_VERSION >= 0x300
static PyBaseExceptionObject *Nuitka_BaseExceptionSingleArg_new(PyThreadState *tstate, PyTypeObject *type,
                                                                PyObject *arg);
static bool Nuitka_CallFinalizerFromDealloc(PyObject *self);
static PyObject *Nuitka_CreateStopIteration(PyThreadState *tstate, PyObject *value);
static void Nuitka_SetStopIterationValue(PyThreadState *tstate, PyObject *value);
static bool Nuitka_PyGen_FetchStopIterationValue(PyThreadState *tstate, PyObject **pvalue);
static PyObject *Nuitka_PyGen_Send(PyThreadState *tstate, PyGenObject *gen, PyObject *arg);
static PyObject *Nuitka_CallGeneratorThrowMethod(PyObject *throw_method,
                                                 struct Nuitka_ExceptionPreservationItem *exception_state);
static PyObject *ERROR_GET_STOP_ITERATION_VALUE(PyThreadState *tstate);
static PyObject *_Nuitka_YieldFromPassExceptionTo(PyThreadState *tstate, PyObject *value,
                                                  struct Nuitka_ExceptionPreservationItem *exception_state);
static bool Nuitka_gen_close_iter(PyThreadState *tstate, PyObject *yield_from);
static PyObject *Nuitka_Generator_throw2_impl(PyThreadState *tstate, struct Nuitka_GeneratorObject *generator,
                                              PyObject *args, struct Nuitka_ExceptionPreservationItem *exception_state);
#endif

static void SET_CURRENT_EXCEPTION_STOP_ITERATION_EMPTY(PyThreadState *tstate);
static void _Nuitka_GeneratorPopFrame(PyThreadState *tstate, Nuitka_ThreadStateFrameType *return_frame);
static bool DROP_ERROR_OCCURRED_GENERATOR_EXIT_OR_STOP_ITERATION(PyThreadState *tstate);
static PyObject *Nuitka_GetGeneratorCloseResult(PyThreadState *tstate);
static bool _Nuitka_Generator_make_throw_exception_state(PyThreadState *tstate,
                                                         struct Nuitka_ExceptionPreservationItem *exception_state,
                                                         PyObject *args);
static bool Nuitka_Generator_CheckThrowArgs(PyObject *args, char const *name);
static PyObject *Nuitka_Generator_InitThrow(PyThreadState *tstate,
                                            struct Nuitka_ExceptionPreservationItem *exception_state, PyObject *args);
static void _Nuitka_Generator_add_throw_traceback_frame(PyThreadState *tstate,
                                                        struct Nuitka_ExceptionPreservationItem *exception_state,
                                                        PyCodeObject *code_object, PyObject *module);
static PyObject *_Nuitka_Generator_close(PyThreadState *tstate, struct Nuitka_GeneratorObject *generator);

#if PYTHON_VERSION >= 0x350
static void RAISE_RUNTIME_ERROR_RAISED_STOP_ITERATION(PyThreadState *tstate, char const *message);
static PyObject *_Nuitka_YieldFromCore(PyThreadState *tstate, PyObject *yield_from, PyObject *send_value,
                                       PyObject **returned_value, bool mode);
static PyObject *Nuitka_Coroutine_throw2_impl(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine,
                                              PyObject *args, struct Nuitka_ExceptionPreservationItem *exception_state);
static PyObject *_Nuitka_Coroutine_close(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine);
static bool Nuitka_Awaitable_HandleThrow(PyThreadState *tstate, PyObject *owner, PyObject **slot,
                                         struct Nuitka_FrameObject **frame, uint8_t *status, uint8_t *state,
                                         bool close_on_genexit, PyObject *args,
                                         struct Nuitka_ExceptionPreservationItem *exception_state, PyObject **result);
static inline PyObject *Nuitka_Awaitable_GetDelegate(PyObject *owner, PyObject **slot, uint8_t *status) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(owner);
#if PYTHON_VERSION >= 0x3d0
    // CPython hides the delegate while forwarding throw and close from 3.13.
    result = FT_ATOMIC_LOAD_UINT8(*status) == status_Suspended ? Py_XNewRef(*slot) : NULL;
#else
    NUITKA_UNREFERENCED_PARAMETER(status);
    result = Py_XNewRef(*slot);
#endif
    Py_END_CRITICAL_SECTION();
    return result != NULL ? result : Py_NewRef_IMMORTAL(Py_None);
}

static inline void Nuitka_Awaitable_ReleaseFrame(PyObject *owner, struct Nuitka_FrameObject **slot) {
    struct Nuitka_FrameObject *frame;
    Py_BEGIN_CRITICAL_SECTION(owner);
    frame = *slot;
    *slot = NULL;
    Py_END_CRITICAL_SECTION();

    if (frame != NULL) {
#if PYTHON_VERSION >= 0x3b0
        frame->m_frame_state = FRAME_COMPLETED;
#else
        Nuitka_Frame_MarkAsNotExecuting(frame);
#endif
        Nuitka_SetFrameGenerator(frame, NULL);
        Nuitka_FrameCache_ReleaseGeneratorFrame(frame);
    }
}

static inline void Nuitka_Awaitable_Suspend(uint8_t *status, struct Nuitka_FrameObject *frame) {
    if (frame != NULL) {
        Nuitka_Frame_MarkAsNotExecuting(frame);
    }
    FT_ATOMIC_STORE_UINT8(*status, status_Suspended);
}

static void _initCompiledCoroutineTypes(void);
#endif

#if PYTHON_VERSION >= 0x360
static void SET_CURRENT_EXCEPTION_STOP_ASYNC_ITERATION(PyThreadState *tstate);
static bool _Nuitka_Asyncgen_close(PyThreadState *tstate, struct Nuitka_AsyncgenObject *asyncgen);
static PyObject *_Nuitka_AsyncgenAsend_throw2(PyThreadState *tstate, struct Nuitka_AsyncgenAsendObject *asyncgen_asend,
                                              struct Nuitka_ExceptionPreservationItem *exception_state);
static bool Nuitka_AsyncgenAsend_Check(PyObject *obj);
static void _initCompiledAsyncgenTypes(void);
#endif

#if PYTHON_VERSION >= 0x3c0
static PyObject *Nuitka_CreateStopAsyncIteration(PyThreadState *tstate);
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
