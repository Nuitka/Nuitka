//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

/** Compiled Coroutines.
 *
 * Unlike in CPython, we have one type for just coroutines, this doesn't do generators
 * nor asyncgen.
 *
 * It strives to be full replacement for normal coroutines.
 *
 */

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"

#include "nuitka/compiled_types_common.h"
#include "nuitka/freelists.h"
#include <structmember.h>
#endif

#if _DEBUG_REFCOUNTS
int count_active_Nuitka_Coroutine_Type = 0;
int count_allocated_Nuitka_Coroutine_Type = 0;
int count_released_Nuitka_Coroutine_Type = 0;
int count_active_Nuitka_CoroutineWrapper_Type = 0;
int count_allocated_Nuitka_CoroutineWrapper_Type = 0;
int count_released_Nuitka_CoroutineWrapper_Type = 0;
int count_active_Nuitka_AIterWrapper_Type = 0;
int count_allocated_Nuitka_AIterWrapper_Type = 0;
int count_released_Nuitka_AIterWrapper_Type = 0;
#endif

static PyObject *_Nuitka_Coroutine_send(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine, uint8_t state,
                                        PyObject *value, bool closing,
                                        struct Nuitka_ExceptionPreservationItem *exception_state);

static Py_hash_t Nuitka_Coroutine_tp_hash(PyObject *self) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

    return coroutine->m_counter;
}

static PyObject *Nuitka_Coroutine_get_name(PyObject *self, void *data) {
    CHECK_OBJECT(self);

    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    return Nuitka_CompiledObject_GetNameRef(self, &coroutine->m_name);
}

static int Nuitka_Coroutine_set_name(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    CHECK_OBJECT_X(value);

    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    return Nuitka_CompiledObject_SetName(self, &coroutine->m_name, value, "__name__ must be set to a string object");
}

static PyObject *Nuitka_Coroutine_get_qualname(PyObject *self, void *data) {
    CHECK_OBJECT(self);

    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    return Nuitka_CompiledObject_GetNameRef(self, &coroutine->m_qualname);
}

static int Nuitka_Coroutine_set_qualname(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    CHECK_OBJECT_X(value);

    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    return Nuitka_CompiledObject_SetName(self, &coroutine->m_qualname, value,
                                         "__qualname__ must be set to a string object");
}

static PyObject *Nuitka_Coroutine_get_cr_await(PyObject *self, void *data) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    return Nuitka_Awaitable_GetDelegate(self, &coroutine->m_yield_from, &coroutine->m_status);
}

static PyObject *Nuitka_Coroutine_get_code(PyObject *self, void *data) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    CHECK_OBJECT(coroutine);
    CHECK_OBJECT(coroutine->m_code_object);

    Py_INCREF(coroutine->m_code_object);
    return (PyObject *)coroutine->m_code_object;
}

static int Nuitka_Coroutine_set_code(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);

    PyThreadState *tstate = PyThreadState_GET();

    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "cr_code is not writable in Nuitka");
    return -1;
}

static PyObject *Nuitka_Coroutine_get_frame(PyObject *self, void *data) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;
    return Nuitka_GetGeneratorFrame(self, &coroutine->m_frame);
}

static int Nuitka_Coroutine_set_frame(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    CHECK_OBJECT_X(value);

    PyThreadState *tstate = PyThreadState_GET();

    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "cr_frame is not writable in Nuitka");
    return -1;
}

// Note: Shared with asyncgen.
static PyObject *_Nuitka_YieldFromCore(PyThreadState *tstate, PyObject *yield_from, PyObject *send_value,
                                       PyObject **returned_value, bool mode) {
    // Send iteration value to the sub-generator, which may be a CPython
    // generator object, something with an iterator next, or a send method,
    // where the latter is only required if values other than "None" need to
    // be passed in.
    CHECK_OBJECT(yield_from);
    CHECK_OBJECT_X(send_value);

    assert(send_value != NULL || HAS_ERROR_OCCURRED(tstate));

    PyObject *retval;

    struct Nuitka_ExceptionPreservationItem exception_state;

    FETCH_ERROR_OCCURRED_STATE(tstate, &exception_state);

    if (HAS_EXCEPTION_STATE(&exception_state)) {
        // Exception, was thrown into us, need to send that to sub-generator.
        // We acquired ownership of the published exception and need to release it potentially.
        retval = _Nuitka_YieldFromPassExceptionTo(tstate, yield_from, &exception_state);

        // TODO: This wants to look at retval most definitely, send_value is going to be NULL.
        if (unlikely(send_value == NULL)) {
            PyObject *error = GET_ERROR_OCCURRED(tstate);

            if (error != NULL && EXCEPTION_MATCH_BOOL_SINGLE(tstate, error, PyExc_StopIteration)) {
                *returned_value = ERROR_GET_STOP_ITERATION_VALUE(tstate);
                assert(!HAS_ERROR_OCCURRED(tstate));

                return NULL;
            }
        }
    } else if (PyGen_CheckExact(yield_from) || PyCoro_CheckExact(yield_from)) {
        retval = Nuitka_PyGen_Send(tstate, (PyGenObject *)yield_from, send_value);
    } else if (send_value == Py_None && Nuitka_CoroutineWrapper_Check(yield_from)) {
        struct Nuitka_CoroutineObject *yield_from_coroutine =
            ((struct Nuitka_CoroutineWrapperObject *)yield_from)->m_coroutine;

        Py_INCREF_IMMORTAL(Py_None);

        struct Nuitka_ExceptionPreservationItem no_exception_state;
        INIT_ERROR_OCCURRED_STATE(&no_exception_state);

        retval = _Nuitka_Coroutine_send(tstate, yield_from_coroutine,
                                        Nuitka_TryEnterGenerator(&yield_from_coroutine->m_status, false), Py_None,
                                        mode ? false : true, &no_exception_state);
    } else if (send_value == Py_None && Py_TYPE(yield_from)->tp_iternext != NULL) {
        retval = Py_TYPE(yield_from)->tp_iternext(yield_from);
    } else {
        NUITKA_PRINT_SLOW_PATH_OBJECT("coroutine yield_from send", yield_from);

        retval = PyObject_CallMethodObjArgs(yield_from, const_str_plain_send, send_value, NULL);
    }

    // Check the sub-generator result
    if (retval == NULL) {
        PyObject *error = GET_ERROR_OCCURRED(tstate);

        if (error == NULL) {
            Py_INCREF_IMMORTAL(Py_None);
            *returned_value = Py_None;
        } else if (likely(EXCEPTION_MATCH_BOOL_SINGLE(tstate, error, PyExc_StopIteration))) {
            // The sub-generator has given an exception. In case of
            // StopIteration, we need to check the value, as it is going to be
            // the expression value of this "yield from", and we are done. All
            // other errors, we need to raise.
            *returned_value = ERROR_GET_STOP_ITERATION_VALUE(tstate);
            assert(!HAS_ERROR_OCCURRED(tstate));

            assert(*returned_value != NULL);
        } else {
            *returned_value = NULL;
        }

        return NULL;
    } else {
        assert(!HAS_ERROR_OCCURRED(tstate));
        return retval;
    }
}

static PyObject *_Nuitka_CallCoroutineCodeC(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine,
                                            PyObject *send_value, bool throw_flag) {
#if PYTHON_VERSION < 0x370
    if (coroutine->m_frame != NULL) {
        RESUME_COROUTINE_EXCEPTION(tstate, coroutine, throw_flag);
    }

    PyObject *result = ((coroutine_code)coroutine->m_code)(tstate, coroutine, send_value);

    if (result == NULL && coroutine->m_yield_from == NULL && coroutine->m_frame != NULL) {
        RESTORE_AND_CLEAR_COROUTINE_EXCEPTION(tstate, coroutine);
    }

    return result;
#else
    assert(coroutine->m_exc_state.previous_item == NULL);

    coroutine->m_exc_state.previous_item = tstate->exc_info;
    tstate->exc_info = (_PyErr_StackItem *)&coroutine->m_exc_state;

#if PYTHON_VERSION >= 0x390
    if (throw_flag) {
        CHAIN_EXCEPTION_STACK_ITEM(tstate);
    }
#else
    NUITKA_UNREFERENCED_PARAMETER(throw_flag);
#endif

    PyObject *result = ((coroutine_code)coroutine->m_code)(tstate, coroutine, send_value);

    tstate->exc_info = coroutine->m_exc_state.previous_item;
    coroutine->m_exc_state.previous_item = NULL;

    return result;
#endif
}

static PyObject *_Nuitka_YieldFromCoroutineCore(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine,
                                                PyObject *send_value, bool mode) {
    CHECK_OBJECT(coroutine);
    CHECK_OBJECT_X(send_value);

#if PYTHON_VERSION < 0x370
    PyObject *yield_from = coroutine->m_yield_from;
    bool preserve_exception = coroutine->m_yield_from_exception_preserving;

    CHECK_OBJECT(yield_from);

    // Need to make it unaccessible while using it.
    coroutine->m_yield_from = NULL;

    if (preserve_exception) {
        SAVE_COROUTINE_EXCEPTION(tstate, coroutine);
    } else {
        SAVE_COROUTINE_EXCEPTION_FROM_THREAD(tstate, coroutine);
    }

    PyObject *returned_value;
    PyObject *yielded = _Nuitka_YieldFromCore(tstate, yield_from, send_value, &returned_value, mode);

    if (yielded != NULL) {
        if (preserve_exception) {
            SAVE_COROUTINE_EXCEPTION(tstate, coroutine);
        } else {
            RESTORE_AND_CLEAR_COROUTINE_EXCEPTION(tstate, coroutine);
        }

        coroutine->m_yield_from = yield_from;

        return yielded;
    }

    assert(coroutine->m_yield_from == NULL);
    Py_DECREF(yield_from);

    yielded = ((coroutine_code)coroutine->m_code)(tstate, coroutine, returned_value);

    if (yielded == NULL && coroutine->m_yield_from == NULL) {
        RESTORE_AND_CLEAR_COROUTINE_EXCEPTION(tstate, coroutine);
    }

    return yielded;
#else
    PyObject *yield_from = Nuitka_SwapYieldFrom((PyObject *)coroutine, &coroutine->m_yield_from, NULL);
    CHECK_OBJECT(yield_from);

    // Before yielding to an inner coroutine, swap the outer coroutine's
    // exception onto the thread state so that sys.exc_info() can see it
    SAVE_COROUTINE_EXCEPTION(tstate, coroutine);

    PyObject *returned_value;
    PyObject *yielded = _Nuitka_YieldFromCore(tstate, yield_from, send_value, &returned_value, mode);

    RESTORE_COROUTINE_EXCEPTION(tstate, coroutine);

    if (yielded == NULL) {
        assert(coroutine->m_yield_from == NULL);
        Py_DECREF(yield_from);

        yielded = _Nuitka_CallCoroutineCodeC(tstate, coroutine, returned_value, false);
    } else {
        assert(coroutine->m_yield_from == NULL);
        Nuitka_SwapYieldFrom((PyObject *)coroutine, &coroutine->m_yield_from, yield_from);
    }

    return yielded;
#endif
}

#if _DEBUG_COROUTINE
NUITKA_MAY_BE_UNUSED static void _PRINT_COROUTINE_STATUS(char const *descriptor, char const *context,
                                                         struct Nuitka_CoroutineObject *coroutine) {
    char const *status;

    switch (Nuitka_Coroutine_GetState(coroutine)) {
    case status_Finished:
        status = "(finished)";
        break;
    case status_Executing:
        status = "(running)";
        break;
    case status_Suspended:
        status = "(suspended)";
        break;
    case status_Unused:
        status = "(unused)";
        break;
    default:
        status = "(ILLEGAL)";
        break;
    }

    PRINT_STRING(descriptor);
    PRINT_STRING(" : ");
    PRINT_STRING(context);
    PRINT_STRING(" ");
    PRINT_ITEM((PyObject *)coroutine);
    PRINT_STRING(" ");
    PRINT_REFCOUNT((PyObject *)coroutine);
    PRINT_STRING(status);
    PRINT_NEW_LINE();
}

#define PRINT_COROUTINE_STATUS(context, coroutine) _PRINT_COROUTINE_STATUS(__FUNCTION__, context, coroutine)

#endif

static PyObject *Nuitka_YieldFromCoroutineNext(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine) {
    CHECK_OBJECT(coroutine);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
    PRINT_NEW_LINE();
#endif
    PyObject *result = _Nuitka_YieldFromCoroutineCore(tstate, coroutine, Py_None, true);
#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Leave", coroutine);
    PRINT_CURRENT_EXCEPTION();
    PRINT_NEW_LINE();
#endif
    return result;
}

static PyObject *Nuitka_YieldFromCoroutineInitial(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine,
                                                  PyObject *send_value) {
    CHECK_OBJECT(coroutine);
    CHECK_OBJECT_X(send_value);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
    PRINT_NEW_LINE();
#endif
    PyObject *result = _Nuitka_YieldFromCoroutineCore(tstate, coroutine, send_value, false);
#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Leave", coroutine);
    PRINT_CURRENT_EXCEPTION();
    PRINT_NEW_LINE();
#endif
    return result;
}

#if PYTHON_VERSION >= 0x352 || !defined(_NUITKA_FULL_COMPAT)
static void Nuitka_Coroutine_SetReuseError(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine) {
#if defined(_NUITKA_FULL_COMPAT)
    NUITKA_UNREFERENCED_PARAMETER(coroutine);
    SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_RuntimeError, "cannot reuse already awaited coroutine");
#else
    PyObject *qualname = Nuitka_CompiledObject_GetNameRef((PyObject *)coroutine, &coroutine->m_qualname);
    PyObject *message = Nuitka_String_FromFormat("cannot reuse already awaited compiled_coroutine %U", qualname);
    Py_DECREF(qualname);
    if (message != NULL) {
        SET_CURRENT_EXCEPTION_TYPE0_VALUE1(tstate, PyExc_RuntimeError, message);
        ADD_CURRENT_EXCEPTION_CONTEXT(tstate);
    }
#endif
}
#endif

// This function is called when sending a value or exception to be handled in the coroutine.
// Note:
//   Exception state is passed for ownership and must be released before returning; it may
//   be empty, and if non-empty will not necessarily be normalized.
static PySendResult _Nuitka_Coroutine_sendR(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine,
                                            uint8_t state, PyObject *value, bool closing,
                                            struct Nuitka_ExceptionPreservationItem *exception_state,
                                            PyObject **result) {
    CHECK_OBJECT(coroutine);
    assert(Nuitka_Coroutine_Check((PyObject *)coroutine));
    CHECK_EXCEPTION_STATE_X(exception_state);
    CHECK_OBJECT_X(value);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
    PRINT_COROUTINE_STRING("closing", closing ? "(closing) " : "(not closing) ");
    PRINT_COROUTINE_VALUE("value", value);
    PRINT_EXCEPTION_STATE(exception_state);
    PRINT_CURRENT_EXCEPTION();
    PRINT_NEW_LINE();
#endif

    // Not both a value and an exception please.
    if (value != NULL) {
        ASSERT_EMPTY_EXCEPTION_STATE(exception_state);
    }

    if (state == status_Unused && value != NULL && value != Py_None) {
        FT_ATOMIC_STORE_UINT8(coroutine->m_status, status_Unused);
        Py_DECREF(value);

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError,
                                        "can't send non-None value to a just-started coroutine");
        return PYGEN_ERROR;
    }

    if (state != status_Finished) {
        if (state == status_Executing) {
            Py_XDECREF(value);
            RELEASE_ERROR_OCCURRED_STATE_X(exception_state);

            SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_ValueError, "coroutine already executing");
            return PYGEN_ERROR;
        }

        Nuitka_ThreadStateFrameType *return_frame = _Nuitka_GetThreadStateFrame(tstate);

        if (state == status_Unused) {
            assert(coroutine->m_resume_frame == NULL);

            // Value will not be used, can only be Py_None or NULL.
            Py_XDECREF(value);
            value = NULL;
        } else {
            assert(coroutine->m_resume_frame);
            pushFrameStackGenerator(tstate, coroutine->m_resume_frame);

            coroutine->m_resume_frame = NULL;
        }

        if (coroutine->m_frame != NULL) {
            Nuitka_Frame_MarkAsExecuting(coroutine->m_frame);
        }

        // Check for thrown exception, publish it to the coroutine code.
        if (unlikely(HAS_EXCEPTION_STATE(exception_state))) {
            assert(value == NULL);

            // Transfer exception ownership to published.
            RESTORE_ERROR_OCCURRED_STATE(tstate, exception_state);
        }

#if _DEBUG_COROUTINE
        PRINT_COROUTINE_STATUS("Switching to coroutine", coroutine);
        PRINT_COROUTINE_VALUE("value", value);
        PRINT_CURRENT_EXCEPTION();
        PRINT_NEW_LINE();
#endif

        PyObject *yielded;

        if (coroutine->m_yield_from == NULL) {
            yielded = _Nuitka_CallCoroutineCodeC(tstate, coroutine, value, HAS_ERROR_OCCURRED(tstate));
        } else {
            // This does not release the value if any, so we need to do it afterwards.
            yielded = Nuitka_YieldFromCoroutineInitial(tstate, coroutine, value);
            Py_XDECREF(value);
        }

        // If the coroutine returns with m_yield_from set, it wants us to yield
        // from that value from now on.
        while (yielded == NULL && coroutine->m_yield_from != NULL) {
            yielded = Nuitka_YieldFromCoroutineNext(tstate, coroutine);
        }

        // Remove the back frame from coroutine if it's there.
        if (coroutine->m_frame) {
            assertFrameObject(coroutine->m_frame);

            Py_CLEAR(coroutine->m_frame->m_frame.f_back);

            // Remember where to resume from.
            coroutine->m_resume_frame = _Nuitka_GetThreadStateFrame(tstate);
        }

        // Return back to the frame that called us.
        _Nuitka_GeneratorPopFrame(tstate, return_frame);

#if _DEBUG_COROUTINE
        PRINT_COROUTINE_STATUS("Returned from coroutine", coroutine);
#endif

#ifndef __NUITKA_NO_ASSERT__
        if (return_frame) {
            assertThreadFrameObject(return_frame);
        }
#endif

        if (yielded == NULL) {
#if _DEBUG_COROUTINE
            PRINT_COROUTINE_STATUS("finishing from yield", coroutine);
            PRINT_COROUTINE_STRING("closing", closing ? "(closing) " : "(not closing) ");
            PRINT_STRING("-> finishing coroutine sets status_Finished\n");
            PRINT_COROUTINE_VALUE("return_value", coroutine->m_returned);
            PRINT_CURRENT_EXCEPTION();
            PRINT_NEW_LINE();
#endif
#if PYTHON_VERSION >= 0x370
            DROP_COROUTINE_EXCEPTION(coroutine);
#endif

            Nuitka_Awaitable_ReleaseFrame((PyObject *)coroutine, &coroutine->m_frame);

            // Closure finalizers must see a closed coroutine, even on return.
            *result = coroutine->m_returned;
            coroutine->m_returned = NULL;
            FT_ATOMIC_STORE_UINT8(coroutine->m_status, status_Finished);
            Nuitka_Generator_ReleaseClosure(coroutine->m_closure, &coroutine->m_closure_given);

            if (*result != NULL) {
#if _DEBUG_COROUTINE
                PRINT_COROUTINE_STATUS("Return value to exception set", coroutine);
                PRINT_CURRENT_EXCEPTION();
                PRINT_NEW_LINE();
#endif
                return PYGEN_RETURN;
            } else {
                PyObject *error = GET_ERROR_OCCURRED(tstate);

                if (error == NULL) {
                    return PYGEN_RETURN;
                } else if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, error, PyExc_StopIteration)) {
                    RAISE_RUNTIME_ERROR_RAISED_STOP_ITERATION(tstate, "coroutine raised StopIteration");

#if _DEBUG_COROUTINE
                    PRINT_COROUTINE_STATUS("Leave with exception set", coroutine);
                    PRINT_CURRENT_EXCEPTION();
                    PRINT_NEW_LINE();
#endif
                }

                return PYGEN_ERROR;
            }
        } else {
            *result = yielded;
            Nuitka_Awaitable_Suspend(&coroutine->m_status, coroutine->m_frame);
            return PYGEN_NEXT;
        }
    } else {
        Py_XDECREF(value);

        // Release exception if any, we are finished with it and will raise another.
        RELEASE_ERROR_OCCURRED_STATE_X(exception_state);

        assert(state == status_Finished);
        // This check got added in Python 3.5.2 only. It's good to do it, but
        // not fully compatible, therefore guard it.
#if PYTHON_VERSION >= 0x352 || !defined(_NUITKA_FULL_COMPAT)
        if (closing == false) {
#if _DEBUG_COROUTINE
            PRINT_COROUTINE_STATUS("Finished coroutine sent into -> RuntimeError", coroutine);
            PRINT_NEW_LINE();
#endif
            Nuitka_Coroutine_SetReuseError(tstate, coroutine);

            return PYGEN_ERROR;
        } else
#endif
        {
            *result = NULL;
            return PYGEN_RETURN;
        }
    }
}

static PyObject *_Nuitka_Coroutine_send(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine, uint8_t state,
                                        PyObject *value, bool closing,
                                        struct Nuitka_ExceptionPreservationItem *exception_state) {

    PyObject *result;
    PySendResult res = _Nuitka_Coroutine_sendR(tstate, coroutine, state, value, closing, exception_state, &result);

    switch (res) {
    case PYGEN_RETURN:
        if (result != NULL) {
            if (result != Py_None) {
                Nuitka_SetStopIterationValue(tstate, result);
            }

            Py_DECREF(result);
        }

        return NULL;
    case PYGEN_NEXT:
        return result;
    case PYGEN_ERROR:
        return NULL;
    default:
        NUITKA_CANNOT_GET_HERE("invalid _Nuitka_Coroutine_sendR result");
    }
}

static PyObject *_Nuitka_Coroutine_send_api(struct Nuitka_CoroutineObject *coroutine, PyObject *value) {
    CHECK_OBJECT(coroutine);
    CHECK_OBJECT(value);

    // We need to transfer ownership of the sent value.
    Py_INCREF(value);

    PyThreadState *tstate = PyThreadState_GET();

    struct Nuitka_ExceptionPreservationItem exception_state;
    INIT_ERROR_OCCURRED_STATE(&exception_state);

    PyObject *result = _Nuitka_Coroutine_send(tstate, coroutine, Nuitka_TryEnterGenerator(&coroutine->m_status, false),
                                              value, false, &exception_state);

    if (result == NULL) {
        if (HAS_ERROR_OCCURRED(tstate) == false) {
            SET_CURRENT_EXCEPTION_STOP_ITERATION_EMPTY(tstate);
        }
    }

    return result;
}

static PyObject *Nuitka_Coroutine_send(PyObject *coroutine_obj, PyObject *value) {
    return _Nuitka_Coroutine_send_api((struct Nuitka_CoroutineObject *)coroutine_obj, value);
}

// Note: Used by compiled frames.
static PyObject *_Nuitka_Coroutine_close(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine) {
#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
#endif
    CHECK_OBJECT(coroutine);

    uint8_t state = Nuitka_TryEnterGenerator(&coroutine->m_status, false);
    if (state == status_Unused) {
#if PYTHON_VERSION == 0x3c0
        coroutine->m_closed_before_start = true;
#endif
        FT_ATOMIC_STORE_UINT8(coroutine->m_status, status_Finished);

        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }

    if (state == status_Suspended || state == status_Executing) {
        struct Nuitka_ExceptionPreservationItem exception_state;
        SET_EXCEPTION_PRESERVATION_STATE_FROM_ARGS(tstate, &exception_state, PyExc_GeneratorExit, NULL, NULL);

        PyObject *result = _Nuitka_Coroutine_send(tstate, coroutine, state, NULL, true, &exception_state);

        if (unlikely(result)) {
            Py_DECREF(result);

            SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "coroutine ignored GeneratorExit");
            return NULL;
        }

        return Nuitka_GetGeneratorCloseResult(tstate);
    }

    Py_INCREF_IMMORTAL(Py_None);
    return Py_None;
}

static PyObject *_Nuitka_Coroutine_close_api(struct Nuitka_CoroutineObject *coroutine, PyObject *args) {
    return _Nuitka_Coroutine_close(PyThreadState_GET(), coroutine);
}

static PyObject *Nuitka_Coroutine_close(PyObject *coroutine_obj, PyObject *args) {
    return _Nuitka_Coroutine_close_api((struct Nuitka_CoroutineObject *)coroutine_obj, args);
}

static bool _Nuitka_Generator_check_throw(PyThreadState *tstate,
                                          struct Nuitka_ExceptionPreservationItem *exception_state);

static void Nuitka_Awaitable_SetExecutingError(PyThreadState *tstate, PyObject *owner) {
    SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_ValueError,
                                                 Nuitka_Coroutine_Check(owner) ? "coroutine already executing"
                                                                               : "async generator already executing");
}

static bool Nuitka_DelegateAwaitableThrow(PyThreadState *tstate, PyObject *owner, PyObject **slot,
                                          struct Nuitka_FrameObject **frame, uint8_t *status, uint8_t *state,
                                          bool close_on_genexit, PyObject *args,
                                          struct Nuitka_ExceptionPreservationItem *exception_state, PyObject **result) {
    PyObject *delegate = *slot;

    if (*frame != NULL) {
        Nuitka_Frame_MarkAsExecuting(*frame);
    }

    if (close_on_genexit &&
        (args != NULL ? EXCEPTION_MATCH_BOOL_SINGLE(tstate, PyTuple_GET_ITEM(args, 0), PyExc_GeneratorExit)
                      : EXCEPTION_STATE_MATCH_BOOL_SINGLE(tstate, exception_state, PyExc_GeneratorExit))) {
        // An invalid throw can still leave the await suspended after close().
        if (!Nuitka_gen_close_iter(tstate, delegate)) {
            RELEASE_ERROR_OCCURRED_STATE_X(exception_state);
            FETCH_ERROR_OCCURRED_STATE(tstate, exception_state);
        }
        return false;
    }

    PyObject *ret;
    if (Nuitka_Generator_Check(delegate)) {
        ret = Nuitka_Generator_throw2_impl(tstate, (struct Nuitka_GeneratorObject *)delegate, args, exception_state);
    } else if (Nuitka_Coroutine_Check(delegate)) {
        ret = Nuitka_Coroutine_throw2_impl(tstate, (struct Nuitka_CoroutineObject *)delegate, args, exception_state);
#if NUITKA_UNCOMPILED_THROW_INTEGRATION
    } else if (args == NULL && (PyGen_CheckExact(delegate) || PyCoro_CheckExact(delegate))) {
        ret = Nuitka_UncompiledGenerator_throw(tstate, (PyGenObject *)delegate, close_on_genexit, exception_state);
#endif
    } else if (Nuitka_CoroutineWrapper_Check(delegate)) {
        struct Nuitka_CoroutineObject *coroutine = ((struct Nuitka_CoroutineWrapperObject *)delegate)->m_coroutine;
        ret = Nuitka_Coroutine_throw2_impl(tstate, coroutine, args, exception_state);
#if PYTHON_VERSION >= 0x360
    } else if (args == NULL && Nuitka_AsyncgenAsend_Check(delegate)) {
        ret = _Nuitka_AsyncgenAsend_throw2(tstate, (struct Nuitka_AsyncgenAsendObject *)delegate, exception_state);
#endif
    } else {
        NUITKA_PRINT_SLOW_PATH_OBJECT("awaitable yield_from throw", delegate);
#if PYTHON_VERSION < 0x3f0
        // Before 3.15 a throw property can close or resume the owner. Its
        // result need not keep the delegate alive during the subsequent call.
        Py_INCREF(delegate);
        Nuitka_Awaitable_Suspend(status, *frame);
#endif
        PyObject *meth = LOOKUP_ATTRIBUTE(tstate, delegate, const_str_plain_throw);
        if (unlikely(meth == NULL && !CHECK_AND_CLEAR_ATTRIBUTE_ERROR_OCCURRED(tstate))) {
            RELEASE_ERROR_OCCURRED_STATE_X(exception_state);
#if PYTHON_VERSION < 0x3f0
            Py_DECREF(delegate);
#else
            Nuitka_Awaitable_Suspend(status, *frame);
#endif
            return true;
        }
#if PYTHON_VERSION < 0x3f0
        *state = Nuitka_TryEnterGenerator(status, meth != NULL);
        if (unlikely(*state == status_Executing)) {
            Py_XDECREF(meth);
            Py_DECREF(delegate);
            RELEASE_ERROR_OCCURRED_STATE_X(exception_state);
            Nuitka_Awaitable_SetExecutingError(tstate, owner);
            return true;
        }

        if (*state == status_Suspended && *frame != NULL) {
            Nuitka_Frame_MarkAsExecuting(*frame);
        }
#endif
        if (unlikely(meth == NULL)) {
#if PYTHON_VERSION < 0x3f0
            Py_DECREF(delegate);
#endif
            return false;
        }

        if (args != NULL) {
            ret = CALL_FUNCTION_WITH_POS_ARGS(tstate, meth, args);
        } else {
            ret = Nuitka_CallGeneratorThrowMethod(meth, exception_state);
        }
#if PYTHON_VERSION < 0x3f0
        // A lookup that closed the owner only borrows it for the call.
        if (*state == status_Finished) {
            FT_ATOMIC_STORE_UINT8(*status, status_Finished);
        }
#endif
        Py_DECREF(meth);
#if PYTHON_VERSION < 0x3f0
        Py_DECREF(delegate);
#endif
        RELEASE_ERROR_OCCURRED_STATE_X(exception_state);
    }

    if (ret != NULL) {
        if (*state == status_Suspended) {
            Nuitka_Awaitable_Suspend(status, *frame);
        }
        *result = ret;
        return true;
    }

    INIT_ERROR_OCCURRED_STATE(exception_state);
    if (!Nuitka_PyGen_FetchStopIterationValue(tstate, result)) {
        FETCH_ERROR_OCCURRED_STATE(tstate, exception_state);
    }
    return false;
}

static void Nuitka_Awaitable_ReleaseClaim(uint8_t *status, struct Nuitka_FrameObject **frame, uint8_t state) {
    if (state == status_Suspended) {
        Nuitka_Awaitable_Suspend(status, *frame);
    } else if (state == status_Unused) {
        FT_ATOMIC_STORE_UINT8(*status, status_Unused);
    }
}

// On return true, result is the final value or error. Otherwise the caller
// must continue the same operation with send, retaining its execution claim.
static bool Nuitka_Awaitable_HandleThrow(PyThreadState *tstate, PyObject *owner, PyObject **slot,
                                         struct Nuitka_FrameObject **frame, uint8_t *status, uint8_t *state,
                                         bool close_on_genexit, PyObject *args,
                                         struct Nuitka_ExceptionPreservationItem *exception_state, PyObject **result) {
    *result = NULL;
    *state = Nuitka_TryEnterGenerator(status, false);
#if PYTHON_VERSION >= 0x3f0
    if (unlikely(*state == status_Executing)) {
        RELEASE_ERROR_OCCURRED_STATE_X(exception_state);
        Nuitka_Awaitable_SetExecutingError(tstate, owner);
        return true;
    }
#endif
    if (*state == status_Suspended && *slot != NULL &&
        Nuitka_DelegateAwaitableThrow(tstate, owner, slot, frame, status, state, close_on_genexit, args,
                                      exception_state, result)) {
        return true;
    }

#if PYTHON_VERSION < 0x3c0
    if (*result == NULL) {
#else
    if (*result == NULL && !HAS_EXCEPTION_STATE(exception_state)) {
#endif
#if PYTHON_VERSION < 0x3f0
        // Until 3.15 an exception constructor can resume or close the owner.
        Nuitka_Awaitable_ReleaseClaim(status, frame, *state);
#endif
#if PYTHON_VERSION < 0x3c0
        bool valid = _Nuitka_Generator_check_throw(tstate, exception_state);
#else
        bool valid = _Nuitka_Generator_make_throw_exception_state(tstate, exception_state, args);
#endif
        if (unlikely(!valid)) {
#if PYTHON_VERSION >= 0x3f0
            Nuitka_Awaitable_ReleaseClaim(status, frame, *state);
#endif
            return true;
        }

#if PYTHON_VERSION < 0x3f0
        *state = Nuitka_TryEnterGenerator(status, false);
        if (*state == status_Suspended && *frame != NULL) {
            Nuitka_Frame_MarkAsExecuting(*frame);
        }
#endif
    }

    // Finalizers must see an executing owner with no delegate. Leaving it
    // attached would also repeat a failed throw lookup in the send path.
    if (*state == status_Suspended && *slot != NULL) {
        PyObject *old = Nuitka_SwapYieldFrom(owner, slot, NULL);
        Py_DECREF(old);
    }

    return false;
}

static PyObject *Nuitka_Coroutine_throw2_impl(PyThreadState *tstate, struct Nuitka_CoroutineObject *coroutine,
                                              PyObject *args,
                                              struct Nuitka_ExceptionPreservationItem *exception_state) {
    CHECK_OBJECT(coroutine);
    assert(Nuitka_Coroutine_Check((PyObject *)coroutine));
    assert((args == NULL) == HAS_EXCEPTION_STATE(exception_state));
    CHECK_EXCEPTION_STATE_X(exception_state);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
    PRINT_EXCEPTION_STATE(exception_state);
    PRINT_NEW_LINE();
#endif

    uint8_t state;
    PyObject *value;
    if (Nuitka_Awaitable_HandleThrow(tstate, (PyObject *)coroutine, &coroutine->m_yield_from, &coroutine->m_frame,
                                     &coroutine->m_status, &state, true, args, exception_state, &value)) {
        return value;
    }

    if (state == status_Suspended || state == status_Executing || value != NULL) {
        return _Nuitka_Coroutine_send(tstate, coroutine, state, value, false, exception_state);
    } else if (state == status_Finished) {
#if PYTHON_VERSION >= 0x352 || !defined(_NUITKA_FULL_COMPAT)
        Nuitka_Coroutine_SetReuseError(tstate, coroutine);
        RELEASE_ERROR_OCCURRED_STATE(exception_state);
#else
        RESTORE_ERROR_OCCURRED_STATE(tstate, exception_state);
#endif

        return NULL;
    } else {
        _Nuitka_Generator_add_throw_traceback_frame(tstate, exception_state, coroutine->m_code_object,
                                                    coroutine->m_module);

        RESTORE_ERROR_OCCURRED_STATE(tstate, exception_state);

#if _DEBUG_COROUTINE
        PRINT_COROUTINE_STATUS("Finishing from exception", coroutine);
        PRINT_NEW_LINE();
#endif

        FT_ATOMIC_STORE_UINT8(coroutine->m_status, status_Finished);

        return NULL;
    }
}

static PyObject *_Nuitka_Coroutine_throw_api(struct Nuitka_CoroutineObject *coroutine, PyObject *args) {
    CHECK_OBJECT(coroutine);
    CHECK_OBJECT_DEEP(args);

    if (unlikely(!Nuitka_Generator_CheckThrowArgs(args, "throw"))) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();
    struct Nuitka_ExceptionPreservationItem exception_state;
    PyObject *delegate_args = Nuitka_Generator_InitThrow(tstate, &exception_state, args);
    PyObject *result = Nuitka_Coroutine_throw2_impl(tstate, coroutine, delegate_args, &exception_state);

    if (result == NULL) {
        if (HAS_ERROR_OCCURRED(tstate) == false) {
            SET_CURRENT_EXCEPTION_STOP_ITERATION_EMPTY(tstate);
        }
    }

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Leave", coroutine);
    PRINT_COROUTINE_VALUE("args", args);
    PRINT_COROUTINE_VALUE("return value", result);
    PRINT_CURRENT_EXCEPTION();
#endif

    return result;
}

static PyObject *Nuitka_Coroutine_throw(PyObject *coroutine_obj, PyObject *args) {
    return _Nuitka_Coroutine_throw_api((struct Nuitka_CoroutineObject *)coroutine_obj, args);
}

static PyObject *Nuitka_Coroutine_tp_repr(PyObject *self) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

    CHECK_OBJECT(self);

    return Nuitka_CompiledObject_FormatRepr(self, &coroutine->m_qualname, "<compiled_coroutine object %U at %p>", self);
}

static int Nuitka_Coroutine_tp_traverse(PyObject *self, visitproc visit, void *arg) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

    CHECK_OBJECT_GC_TRAVERSE(self);

    // We deliberately skip __name__ and __qualname__ since plain strings cannot participate in cycles.
    Py_VISIT(coroutine->m_yield_from);
    Py_VISIT(coroutine->m_frame);

    for (Py_ssize_t i = 0; i < coroutine->m_closure_given; i++) {
        Py_VISIT(coroutine->m_closure[i]);
    }

#if PYTHON_VERSION >= 0x370
    Py_VISIT(coroutine->m_exc_state.exception_value);
#endif
    Py_VISIT(coroutine->m_returned);

    return 0;
}

static struct Nuitka_CoroutineWrapperObject *free_list_coro_wrappers = NULL;
static int free_list_coro_wrappers_count = 0;
NUITKA_FREELIST_DECLARE_LOCK(free_list_coro_wrappers)

static PyObject *Nuitka_Coroutine_await(PyObject *self) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

    CHECK_OBJECT(self);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
    PRINT_NEW_LINE();
#endif

#if _DEBUG_REFCOUNTS
    count_active_Nuitka_CoroutineWrapper_Type += 1;
    count_allocated_Nuitka_CoroutineWrapper_Type += 1;
#endif

    struct Nuitka_CoroutineWrapperObject *result;

    allocateFromFreeListFixed(free_list_coro_wrappers, struct Nuitka_CoroutineWrapperObject,
                              Nuitka_CoroutineWrapper_Type);

    if (unlikely(result == NULL)) {
        return NULL;
    }

    result->m_coroutine = coroutine;
    Py_INCREF(result->m_coroutine);

    Nuitka_GC_Track(result);

    return (PyObject *)result;
}

#if PYTHON_VERSION >= 0x3a0
static PySendResult _Nuitka_Coroutine_am_send(PyObject *self, PyObject *arg, PyObject **result) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
#endif
    *result = NULL;
    PyThreadState *tstate = PyThreadState_GET();

    // We need to transfer ownership of the sent value.
    Py_INCREF(arg);

    struct Nuitka_ExceptionPreservationItem exception_state;
    INIT_ERROR_OCCURRED_STATE(&exception_state);

    PySendResult res = _Nuitka_Coroutine_sendR(tstate, coroutine, Nuitka_TryEnterGenerator(&coroutine->m_status, false),
                                               arg, false, &exception_state, result);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Leave", coroutine);
    PRINT_COROUTINE_VALUE("result", *result);
    PRINT_NEW_LINE();
#endif
    return res;
}
#endif

static void Nuitka_Coroutine_tp_finalize(PyObject *self) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

    if (Nuitka_Coroutine_GetState(coroutine) != status_Suspended) {
        return;
    }

    PyThreadState *tstate = PyThreadState_GET();

    struct Nuitka_ExceptionPreservationItem saved_exception_state;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception_state);

    PyObject *close_result = _Nuitka_Coroutine_close(tstate, coroutine);

    if (unlikely(close_result == NULL)) {
        Nuitka_WriteUnraisable(tstate, (PyObject *)coroutine);
    } else {
        Py_DECREF(close_result);
    }

    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception_state);
}

#define MAX_COROUTINE_FREE_LIST_COUNT 100
static struct Nuitka_CoroutineObject *free_list_coroutines = NULL;
static int free_list_coroutines_count = 0;
NUITKA_FREELIST_DECLARE_LOCK(free_list_coroutines)

static void Nuitka_Coroutine_tp_dealloc(PyObject *self) {
    struct Nuitka_CoroutineObject *coroutine = (struct Nuitka_CoroutineObject *)self;

#if _DEBUG_REFCOUNTS
    count_active_Nuitka_Coroutine_Type -= 1;
    count_released_Nuitka_Coroutine_Type += 1;
#endif
    if (coroutine->m_weakrefs != NULL) {
        Nuitka_GC_UnTrack(coroutine);

        // TODO: Avoid API call and make this our own function to reuse the
        // pattern of temporarily untracking the value or maybe even to avoid
        // the need to do it. It may also be a lot of work to do that though
        // and maybe having weakrefs is uncommon.
        PyObject_ClearWeakRefs((PyObject *)coroutine);

        Nuitka_GC_Track(coroutine);
    }

    if (Nuitka_CallFinalizerFromDealloc((PyObject *)coroutine) == false) {
        return;
    }

    // Now it is safe to release references and memory for it.
    Nuitka_GC_UnTrack(coroutine);

#if _DEBUG_COROUTINE
    PRINT_COROUTINE_STATUS("Enter", coroutine);
    PRINT_NEW_LINE();
#endif

    Nuitka_Generator_ReleaseClosure(coroutine->m_closure, &coroutine->m_closure_given);

#if PYTHON_VERSION >= 0x370
    Py_XDECREF(coroutine->m_origin);
    coroutine->m_origin = NULL;
#endif

    if (coroutine->m_frame) {
#if 0x300 <= PYTHON_VERSION && PYTHON_VERSION < 0x370
        DROP_COROUTINE_EXCEPTION(coroutine);
#endif

        struct Nuitka_FrameObject *release_frame = coroutine->m_frame;
        coroutine->m_frame = NULL;

        Nuitka_SetFrameGenerator(release_frame, NULL);
        Nuitka_FrameCache_ReleaseGeneratorFrame(release_frame);
    }

    Py_DECREF(coroutine->m_name);
    Py_DECREF(coroutine->m_qualname);

    // TODO: Maybe push this into the freelist code and do
    // it on allocation.
    _PyGC_CLEAR_FINALIZED((PyObject *)coroutine);

#if PYTHON_VERSION >= 0x370
    DROP_COROUTINE_EXCEPTION(coroutine);
#endif

    releaseToFreeList(free_list_coroutines, coroutine, MAX_COROUTINE_FREE_LIST_COUNT);
}

// TODO: Set "__doc__" automatically for method clones of compiled types from
// the documentation of built-in original type.
static PyMethodDef Nuitka_Coroutine_methods[] = {{"send", (PyCFunction)Nuitka_Coroutine_send, METH_O, NULL},
                                                 {"throw", (PyCFunction)Nuitka_Coroutine_throw, METH_VARARGS, NULL},
                                                 {"close", (PyCFunction)Nuitka_Coroutine_close, METH_NOARGS, NULL},
                                                 {NULL}};

static PyObject *Nuitka_Coroutine_get_running(PyObject *self, void *data) {
    uint8_t state = Nuitka_Coroutine_GetState((struct Nuitka_CoroutineObject *)self);
    return Py_NewRef_IMMORTAL(BOOL_FROM(state == status_Executing));
}

#if PYTHON_VERSION >= 0x3b0
static PyObject *Nuitka_Coroutine_get_suspended(PyObject *self, void *data) {
    uint8_t state = Nuitka_Coroutine_GetState((struct Nuitka_CoroutineObject *)self);
    return Py_NewRef_IMMORTAL(BOOL_FROM(state == status_Suspended));
}
#endif

#if PYTHON_VERSION >= 0x3f0
static PyObject *Nuitka_Coroutine_get_state(PyObject *self, void *data) {
    uint8_t state = Nuitka_Coroutine_GetState((struct Nuitka_CoroutineObject *)self);
    return Nuitka_GeneratorStateName(state, const_str_plain_CORO_CREATED, const_str_plain_CORO_RUNNING,
                                     const_str_plain_CORO_SUSPENDED, const_str_plain_CORO_CLOSED);
}
#endif

// TODO: Set "__doc__" automatically for method clones of compiled types from
// the documentation of built-in original type.
static PyGetSetDef Nuitka_Coroutine_tp_getset[] = {
    {(char *)"__name__", Nuitka_Coroutine_get_name, Nuitka_Coroutine_set_name, NULL},
    {(char *)"__qualname__", Nuitka_Coroutine_get_qualname, Nuitka_Coroutine_set_qualname, NULL},
    {(char *)"cr_await", Nuitka_Coroutine_get_cr_await, NULL, NULL},
    {(char *)"cr_code", Nuitka_Coroutine_get_code, Nuitka_Coroutine_set_code, NULL},
    {(char *)"cr_frame", Nuitka_Coroutine_get_frame, Nuitka_Coroutine_set_frame, NULL},
    {(char *)"cr_running", Nuitka_Coroutine_get_running, NULL, NULL},
#if PYTHON_VERSION >= 0x3b0
    {(char *)"cr_suspended", Nuitka_Coroutine_get_suspended, NULL, NULL},
#endif
#if PYTHON_VERSION >= 0x3f0
    {(char *)"cr_state", Nuitka_Coroutine_get_state, NULL, (char *)"state of the coroutine"},
#endif

    {NULL}};

static PyMemberDef Nuitka_Coroutine_members[] = {
#if PYTHON_VERSION >= 0x370
    {(char *)"cr_origin", T_OBJECT, offsetof(struct Nuitka_CoroutineObject, m_origin), READONLY},

#endif
    {NULL}};

static PyAsyncMethods Nuitka_Coroutine_as_async = {
    (unaryfunc)Nuitka_Coroutine_await, // am_await
    0,                                 // am_aiter
    0                                  // am_anext
#if PYTHON_VERSION >= 0x3a0
    ,
    (sendfunc)_Nuitka_Coroutine_am_send // am_send
#endif

};

PyTypeObject Nuitka_Coroutine_Type = {
    PyVarObject_HEAD_INIT(NULL, 0) "compiled_coroutine",                // tp_name
    sizeof(struct Nuitka_CoroutineObject),                              // tp_basicsize
    sizeof(struct Nuitka_CellObject *),                                 // tp_itemsize
    (destructor)Nuitka_Coroutine_tp_dealloc,                            // tp_dealloc
    0,                                                                  // tp_print
    0,                                                                  // tp_getattr
    0,                                                                  // tp_setattr
    &Nuitka_Coroutine_as_async,                                         // tp_as_async
    (reprfunc)Nuitka_Coroutine_tp_repr,                                 // tp_repr
    0,                                                                  // tp_as_number
    0,                                                                  // tp_as_sequence
    0,                                                                  // tp_as_mapping
    (hashfunc)Nuitka_Coroutine_tp_hash,                                 // tp_hash
    0,                                                                  // tp_call
    0,                                                                  // tp_str
    0,                                                                  // tp_getattro (PyObject_GenericGetAttr)
    0,                                                                  // tp_setattro
    0,                                                                  // tp_as_buffer
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC | Py_TPFLAGS_HAVE_FINALIZE, // tp_flags
    0,                                                                  // tp_doc
    (traverseproc)Nuitka_Coroutine_tp_traverse,                         // tp_traverse
    0,                                                                  // tp_clear
    0,                                                                  // tp_richcompare
    offsetof(struct Nuitka_CoroutineObject, m_weakrefs),                // tp_weaklistoffset
    0,                                                                  // tp_iter
    0,                                                                  // tp_iternext
    Nuitka_Coroutine_methods,                                           // tp_methods
    Nuitka_Coroutine_members,                                           // tp_members
    Nuitka_Coroutine_tp_getset,                                         // tp_getset
    0,                                                                  // tp_base
    0,                                                                  // tp_dict
    0,                                                                  // tp_descr_get
    0,                                                                  // tp_descr_set
    0,                                                                  // tp_dictoffset
    0,                                                                  // tp_init
    0,                                                                  // tp_alloc
    0,                                                                  // tp_new
    0,                                                                  // tp_free
    0,                                                                  // tp_is_gc
    0,                                                                  // tp_bases
    0,                                                                  // tp_mro
    0,                                                                  // tp_cache
    0,                                                                  // tp_subclasses
    0,                                                                  // tp_weaklist
    0,                                                                  // tp_del
    0,                                                                  // tp_version_tag
    (destructor)Nuitka_Coroutine_tp_finalize,                           // tp_finalize
};

static void Nuitka_CoroutineWrapper_tp_dealloc(PyObject *self) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)self;

    Nuitka_GC_UnTrack(self);

    assert(Py_REFCNT(cw) == 0);
    Py_SET_REFCNT(cw, 1);

#if _DEBUG_REFCOUNTS
    count_active_Nuitka_CoroutineWrapper_Type -= 1;
    count_released_Nuitka_CoroutineWrapper_Type += 1;
#endif
    CHECK_OBJECT(cw->m_coroutine);

    Py_DECREF(cw->m_coroutine);
    cw->m_coroutine = NULL;

    assert(Py_REFCNT(cw) == 1);
    Py_SET_REFCNT(cw, 0);

    releaseToFreeList(free_list_coro_wrappers, cw, MAX_COROUTINE_FREE_LIST_COUNT);
}

static PyObject *Nuitka_CoroutineWrapper_tp_iternext(PyObject *self) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)self;

    CHECK_OBJECT(self);

    return _Nuitka_Coroutine_send_api(cw->m_coroutine, Py_None);
}

static int Nuitka_CoroutineWrapper_tp_traverse(PyObject *self, visitproc visit, void *arg) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)self;

    CHECK_OBJECT_GC_TRAVERSE(self);

    Py_VISIT((PyObject *)cw->m_coroutine);
    return 0;
}

static PyObject *Nuitka_CoroutineWrapper_send(PyObject *cw_obj, PyObject *arg) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)cw_obj;
    CHECK_OBJECT(cw);
    CHECK_OBJECT(arg);

    return _Nuitka_Coroutine_send_api(cw->m_coroutine, arg);
}

static PyObject *Nuitka_CoroutineWrapper_throw(PyObject *cw_obj, PyObject *args) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)cw_obj;
    CHECK_OBJECT(cw);
    CHECK_OBJECT_DEEP(args);

    return _Nuitka_Coroutine_throw_api(cw->m_coroutine, args);
}

static PyObject *Nuitka_CoroutineWrapper_close(PyObject *cw_obj, PyObject *args) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)cw_obj;
    CHECK_OBJECT(cw);

    return _Nuitka_Coroutine_close_api(cw->m_coroutine, args);
}

static PyObject *Nuitka_CoroutineWrapper_tp_repr(PyObject *self) {
    struct Nuitka_CoroutineWrapperObject *cw = (struct Nuitka_CoroutineWrapperObject *)self;

    CHECK_OBJECT(self);
    CHECK_OBJECT(cw->m_coroutine);

    return Nuitka_CompiledObject_FormatRepr((PyObject *)cw->m_coroutine, &cw->m_coroutine->m_qualname,
                                            "<compiled_coroutine_wrapper object %U at %p>", self);
}

static PyMethodDef Nuitka_CoroutineWrapper_methods[] = {
    {"send", (PyCFunction)Nuitka_CoroutineWrapper_send, METH_O, NULL},
    {"throw", (PyCFunction)Nuitka_CoroutineWrapper_throw, METH_VARARGS, NULL},
    {"close", (PyCFunction)Nuitka_CoroutineWrapper_close, METH_NOARGS, NULL},
    {NULL}};

PyTypeObject Nuitka_CoroutineWrapper_Type = {
    PyVarObject_HEAD_INIT(NULL, 0) "compiled_coroutine_wrapper",
    sizeof(struct Nuitka_CoroutineWrapperObject),      // tp_basicsize
    0,                                                 // tp_itemsize
    (destructor)Nuitka_CoroutineWrapper_tp_dealloc,    // tp_dealloc
    0,                                                 // tp_print
    0,                                                 // tp_getattr
    0,                                                 // tp_setattr
    0,                                                 // tp_as_async
    (reprfunc)Nuitka_CoroutineWrapper_tp_repr,         // tp_repr
    0,                                                 // tp_as_number
    0,                                                 // tp_as_sequence
    0,                                                 // tp_as_mapping
    0,                                                 // tp_hash
    0,                                                 // tp_call
    0,                                                 // tp_str
    0,                                                 // tp_getattro (PyObject_GenericGetAttr)
    0,                                                 // tp_setattro
    0,                                                 // tp_as_buffer
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC,           // tp_flags
    0,                                                 // tp_doc
    (traverseproc)Nuitka_CoroutineWrapper_tp_traverse, // tp_traverse
    0,                                                 // tp_clear
    0,                                                 // tp_richcompare
    0,                                                 // tp_weaklistoffset
    0,                                                 // tp_iter (PyObject_SelfIter)
    (iternextfunc)Nuitka_CoroutineWrapper_tp_iternext, // tp_iternext
    Nuitka_CoroutineWrapper_methods,                   // tp_methods
    0,                                                 // tp_members
    0,                                                 // tp_getset
    0,                                                 // tp_base
    0,                                                 // tp_dict
    0,                                                 // tp_descr_get
    0,                                                 // tp_descr_set
    0,                                                 // tp_dictoffset
    0,                                                 // tp_init
    0,                                                 // tp_alloc
    0,                                                 // tp_new
    0,                                                 // tp_free
};

#if PYTHON_VERSION >= 0x3b0

// Not exported by the core library.
static int Nuitka_PyInterpreterFrame_GetLine(_PyInterpreterFrame *frame) {
    // TODO: For Nuitka frames there is a better way actually, since
    // we have the line number stored.

    int addr = _PyInterpreterFrame_LASTI(frame) * sizeof(_Py_CODEUNIT);
    return PyCode_Addr2Line(Nuitka_InterpreterFrame_GetCodeObject(frame), addr);
}

static PyObject *computeCoroutineOrigin(PyThreadState *tstate, int origin_depth) {
    _PyInterpreterFrame *current_frame = CURRENT_TSTATE_INTERPRETER_FRAME(tstate);

    int frame_count = 0;
    _PyInterpreterFrame *frame = current_frame;
    while (frame != NULL && frame_count < origin_depth) {
        // CPython 3.11+ C-stack shim frames store Py_None as f_executable.
        if (Nuitka_InterpreterFrame_GetCodeObject(frame) != (PyCodeObject *)Py_None) {
            frame_count += 1;
        }
        frame = frame->previous;
    }
    PyObject *cr_origin = MAKE_TUPLE_EMPTY_VAR(tstate, frame_count);

    frame = current_frame;
    int i = 0;
    while (frame != NULL && i < frame_count) {
        PyCodeObject *code_object = Nuitka_InterpreterFrame_GetCodeObject(frame);

        if (code_object != (PyCodeObject *)Py_None) {
            int line = Nuitka_PyInterpreterFrame_GetLine(frame);

            assert(code_object->co_filename != NULL);
            assert(code_object->co_name != NULL);
            PyObject *frame_info = Py_BuildValue("OiO", code_object->co_filename, line, code_object->co_name);
            assert(frame_info);

            PyTuple_SET_ITEM(cr_origin, i, frame_info);
            i += 1;
        }

        frame = frame->previous;
    }

    return cr_origin;
}

#elif PYTHON_VERSION >= 0x370
static PyObject *computeCoroutineOrigin(PyThreadState *tstate, int origin_depth) {
    PyFrameObject *frame = PyEval_GetFrame();

    int frame_count = 0;

    while (frame != NULL && frame_count < origin_depth) {
        if (Nuitka_Frame_GetCodeObject(frame) != (PyCodeObject *)Py_None) {
            frame_count += 1;
        }
        frame = frame->f_back;
    }

    PyObject *cr_origin = MAKE_TUPLE_EMPTY_VAR(tstate, frame_count);

    frame = PyEval_GetFrame();
    int i = 0;

    while (frame != NULL && i < frame_count) {
        PyCodeObject *code_object = Nuitka_Frame_GetCodeObject(frame);

        if (code_object != (PyCodeObject *)Py_None) {
            PyObject *filename = code_object->co_filename;
            CHECK_OBJECT(filename);
            PyObject *co_name = frame->f_code->co_name;
            CHECK_OBJECT(co_name);

            PyObject *frame_info = Py_BuildValue("OiO", filename, PyFrame_GetLineNumber(frame), co_name);

            assert(frame_info);

            PyTuple_SET_ITEM(cr_origin, i, frame_info);
            i += 1;
        }

        frame = frame->f_back;
    }

    return cr_origin;
}
#endif

PyObject *Nuitka_Coroutine_New(PyThreadState *tstate, coroutine_code code, PyObject *module, PyObject *name,
                               PyObject *qualname, PyCodeObject *code_object, struct Nuitka_CellObject **closure,
                               Py_ssize_t closure_given, Py_ssize_t heap_storage_size) {
#if _DEBUG_REFCOUNTS
    count_active_Nuitka_Coroutine_Type += 1;
    count_allocated_Nuitka_Coroutine_Type += 1;
#endif

    struct Nuitka_CoroutineObject *result;

    // TODO: Change the var part of the type to 1 maybe
    Py_ssize_t full_size = closure_given + (heap_storage_size + sizeof(void *) - 1) / sizeof(void *);

    allocateFromFreeList(free_list_coroutines, struct Nuitka_CoroutineObject, Nuitka_Coroutine_Type, full_size);

    result->m_heap_storage = &result->m_closure[closure_given];

    result->m_code = (void *)code;

    CHECK_OBJECT(module);
    result->m_module = module;

    CHECK_OBJECT(name);
    result->m_name = name;
    Py_INCREF(name);

    // The "qualname" defaults to NULL for most compact C code.
    if (qualname == NULL) {
        qualname = name;
    }
    CHECK_OBJECT(qualname);

    result->m_qualname = qualname;
    Py_INCREF(qualname);

    result->m_yield_from = NULL;
#if 0x300 <= PYTHON_VERSION && PYTHON_VERSION < 0x370
    result->m_yield_from_exception_preserving = false;
#endif

    memcpy(&result->m_closure[0], closure, closure_given * sizeof(struct Nuitka_CellObject *));
    result->m_closure_given = closure_given;

    result->m_weakrefs = NULL;

    result->m_status = status_Unused;
    result->m_awaiting = false;

#if PYTHON_VERSION == 0x3c0
    result->m_closed_before_start = false;
#endif

    result->m_yield_return_index = 0;

    result->m_returned = NULL;

    result->m_frame = NULL;
    result->m_code_object = code_object;

    result->m_resume_frame = NULL;

#if PYTHON_VERSION >= 0x370
    int origin_depth = tstate->coroutine_origin_tracking_depth;

    if (origin_depth == 0) {
        result->m_origin = NULL;
    } else {
        result->m_origin = computeCoroutineOrigin(tstate, origin_depth);
    }
#endif

#if PYTHON_VERSION >= 0x370
    result->m_exc_state = Nuitka_ExceptionStackItem_Empty;
#endif

    static Nuitka_ObjectCounter_t Nuitka_Coroutine_counter = 0;
    result->m_counter = Nuitka_NextObjectCounter(&Nuitka_Coroutine_counter);

    Nuitka_GC_Track(result);
    return (PyObject *)result;
}

static inline PyCodeObject *_Nuitka_PyGen_GetCode(PyGenObject *gen) {
#if PYTHON_VERSION < 0x3c0
    return (PyCodeObject *)gen->gi_code;
#elif PYTHON_VERSION < 0x3d0
    _PyInterpreterFrame *frame = (_PyInterpreterFrame *)(gen->gi_iframe);
    return frame->f_code;
#elif PYTHON_VERSION < 0x3e0
    _PyInterpreterFrame *frame = (_PyInterpreterFrame *)(gen->gi_iframe);
    return (PyCodeObject *)frame->f_executable;
#else
    return Nuitka_InterpreterFrame_GetCodeObject(&gen->gi_iframe);
#endif
}

static int gen_is_coroutine(PyObject *obj) {
    if (PyGen_CheckExact(obj)) {
        PyCodeObject *code = _Nuitka_PyGen_GetCode((PyGenObject *)obj);

        if (code->co_flags & CO_ITERABLE_COROUTINE) {
            return 1;
        }
    }

    return 0;
}

static PyObject *Nuitka_GetAwaitableIter(PyThreadState *tstate, PyObject *value) {
    CHECK_OBJECT(value);

#if _DEBUG_COROUTINE
    PRINT_STRING("Nuitka_GetAwaitableIter: Enter ");
    PRINT_ITEM(value);
    PRINT_NEW_LINE();
#endif

    unaryfunc getter_func = NULL;

    if (PyCoro_CheckExact(value) || gen_is_coroutine(value)) {
        Py_INCREF(value);
        return value;
    }

    if (Py_TYPE(value)->tp_as_async != NULL) {
        getter_func = Py_TYPE(value)->tp_as_async->am_await;
    }

    if (getter_func != NULL) {
        PyObject *result = (*getter_func)(value);

        if (result != NULL) {
            if (unlikely(PyCoro_CheckExact(result) || gen_is_coroutine(result) || Nuitka_Coroutine_Check(result))) {
#if PYTHON_VERSION >= 0x3f0
                SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED("%s.__await__() must return an iterator, not coroutine",
                                                               value);
#else
                SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "__await__() returned a coroutine");
#endif

                Py_DECREF(result);

                return NULL;
            }

            if (unlikely(!HAS_ITERNEXT(result))) {
#if PYTHON_VERSION >= 0x3f0
                SET_CURRENT_EXCEPTION_TYPE_COMPLAINT_QUALIFIED2("%s.__await__() must return an iterator, not %s", value,
                                                                result);
#else
                SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("__await__() returned non-iterator of type '%s'", result);
#endif

                Py_DECREF(result);

                return NULL;
            }
        }

        return result;
    }

#if PYTHON_VERSION >= 0x3f0 || (PYTHON_VERSION >= 0x3e0 && defined(_NUITKA_FULL_COMPAT))
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, "'%.100s' object can't be awaited", Py_TYPE(value)->tp_name);
#else
    SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("object %s can't be used in 'await' expression", value);
#endif

    return NULL;
}

#if PYTHON_VERSION >= 0x366
static void FORMAT_AWAIT_ERROR(PyThreadState *tstate, PyObject *value, int await_kind) {
    CHECK_OBJECT(value);

    if (await_kind == await_enter) {
        PyErr_Format(PyExc_TypeError,
                     "'async with' received an object from __aenter__ that does not implement __await__: %s",
                     Py_TYPE(value)->tp_name);
    } else if (await_kind == await_exit) {
        PyErr_Format(PyExc_TypeError,
                     "'async with' received an object from __aexit__ that does not implement __await__: %s",
                     Py_TYPE(value)->tp_name);
    }

    assert(HAS_ERROR_OCCURRED(tstate));
}
#endif

PyObject *ASYNC_AWAIT(PyThreadState *tstate, PyObject *awaitable, Await_Kind await_kind) {
    CHECK_OBJECT(awaitable);

#if _DEBUG_COROUTINE
    PRINT_STRING("ASYNC_AWAIT: Enter for awaitable ");
    PRINT_STRING(await_kind == await_enter ? "enter" : "exit");
    PRINT_STRING(" ");
    PRINT_ITEM(awaitable);
    PRINT_NEW_LINE();
#endif

    PyObject *awaitable_iter = Nuitka_GetAwaitableIter(tstate, awaitable);

    if (unlikely(awaitable_iter == NULL)) {
#if PYTHON_VERSION >= 0x366
        FORMAT_AWAIT_ERROR(tstate, awaitable, await_kind);
#endif
        return NULL;
    }

#if PYTHON_VERSION >= 0x352 || !defined(_NUITKA_FULL_COMPAT)
    /* This check got added in Python 3.5.2 only. It's good to do it, but
     * not fully compatible, therefore guard it.
     */

    if (Nuitka_Coroutine_Check(awaitable)) {
        struct Nuitka_CoroutineObject *awaited_coroutine = (struct Nuitka_CoroutineObject *)awaitable;

        if (FT_ATOMIC_LOAD_UINT8_RELAXED(awaited_coroutine->m_awaiting)) {
            Py_DECREF(awaitable_iter);

            SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "coroutine is being awaited already");

            return NULL;
        }
    }
#endif

#if _DEBUG_COROUTINE
    PRINT_STRING("ASYNC_AWAIT: Result ");
    PRINT_ITEM(awaitable);
    PRINT_NEW_LINE();
#endif

    return awaitable_iter;
}

#if PYTHON_VERSION >= 0x352

// Our "aiter" wrapper clone.
struct Nuitka_AIterWrapper {
    PyObject_HEAD

        PyObject *aw_aiter;
};

static PyObject *Nuitka_AIterWrapper_tp_repr(PyObject *self) {
    struct Nuitka_AIterWrapper *aw = (struct Nuitka_AIterWrapper *)self;

    return PyUnicode_FromFormat("<compiled_aiter_wrapper object of %R at %p>", aw->aw_aiter, aw);
}

static PyObject *Nuitka_AIterWrapper_iternext(PyObject *self) {
    struct Nuitka_AIterWrapper *aw = (struct Nuitka_AIterWrapper *)self;

    CHECK_OBJECT(aw);

    PyThreadState *tstate = PyThreadState_GET();

#if PYTHON_VERSION < 0x360
    SET_CURRENT_EXCEPTION_TYPE0_VALUE0(tstate, PyExc_StopIteration, aw->aw_aiter);
#elif PYTHON_VERSION < 0x3c0
    if (!PyTuple_Check(aw->aw_aiter) && !PyExceptionInstance_Check(aw->aw_aiter)) {
        SET_CURRENT_EXCEPTION_TYPE0_VALUE0(tstate, PyExc_StopIteration, aw->aw_aiter);
    } else {
        PyObject *result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, PyExc_StopIteration, aw->aw_aiter);

        if (unlikely(result == NULL)) {
            return NULL;
        }

        struct Nuitka_ExceptionPreservationItem exception_state = {_Py_NewRef(PyExc_StopIteration), result, NULL};

        RESTORE_ERROR_OCCURRED_STATE(tstate, &exception_state);
    }
#else
    struct Nuitka_ExceptionPreservationItem exception_state = {Nuitka_CreateStopIteration(tstate, aw->aw_aiter)};

    RESTORE_ERROR_OCCURRED_STATE(tstate, &exception_state);
#endif

    return NULL;
}

static int Nuitka_AIterWrapper_traverse(PyObject *self, visitproc visit, void *arg) {
    struct Nuitka_AIterWrapper *aw = (struct Nuitka_AIterWrapper *)self;

    CHECK_OBJECT_GC_TRAVERSE(self);

    Py_VISIT((PyObject *)aw->aw_aiter);
    return 0;
}

static struct Nuitka_AIterWrapper *free_list_coroutine_aiter_wrappers = NULL;
static int free_list_coroutine_aiter_wrappers_count = 0;
NUITKA_FREELIST_DECLARE_LOCK(free_list_coroutine_aiter_wrappers)

static void Nuitka_AIterWrapper_dealloc(PyObject *self) {
    struct Nuitka_AIterWrapper *aw = (struct Nuitka_AIterWrapper *)self;

#if _DEBUG_REFCOUNTS
    count_active_Nuitka_AIterWrapper_Type -= 1;
    count_released_Nuitka_AIterWrapper_Type += 1;
#endif

    Nuitka_GC_UnTrack((PyObject *)aw);

    CHECK_OBJECT(aw->aw_aiter);
    Py_DECREF(aw->aw_aiter);

    releaseToFreeList(free_list_coroutine_aiter_wrappers, aw, MAX_COROUTINE_FREE_LIST_COUNT);
}

static PyAsyncMethods Nuitka_AIterWrapper_as_async = {
    0, // am_await (PyObject_SelfIter)
    0, // am_aiter
    0  // am_anext
};

PyTypeObject Nuitka_AIterWrapper_Type = {
    PyVarObject_HEAD_INIT(NULL, 0) "compiled_aiter_wrapper",
    sizeof(struct Nuitka_AIterWrapper),                          // tp_basicsize
    0,                                                           // tp_itemsize
    (destructor)Nuitka_AIterWrapper_dealloc,                     // tp_dealloc
    0,                                                           // tp_print
    0,                                                           // tp_getattr
    0,                                                           // tp_setattr
    &Nuitka_AIterWrapper_as_async,                               // tp_as_async
    (reprfunc)Nuitka_AIterWrapper_tp_repr,                       // tp_repr
    0,                                                           // tp_as_number
    0,                                                           // tp_as_sequence
    0,                                                           // tp_as_mapping
    0,                                                           // tp_hash
    0,                                                           // tp_call
    0,                                                           // tp_str
    0,                                                           // tp_getattro (PyObject_GenericGetAttr)
    0,                                                           // tp_setattro
    0,                                                           // tp_as_buffer
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC,                     // tp_flags
    "A wrapper object for '__aiter__' backwards compatibility.", // tp_doc
    (traverseproc)Nuitka_AIterWrapper_traverse,                  // tp_traverse
    0,                                                           // tp_clear
    0,                                                           // tp_richcompare
    0,                                                           // tp_weaklistoffset
    0,                                                           // tp_iter (PyObject_SelfIter)
    (iternextfunc)Nuitka_AIterWrapper_iternext,                  // tp_iternext
    0,                                                           // tp_methods
    0,                                                           // tp_members
    0,                                                           // tp_getset
    0,                                                           // tp_base
    0,                                                           // tp_dict
    0,                                                           // tp_descr_get
    0,                                                           // tp_descr_set
    0,                                                           // tp_dictoffset
    0,                                                           // tp_init
    0,                                                           // tp_alloc
    0,                                                           // tp_new
    0,                                                           // tp_free
};

static PyObject *Nuitka_AIterWrapper_New(PyObject *aiter) {
    CHECK_OBJECT(aiter);

#if _DEBUG_REFCOUNTS
    count_active_Nuitka_AIterWrapper_Type += 1;
    count_allocated_Nuitka_AIterWrapper_Type += 1;
#endif
    struct Nuitka_AIterWrapper *result;

    allocateFromFreeListFixed(free_list_coroutine_aiter_wrappers, struct Nuitka_AIterWrapper, Nuitka_AIterWrapper_Type);

    CHECK_OBJECT(aiter);

    Py_INCREF(aiter);
    result->aw_aiter = aiter;

    Nuitka_GC_Track(result);
    return (PyObject *)result;
}

#endif

PyObject *ASYNC_MAKE_ITERATOR(PyThreadState *tstate, PyObject *value) {
    CHECK_OBJECT(value);

#if _DEBUG_COROUTINE
    PRINT_STRING("AITER entry:");
    PRINT_ITEM(value);

    PRINT_NEW_LINE();
#endif

    unaryfunc getter_func = NULL;

    if (Py_TYPE(value)->tp_as_async) {
        getter_func = Py_TYPE(value)->tp_as_async->am_aiter;
    }

    if (unlikely(getter_func == NULL)) {
        PyErr_Format(PyExc_TypeError, "'async for' requires an object with __aiter__ method, got %s",
                     Py_TYPE(value)->tp_name);

        return NULL;
    }

    PyObject *iter = (*getter_func)(value);

    if (unlikely(iter == NULL)) {
        return NULL;
    }

#if PYTHON_VERSION >= 0x370
    if (unlikely(Py_TYPE(iter)->tp_as_async == NULL || Py_TYPE(iter)->tp_as_async->am_anext == NULL)) {
        PyErr_Format(PyExc_TypeError,
                     "'async for' received an object from __aiter__ that does not implement __anext__: %s",
                     Py_TYPE(iter)->tp_name);

        Py_DECREF(iter);
        return NULL;
    }
#endif

#if PYTHON_VERSION >= 0x352
    /* Starting with Python 3.5.2 it is acceptable to return an async iterator
     * directly, instead of an awaitable.
     */
    if (Py_TYPE(iter)->tp_as_async != NULL && Py_TYPE(iter)->tp_as_async->am_anext != NULL) {
        PyObject *wrapper = Nuitka_AIterWrapper_New(iter);
        Py_DECREF(iter);

        iter = wrapper;
    }
#endif

    PyObject *awaitable_iter = Nuitka_GetAwaitableIter(tstate, iter);

    if (unlikely(awaitable_iter == NULL)) {
#if PYTHON_VERSION >= 0x360
        _PyErr_FormatFromCause(
#else
        PyErr_Format(
#endif
            PyExc_TypeError, "'async for' received an invalid object from __aiter__: %s", Py_TYPE(iter)->tp_name);

        Py_DECREF(iter);

        return NULL;
    }

    Py_DECREF(iter);

    return awaitable_iter;
}

PyObject *ASYNC_ITERATOR_NEXT(PyThreadState *tstate, PyObject *value) {
    CHECK_OBJECT(value);

#if _DEBUG_COROUTINE
    PRINT_STRING("ANEXT entry:");
    PRINT_ITEM(value);

    PRINT_NEW_LINE();
#endif

    unaryfunc getter_func = NULL;

    if (Py_TYPE(value)->tp_as_async) {
        getter_func = Py_TYPE(value)->tp_as_async->am_anext;
    }

    if (unlikely(getter_func == NULL)) {
        SET_CURRENT_EXCEPTION_TYPE_COMPLAINT("'async for' requires an iterator with __anext__ method, got %s", value);

        return NULL;
    }

    PyObject *next_value = (*getter_func)(value);

    if (unlikely(next_value == NULL)) {
        return NULL;
    }

    PyObject *awaitable_iter = Nuitka_GetAwaitableIter(tstate, next_value);

    if (unlikely(awaitable_iter == NULL)) {
#if PYTHON_VERSION >= 0x360
        _PyErr_FormatFromCause(
#else
        PyErr_Format(
#endif
            PyExc_TypeError, "'async for' received an invalid object from __anext__: %s", Py_TYPE(next_value)->tp_name);

        Py_DECREF(next_value);

        return NULL;
    }

    Py_DECREF(next_value);

    return awaitable_iter;
}

static void _initCompiledCoroutineTypes(void) {
    Nuitka_PyType_Ready(&Nuitka_Coroutine_Type, // type
                        &PyCoro_Type,           // base
                        true,                   // generic_get_attr
                        false,                  // generic_set_attr
                        false,                  // self_iter
                        false,                  // await_self_iter
                        false                   // await_self_aiter
    );

    // Be a paranoid subtype of uncompiled coroutine, we want nothing shared.
    assert(Nuitka_Coroutine_Type.tp_doc != PyCoro_Type.tp_doc || PyCoro_Type.tp_doc == NULL);
    assert(Nuitka_Coroutine_Type.tp_traverse != PyCoro_Type.tp_traverse);
    assert(Nuitka_Coroutine_Type.tp_clear != PyCoro_Type.tp_clear || PyCoro_Type.tp_clear == NULL);
    assert(Nuitka_Coroutine_Type.tp_richcompare != PyCoro_Type.tp_richcompare || PyCoro_Type.tp_richcompare == NULL);
    assert(Nuitka_Coroutine_Type.tp_weaklistoffset != PyCoro_Type.tp_weaklistoffset);
    assert(Nuitka_Coroutine_Type.tp_iter != PyCoro_Type.tp_iter || PyCoro_Type.tp_iter == NULL);
    assert(Nuitka_Coroutine_Type.tp_iternext != PyCoro_Type.tp_iternext || PyCoro_Type.tp_iternext == NULL);
    assert(Nuitka_Coroutine_Type.tp_as_async != PyCoro_Type.tp_as_async || PyCoro_Type.tp_as_async == NULL);
    assert(Nuitka_Coroutine_Type.tp_methods != PyCoro_Type.tp_methods);
    assert(Nuitka_Coroutine_Type.tp_members != PyCoro_Type.tp_members);
    assert(Nuitka_Coroutine_Type.tp_getset != PyCoro_Type.tp_getset);
    assert(Nuitka_Coroutine_Type.tp_dict != PyCoro_Type.tp_dict);
    assert(Nuitka_Coroutine_Type.tp_descr_get != PyCoro_Type.tp_descr_get || PyCoro_Type.tp_descr_get == NULL);

    assert(Nuitka_Coroutine_Type.tp_descr_set != PyCoro_Type.tp_descr_set || PyCoro_Type.tp_descr_set == NULL);
    assert(Nuitka_Coroutine_Type.tp_dictoffset != PyCoro_Type.tp_dictoffset || PyCoro_Type.tp_dictoffset == 0);
    // TODO: These get changed and into the same thing, not sure what to compare against, project something
    // assert(Nuitka_Coroutine_Type.tp_init != PyCoro_Type.tp_init || PyCoro_Type.tp_init == NULL);
    // assert(Nuitka_Coroutine_Type.tp_alloc != PyCoro_Type.tp_alloc || PyCoro_Type.tp_alloc == NULL);
    // assert(Nuitka_Coroutine_Type.tp_new != PyCoro_Type.tp_new || PyCoro_Type.tp_new == NULL);
    // assert(Nuitka_Coroutine_Type.tp_free != PyCoro_Type.tp_free || PyCoro_Type.tp_free == NULL);
    assert(Nuitka_Coroutine_Type.tp_bases != PyCoro_Type.tp_bases);
    assert(Nuitka_Coroutine_Type.tp_mro != PyCoro_Type.tp_mro);
    assert(Nuitka_Coroutine_Type.tp_cache != PyCoro_Type.tp_cache || PyCoro_Type.tp_cache == NULL);
    assert(Nuitka_Coroutine_Type.tp_subclasses != PyCoro_Type.tp_subclasses || PyCoro_Type.tp_subclasses == NULL);
    assert(Nuitka_Coroutine_Type.tp_weaklist != PyCoro_Type.tp_weaklist);
    assert(Nuitka_Coroutine_Type.tp_del != PyCoro_Type.tp_del || PyCoro_Type.tp_del == NULL);
    assert(Nuitka_Coroutine_Type.tp_finalize != PyCoro_Type.tp_finalize || PyCoro_Type.tp_finalize == NULL);

    Nuitka_PyType_Ready(&Nuitka_CoroutineWrapper_Type, // type
                        NULL,                          // base
                        true,                          // generic_get_attr
                        false,                         // generic_set_attr
                        true,                          // self_iter
                        false,                         // await_self_iter
                        false                          // await_self_aiter
    );

#if PYTHON_VERSION >= 0x352
    Nuitka_PyType_Ready(&Nuitka_AIterWrapper_Type, // type
                        NULL,                      // base
                        true,                      // generic_get_attr
                        false,                     // generic_set_attr
                        true,                      // self_iter
                        true,                      // await_self_iter
                        false                      // await_self_aiter
    );
#endif
}

// Chain asyncgen code to coroutine and generator code, as it uses same functions,
// and then we can have some things static if both are in the same compilation unit.

#if PYTHON_VERSION >= 0x360
#include "CompiledAsyncgenType.c"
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
