//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

#pragma once
#ifndef __NUITKA_COMPILED_GENERATOR_H__
#define __NUITKA_COMPILED_GENERATOR_H__

/* This file is included from another C file, help IDEs to still parse it on its own. */
#ifdef __IDE_ONLY__
#include "nuitka/cpython_api_compat.h"
#include "nuitka/defines.h"
#include "nuitka/exceptions.h"
#endif

#ifdef __cplusplus
enum Generator_Status { status_Unused, status_Running, status_Finished, status_Executing };
#else
typedef int Generator_Status;
static const uint8_t status_Unused = 0;
static const uint8_t status_Running = 1;
static const uint8_t status_Finished = 2;
static const uint8_t status_Executing = 3;
#endif

// Backported for Python < 3.10.
#if PYTHON_VERSION < 0x3a0
typedef enum {
    PYGEN_RETURN = 0,
    PYGEN_ERROR = -1,
    PYGEN_NEXT = 1,
} PySendResult;
#endif

struct Nuitka_GeneratorObject {
    PyObject_VAR_HEAD

        PyObject *m_name;

    // TODO: Only to make traceback for non-started throw
    PyObject *m_module;

#if PYTHON_VERSION >= 0x350
    PyObject *m_qualname;
#endif
#if PYTHON_VERSION >= 0x300
    PyObject *m_yield_from;
#endif
#if 0x300 <= PYTHON_VERSION && PYTHON_VERSION < 0x370
    bool m_yield_from_exception_preserving;
#endif

    PyObject *m_weakrefs;

#ifdef Py_GIL_DISABLED
    // A caller must see either the last completed operation's state or
    // exclusive execution, including while the owner is cleaning up.
    uint8_t m_resume_state;
#else
    int m_running;
#endif

    void *m_code;

    struct Nuitka_FrameObject *m_frame;
    PyCodeObject *m_code_object;

    // Only the active call can change the lifecycle before publishing it on return.
    uint8_t m_status;

#if PYTHON_VERSION == 0x3c0
    // CPython 3.12.0 fails to clear the frame of a generator that is closed
    // before it started, and therefore reports it as created, and we mimic
    // that for compatibility.
    int m_closed_before_start;
#endif

#if PYTHON_VERSION >= 0x370
    struct Nuitka_ExceptionStackItem m_exc_state;
#endif

    // The label index to resume after yield.
    int m_yield_return_index;

    // Return value when generator finishes (yielded value is NULL); NULL while yielding.
#if PYTHON_VERSION >= 0x300
    PyObject *m_returned;
#endif

    Nuitka_ObjectCounter_t m_counter;

    void *m_heap_storage;

    // Trailing flexible array allocated with space for m_closure_given cells plus heap storage.
    Py_ssize_t m_closure_given;
    struct Nuitka_CellObject *m_closure[1];
};

extern PyTypeObject Nuitka_Generator_Type;

typedef PyObject *(*generator_code)(PyThreadState *tstate, struct Nuitka_GeneratorObject *, PyObject *);

extern PyObject *Nuitka_Generator_New(generator_code code, PyObject *module, PyObject *name,
#if PYTHON_VERSION >= 0x350
                                      PyObject *qualname,
#endif
                                      PyCodeObject *code_object, struct Nuitka_CellObject **closure,
                                      Py_ssize_t closure_given, Py_ssize_t heap_storage_size);

extern PyObject *Nuitka_Generator_NewEmpty(PyObject *module, PyObject *name,
#if PYTHON_VERSION >= 0x350
                                           PyObject *qualname,
#endif
                                           PyCodeObject *code_object, struct Nuitka_CellObject **closure,
                                           Py_ssize_t closure_given);

extern PyObject *Nuitka_Generator_qiter(PyThreadState *tstate, struct Nuitka_GeneratorObject *generator,
                                        bool *finished);

static inline bool Nuitka_Generator_Check(PyObject *obj) { return Py_TYPE(obj) == &Nuitka_Generator_Type; }

static inline uint8_t Nuitka_Generator_GetState(struct Nuitka_GeneratorObject *generator) {
#ifdef Py_GIL_DISABLED
    return FT_ATOMIC_LOAD_UINT8(generator->m_resume_state);
#else
    return generator->m_running ? status_Executing : generator->m_status;
#endif
}

#if PYTHON_VERSION >= 0x300
static inline PyObject *Nuitka_Generator_SwapYieldFrom(struct Nuitka_GeneratorObject *generator, PyObject *value) {
    PyObject *old;
    Py_BEGIN_CRITICAL_SECTION(generator);
    old = generator->m_yield_from;
    generator->m_yield_from = value;
    Py_END_CRITICAL_SECTION();
    return old;
}
#endif

static inline void SAVE_GENERATOR_EXCEPTION(PyThreadState *tstate, struct Nuitka_GeneratorObject *generator) {
    /* Before Python3.7: When yielding from an exception handler in Python3,
     * the exception preserved to the frame is restored, while the current one
     * is put as there.
     *
     * Python3.7: The exception is preserved in the generator object itself,
     * which is made the current exception state while the generator runs.
     */

#if _DEBUG_EXCEPTIONS
    PRINT_STRING("SAVE_GENERATOR_EXCEPTION: Saving: ");
    PRINT_PUBLISHED_EXCEPTION();
#endif

#if PYTHON_VERSION < 0x370
#if PYTHON_VERSION < 0x3b0
    PyObject *saved_exception_type = EXC_TYPE(tstate);
#endif
    PyObject *saved_exception_value = EXC_VALUE(tstate);
#if PYTHON_VERSION < 0x3b0
    PyTracebackObject *saved_exception_traceback = EXC_TRACEBACK(tstate);
#endif

    EXC_TYPE(tstate) = tstate->frame->f_exc_type;
    EXC_VALUE(tstate) = tstate->frame->f_exc_value;
    SET_EXC_TRACEBACK(tstate, tstate->frame->f_exc_traceback);

#if _DEBUG_EXCEPTIONS
    PRINT_STRING("SAVE_GENERATOR_EXCEPTION: Restored: ");
    PRINT_PUBLISHED_EXCEPTION();
#endif

    tstate->frame->f_exc_type = saved_exception_type;
    tstate->frame->f_exc_value = saved_exception_value;
    tstate->frame->f_exc_traceback = (PyObject *)saved_exception_traceback;
#else
    assert(generator->m_exc_state.previous_item == NULL);

    generator->m_exc_state.previous_item = tstate->exc_info;
    tstate->exc_info = (_PyErr_StackItem *)&generator->m_exc_state;
#endif
}

static inline void RESTORE_GENERATOR_EXCEPTION(PyThreadState *tstate, struct Nuitka_GeneratorObject *generator) {
    // When returning from yield, the exception of the frame is preserved, and
    // the one that enters should be there.

#if _DEBUG_EXCEPTIONS
    PRINT_STRING("RESTORE_GENERATOR_EXCEPTION: Replacing :");
    PRINT_PUBLISHED_EXCEPTION();
#endif

#if PYTHON_VERSION < 0x370
#if PYTHON_VERSION < 0x3b0
    PyObject *saved_exception_type = EXC_TYPE(tstate);
#endif
    PyObject *saved_exception_value = EXC_VALUE(tstate);
#if PYTHON_VERSION < 0x3b0
    PyTracebackObject *saved_exception_traceback = EXC_TRACEBACK(tstate);
#endif

    EXC_TYPE(tstate) = tstate->frame->f_exc_type;
    EXC_VALUE(tstate) = tstate->frame->f_exc_value;
    SET_EXC_TRACEBACK(tstate, tstate->frame->f_exc_traceback);

    tstate->frame->f_exc_type = saved_exception_type;
    tstate->frame->f_exc_value = saved_exception_value;
    tstate->frame->f_exc_traceback = (PyObject *)saved_exception_traceback;
#else
    assert(generator->m_exc_state.previous_item != NULL);

    tstate->exc_info = generator->m_exc_state.previous_item;
    generator->m_exc_state.previous_item = NULL;
#endif

#if _DEBUG_EXCEPTIONS
    PRINT_STRING("RESTORE_GENERATOR_EXCEPTION: Restored:");
    PRINT_PUBLISHED_EXCEPTION();
#endif
}

#if 0x300 <= PYTHON_VERSION && PYTHON_VERSION < 0x370
static inline void SAVE_GENERATOR_EXCEPTION_FROM_THREAD(PyThreadState *tstate,
                                                        struct Nuitka_GeneratorObject *generator) {
    PyObject *old_type = EXC_TYPE_F(generator);
    PyObject *old_value = EXC_VALUE_F(generator);
    PyObject *old_tb = EXC_TRACEBACK_F(generator);

    EXC_TYPE_F(generator) = EXC_TYPE(tstate);
    Py_XINCREF(EXC_TYPE_F(generator));
    EXC_VALUE_F(generator) = EXC_VALUE(tstate);
    Py_XINCREF(EXC_VALUE_F(generator));
    ASSIGN_EXC_TRACEBACK_F(generator, EXC_TRACEBACK(tstate));
    Py_XINCREF(EXC_TRACEBACK_F(generator));

    Py_XDECREF(old_type);
    Py_XDECREF(old_value);
    Py_XDECREF(old_tb);
}

static inline void RESUME_GENERATOR_EXCEPTION(PyThreadState *tstate, struct Nuitka_GeneratorObject *generator,
                                              bool throw_flag) {
    if (throw_flag || EXC_TYPE_F(generator) == NULL || EXC_TYPE_F(generator) == Py_None) {
        SAVE_GENERATOR_EXCEPTION_FROM_THREAD(tstate, generator);
    } else {
        SAVE_GENERATOR_EXCEPTION(tstate, generator);
    }
}

static inline void RESTORE_AND_CLEAR_GENERATOR_EXCEPTION(PyThreadState *tstate,
                                                         struct Nuitka_GeneratorObject *generator) {
    assert(generator->m_frame != NULL);

    struct Nuitka_ExceptionStackItem exc_state;

    exc_state.exception_type = EXC_TYPE_F(generator);
    exc_state.exception_value = EXC_VALUE_F(generator);
    exc_state.exception_tb = (PyTracebackObject *)EXC_TRACEBACK_F(generator);

    SET_CURRENT_EXCEPTION(tstate, &exc_state);

    EXC_TYPE_F(generator) = NULL;
    EXC_VALUE_F(generator) = NULL;
    EXC_TRACEBACK_F(generator) = NULL;
}
#endif

// Save and restore C locals in generator heap storage across yields; capacity
// is checked only in debug mode.
#ifndef __NUITKA_NO_ASSERT__
extern void Nuitka_PreserveHeap(size_t capacity, void *dest, ...);
extern void Nuitka_RestoreHeap(size_t capacity, void *source, ...);
#define NUITKA_PRESERVE_HEAP(dest, capacity, ...) Nuitka_PreserveHeap(capacity, dest, __VA_ARGS__)
#define NUITKA_RESTORE_HEAP(source, capacity, ...) Nuitka_RestoreHeap(capacity, source, __VA_ARGS__)
#else
extern void Nuitka_PreserveHeap(void *dest, ...);
extern void Nuitka_RestoreHeap(void *source, ...);
#define NUITKA_PRESERVE_HEAP(dest, capacity, ...) Nuitka_PreserveHeap(dest, __VA_ARGS__)
#define NUITKA_RESTORE_HEAP(source, capacity, ...) Nuitka_RestoreHeap(source, __VA_ARGS__)
#endif

NUITKA_MAY_BE_UNUSED static void STORE_GENERATOR_EXCEPTION(PyThreadState *tstate,
                                                           struct Nuitka_GeneratorObject *generator) {
#if 0x300 <= PYTHON_VERSION && PYTHON_VERSION < 0x370
    SAVE_GENERATOR_EXCEPTION_FROM_THREAD(tstate, generator);
#else
#if PYTHON_VERSION < 0x3b0
    EXC_TYPE_F(generator) = EXC_TYPE(tstate);
    if (EXC_TYPE_F(generator) == Py_None) {
        EXC_TYPE_F(generator) = NULL;
    }
    Py_XINCREF(EXC_TYPE_F(generator));
#endif
    EXC_VALUE_F(generator) = EXC_VALUE(tstate);
    Py_XINCREF(EXC_VALUE_F(generator));
#if PYTHON_VERSION < 0x3b0
    ASSIGN_EXC_TRACEBACK_F(generator, EXC_TRACEBACK(tstate));
    Py_XINCREF(EXC_TRACEBACK_F(generator));
#endif
#endif
}
NUITKA_MAY_BE_UNUSED static void DROP_GENERATOR_EXCEPTION(struct Nuitka_GeneratorObject *generator) {
#if PYTHON_VERSION < 0x3b0
    Py_CLEAR(EXC_TYPE_F(generator));
#endif
    Py_CLEAR(EXC_VALUE_F(generator));
#if PYTHON_VERSION < 0x3b0
    Py_CLEAR(EXC_TRACEBACK_F(generator));
#endif
#if PYTHON_VERSION >= 0x370
    generator->m_exc_state.previous_item = NULL;
#endif
}

#if _DEBUG_REFCOUNTS
extern int count_active_Nuitka_Generator_Type;
extern int count_allocated_Nuitka_Generator_Type;
extern int count_released_Nuitka_Generator_Type;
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
