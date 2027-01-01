//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// Compiled function type.

// The backbone of the integration into CPython. Try to behave as well as normal
// functions and built-in functions, or even better.

#include "nuitka/prelude.h"

#include "nuitka/compiled_types_common.h"

#include "nuitka/compiled_method.h"

#include "nuitka/freelists.h"

// Needed for offsetof
#include <stddef.h>
#include <structmember.h>

// spell-checker: ignore getset,kwdefaults,m_varnames,nargsf,qualname,vectorcall,weakrefs

#if _DEBUG_REFCOUNTS
int count_active_Nuitka_Function_Type;
int count_allocated_Nuitka_Function_Type;
int count_released_Nuitka_Function_Type;
#endif

static PyObject *Nuitka_Function_descr_get(PyObject *function, PyObject *obj, PyObject *class_object) {
    assert(Nuitka_Function_Check(function));
    CHECK_OBJECT((PyObject *)function);
    assert(_PyObject_GC_IS_TRACKED(function));

#if PYTHON_VERSION >= 0x300
    if (obj == NULL || obj == Py_None) {
        Py_INCREF(function);
        return function;
    }
#endif

    return Nuitka_Method_New((struct Nuitka_FunctionObject *)function, obj == Py_None ? NULL : obj, class_object);
}

static PyObject *Nuitka_Function_tp_repr(PyObject *self) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

#if PYTHON_VERSION < 0x300
    return Nuitka_String_FromFormat("<compiled_function %s at %p>", Nuitka_String_AsString(function->m_name), function);
#else
    return Nuitka_CompiledObject_FormatRepr(self, &function->m_qualname, "<compiled_function %U at %p>", self);
#endif
}

static int Nuitka_Function_tp_traverse(PyObject *self, visitproc visit, void *arg) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    CHECK_OBJECT_GC_TRAVERSE(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    // We deliberately skip __doc__, __name__, __qualname__ and __module__
    // since their usual values (plain strings or None) cannot participate in cycles.
    Py_VISIT(function->m_dict);
    Py_VISIT(function->m_defaults);
#if PYTHON_VERSION >= 0x300
    Py_VISIT(function->m_kwdefaults);
    Py_VISIT(function->m_annotations);
#endif
#if PYTHON_VERSION >= 0x3c0
    Py_VISIT(function->m_type_params);
#endif
#if PYTHON_VERSION >= 0x3e0
    Py_VISIT(function->m_annotate);
#endif

    for (Py_ssize_t i = 0; i < function->m_closure_given; i++) {
        Py_VISIT(function->m_closure[i]);
    }

    return 0;
}

static Py_hash_t Nuitka_Function_tp_hash(PyObject *self) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    return function->m_counter;
}

static PyObject *Nuitka_Function_get_name(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    return Nuitka_CompiledObject_GetNameRef(self, &function->m_name);
}

static int Nuitka_Function_set_name(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    return Nuitka_CompiledObject_SetName(self, &function->m_name, value, "__name__ must be set to a string object");
}

#if PYTHON_VERSION >= 0x300
static PyObject *Nuitka_Function_get_qualname(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    return Nuitka_CompiledObject_GetNameRef(self, &function->m_qualname);
}

static int Nuitka_Function_set_qualname(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    return Nuitka_CompiledObject_SetName(self, &function->m_qualname, value,
                                         "__qualname__ must be set to a string object");
}
#endif

static PyObject *Nuitka_Function_get_doc(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result = function->m_doc;

    if (result == NULL) {
        result = Py_None;
    }

    CHECK_OBJECT(result);

    Py_INCREF(result);
    return result;
}

static int Nuitka_Function_set_doc(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));
    CHECK_OBJECT_X(value);

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *old = function->m_doc;

    function->m_doc = value;
    Py_XINCREF(value);

    Py_XDECREF(old);

    return 0;
}

static PyObject *Nuitka_Function_get_dict(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    if (function->m_dict == NULL) {
        NUITKA_MAY_BE_UNUSED PyThreadState *tstate = PyThreadState_GET();

        function->m_dict = MAKE_DICT_EMPTY(tstate);
    }

    CHECK_OBJECT(function->m_dict);

    Py_INCREF(function->m_dict);
    return function->m_dict;
}

static int Nuitka_Function_set_dict(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));
    CHECK_OBJECT_X(value);

    if (unlikely(value == NULL)) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "function's dictionary may not be deleted");
        return -1;
    }

    if (likely(PyDict_Check(value))) {
        struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
        PyObject *old = function->m_dict;
        CHECK_OBJECT_X(old);

        Py_INCREF(value);
        function->m_dict = value;
        Py_XDECREF(old);

        return 0;
    } else {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "setting function's dictionary to a non-dict");
        return -1;
    }
}

static PyObject *Nuitka_Function_get_code(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result = (PyObject *)function->m_code_object;
    Py_INCREF(result);
    return result;
}

static int Nuitka_Function_set_code(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    PyThreadState *tstate = PyThreadState_GET();
    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "__code__ is not writable in Nuitka");
    return -1;
}

static PyObject *Nuitka_Function_get_compiled(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    PyObject *result = Nuitka_dunder_compiled_value;
    CHECK_OBJECT(result);

    Py_INCREF(result);
    return result;
}

static int Nuitka_Function_set_compiled(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    PyThreadState *tstate = PyThreadState_GET();
    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "__compiled__ is not writable");
    return -1;
}

static PyObject *Nuitka_Function_get_compiled_constant(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result = function->m_constant_return_value;

    if (result == NULL) {
        PyThreadState *tstate = PyThreadState_GET();
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_AttributeError, "non-constant return value");

        return NULL;
    }
    CHECK_OBJECT(result);

    Py_INCREF_IMMORTAL(result);
    return result;
}

static int Nuitka_Function_set_compiled_constant(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    PyThreadState *tstate = PyThreadState_GET();

    SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_RuntimeError, "__compiled_constant__ is not writable");
    return -1;
}

static PyObject *Nuitka_Function_get_closure(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    if (function->m_closure_given > 0) {
        NUITKA_MAY_BE_UNUSED PyThreadState *tstate = PyThreadState_GET();

        PyObject *result = MAKE_TUPLE_EMPTY(tstate, function->m_closure_given);
        assert(result != NULL);

        for (Py_ssize_t closure_index = 0; closure_index < function->m_closure_given; closure_index++) {
            PyTuple_SET_ITEM0(result, closure_index, (PyObject *)function->m_closure[closure_index]);
        }

        return result;
    } else {
        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }
}

static int Nuitka_Function_set_readonly(PyObject *self, PyObject *value, void *data) {
    NUITKA_UNREFERENCED_PARAMETER(value);
    NUITKA_UNREFERENCED_PARAMETER(data);

    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    PyThreadState *tstate = PyThreadState_GET();

#if PYTHON_VERSION < 0x300
    PyObject *exception_type = PyExc_TypeError;
#else
    PyObject *exception_type = PyExc_AttributeError;
#endif
    SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, exception_type, "readonly attribute");

    return -1;
}

// CPython 3.13t does not export the interpreter pause APIs. From 3.14t on,
// readers must stay attached until they own the defaults they need.
#if defined(Py_GIL_DISABLED) && PYTHON_VERSION < 0x3e0
#define NUITKA_BEGIN_DEFAULTS_ACCESS(function) Py_BEGIN_CRITICAL_SECTION((PyObject *)(function))
#define NUITKA_END_DEFAULTS_ACCESS() Py_END_CRITICAL_SECTION()
#else
#define NUITKA_BEGIN_DEFAULTS_ACCESS(function) {
#define NUITKA_END_DEFAULTS_ACCESS() }
#endif

static PyObject *Nuitka_Function_get_defaults(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result;
    NUITKA_BEGIN_DEFAULTS_ACCESS(function);
    result = Py_NewRef(function->m_defaults);
    NUITKA_END_DEFAULTS_ACCESS();

    return result;
}

static inline Py_ssize_t getPositionalDefaultsCount(PyObject *defaults) {
    return defaults == Py_None ? 0 : PyTuple_GET_SIZE(defaults);
}

static void replacePositionalDefaults(struct Nuitka_FunctionObject *function, PyObject *defaults) {
#if defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3e0
    if (function->m_defaults == defaults) {
        return;
    }

    PyInterpreterState *interp = PyThreadState_GET()->interp;
    _PyEval_StopTheWorld(interp);
#endif

    PyObject *old;
    NUITKA_BEGIN_DEFAULTS_ACCESS(function);
    old = function->m_defaults;
    function->m_defaults = Py_NewRef(defaults);
    NUITKA_END_DEFAULTS_ACCESS();

#if defined(Py_GIL_DISABLED) && PYTHON_VERSION >= 0x3e0
    _PyEval_StartTheWorld(interp);
#endif

    // A finalizer in the displaced tuple can call the function.
    Py_DECREF(old);
}

static int Nuitka_Function_set_defaults(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));
    CHECK_OBJECT_X(value);

    if (value == NULL) {
        value = Py_None;
    }

    if (unlikely(value != Py_None && PyTuple_Check(value) == false)) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_TypeError,
                                                     "__defaults__ must be set to a tuple object");
        return -1;
    }

    replacePositionalDefaults((struct Nuitka_FunctionObject *)self, value);

    return 0;
}

#if PYTHON_VERSION >= 0x300
static PyObject *Nuitka_Function_get_kwdefaults(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result = function->m_kwdefaults;
    CHECK_OBJECT_X(result);

    if (result == NULL) {
        result = Py_None;
    }

    Py_INCREF(result);
    return result;
}

static int Nuitka_Function_set_kwdefaults(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));
    CHECK_OBJECT_X(value);

    if (value == NULL) {
        value = Py_None;
    }

    if (unlikely(value != Py_None && PyDict_Check(value) == false)) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "__kwdefaults__ must be set to a dict object");
        return -1;
    }

    if (value == Py_None) {
        value = NULL;
    }

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *old = function->m_kwdefaults;
    CHECK_OBJECT_X(old);

    Py_XINCREF(value);
    function->m_kwdefaults = value;
    Py_XDECREF(old);

    return 0;
}

static PyObject *Nuitka_Function_get_annotations(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    if (function->m_annotations == NULL) {
        NUITKA_MAY_BE_UNUSED PyThreadState *tstate = PyThreadState_GET();
#if PYTHON_VERSION < 0x3e0
        function->m_annotations = MAKE_DICT_EMPTY(tstate);
#else
        if (function->m_annotate == NULL || function->m_annotate == Py_None) {
            function->m_annotations = MAKE_DICT_EMPTY(tstate);
            if (function->m_annotations == NULL) {
                return NULL;
            }
        } else {
            function->m_annotations = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, function->m_annotate, const_int_pos_1);
            if (function->m_annotations == NULL) {
                return NULL;
            }
        }
#endif
    }
    CHECK_OBJECT(function->m_annotations);

    Py_INCREF(function->m_annotations);
    return function->m_annotations;
}

static int Nuitka_Function_set_annotations(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    if (unlikely(value != NULL && PyDict_Check(value) == false)) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "__annotations__ must be set to a dict object");
        return -1;
    }

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *old = function->m_annotations;
    CHECK_OBJECT_X(old);

    Py_XINCREF(value);
    function->m_annotations = value;
    Py_XDECREF(old);

#if PYTHON_VERSION >= 0x3e0
    old = function->m_annotate;
    CHECK_OBJECT_X(old);

    function->m_annotate = NULL;
    Py_XDECREF(old);
#endif

    return 0;
}

#endif

#if PYTHON_VERSION >= 0x3e0
static nuitka_bool _Nuitka_FormatEqualsLong(PyObject *format, long expected) {
    PyObject *expected_obj = Nuitka_PyLong_FromLong(expected);
    nuitka_bool result = RICH_COMPARE_EQ_NBOOL_OBJECT_LONG(format, expected_obj);
    Py_DECREF(expected_obj);

    return result;
}

int Nuitka_NormalizeForceCAnnotateFormat(PyThreadState *tstate, PyObject *format) {
    CHECK_OBJECT(format);

    nuitka_bool is_value = RICH_COMPARE_EQ_NBOOL_OBJECT_LONG(format, const_int_pos_1);
    if (unlikely(is_value == NUITKA_BOOL_EXCEPTION)) {
        return -1;
    }

    if (is_value == NUITKA_BOOL_TRUE) {
        return 1;
    }

    // Compiled annotate/evaluate functions cannot be re-executed by annotationlib
    // with fake globals, so handle FORWARDREF directly as VALUE and reject
    // VALUE_WITH_FAKE_GLOBALS (2) with NotImplementedError.
    nuitka_bool is_forwardref = _Nuitka_FormatEqualsLong(format, 3);
    if (unlikely(is_forwardref == NUITKA_BOOL_EXCEPTION)) {
        return -1;
    }

    if (is_forwardref == NUITKA_BOOL_TRUE) {
        return 1;
    }

    // Compiled annotate/evaluate functions cannot be re-executed by annotationlib,
    // so handle Format.STRING (4) directly; this also covers 3.14.0, which lacks
    // the probe that would otherwise fall back to annotations_to_string.
    nuitka_bool is_string = _Nuitka_FormatEqualsLong(format, 4);
    if (unlikely(is_string == NUITKA_BOOL_EXCEPTION)) {
        return -1;
    }

    if (is_string == NUITKA_BOOL_TRUE) {
        return 4;
    }

    SET_CURRENT_EXCEPTION_TYPE0(tstate, PyExc_NotImplementedError);
    return -1;
}

PyObject *Nuitka_FormatEvaluateStringResult(PyThreadState *tstate, PyObject *value) {
    CHECK_OBJECT(value);

    if (PyUnicode_Check(value)) {
        return value;
    }

    PyObject *annotationlib_module = PyImport_ImportModule("annotationlib");
    if (unlikely(annotationlib_module == NULL)) {
        Py_DECREF(value);
        return NULL;
    }

    PyObject *type_repr = PyObject_GetAttrString(annotationlib_module, "type_repr");
    Py_DECREF(annotationlib_module);

    if (unlikely(type_repr == NULL)) {
        Py_DECREF(value);
        return NULL;
    }

    PyObject *result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, type_repr, value);
    Py_DECREF(type_repr);
    Py_DECREF(value);

    return result;
}

// CPython 3.14.0 'annotationlib' lacks the VALUE_WITH_FAKE_GLOBALS probe added
// in 3.14.1, and would re-execute compiled annotate or materialized C functions
// for 'Format.STRING'. Converting here also covers modules compiled on newer
// 3.14 patch releases and loaded into a 3.14.0 runtime.
PyObject *Nuitka_FormatAnnotateStringResult(PyThreadState *tstate, PyObject *annotations) {
    CHECK_OBJECT(annotations);
    assert(PyDict_Check(annotations));

    PyObject *annotationlib_module = PyImport_ImportModule("annotationlib");
    if (unlikely(annotationlib_module == NULL)) {
        Py_DECREF(annotations);
        return NULL;
    }

    PyObject *annotations_to_string = PyObject_GetAttrString(annotationlib_module, "annotations_to_string");
    Py_DECREF(annotationlib_module);

    if (unlikely(annotations_to_string == NULL)) {
        Py_DECREF(annotations);
        return NULL;
    }

    PyObject *result = CALL_FUNCTION_WITH_SINGLE_ARG(tstate, annotations_to_string, annotations);
    Py_DECREF(annotations_to_string);
    Py_DECREF(annotations);

    return result;
}

static PyObject *Nuitka_Function_annotateFromMaterialized(PyObject *self, PyObject *format) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));
    CHECK_OBJECT(format);

    PyThreadState *tstate = PyThreadState_GET();

    // This C function has no re-executable '__code__', so 'Format.STRING' must
    // be converted here instead of by 'annotationlib' re-executing it.
    int normalized_format = Nuitka_NormalizeForceCAnnotateFormat(tstate, format);
    if (unlikely(normalized_format < 0)) {
        return NULL;
    }

    PyObject *annotations = Nuitka_Function_get_annotations(self, NULL);
    if (unlikely(annotations == NULL)) {
        return NULL;
    }

    if (normalized_format == 4) {
        return Nuitka_FormatAnnotateStringResult(tstate, annotations);
    }

    return annotations;
}

static PyMethodDef Nuitka_Function_annotate_from_materialized_method = {
    "__annotate__", (PyCFunction)Nuitka_Function_annotateFromMaterialized, METH_O, NULL};

static PyObject *Nuitka_Function_get_annotate(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    if (function->m_annotate == NULL) {
        Py_INCREF_IMMORTAL(Py_None);
        return Py_None;
    }

    if (function->m_annotate == Py_None) {
        return PyCFunction_NewEx(&Nuitka_Function_annotate_from_materialized_method, self, NULL);
    }

    CHECK_OBJECT(function->m_annotate);

    Py_INCREF(function->m_annotate);
    return function->m_annotate;
}

static int Nuitka_Function_set_annotate(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    // Same to us, immortal value needs no ref count handling for 3.14 only
    // code.
    if (value == Py_None) {
        value = NULL;
    }

    if (unlikely(value != NULL && !Nuitka_PyCheckCallable(value))) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "__annotate__ must be callable or None");
        return -1;
    }

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *old = function->m_annotate;
    CHECK_OBJECT_X(old);
    Py_XINCREF(value);
    function->m_annotate = value;
    Py_XDECREF(old);

    if (value != NULL) {
        old = function->m_annotations;
        CHECK_OBJECT_X(old);

        function->m_annotations = NULL;
        Py_XDECREF(old);
    }

    return 0;
}
#endif

static PyObject *Nuitka_Function_get_globals(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result = PyModule_GetDict(function->m_module);
    CHECK_OBJECT(result);

    Py_INCREF(result);
    return result;
}

#if PYTHON_VERSION >= 0x3a0
static PyObject *Nuitka_Function_get_builtins(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    PyThreadState *tstate = PyThreadState_GET();
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *builtins =
        LOOKUP_SUBSCRIPT(tstate, (PyObject *)MODULE_DICT(function->m_module), const_str_plain___builtins__);
    if (builtins == NULL) {
        return NULL;
    }

    if (PyModule_Check(builtins)) {
        PyObject *builtins_dict = (PyObject *)MODULE_DICT(builtins);
        Py_INCREF(builtins_dict);
        Py_DECREF(builtins);
        return builtins_dict;
    }

    return builtins;
}
#endif

#if PYTHON_VERSION >= 0x3c0
static int Nuitka_Function_set_type_params(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    CHECK_OBJECT_X(value);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    if (unlikely(value == NULL || !PyTuple_Check(value))) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "__type_params__ must be set to a tuple");
        return -1;
    }

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    Py_SETREF(function->m_type_params, Py_NewRef(value));
    return 0;
}

static PyObject *Nuitka_Function_get_type_params(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    if (function->m_type_params == NULL) {
        Py_INCREF_IMMORTAL(const_tuple_empty);
        return const_tuple_empty;
    }
    Py_INCREF(function->m_type_params);
    return function->m_type_params;
}
#endif

static int Nuitka_Function_set_module(PyObject *self, PyObject *value, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));
    CHECK_OBJECT_X(value);

    // __module__ accepts arbitrary objects, and deletion clears the slot.
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *old;
    Py_XINCREF(value);
    Py_BEGIN_CRITICAL_SECTION(self);
    old = function->m_module_name;
    function->m_module_name = value;
    Py_END_CRITICAL_SECTION();

    // A finalizer of the previous value can modify the function again.
    Py_XDECREF(old);
    return 0;
}

static PyObject *Nuitka_Function_get_module(PyObject *self, void *data) {
    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = Py_XNewRef(function->m_module_name);
    Py_END_CRITICAL_SECTION();

    return result != NULL ? result : Py_NewRef_IMMORTAL(Py_None);
}

static PyGetSetDef Nuitka_Function_getset[] = {
#if PYTHON_VERSION >= 0x300
    {(char *)"__qualname__", Nuitka_Function_get_qualname, Nuitka_Function_set_qualname, NULL},
#endif
#if PYTHON_VERSION < 0x300
    {(char *)"func_name", Nuitka_Function_get_name, Nuitka_Function_set_name, NULL},
#endif
    {(char *)"__name__", Nuitka_Function_get_name, Nuitka_Function_set_name, NULL},
#if PYTHON_VERSION < 0x300
    {(char *)"func_doc", Nuitka_Function_get_doc, Nuitka_Function_set_doc, NULL},
#endif
    {(char *)"__doc__", Nuitka_Function_get_doc, Nuitka_Function_set_doc, NULL},
#if PYTHON_VERSION < 0x300
    {(char *)"func_dict", Nuitka_Function_get_dict, Nuitka_Function_set_dict, NULL},
#endif
    {(char *)"__dict__", Nuitka_Function_get_dict, Nuitka_Function_set_dict, NULL},
#if PYTHON_VERSION < 0x300
    {(char *)"func_code", Nuitka_Function_get_code, Nuitka_Function_set_code, NULL},
#endif
    {(char *)"__code__", Nuitka_Function_get_code, Nuitka_Function_set_code, NULL},
#if PYTHON_VERSION < 0x300
    {(char *)"func_defaults", Nuitka_Function_get_defaults, Nuitka_Function_set_defaults, NULL},
#endif
    {(char *)"__defaults__", Nuitka_Function_get_defaults, Nuitka_Function_set_defaults, NULL},
#if PYTHON_VERSION < 0x300
    {(char *)"func_globals", Nuitka_Function_get_globals, Nuitka_Function_set_readonly, NULL},
#endif
    {(char *)"__closure__", Nuitka_Function_get_closure, Nuitka_Function_set_readonly, NULL},
#if PYTHON_VERSION < 0x300
    {(char *)"func_closure", Nuitka_Function_get_closure, Nuitka_Function_set_readonly, NULL},
#endif
    {(char *)"__globals__", Nuitka_Function_get_globals, Nuitka_Function_set_readonly, NULL},
    {(char *)"__module__", Nuitka_Function_get_module, Nuitka_Function_set_module, NULL},
#if PYTHON_VERSION >= 0x300
    {(char *)"__kwdefaults__", Nuitka_Function_get_kwdefaults, Nuitka_Function_set_kwdefaults, NULL},
    {(char *)"__annotations__", Nuitka_Function_get_annotations, Nuitka_Function_set_annotations, NULL},
#endif
#if PYTHON_VERSION >= 0x3a0
    {(char *)"__builtins__", Nuitka_Function_get_builtins, Nuitka_Function_set_readonly, NULL},
#endif
#if PYTHON_VERSION >= 0x3c0
    {(char *)"__type_params__", Nuitka_Function_get_type_params, Nuitka_Function_set_type_params, NULL},
#endif
#if PYTHON_VERSION >= 0x3e0
    {(char *)"__annotate__", Nuitka_Function_get_annotate, Nuitka_Function_set_annotate, NULL},
#endif
    {(char *)"__compiled__", Nuitka_Function_get_compiled, Nuitka_Function_set_compiled, NULL},
    {(char *)"__compiled_constant__", Nuitka_Function_get_compiled_constant, Nuitka_Function_set_compiled_constant,
     NULL},
    {NULL}};

static PyObject *Nuitka_Function_reduce(PyObject *self, PyObject *unused) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

#if PYTHON_VERSION < 0x300
    return Nuitka_CompiledObject_GetNameRef(self, &function->m_name);
#else
    return Nuitka_CompiledObject_GetNameRef(self, &function->m_qualname);
#endif
}

static PyObject *Nuitka_Function_clone(PyObject *self, PyObject *unused) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));
    assert(_PyObject_GC_IS_TRACKED(self));

#if PYTHON_VERSION >= 0x300
    PyThreadState *tstate = PyThreadState_GET();

    PyObject *annotations = NULL;

#if PYTHON_VERSION >= 0x3e0
    bool annotations_explicit_none = function->m_annotate == NULL && function->m_annotations != NULL;

    if (function->m_annotate != NULL && function->m_annotate != Py_None) {
        annotations = function->m_annotate;
        Py_INCREF(annotations);
    } else
#endif
    {
        // Copying a sparse dictionary can execute Python code that replaces the source.
        annotations = Py_XNewRef(function->m_annotations);

        if (annotations != NULL) {
            if (DICT_SIZE(annotations) != 0) {
                PyObject *source = annotations;
                annotations = DICT_COPY(tstate, source);
                Py_DECREF(source);

                if (unlikely(annotations == NULL)) {
                    return NULL;
                }
            } else {
                Py_CLEAR(annotations);
            }
        }
    }

    PyObject *kwdefaults = Py_XNewRef(function->m_kwdefaults);
    if (kwdefaults != NULL) {
        if (DICT_SIZE(kwdefaults) != 0) {
            PyObject *source = kwdefaults;
            kwdefaults = DICT_COPY(tstate, source);
            Py_DECREF(source);

            if (unlikely(kwdefaults == NULL)) {
                Py_XDECREF(annotations);
                return NULL;
            }
        } else {
            Py_CLEAR(kwdefaults);
        }
    }
#endif

    for (Py_ssize_t i = 0; i < function->m_closure_given; i++) {
        assert(function->m_closure[i]);
        Py_INCREF(function->m_closure[i]);
    }

#if PYTHON_VERSION >= 0x3c0
    Py_XINCREF(function->m_type_params);
#endif

    PyObject *name;
    PyObject *defaults;
    PyObject *module_name;
#if PYTHON_VERSION >= 0x300
    PyObject *qualname;
#endif
    Py_BEGIN_CRITICAL_SECTION(self);
    name = Py_NewRef(function->m_name);
    defaults = Py_NewRef(function->m_defaults);
    module_name = Py_XNewRef(function->m_module_name);
#if PYTHON_VERSION >= 0x300
    qualname = Py_NewRef(function->m_qualname);
#endif
    Py_END_CRITICAL_SECTION();

    struct Nuitka_FunctionObject *result =
        Nuitka_Function_New(function->m_c_code, name,
#if PYTHON_VERSION >= 0x300
                            qualname,
#endif
                            function->m_code_object, defaults,
#if PYTHON_VERSION >= 0x300
                            kwdefaults, annotations,
#endif
                            function->m_module, function->m_doc, function->m_closure, function->m_closure_given
#if PYTHON_VERSION >= 0x300
                            ,
#if PYTHON_VERSION >= 0x3c0
                            function->m_type_params
#else
                            NULL
#endif
#endif
        );

    Py_XSETREF(result->m_module_name, module_name);

    Py_DECREF(name);
#if PYTHON_VERSION >= 0x300
    Py_DECREF(qualname);
#endif

#if PYTHON_VERSION >= 0x3e0
    if (annotations_explicit_none && result->m_annotate != NULL) {
        Py_DECREF(result->m_annotate);
        result->m_annotate = NULL;
    }
#endif

    return (PyObject *)result;
}

#define MAX_FUNCTION_FREE_LIST_COUNT 100
static struct Nuitka_FunctionObject *free_list_functions = NULL;
static int free_list_functions_count = 0;
NUITKA_FREELIST_DECLARE_LOCK(free_list_functions)

static void Nuitka_Function_clear_attributes(struct Nuitka_FunctionObject *function) {
    Py_CLEAR(function->m_module_name);
    Py_CLEAR(function->m_dict);
#if PYTHON_VERSION >= 0x300
    Py_CLEAR(function->m_kwdefaults);
    Py_CLEAR(function->m_annotations);
#endif
#if PYTHON_VERSION >= 0x3e0
    Py_CLEAR(function->m_annotate);
#endif
}

static int Nuitka_Function_tp_clear(PyObject *self) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    // A finalizer can call the function while its cycle is being cleared.
    // Shared closure cells must stay usable by surviving functions.
    replacePositionalDefaults(function, Py_None);
#if PYTHON_VERSION >= 0x3c0
    Py_SETREF(function->m_type_params, Py_NewRef_IMMORTAL(const_tuple_empty));
#endif
    Nuitka_Function_clear_attributes(function);

    return 0;
}

static void Nuitka_Function_tp_dealloc(PyObject *self) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

#if _DEBUG_REFCOUNTS
    count_active_Nuitka_Function_Type -= 1;
    count_released_Nuitka_Function_Type += 1;
#endif

    assert(Nuitka_Function_Check((PyObject *)function));
    assert(_PyObject_GC_IS_TRACKED(function));

#ifndef __NUITKA_NO_ASSERT__
    PyThreadState *tstate = PyThreadState_GET();

    struct Nuitka_ExceptionPreservationItem saved_exception_state1;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception_state1);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception_state1);
#endif
    Nuitka_GC_UnTrack(function);

    if (function->m_weakrefs != NULL) {
        PyObject_ClearWeakRefs((PyObject *)function);
    }

    Py_DECREF(function->m_name);
#if PYTHON_VERSION >= 0x300
    Py_DECREF(function->m_qualname);
#endif

#if PYTHON_VERSION >= 0x3c0
    Py_XDECREF(function->m_type_params);
#endif

    Nuitka_Function_clear_attributes(function);
    Py_DECREF(function->m_defaults);

    Py_XDECREF(function->m_doc);

    for (Py_ssize_t i = 0; i < function->m_closure_given; i++) {
        assert(function->m_closure[i]);
        Py_DECREF(function->m_closure[i]);
    }

    releaseToFreeList(free_list_functions, function, MAX_FUNCTION_FREE_LIST_COUNT);

#ifndef __NUITKA_NO_ASSERT__
    struct Nuitka_ExceptionPreservationItem saved_exception_state2;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception_state2);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception_state2);

    ASSERT_SAME_EXCEPTION_STATE(&saved_exception_state1, &saved_exception_state2);
#endif
}

static PyObject *Nuitka_Function_keep_alive(PyObject *self, PyObject *unused) {
    NUITKA_UNREFERENCED_PARAMETER(unused);

    CHECK_OBJECT(self);
    assert(Nuitka_Function_Check(self));

    // Deliberately leak a reference. External C code, e.g. PySide6 signal
    // connections, may hold a borrowed pointer to compiled methods and release
    // it after interpreter finalization, which would be a use after free
    // otherwise.
    Py_INCREF(self);

    Py_RETURN_NONE;
}

static PyMethodDef Nuitka_Function_methods[] = {
    {"__reduce__", (PyCFunction)Nuitka_Function_reduce, METH_NOARGS, NULL},
    {"clone", (PyCFunction)Nuitka_Function_clone, METH_NOARGS, NULL},
    {"__nuitka_keep_alive__", (PyCFunction)Nuitka_Function_keep_alive, METH_NOARGS, NULL},
    {NULL}};

static PyObject *Nuitka_Function_tp_call(PyObject *self, PyObject *tuple_args, PyObject *kw);

PyTypeObject Nuitka_Function_Type = {
    PyVarObject_HEAD_INIT(NULL, 0) "compiled_function", // tp_name
    sizeof(struct Nuitka_FunctionObject),               // tp_basicsize
    sizeof(struct Nuitka_CellObject *),                 // tp_itemsize
    (destructor)Nuitka_Function_tp_dealloc,             // tp_dealloc
#if PYTHON_VERSION < 0x380 || defined(_NUITKA_EXPERIMENTAL_DISABLE_VECTORCALL_SLOT)
    0, // tp_print
#else
    offsetof(struct Nuitka_FunctionObject, m_vectorcall), // tp_vectorcall_offset
#endif
    0,                                    // tp_getattr
    0,                                    // tp_setattr
    0,                                    // tp_compare
    (reprfunc)Nuitka_Function_tp_repr,    // tp_repr
    0,                                    // tp_as_number
    0,                                    // tp_as_sequence
    0,                                    // tp_as_mapping
    (hashfunc)Nuitka_Function_tp_hash,    // tp_hash
    (ternaryfunc)Nuitka_Function_tp_call, // tp_call
    0,                                    // tp_str
    0,                                    // tp_getattro (PyObject_GenericGetAttr)
    0,                                    // tp_setattro
    0,                                    // tp_as_buffer
    Py_TPFLAGS_DEFAULT |
#if PYTHON_VERSION < 0x300
        Py_TPFLAGS_HAVE_WEAKREFS |
#endif
#if PYTHON_VERSION >= 0x380 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_VECTORCALL_SLOT)
        _Py_TPFLAGS_HAVE_VECTORCALL |
#endif
#if PYTHON_VERSION >= 0x380
        Py_TPFLAGS_METHOD_DESCRIPTOR |
#endif
        Py_TPFLAGS_HAVE_GC,                             // tp_flags
    0,                                                  // tp_doc
    (traverseproc)Nuitka_Function_tp_traverse,          // tp_traverse
    (inquiry)Nuitka_Function_tp_clear,                  // tp_clear
    0,                                                  // tp_richcompare
    offsetof(struct Nuitka_FunctionObject, m_weakrefs), // tp_weaklistoffset
    0,                                                  // tp_iter
    0,                                                  // tp_iternext
    Nuitka_Function_methods,                            // tp_methods
    0,                                                  // tp_members
    Nuitka_Function_getset,                             // tp_getset
    0,                                                  // tp_base
    0,                                                  // tp_dict
    Nuitka_Function_descr_get,                          // tp_descr_get
    0,                                                  // tp_descr_set
    offsetof(struct Nuitka_FunctionObject, m_dict),     // tp_dictoffset
    0,                                                  // tp_init
    0,                                                  // tp_alloc
    0,                                                  // tp_new
    0,                                                  // tp_free
    0,                                                  // tp_is_gc
    0,                                                  // tp_bases
    0,                                                  // tp_mro
    0,                                                  // tp_cache
    0,                                                  // tp_subclasses
    0,                                                  // tp_weaklist
    0,                                                  // tp_del
    0                                                   // tp_version_tag
#if PYTHON_VERSION >= 0x300
    ,
    0 // tp_finalizer
#endif
};

void _initCompiledFunctionType(void) {
    Nuitka_PyType_Ready(&Nuitka_Function_Type, // type
                        &PyFunction_Type,      // base
                        true,                  // generic_get_attr
                        false,                 // generic_set_attr
                        false,                 // self_iter
                        false,                 // await_self_iter
                        false                  // await_self_aiter
    );

    // Be a paranoid subtype of uncompiled function, we want nothing shared.
    assert(Nuitka_Function_Type.tp_doc != PyFunction_Type.tp_doc);
    assert(Nuitka_Function_Type.tp_traverse != PyFunction_Type.tp_traverse);
    assert(Nuitka_Function_Type.tp_clear != PyFunction_Type.tp_clear || PyFunction_Type.tp_clear == NULL);
    assert(Nuitka_Function_Type.tp_richcompare != PyFunction_Type.tp_richcompare ||
           PyFunction_Type.tp_richcompare == NULL);
    assert(Nuitka_Function_Type.tp_weaklistoffset != PyFunction_Type.tp_weaklistoffset);
    assert(Nuitka_Function_Type.tp_iter != PyFunction_Type.tp_iter || PyFunction_Type.tp_iter == NULL);
    assert(Nuitka_Function_Type.tp_iternext != PyFunction_Type.tp_iternext || PyFunction_Type.tp_iternext == NULL);
    assert(Nuitka_Function_Type.tp_methods != PyFunction_Type.tp_methods);
    assert(Nuitka_Function_Type.tp_members != PyFunction_Type.tp_members);
    assert(Nuitka_Function_Type.tp_getset != PyFunction_Type.tp_getset);
    assert(Nuitka_Function_Type.tp_dict != PyFunction_Type.tp_dict);
    assert(Nuitka_Function_Type.tp_descr_get != PyFunction_Type.tp_descr_get);

    assert(Nuitka_Function_Type.tp_descr_set != PyFunction_Type.tp_descr_set || PyFunction_Type.tp_descr_set == NULL);
    assert(Nuitka_Function_Type.tp_dictoffset != PyFunction_Type.tp_dictoffset);
    // TODO: These get changed and into the same thing, not sure what to compare against, project something
    // assert(Nuitka_Function_Type.tp_init != PyFunction_Type.tp_init || PyFunction_Type.tp_init == NULL);
    // assert(Nuitka_Function_Type.tp_alloc != PyFunction_Type.tp_alloc || PyFunction_Type.tp_alloc == NULL);
    // assert(Nuitka_Function_Type.tp_new != PyFunction_Type.tp_new || PyFunction_Type.tp_new == NULL);
    // assert(Nuitka_Function_Type.tp_free != PyFunction_Type.tp_free || PyFunction_Type.tp_free == NULL);
    assert(Nuitka_Function_Type.tp_bases != PyFunction_Type.tp_bases);
    assert(Nuitka_Function_Type.tp_mro != PyFunction_Type.tp_mro);
    assert(Nuitka_Function_Type.tp_cache != PyFunction_Type.tp_cache || PyFunction_Type.tp_cache == NULL);
    assert(Nuitka_Function_Type.tp_subclasses != PyFunction_Type.tp_subclasses ||
           PyFunction_Type.tp_subclasses == NULL);
    assert(Nuitka_Function_Type.tp_weaklist != PyFunction_Type.tp_weaklist);
    assert(Nuitka_Function_Type.tp_del != PyFunction_Type.tp_del || PyFunction_Type.tp_del == NULL);
#if PYTHON_VERSION >= 0x300
    assert(Nuitka_Function_Type.tp_finalize != PyFunction_Type.tp_finalize || PyFunction_Type.tp_finalize == NULL);
#endif

    // Make sure we don't miss out on attributes we are not having or should not have.
#ifndef __NUITKA_NO_ASSERT__
    for (struct PyGetSetDef *own = &Nuitka_Function_getset[0]; own->name != NULL; own++) {
        bool found = false;

        for (struct PyGetSetDef *related = PyFunction_Type.tp_getset; related->name != NULL; related++) {
            if (strcmp(related->name, own->name) == 0) {
                found = true;
            }
        }

        if (found == false) {
            if (strcmp(own->name, "__doc__") == 0) {
                // We do that one differently right now.
                continue;
            }
#if PYTHON_VERSION < 0x300
            if (strcmp(own->name, "func_doc") == 0) {
                // We do that one differently right now.
                continue;
            }
#endif

            if (strcmp(own->name, "__globals__") == 0) {
                // We do that one differently right now.
                continue;
            }

#if PYTHON_VERSION < 0x300
            if (strcmp(own->name, "func_globals") == 0) {
                // We do that one differently right now.
                continue;
            }
#endif

#if PYTHON_VERSION >= 0x3a0
            if (strcmp(own->name, "__builtins__") == 0) {
                // We do that one differently right now.
                continue;
            }
#endif

            if (strcmp(own->name, "__module__") == 0) {
                // We do that one differently right now.
                continue;
            }

            if (strcmp(own->name, "__closure__") == 0) {
                // We have to do that differently, because we do not keep this around until
                // needed, and we make it read-only
                continue;
            }

#if PYTHON_VERSION < 0x300
            if (strcmp(own->name, "func_closure") == 0) {
                // We have to do that differently, because we do not keep this around until
                // needed, and we make it read-only
                continue;
            }
#endif

            if (strcmp(own->name, "__compiled__") == 0 || strcmp(own->name, "__compiled_constant__") == 0) {
                // Nuitka-specific attributes not present on CPython's PyFunction_Type.
                continue;
            }

            PRINT_FORMAT("Not found in uncompiled type: %s\n", own->name);
            NUITKA_CANNOT_GET_HERE("Type problem");
        }
    }

    for (struct PyGetSetDef *related = PyFunction_Type.tp_getset; related->name != NULL; related++) {
        bool found = false;

        for (struct PyGetSetDef *own = &Nuitka_Function_getset[0]; own->name != NULL; own++) {
            if (strcmp(related->name, own->name) == 0) {
                found = true;
            }
        }

        if (found == false) {
            PRINT_FORMAT("Not found in compiled type: %s\n", related->name);
            NUITKA_CANNOT_GET_HERE("Type problem");
        }
    }

    for (struct PyMemberDef *related = PyFunction_Type.tp_members; related->name != NULL; related++) {
        bool found = false;

        for (struct PyGetSetDef *own = &Nuitka_Function_getset[0]; own->name != NULL; own++) {
            if (strcmp(related->name, own->name) == 0) {
                found = true;
            }
        }

        if (found == false) {
            PRINT_FORMAT("Not found in compiled type: %s\n", related->name);
            NUITKA_CANNOT_GET_HERE("Type problem");
        }
    }
#endif
}

// Shared implementations for empty functions. When a function body is empty, but
// still needs to exist, e.g. overloaded functions, this is saving the effort to
// produce one.
static PyObject *_Nuitka_FunctionEmptyCodeNoneImpl(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                   PyObject **python_pars) {
    CHECK_OBJECT((PyObject *)function);
    assert(Nuitka_Function_Check((PyObject *)function));
    assert(_PyObject_GC_IS_TRACKED(function));

    Py_ssize_t arg_count = function->m_args_overall_count;

    for (Py_ssize_t i = 0; i < arg_count; i++) {
        Py_DECREF(python_pars[i]);
    }

    PyObject *result = Py_None;

    Py_INCREF(result);
    return result;
}

static PyObject *_Nuitka_FunctionEmptyCodeTrueImpl(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                   PyObject **python_pars) {
    CHECK_OBJECT((PyObject *)function);
    assert(Nuitka_Function_Check((PyObject *)function));
    assert(_PyObject_GC_IS_TRACKED(function));

    Py_ssize_t arg_count = function->m_args_overall_count;

    for (Py_ssize_t i = 0; i < arg_count; i++) {
        Py_DECREF(python_pars[i]);
    }

    PyObject *result = Py_True;

    Py_INCREF_IMMORTAL(result);
    return result;
}

static PyObject *_Nuitka_FunctionEmptyCodeFalseImpl(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                    PyObject **python_pars) {
    CHECK_OBJECT((PyObject *)function);
    assert(Nuitka_Function_Check((PyObject *)function));
    assert(_PyObject_GC_IS_TRACKED(function));

    Py_ssize_t arg_count = function->m_args_overall_count;

    for (Py_ssize_t i = 0; i < arg_count; i++) {
        Py_DECREF(python_pars[i]);
    }

    PyObject *result = Py_False;
    Py_INCREF_IMMORTAL(result);
    return result;
}

static PyObject *_Nuitka_FunctionEmptyCodeGenericImpl(PyThreadState *tstate,
                                                      struct Nuitka_FunctionObject const *function,
                                                      PyObject **python_pars) {
    CHECK_OBJECT((PyObject *)function);
    assert(Nuitka_Function_Check((PyObject *)function));
    assert(_PyObject_GC_IS_TRACKED(function));

    Py_ssize_t arg_count = function->m_args_overall_count;

    for (Py_ssize_t i = 0; i < arg_count; i++) {
        Py_DECREF(python_pars[i]);
    }

    PyObject *result = function->m_constant_return_value;

    Py_INCREF_IMMORTAL(result);
    return result;
}

void Nuitka_Function_EnableConstReturnTrue(struct Nuitka_FunctionObject *function) {
    function->m_constant_return_value = Py_True;
    function->m_c_code = _Nuitka_FunctionEmptyCodeTrueImpl;
}

void Nuitka_Function_EnableConstReturnFalse(struct Nuitka_FunctionObject *function) {
    function->m_constant_return_value = Py_False;
    function->m_c_code = _Nuitka_FunctionEmptyCodeFalseImpl;
}

void Nuitka_Function_EnableConstReturnGeneric(struct Nuitka_FunctionObject *function, PyObject *value) {
#if PYTHON_VERSION >= 0x3c0
    assert(_Py_IsImmortal(value));
#endif
    function->m_constant_return_value = value;
    function->m_c_code = _Nuitka_FunctionEmptyCodeGenericImpl;
}

#ifdef _NUITKA_PLUGIN_DILL_ENABLED
int Nuitka_Function_GetFunctionCodeIndex(PyThreadState *tstate, struct Nuitka_FunctionObject *function,
                                         struct Nuitka_FunctionTableEntry const *function_table) {

    if (function->m_c_code == _Nuitka_FunctionEmptyCodeTrueImpl) {
        return -2;
    }

    if (function->m_c_code == _Nuitka_FunctionEmptyCodeFalseImpl) {
        return -3;
    }

    if (function->m_c_code == _Nuitka_FunctionEmptyCodeNoneImpl) {
        return -4;
    }

    if (function->m_c_code == _Nuitka_FunctionEmptyCodeGenericImpl) {
        return -5;
    }

    struct Nuitka_FunctionTableEntry const *current = function_table;
    int offset = 0;

    while (current->impl != NULL) {
        if (current->impl == function->m_c_code) {
            break;
        }

        current += 1;
        offset += 1;
    }

    if (current->impl == NULL) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "Cannot find compiled function in module.");
        return -1;
    }

    return offset;
}

PyObject *Nuitka_Function_GetFunctionState(struct Nuitka_FunctionObject *function,
                                           struct Nuitka_FunctionTableEntry const *function_table) {
    PyThreadState *tstate = PyThreadState_GET();

    int offset = Nuitka_Function_GetFunctionCodeIndex(tstate, function, function_table);

    if (unlikely(offset == -1)) {
        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "Cannot find compiled function in module.");
        return NULL;
    }

    PyObject *code_object_desc = Nuitka_Function_ExtractCodeObjectDescription(tstate, function);

    PyObject *result = MAKE_TUPLE_EMPTY(tstate, 11);
    PyObject *function_index = Nuitka_PyLong_FromLong(offset);
    if (offset >= 0 && function_table[offset].key != NULL) {
        function_index = MAKE_TUPLE2_0(tstate, function_index, Nuitka_String_FromString(function_table[offset].key));
    }
    PyTuple_SET_ITEM(result, 0, function_index);
    PyTuple_SET_ITEM(result, 1, code_object_desc);
    PyTuple_SET_ITEM(result, 2, Nuitka_Function_get_defaults((PyObject *)function, NULL));
#if PYTHON_VERSION >= 0x300
    PyTuple_SET_ITEM0(result, 3, function->m_kwdefaults ? function->m_kwdefaults : Py_None);
#else
    PyTuple_SET_ITEM_IMMORTAL(result, 3, Py_None);
#endif
    PyTuple_SET_ITEM0(result, 4, function->m_doc != NULL ? function->m_doc : Py_None);

    if (offset == -5) {
        CHECK_OBJECT(function->m_constant_return_value);
        PyTuple_SET_ITEM_IMMORTAL(result, 5, function->m_constant_return_value);
    } else {
        PyTuple_SET_ITEM_IMMORTAL(result, 5, Py_None);
    }

#if PYTHON_VERSION >= 0x300
    PyTuple_SET_ITEM(result, 6, Nuitka_CompiledObject_GetNameRef((PyObject *)function, &function->m_qualname));
#else
    PyTuple_SET_ITEM_IMMORTAL(result, 6, Py_None);
#endif

    if (function->m_closure_given > 0) {
        PyObject *closure = MAKE_TUPLE_EMPTY(tstate, function->m_closure_given);
        PyTuple_SET_ITEM(result, 7, closure);

        for (Py_ssize_t i = 0; i < function->m_closure_given; i++) {
            PyObject *cell_value = Nuitka_CellOrPyCell_GetRef((PyObject *)function->m_closure[i]);

            if (unlikely(cell_value == NULL)) {
                Py_DECREF(result);
                SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_ValueError, "Cell is empty");
                return NULL;
            }

            PyTuple_SET_ITEM(closure, i, cell_value);
        }
    } else {
        PyTuple_SET_ITEM_IMMORTAL(result, 7, Py_None);
    }

#if PYTHON_VERSION >= 0x300
    PyTuple_SET_ITEM0(result, 8,
                      (function->m_annotations && DICT_SIZE(function->m_annotations) > 0) ? function->m_annotations
                                                                                          : Py_None);
#else
    PyTuple_SET_ITEM_IMMORTAL(result, 8, Py_None);
#endif

    PyTuple_SET_ITEM0(result, 9, function->m_dict ? function->m_dict : Py_None);
    PyTuple_SET_ITEM(result, 10, Nuitka_Function_get_module((PyObject *)function, NULL));
    CHECK_OBJECT_DEEP(result);

    return result;
}

struct Nuitka_FunctionObject *Nuitka_Function_CreateFunctionViaCodeIndex(
    PyObject *module, PyObject *function_qualname, PyObject *function_index, PyObject *code_object_desc,
    PyObject *constant_return_value, PyObject *defaults, PyObject *kw_defaults, PyObject *doc, PyObject *closure,
    PyObject *annotations, PyObject *func_dict, PyObject *func_module_name,
    struct Nuitka_FunctionTableEntry const *function_table, int function_table_size) {
    int offset = -1;
    if (Nuitka_String_CheckExact(function_index)) {
        for (int i = 0; i < function_table_size; i++) {
            char const *key = function_table[i].key;
#if PYTHON_VERSION >= 0x300
            if (key != NULL && Nuitka_Unicode_CompareWithASCIIString(function_index, key) == 0) {
#else
            if (key != NULL && strlen(key) == (size_t)PyString_GET_SIZE(function_index) &&
                strcmp(PyString_AS_STRING(function_index), key) == 0) {
#endif
                offset = i;
                break;
            }
        }

        if (offset == -1) {
            PyThreadState *tstate = PyThreadState_GET();

            SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError,
                                            "Cannot find compiled function in spawned main module.");
            return NULL;
        }
    } else {
        if (PyTuple_CheckExact(function_index)) {
            function_index = PyTuple_GET_ITEM(function_index, 0);
        }
        offset = PyLong_AsLong(function_index);
    }

    if (offset >= function_table_size || offset < -5 || offset == -1) {
        PyThreadState *tstate = PyThreadState_GET();

        SET_CURRENT_EXCEPTION_TYPE0_STR(tstate, PyExc_TypeError, "Wrong offset for compiled function.");
        return NULL;
    }

    PyObject *filename = PyTuple_GET_ITEM(code_object_desc, 0);
    PyObject *function_name = PyTuple_GET_ITEM(code_object_desc, 1);
    PyObject *line = PyTuple_GET_ITEM(code_object_desc, 2);
    int line_int = PyLong_AsLong(line);
    assert(line_int != -1);

    PyObject *arg_names = PyTuple_GET_ITEM(code_object_desc, 3);
    PyObject *arg_count = PyTuple_GET_ITEM(code_object_desc, 4);
    int arg_count_int = PyLong_AsLong(arg_count);
    assert(arg_count_int != -1);

    PyObject *flags = PyTuple_GET_ITEM(code_object_desc, 5);
    int flags_int = PyLong_AsLong(flags);
    assert(flags_int != -1);

    PyObject *kw_only_count = PyTuple_GET_ITEM(code_object_desc, 6);
    int kw_only_count_int = PyLong_AsLong(kw_only_count);
    assert(kw_only_count_int != -1);

    PyObject *pos_only_count = PyTuple_GET_ITEM(code_object_desc, 7);
    int pos_only_count_int = PyLong_AsLong(pos_only_count);
    assert(pos_only_count_int != -1);

    PyCodeObject *code_object =
        MAKE_CODE_OBJECT(filename, line_int, flags_int, function_name, function_qualname, arg_names,
                         NULL, // free_vars
                         arg_count_int, kw_only_count_int, pos_only_count_int);
    if (unlikely(code_object == NULL)) {
        return NULL;
    }

    Py_ssize_t closure_size;

    if (closure != Py_None) {
        closure_size = PyTuple_GET_SIZE(closure);
    } else {
        closure_size = 0;
    }

    NUITKA_DYNAMIC_ARRAY_DECL(closure_cells, struct Nuitka_CellObject *, closure_size);

    for (Py_ssize_t i = 0; i < closure_size; i++) {
        closure_cells[i] = Nuitka_Cell_New0(PyTuple_GET_ITEM(closure, i));
    }

    // Function creation takes no reference to these.
    Py_INCREF(defaults);

    if (kw_defaults == Py_None) {
        kw_defaults = NULL;
    } else {
        Py_INCREF(kw_defaults);
    }

    if (annotations == Py_None) {
        annotations = NULL;
    } else {
        Py_INCREF(annotations);
    }

    // Determine the metadata to restore before constructing the function.
    PyObject *restored_module_name = Py_XNewRef(func_module_name);
    if (func_module_name == NULL && func_dict != Py_None) {
        // Older serialized state represented __module__ as a dictionary entry.
        PyThreadState *tstate = PyThreadState_GET();
        restored_module_name = DICT_GET_ITEM1(tstate, func_dict, const_str_plain___module__);
        if (restored_module_name == NULL) {
            DROP_ERROR_OCCURRED(tstate);
        }
    }

    struct Nuitka_FunctionObject *result =
        Nuitka_Function_New(offset >= 0 ? function_table[offset].impl : NULL, code_object->co_name,
#if PYTHON_VERSION >= 0x300
                            function_qualname,
#endif
                            code_object, defaults,
#if PYTHON_VERSION >= 0x300
                            kw_defaults, annotations,
#endif
                            module, doc, closure_cells, closure_size
#if PYTHON_VERSION >= 0x300
                            ,
                            NULL
#endif
        );

    CHECK_OBJECT(result);

    if (restored_module_name != NULL) {
        Py_XSETREF(result->m_module_name, restored_module_name);
    }

    if (offset == -2) {
        Nuitka_Function_EnableConstReturnTrue(result);
    } else if (offset == -3) {
        Nuitka_Function_EnableConstReturnFalse(result);
    } else if (offset == -4) {
        result->m_c_code = _Nuitka_FunctionEmptyCodeNoneImpl;
    } else if (offset == -5) {
        CHECK_OBJECT(constant_return_value);

        Py_SET_REFCNT_IMMORTAL(constant_return_value);

        Nuitka_Function_EnableConstReturnGeneric(result, constant_return_value);

        Py_INCREF_IMMORTAL(constant_return_value);
    } else if (offset < 0) {
        NUITKA_CANNOT_GET_HERE("Compiled function un-pickle problem");
    }

    assert(result->m_dict == NULL);
    if (func_dict != Py_None) {
        Py_INCREF(func_dict);
        result->m_dict = func_dict;
    }

    assert(result->m_c_code != NULL);

    return result;
}

PyObject *Nuitka_Function_ExtractCodeObjectDescription(PyThreadState *tstate, struct Nuitka_FunctionObject *function) {
    PyObject *code_object_desc = MAKE_TUPLE_EMPTY(tstate, 8);

    PyTuple_SET_ITEM0(code_object_desc, 0, function->m_code_object->co_filename);
    PyTuple_SET_ITEM0(code_object_desc, 1, function->m_code_object->co_name);
    PyTuple_SET_ITEM(code_object_desc, 2, Nuitka_PyLong_FromLong(function->m_code_object->co_firstlineno));
#if PYTHON_VERSION < 0x3b0
    PyTuple_SET_ITEM0(code_object_desc, 3, function->m_code_object->co_varnames);
#else
    // spell-checker: ignore PyCode_GetVarnames
    PyTuple_SET_ITEM(code_object_desc, 3, PyCode_GetVarnames(function->m_code_object));
#endif
    PyTuple_SET_ITEM(code_object_desc, 4, Nuitka_PyLong_FromLong(function->m_code_object->co_argcount));
    PyTuple_SET_ITEM(code_object_desc, 5, Nuitka_PyLong_FromLong(function->m_code_object->co_flags));

#if PYTHON_VERSION < 0x300
    PyTuple_SET_ITEM0(code_object_desc, 6, const_int_0);
#else
    PyTuple_SET_ITEM(code_object_desc, 6, Nuitka_PyLong_FromLong(function->m_code_object->co_kwonlyargcount));
#endif

#if PYTHON_VERSION < 0x380
    PyTuple_SET_ITEM0(code_object_desc, 7, const_int_0);
#else
    PyTuple_SET_ITEM(code_object_desc, 7, Nuitka_PyLong_FromLong(function->m_code_object->co_posonlyargcount));
#endif

    CHECK_OBJECT_DEEP(code_object_desc);

    return code_object_desc;
}
#endif

#if PYTHON_VERSION >= 0x380 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_VECTORCALL_SLOT)
static PyObject *Nuitka_Function_tp_vectorcall(PyObject *self, PyObject *const *stack, size_t nargsf,
                                               PyObject *kw_names);
#endif

#if PYTHON_VERSION < 0x300
struct Nuitka_FunctionObject *Nuitka_Function_New(function_impl_code c_code, PyObject *name, PyCodeObject *code_object,
                                                  PyObject *defaults, PyObject *module, PyObject *doc,
                                                  struct Nuitka_CellObject **closure, Py_ssize_t closure_given)
#else
struct Nuitka_FunctionObject *
Nuitka_Function_New(function_impl_code c_code, PyObject *name, PyObject *qualname, PyCodeObject *code_object,
                    PyObject *defaults, PyObject *kw_defaults, PyObject *annotations, PyObject *module, PyObject *doc,
                    struct Nuitka_CellObject **closure, Py_ssize_t closure_given, PyObject *type_params)
#endif
{
#if _DEBUG_REFCOUNTS
    count_active_Nuitka_Function_Type += 1;
    count_allocated_Nuitka_Function_Type += 1;
#endif

    // Resolve the initial module name before allocating the function object.
    // The owning module still supplies its globals and builtins.
    PyThreadState *tstate = PyThreadState_GET();
    PyObject *module_name = MODULE_NAME1(tstate, module);
    if (unlikely(module_name == NULL)) {
        DROP_ERROR_OCCURRED(tstate);
    }

    struct Nuitka_FunctionObject *result;

    allocateFromFreeList(free_list_functions, struct Nuitka_FunctionObject, Nuitka_Function_Type, closure_given);

    assert(closure_given == 0 || closure != NULL);

    memcpy(&result->m_closure[0], closure, closure_given * sizeof(struct Nuitka_CellObject *));
    result->m_closure_given = closure_given;

    if (c_code != NULL) {
        result->m_c_code = c_code;
        result->m_constant_return_value = NULL;
    } else {
        result->m_c_code = _Nuitka_FunctionEmptyCodeNoneImpl;
        result->m_constant_return_value = Py_None;
    }

    Py_INCREF(name);
    result->m_name = name;

#if PYTHON_VERSION >= 0x300
    // The "qualname" defaults to NULL for most compact C code.
    if (qualname == NULL) {
        qualname = name;
    }
    CHECK_OBJECT(qualname);

    Py_INCREF(qualname);
    result->m_qualname = qualname;
#endif

    if (defaults == NULL) {
        Py_INCREF_IMMORTAL(Py_None);
        defaults = Py_None;
    }
    CHECK_OBJECT(defaults);
    assert(defaults == Py_None || PyTuple_Check(defaults));
    result->m_defaults = defaults;

#if PYTHON_VERSION >= 0x300
    assert(kw_defaults == NULL || (PyDict_Check(kw_defaults) && DICT_SIZE(kw_defaults) > 0));
    result->m_kwdefaults = kw_defaults;
#endif

#if PYTHON_VERSION >= 0x3e0
    if (annotations == NULL) {
        result->m_annotations = NULL;
        result->m_annotate = NULL;
    } else if (Nuitka_PyCheckCallable(annotations)) {
        result->m_annotations = NULL;
        result->m_annotate = annotations;
    } else {
        assert(PyDict_Check(annotations) && DICT_SIZE(annotations) > 0);
        result->m_annotations = annotations;
        Py_INCREF_IMMORTAL(Py_None);
        result->m_annotate = Py_None;
    }
#elif PYTHON_VERSION >= 0x300
    assert(annotations == NULL || (PyDict_Check(annotations) && DICT_SIZE(annotations) > 0));
    result->m_annotations = annotations;
#endif

    result->m_code_object = code_object;
    result->m_args_positional_count = code_object->co_argcount;
    result->m_args_keywords_count = result->m_args_positional_count;
#if PYTHON_VERSION >= 0x300
    result->m_args_keywords_count += code_object->co_kwonlyargcount;
#endif
#if PYTHON_VERSION >= 0x380
    result->m_args_pos_only_count = code_object->co_posonlyargcount;
#endif

    result->m_args_overall_count = result->m_args_keywords_count + ((code_object->co_flags & CO_VARARGS) ? 1 : 0) +
                                   ((code_object->co_flags & CO_VARKEYWORDS) ? 1 : 0);

    result->m_args_simple = (code_object->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) == 0;
#if PYTHON_VERSION >= 0x300
    if (code_object->co_kwonlyargcount > 0) {
        result->m_args_simple = false;
    }
#endif

    if ((code_object->co_flags & CO_VARARGS) != 0) {
        result->m_args_star_list_index = result->m_args_keywords_count;
    } else {
        result->m_args_star_list_index = -1;
    }

    if ((code_object->co_flags & CO_VARKEYWORDS) != 0) {
        result->m_args_star_dict_index = result->m_args_keywords_count;

        if (code_object->co_flags & CO_VARARGS) {
            result->m_args_star_dict_index += 1;
        }
    } else {
        result->m_args_star_dict_index = -1;
    }

    result->m_varnames = Nuitka_GetCodeVarNames(code_object);

    result->m_module = module;

    result->m_module_name = module_name;

    Py_XINCREF(doc);
    result->m_doc = doc;

    result->m_dict = NULL;
    result->m_weakrefs = NULL;

    static Nuitka_ObjectCounter_t Nuitka_Function_counter = 0;
    result->m_counter = Nuitka_NextObjectCounter(&Nuitka_Function_counter);

#if PYTHON_VERSION >= 0x380 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_VECTORCALL_SLOT)
    result->m_vectorcall = (vectorcallfunc)Nuitka_Function_tp_vectorcall;
#endif

#if PYTHON_VERSION >= 0x3c0
    if (type_params == NULL) {
        result->m_type_params = const_tuple_empty;
        assert(_Py_IsImmortal(result->m_type_params));
    } else {
        result->m_type_params = type_params;
    }
#endif

    Nuitka_GC_Track(result);

    assert(Py_REFCNT(result) == 1);

    return result;
}

#if PYTHON_VERSION >= 0x300
static PyObject *getArgumentErrorNameRef(struct Nuitka_FunctionObject const *function) {
#if PYTHON_VERSION < 0x3a0
    // CPython switched from the code object's name to the function's qualified name in 3.10.
    return Py_NewRef(function->m_code_object->co_name);
#else
    return Nuitka_CompiledObject_GetNameRef((PyObject *)function, &function->m_qualname);
#endif
}

static void formatErrorTooManyArguments(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                        Py_ssize_t given, Py_ssize_t kw_only) {
    Py_ssize_t top_level_parameter_count = function->m_args_positional_count;
    Py_ssize_t defaults_given;
    NUITKA_BEGIN_DEFAULTS_ACCESS(function);
    defaults_given = getPositionalDefaultsCount(function->m_defaults);
    NUITKA_END_DEFAULTS_ACCESS();

    char const *plural = top_level_parameter_count == 1 && defaults_given == 0 ? "" : "s";
    char const *verb = given == 1 && kw_only == 0 ? "was" : "were";
    char keyword_only_part[100];

    if (kw_only > 0) {
        snprintf(keyword_only_part, sizeof(keyword_only_part) - 1,
                 " positional argument%s (and %" PY_FORMAT_SIZE_T "d keyword-only argument%s)", given != 1 ? "s" : "",
                 kw_only, kw_only != 1 ? "s" : "");
    } else {
        keyword_only_part[0] = 0;
    }

    PyObject *name = getArgumentErrorNameRef(function);
    PyObject *message;
    if (defaults_given == 0) {
        message = Nuitka_String_FromFormat("%U() takes %zd positional argument%s but %zd%s %s given", name,
                                           top_level_parameter_count, plural, given, keyword_only_part, verb);
    } else {
        message = Nuitka_String_FromFormat("%U() takes from %zd to %zd positional argument%s but %zd%s %s given", name,
                                           top_level_parameter_count - defaults_given, top_level_parameter_count,
                                           plural, given, keyword_only_part, verb);
    }
    Py_DECREF(name);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
}
#endif

static void formatErrorUnexpectedKeyword(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                         PyObject *key, bool pos_only_error) {
#if PYTHON_VERSION < 0x300
    NUITKA_UNREFERENCED_PARAMETER(tstate);
    assert(!pos_only_error);
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError, "%s() got an unexpected keyword argument '%s'",
                                        Nuitka_String_AsString(function->m_code_object->co_name),
                                        Nuitka_String_Check(key) ? Nuitka_String_AsString(key) : "<non-string>");
#else
    assert(PyUnicode_Check(key));
    PyObject *name = getArgumentErrorNameRef(function);
    PyObject *message;
    if (pos_only_error) {
        message = Nuitka_String_FromFormat("%U() got some positional-only arguments passed as keyword arguments: '%U'",
                                           name, key);
    } else {
        message = Nuitka_String_FromFormat("%U() got an unexpected keyword argument '%U'", name, key);
    }

    Py_DECREF(name);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
#endif
}

static void formatErrorKeywordsMustBeString(PyThreadState *tstate, struct Nuitka_FunctionObject const *function) {
#if PYTHON_VERSION < 0x390
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT1(PyExc_TypeError, "%s() keywords must be strings",
                                        Nuitka_String_AsString(function->m_code_object->co_name));
#else
    SET_CURRENT_EXCEPTION_TYPE0_STR_WITH_CONTEXT(tstate, PyExc_TypeError, "keywords must be strings");
#endif
}

static inline bool checkKeywordType(PyObject *arg_name) {
#if PYTHON_VERSION < 0x300
    return (PyString_Check(arg_name) || PyUnicode_Check(arg_name));
#else
    return PyUnicode_Check(arg_name) != 0;
#endif
}

#if PYTHON_VERSION >= 0x300
static void formatErrorNoArgumentAllowedKwSplit(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                PyObject *kw_names) {
#if PYTHON_VERSION >= 0x390
    Py_ssize_t kw_size = PyTuple_GET_SIZE(kw_names);

    for (Py_ssize_t i = 0; i < kw_size; i++) {
        if (unlikely(!checkKeywordType(PyTuple_GET_ITEM(kw_names, i)))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return;
        }
    }
#else
    if (unlikely(!checkKeywordType(PyTuple_GET_ITEM(kw_names, 0)))) {
        formatErrorKeywordsMustBeString(tstate, function);
        return;
    }
#endif

    formatErrorUnexpectedKeyword(tstate, function, PyTuple_GET_ITEM(kw_names, 0), false);
}
#endif

static void formatErrorNoArgumentAllowed(
#if PYTHON_VERSION >= 0x300
    PyThreadState *tstate,
#endif
    struct Nuitka_FunctionObject const *function,
#if PYTHON_VERSION >= 0x300
    PyObject *kw,
#endif
    Py_ssize_t given) {
#if PYTHON_VERSION < 0x300
    char const *function_name = Nuitka_String_AsString(function->m_code_object->co_name);

    PyErr_Format(PyExc_TypeError, "%s() takes no arguments (%zd given)", function_name, given);
#else
    if (kw == NULL) {
        formatErrorTooManyArguments(tstate, function, given, 0);
    } else {
        Py_ssize_t pos = 0;
        PyObject *key, *value;
        PyObject *first_key = NULL;

        while (Nuitka_DictNext(kw, &pos, &key, &value)) {
            if (unlikely(!checkKeywordType(key))) {
                formatErrorKeywordsMustBeString(tstate, function);
                return;
            }

            if (first_key == NULL) {
                first_key = key;
#if PYTHON_VERSION < 0x390
                break;
#endif
            }
        }

        assert(first_key != NULL);

        formatErrorUnexpectedKeyword(tstate, function, first_key, false);
    }
#endif
}

static void formatErrorMultipleValuesGiven(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                           Py_ssize_t index) {
#if PYTHON_VERSION < 0x300
    SET_CURRENT_EXCEPTION_TYPE0_FORMAT2(PyExc_TypeError, "%s() got multiple values for keyword argument '%s'",
                                        Nuitka_String_AsString(function->m_code_object->co_name),
                                        Nuitka_String_AsString(function->m_varnames[index]));
#else
    PyObject *name = getArgumentErrorNameRef(function);
    PyObject *message =
        Nuitka_String_FromFormat("%U() got multiple values for argument '%U'", name, function->m_varnames[index]);
    Py_DECREF(name);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
#endif
}

#if PYTHON_VERSION < 0x300
static void formatErrorTooFewArguments(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
#if PYTHON_VERSION < 0x270
                                       Py_ssize_t kw_size,
#endif
                                       Py_ssize_t given) {
    Py_ssize_t defaults_given = getPositionalDefaultsCount(function->m_defaults);
    Py_ssize_t required_parameter_count = function->m_args_positional_count - defaults_given;

    char const *function_name = Nuitka_String_AsString(function->m_code_object->co_name);
    char const *violation = (defaults_given != 0 || function->m_args_star_list_index != -1) ? "at least" : "exactly";
    char const *plural = required_parameter_count == 1 ? "" : "s";

#if PYTHON_VERSION < 0x270
    if (kw_size > 0) {
        PyErr_Format(PyExc_TypeError, "%s() takes %s %zd non-keyword argument%s (%zd given)", function_name, violation,
                     required_parameter_count, plural, given - defaults_given);
    } else {
        PyErr_Format(PyExc_TypeError, "%s() takes %s %zd argument%s (%zd given)", function_name, violation,
                     required_parameter_count, plural, given);
    }
#else
    PyErr_Format(PyExc_TypeError, "%s() takes %s %zd argument%s (%zd given)", function_name, violation,
                 required_parameter_count, plural, given);
#endif
}
#else
static void formatErrorTooFewArguments(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                       PyObject **values) {
    Py_ssize_t max_missing = 0;

    for (Py_ssize_t i = function->m_args_positional_count - 1; i >= 0; --i) {
        if (values[i] == NULL) {
            max_missing += 1;
        }
    }

    PyObject *list_str = PyUnicode_FromString("");

    PyObject *comma_str = PyUnicode_FromString(", ");
    PyObject *and_str = PyUnicode_FromString(max_missing == 2 ? " and " : ", and ");

    Py_ssize_t missing = 0;
    for (Py_ssize_t i = function->m_args_positional_count - 1; i >= 0; --i) {
        if (values[i] == NULL) {
            PyObject *current_str = function->m_varnames[i];

            PyObject *current = PyObject_Repr(current_str);

            if (missing == 0) {
                PyObject *old = list_str;

                list_str = UNICODE_CONCAT(tstate, list_str, current);

                Py_DECREF(old);
            } else if (missing == 1) {
                PyObject *old = list_str;

                list_str = UNICODE_CONCAT(tstate, and_str, list_str);

                Py_DECREF(old);
                old = list_str;

                list_str = UNICODE_CONCAT(tstate, current, list_str);

                Py_DECREF(old);
            } else {
                PyObject *old = list_str;

                list_str = UNICODE_CONCAT(tstate, comma_str, list_str);

                Py_DECREF(old);
                old = list_str;

                list_str = UNICODE_CONCAT(tstate, current, list_str);

                Py_DECREF(old);
            }

            Py_DECREF(current);

            missing += 1;
        }
    }

    Py_DECREF(comma_str);
    Py_DECREF(and_str);

    PyObject *name = getArgumentErrorNameRef(function);
    PyObject *message = Nuitka_String_FromFormat("%U() missing %zd required positional argument%s: %U", name,
                                                 max_missing, max_missing > 1 ? "s" : "", list_str);
    Py_DECREF(name);
    Py_DECREF(list_str);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
}
#endif

#if PYTHON_VERSION < 0x300
static void formatErrorTooManyArguments(struct Nuitka_FunctionObject const *function, Py_ssize_t given
#if PYTHON_VERSION < 0x270
                                        ,
                                        Py_ssize_t kw_size
#endif
) {
    Py_ssize_t top_level_parameter_count = function->m_args_positional_count;
    char const *function_name = Nuitka_String_AsString(function->m_code_object->co_name);
    char const *violation = getPositionalDefaultsCount(function->m_defaults) != 0 ? "at most" : "exactly";
    char const *plural = top_level_parameter_count == 1 ? "" : "s";

#if PYTHON_VERSION < 0x270
    PyErr_Format(PyExc_TypeError, "%s() takes %s %zd%s argument%s (%zd given)", function_name, violation,
                 top_level_parameter_count, kw_size > 0 ? " non-keyword" : "", plural, given);
#else
    PyErr_Format(PyExc_TypeError, "%s() takes %s %zd argument%s (%zd given)", function_name, violation,
                 top_level_parameter_count, plural, given);
#endif
}
#endif

#if PYTHON_VERSION >= 0x300
static void formatErrorTooFewKwOnlyArguments(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                             PyObject **kw_vars) {
    Py_ssize_t co_kwonlyargcount = function->m_code_object->co_kwonlyargcount;

    Py_ssize_t max_missing = 0;

    for (Py_ssize_t i = co_kwonlyargcount - 1; i >= 0; --i) {
        if (kw_vars[i] == NULL) {
            max_missing += 1;
        }
    }

    PyObject *list_str = PyUnicode_FromString("");

    PyObject *comma_str = PyUnicode_FromString(", ");
    PyObject *and_str = PyUnicode_FromString(max_missing == 2 ? " and " : ", and ");

    Py_ssize_t missing = 0;
    for (Py_ssize_t i = co_kwonlyargcount - 1; i >= 0; --i) {
        if (kw_vars[i] == NULL) {
            PyObject *current_str = function->m_varnames[function->m_args_positional_count + i];

            PyObject *current = PyObject_Repr(current_str);

            if (missing == 0) {
                PyObject *old = list_str;

                list_str = UNICODE_CONCAT(tstate, list_str, current);

                if (unlikely(list_str == NULL)) {
                    list_str = old;
                    break;
                }

                Py_DECREF(old);
            } else if (missing == 1) {
                PyObject *old = list_str;

                list_str = UNICODE_CONCAT(tstate, and_str, list_str);

                if (unlikely(list_str == NULL)) {
                    list_str = old;
                    break;
                }

                Py_DECREF(old);
                old = list_str;

                list_str = UNICODE_CONCAT(tstate, current, list_str);

                if (unlikely(list_str == NULL)) {
                    list_str = old;
                    break;
                }

                Py_DECREF(old);
            } else {
                PyObject *old = list_str;

                list_str = UNICODE_CONCAT(tstate, comma_str, list_str);

                if (unlikely(list_str == NULL)) {
                    list_str = old;
                    break;
                }

                Py_DECREF(old);
                old = list_str;

                list_str = UNICODE_CONCAT(tstate, current, list_str);

                if (unlikely(list_str == NULL)) {
                    list_str = old;
                    break;
                }

                Py_DECREF(old);
            }

            Py_DECREF(current);

            missing += 1;
        }
    }

    assert(missing != 0);

    Py_DECREF(comma_str);
    Py_DECREF(and_str);

    PyObject *name = getArgumentErrorNameRef(function);
    PyObject *message = Nuitka_String_FromFormat("%U() missing %zd required keyword-only argument%s: %U", name,
                                                 max_missing, max_missing > 1 ? "s" : "", list_str);
    Py_DECREF(name);
    Py_DECREF(list_str);
    SET_CURRENT_EXCEPTION_TYPE0_VALUE1_WITH_CONTEXT(tstate, PyExc_TypeError, message);
}
#endif

static inline nuitka_bool RICH_COMPARE_EQ_NBOOL_ARG_NAMES(PyObject *operand1, PyObject *operand2) {
    // Compare with argument name. We know our type, but from the outside, it
    // can be a derived type, or in case of Python2, a unicode value to compare
    // with a string. These half sided comparisons will make the switch to the
    // special one immediately if possible though.

#if PYTHON_VERSION < 0x300
    return RICH_COMPARE_EQ_NBOOL_STR_OBJECT(operand1, operand2);
#else
    return RICH_COMPARE_EQ_NBOOL_UNICODE_OBJECT(operand1, operand2);
#endif
}

#if PYTHON_VERSION < 0x300
static Py_ssize_t handleKeywordArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                    PyObject **python_pars, PyObject *kw)
#else
static Py_ssize_t handleKeywordArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                    PyObject **python_pars, Py_ssize_t *kw_only_found, PyObject *kw)
#endif
{
    Py_ssize_t keywords_count = function->m_args_keywords_count;

#if PYTHON_VERSION >= 0x300
    Py_ssize_t keyword_after_index = function->m_args_positional_count;
#endif

    assert(function->m_args_star_dict_index == -1);

    Py_ssize_t kw_found = 0;
    Py_ssize_t pos = 0;
    PyObject *key, *value;
    Py_ssize_t duplicate_index = 0;

    // Exact unicode dict keys cannot contain duplicate names, as equal
    // strings hash identically.
    bool is_unicode_dict = false;

#if PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED)
    is_unicode_dict = kw != NULL && DK_IS_UNICODE(((PyDictObject *)kw)->ma_keys);
#endif

    while (Nuitka_DictNext(kw, &pos, &key, &value)) {
        if (!is_unicode_dict && unlikely(!checkKeywordType(key))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return -1;
        }

        bool found = false;

        Py_INCREF(key);
        Py_INCREF(value);

#if PYTHON_VERSION < 0x380
        Py_ssize_t kw_arg_start = 0;
#else
        Py_ssize_t kw_arg_start = function->m_args_pos_only_count;
#endif

        for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
            if (function->m_varnames[i] == key) {
                if (!is_unicode_dict && unlikely(python_pars[i] != NULL)) {
                    duplicate_index = i;
                    goto duplicate_keyword_error;
                }

                python_pars[i] = value;

#if PYTHON_VERSION >= 0x300
                if (i >= keyword_after_index) {
                    *kw_only_found += 1;
                }
#endif

                found = true;
                break;
            }
        }

        if (found == false) {
            PyObject **var_names = function->m_varnames;

            for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    Py_DECREF(key);
                    Py_DECREF(value);
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    if (!is_unicode_dict && unlikely(python_pars[i] != NULL)) {
                        duplicate_index = i;
                        goto duplicate_keyword_error;
                    }

                    python_pars[i] = value;

#if PYTHON_VERSION >= 0x300
                    if (i >= keyword_after_index) {
                        *kw_only_found += 1;
                    }
#endif

                    found = true;
                    break;
                }
            }
        }

        if (unlikely(found == false)) {
#if PYTHON_VERSION >= 0x390
            PyObject *other_key, *other_value;
            while (Nuitka_DictNext(kw, &pos, &other_key, &other_value)) {
                if (unlikely(!checkKeywordType(other_key))) {
                    formatErrorKeywordsMustBeString(tstate, function);
                    Py_DECREF(key);
                    Py_DECREF(value);
                    return -1;
                }
            }
#endif

            bool pos_only_error = false;

            for (Py_ssize_t i = 0; i < kw_arg_start; i++) {
                PyObject **var_names = function->m_varnames;
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    Py_DECREF(key);
                    Py_DECREF(value);
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    pos_only_error = true;
                    break;
                }
            }

            formatErrorUnexpectedKeyword(tstate, function, key, pos_only_error);

            Py_DECREF(key);
            Py_DECREF(value);

            return -1;
        }

        Py_DECREF(key);

        kw_found += 1;
    }

    return kw_found;

duplicate_keyword_error:
    formatErrorMultipleValuesGiven(tstate, function, duplicate_index);
    Py_DECREF(key);
    Py_DECREF(value);
    return -1;
}

#if PYTHON_VERSION < 0x300
static Py_ssize_t handleKeywordArgsSplit(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                         PyObject **python_pars, PyObject *const *kw_values, PyObject *kw_names)
#else
static Py_ssize_t handleKeywordArgsSplit(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                         PyObject **python_pars, Py_ssize_t *kw_only_found, PyObject *const *kw_values,
                                         PyObject *kw_names)
#endif
{
    Py_ssize_t keywords_count = function->m_args_keywords_count;

#if PYTHON_VERSION >= 0x300
    Py_ssize_t keyword_after_index = function->m_args_positional_count;
#endif

    assert(function->m_args_star_dict_index == -1);

    Py_ssize_t kw_found = 0;
    Py_ssize_t duplicate_index = 0;

    Py_ssize_t kw_names_size = PyTuple_GET_SIZE(kw_names);

    PyObject *value = NULL;

    for (Py_ssize_t kw_index = 0; kw_index < kw_names_size; kw_index++) {
        PyObject *key = PyTuple_GET_ITEM(kw_names, kw_index);
        value = kw_values[kw_index];

#if defined(_NUITKA_FULL_COMPAT) || defined(_NUITKA_MODULE_MODE)
        if (unlikely(!checkKeywordType(key))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return -1;
        }
#else
        assert(checkKeywordType(key));
#endif

        bool found = false;

#if PYTHON_VERSION < 0x380
        Py_ssize_t kw_arg_start = 0;
#else
        Py_ssize_t kw_arg_start = function->m_args_pos_only_count;
#endif

        Py_INCREF(value);

        for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
            if (function->m_varnames[i] == key) {
                if (unlikely(python_pars[i] != NULL)) {
                    duplicate_index = i;
                    goto duplicate_keyword_error;
                }

                python_pars[i] = value;

#if PYTHON_VERSION >= 0x300
                if (i >= keyword_after_index) {
                    *kw_only_found += 1;
                }
#endif

                found = true;
                break;
            }
        }

        if (found == false) {
            PyObject **var_names = function->m_varnames;

            for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
                // TODO: Could do better here, STR/UNICODE key knowledge being there.
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    Py_DECREF(value);
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    if (unlikely(python_pars[i] != NULL)) {
                        duplicate_index = i;
                        goto duplicate_keyword_error;
                    }

                    python_pars[i] = value;

#if PYTHON_VERSION >= 0x300
                    if (i >= keyword_after_index) {
                        *kw_only_found += 1;
                    }
#endif

                    found = true;
                    break;
                }
            }
        }

        if (unlikely(found == false)) {
#if PYTHON_VERSION >= 0x390
            for (Py_ssize_t j = kw_index + 1; j < kw_names_size; j++) {
                if (unlikely(!checkKeywordType(PyTuple_GET_ITEM(kw_names, j)))) {
                    formatErrorKeywordsMustBeString(tstate, function);
                    Py_DECREF(value);
                    return -1;
                }
            }
#endif

            bool pos_only_error = false;

            for (Py_ssize_t i = 0; i < kw_arg_start; i++) {
                PyObject **var_names = function->m_varnames;
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    Py_DECREF(value);
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    pos_only_error = true;
                    break;
                }
            }

            formatErrorUnexpectedKeyword(tstate, function, key, pos_only_error);

            Py_DECREF(value);

            return -1;
        }

        kw_found += 1;
    }

    return kw_found;

duplicate_keyword_error:
    formatErrorMultipleValuesGiven(tstate, function, duplicate_index);
    Py_DECREF(value);
    return -1;
}

#if PYTHON_VERSION < 0x300
static Py_ssize_t handleKeywordArgsWithStarDict(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                PyObject **python_pars, PyObject *kw)
#else
static Py_ssize_t handleKeywordArgsWithStarDict(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                PyObject **python_pars, Py_ssize_t *kw_only_found, PyObject *kw)
#endif
{
    assert(function->m_args_star_dict_index != -1);

    Py_ssize_t kw_found = 0;
    Py_ssize_t keywords_count = function->m_args_keywords_count;
#if PYTHON_VERSION >= 0x300
    Py_ssize_t keyword_after_index = function->m_args_positional_count;
#endif

    Py_ssize_t star_dict_index = function->m_args_star_dict_index;
    python_pars[star_dict_index] = MAKE_DICT_EMPTY(tstate);
    assert(python_pars[star_dict_index] != NULL);

    if (kw == NULL || ((PyDictObject *)kw)->ma_used == 0) {
        return 0;
    }

    Py_ssize_t duplicate_index = 0;

    // Exact unicode dict keys cannot contain duplicate names, as equal
    // strings hash identically.
    bool is_unicode_dict = false;

#if PYTHON_VERSION >= 0x3b0 && !defined(Py_GIL_DISABLED)
    is_unicode_dict = DK_IS_UNICODE(((PyDictObject *)kw)->ma_keys);
#endif

    PyObject **var_names = function->m_varnames;

#if PYTHON_VERSION < 0x380
    Py_ssize_t kw_arg_start = 0;
#else
    Py_ssize_t kw_arg_start = function->m_args_pos_only_count;
#endif

    Py_ssize_t pos = 0;
    PyObject *key, *value;

    while (Nuitka_DictNext(kw, &pos, &key, &value)) {
        if (!is_unicode_dict && unlikely(!checkKeywordType(key))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return -1;
        }

        bool found = false;

        for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
            if (var_names[i] == key) {
                if (!is_unicode_dict && unlikely(python_pars[i] != NULL)) {
                    duplicate_index = i;
                    goto duplicate_keyword_error;
                }

                Py_INCREF(value);
                python_pars[i] = value;

                kw_found += 1;

#if PYTHON_VERSION >= 0x300
                if (i >= keyword_after_index) {
                    *kw_only_found += 1;
                }
#endif

                found = true;
                break;
            }
        }

        if (found == false) {
            for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    if (!is_unicode_dict && unlikely(python_pars[i] != NULL)) {
                        duplicate_index = i;
                        goto duplicate_keyword_error;
                    }

                    Py_INCREF(value);
                    python_pars[i] = value;

                    kw_found += 1;

#if PYTHON_VERSION >= 0x300
                    if (i >= keyword_after_index) {
                        *kw_only_found += 1;
                    }
#endif

                    found = true;
                    break;
                }
            }
        }

        if (found == false) {
            if (unlikely(DICT_SET_ITEM(tstate, python_pars[star_dict_index], key, value) == false)) {
                return -1;
            }
        }
    }

    return kw_found;

duplicate_keyword_error:
    formatErrorMultipleValuesGiven(tstate, function, duplicate_index);
    return -1;
}

#if PYTHON_VERSION < 0x300
static Py_ssize_t
handleKeywordArgsSplitWithStarDict(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                   PyObject **python_pars, PyObject *const *kw_values, PyObject *kw_names)
#else
static Py_ssize_t handleKeywordArgsSplitWithStarDict(PyThreadState *tstate,
                                                     struct Nuitka_FunctionObject const *function,
                                                     PyObject **python_pars, Py_ssize_t *kw_only_found,
                                                     PyObject *const *kw_values, PyObject *kw_names)
#endif
{

    Py_ssize_t star_dict_index = function->m_args_star_dict_index;
    assert(star_dict_index != -1);

    python_pars[star_dict_index] = MAKE_DICT_EMPTY(tstate);
    assert(python_pars[star_dict_index] != NULL);

    Py_ssize_t kw_found = 0;
    Py_ssize_t duplicate_index = 0;
    Py_ssize_t keywords_count = function->m_args_keywords_count;
#if PYTHON_VERSION >= 0x300
    Py_ssize_t keyword_after_index = function->m_args_positional_count;
#endif

    PyObject **var_names = function->m_varnames;

#if PYTHON_VERSION < 0x380
    Py_ssize_t kw_arg_start = 0;
#else
    Py_ssize_t kw_arg_start = function->m_args_pos_only_count;
#endif

    Py_ssize_t kw_names_size = PyTuple_GET_SIZE(kw_names);

    for (Py_ssize_t kw_index = 0; kw_index < kw_names_size; kw_index++) {
        PyObject *key = PyTuple_GET_ITEM(kw_names, kw_index);
        PyObject *value = kw_values[kw_index];
        bool found = false;

        if (unlikely(!checkKeywordType(key))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return -1;
        }

        for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
            if (var_names[i] == key) {
                if (unlikely(python_pars[i] != NULL)) {
                    duplicate_index = i;
                    goto duplicate_keyword_error;
                }

                Py_INCREF(value);
                python_pars[i] = value;

                kw_found += 1;

#if PYTHON_VERSION >= 0x300
                if (i >= keyword_after_index) {
                    *kw_only_found += 1;
                }
#endif

                found = true;
                break;
            }
        }

        if (found == false) {
            for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    if (unlikely(python_pars[i] != NULL)) {
                        duplicate_index = i;
                        goto duplicate_keyword_error;
                    }

                    Py_INCREF(value);
                    python_pars[i] = value;

                    kw_found += 1;

#if PYTHON_VERSION >= 0x300
                    if (i >= keyword_after_index) {
                        *kw_only_found += 1;
                    }
#endif

                    found = true;
                    break;
                }
            }
        }

        if (found == false) {
            if (unlikely(DICT_SET_ITEM(tstate, python_pars[star_dict_index], key, value) == false)) {
                return -1;
            }
        }
    }

    return kw_found;

duplicate_keyword_error:
    formatErrorMultipleValuesGiven(tstate, function, duplicate_index);
    return -1;
}

static void makeStarListTupleCopy(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                  PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size) {
    assert(function->m_args_star_list_index != -1);
    Py_ssize_t list_star_index = function->m_args_star_list_index;

    // Copy left-over argument values to the star list parameter given.
    if (args_size > function->m_args_positional_count) {
        python_pars[list_star_index] =
            MAKE_TUPLE(tstate, &args[function->m_args_positional_count], args_size - function->m_args_positional_count);
    } else {
        python_pars[list_star_index] = const_tuple_empty;
        Py_INCREF(const_tuple_empty);
    }
}

static void makeStarListTupleCopyMethod(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                        PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size) {
    assert(function->m_args_star_list_index != -1);
    Py_ssize_t list_star_index = function->m_args_star_list_index;

    // Copy left-over argument values to the star list parameter given.
    if (args_size + 1 > function->m_args_positional_count) {
        python_pars[list_star_index] = MAKE_TUPLE(tstate, &args[function->m_args_positional_count - 1],
                                                  args_size + 1 - function->m_args_positional_count);
    } else {
        python_pars[list_star_index] = const_tuple_empty;
        Py_INCREF(const_tuple_empty);
    }
}

static inline bool bindPositionalDefaults(struct Nuitka_FunctionObject const *function, PyObject **python_pars,
                                          Py_ssize_t start, bool has_keywords) {
    Py_ssize_t count = function->m_args_positional_count;
    if (start >= count) {
        return true;
    }

    bool complete = true;
    NUITKA_BEGIN_DEFAULTS_ACCESS(function);
    PyObject *defaults = function->m_defaults;
    Py_ssize_t required = count - getPositionalDefaultsCount(defaults);

    Py_ssize_t i = start;
    for (; i < required; i++) {
        if (!has_keywords || python_pars[i] == NULL) {
            python_pars[i] = NULL;
            complete = false;
        }
    }

    for (; i < count; i++) {
        if (!has_keywords || python_pars[i] == NULL) {
            python_pars[i] = Py_NewRef(PyTuple_GET_ITEM(defaults, i - required));
        }
    }
    NUITKA_END_DEFAULTS_ACCESS();

    return complete;
}

static bool handleMethodArgumentsPlainOnly(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                           PyObject **python_pars, PyObject *obj, PyObject *const *args,
                                           Py_ssize_t args_size) {
    Py_ssize_t arg_count = function->m_args_positional_count;

    if (arg_count >= 1) {
        python_pars[0] = Py_NewRef(obj);
    } else if (function->m_args_star_list_index != -1) {
        PyObject *star_args = MAKE_TUPLE_EMPTY(tstate, args_size + 1);
        PyTuple_SET_ITEM0(star_args, 0, obj);

        for (Py_ssize_t i = 0; i < args_size; i++) {
            PyTuple_SET_ITEM0(star_args, i + 1, args[i]);
        }

        python_pars[function->m_args_star_list_index] = star_args;
        return true;
    }

    if (unlikely(args_size + 1 > arg_count && function->m_args_star_list_index == -1)) {
#if PYTHON_VERSION < 0x270
        formatErrorTooManyArguments(function, args_size + 1, 0);
#elif PYTHON_VERSION < 0x300
        formatErrorTooManyArguments(function, args_size + 1);
#else
        formatErrorTooManyArguments(tstate, function, args_size + 1, 0);
#endif
        return false;
    }

    for (Py_ssize_t i = 0; i < args_size && i + 1 < arg_count; i++) {
        python_pars[i + 1] = Py_NewRef(args[i]);
    }

    if (unlikely(!bindPositionalDefaults(function, python_pars, args_size + 1, false))) {
#if PYTHON_VERSION < 0x270
        formatErrorTooFewArguments(tstate, function, 0, args_size + 1);
#elif PYTHON_VERSION < 0x300
        formatErrorTooFewArguments(tstate, function, args_size + 1);
#else
        formatErrorTooFewArguments(tstate, function, python_pars);
#endif
        return false;
    }

    if (function->m_args_star_list_index != -1) {
        makeStarListTupleCopyMethod(tstate, function, python_pars, args, args_size);
    }

    return true;
}

#if PYTHON_VERSION < 0x270
static bool _handleArgumentsPlain(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                  PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size,
                                  Py_ssize_t kw_found, Py_ssize_t kw_size)
#elif PYTHON_VERSION < 0x300
static bool _handleArgumentsPlain(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                  PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size,
                                  Py_ssize_t kw_found)
#else
static bool _handleArgumentsPlain(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                  PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size,
                                  Py_ssize_t kw_found, Py_ssize_t kw_only_found)
#endif
{
    Py_ssize_t arg_count = function->m_args_positional_count;

#if PYTHON_VERSION < 0x300
    if (unlikely(args_size > arg_count && function->m_args_star_list_index == -1)) {
#if PYTHON_VERSION < 0x270
        formatErrorTooManyArguments(function, args_size, kw_size);
#else
        formatErrorTooManyArguments(function, args_size + kw_found);
#endif
        return false;
    }
#endif

    for (Py_ssize_t i = 0; i < args_size && i < arg_count; i++) {
        if (unlikely(kw_found > 0 && python_pars[i] != NULL)) {
            formatErrorMultipleValuesGiven(tstate, function, i);
            return false;
        }

        python_pars[i] = Py_NewRef(args[i]);
    }

    if (unlikely(!bindPositionalDefaults(function, python_pars, args_size, kw_found > 0))) {
#if PYTHON_VERSION < 0x270
        formatErrorTooFewArguments(tstate, function, kw_size, args_size + kw_found);
#elif PYTHON_VERSION < 0x300
        formatErrorTooFewArguments(tstate, function, args_size + kw_found);
#else
        formatErrorTooFewArguments(tstate, function, python_pars);
#endif
        return false;
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely(args_size > arg_count && function->m_args_star_list_index == -1)) {
        formatErrorTooManyArguments(tstate, function, args_size, kw_only_found);
        return false;
    }
#endif

    if (function->m_args_star_list_index != -1) {
        makeStarListTupleCopy(tstate, function, python_pars, args, args_size);
    }

    return true;
}

static void releaseParameters(struct Nuitka_FunctionObject const *function, PyObject *const *python_pars) {
    Py_ssize_t arg_count = function->m_args_overall_count;

    for (Py_ssize_t i = 0; i < arg_count; i++) {
        Py_XDECREF(python_pars[i]);
    }
}

#if PYTHON_VERSION >= 0x300
static bool resolveKwOnlyDefaults(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                  PyObject **python_pars) {
    // Python 3 reports all missing keyword-only arguments at once.
    bool kw_only_error = false;

    for (Py_ssize_t i = function->m_args_positional_count; i < function->m_args_keywords_count; i++) {
        if (python_pars[i] == NULL) {
            PyObject *arg_name = function->m_varnames[i];

            if (function->m_kwdefaults != NULL) {
                python_pars[i] = DICT_GET_ITEM1(tstate, function->m_kwdefaults, arg_name);

                if (unlikely(python_pars[i] == NULL && HAS_ERROR_OCCURRED(tstate))) {
                    releaseParameters(function, python_pars);
                    return false;
                }
            }

            if (unlikely(python_pars[i] == NULL)) {
                kw_only_error = true;
            }
        }
    }

    if (unlikely(kw_only_error)) {
        formatErrorTooFewKwOnlyArguments(tstate, function, &python_pars[function->m_args_positional_count]);

        releaseParameters(function, python_pars);
        return false;
    }

    return true;
}
#endif

static bool parseArgumentsPos(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                              PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size) {
    Py_ssize_t arg_count = function->m_args_positional_count;

    if (unlikely(arg_count == 0 && function->m_args_simple && args_size != 0)) {
#if PYTHON_VERSION < 0x300
        formatErrorNoArgumentAllowed(function, args_size);
#else
        formatErrorNoArgumentAllowed(tstate, function, NULL, args_size);
#endif

        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x270 && PYTHON_VERSION < 0x300
    bool result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, 0);
#else
    bool result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, 0, 0);
#endif

    if (result == false) {
        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely(resolveKwOnlyDefaults(tstate, function, python_pars) == false)) {
        return false;
    }
#endif

    if (function->m_args_star_dict_index != -1) {
        python_pars[function->m_args_star_dict_index] = MAKE_DICT_EMPTY(tstate);
    }

    return true;
}

static bool parseArgumentsMethodPos(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                    PyObject **python_pars, PyObject *obj, PyObject *const *args,
                                    Py_ssize_t args_size) {
    bool result;

    result = handleMethodArgumentsPlainOnly(tstate, function, python_pars, obj, args, args_size);

    if (result == false) {
        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely(resolveKwOnlyDefaults(tstate, function, python_pars) == false)) {
        return false;
    }
#endif

    if (function->m_args_star_dict_index != -1) {
        python_pars[function->m_args_star_dict_index] = MAKE_DICT_EMPTY(tstate);
    }

    return true;
}

static bool parseArgumentsFullKwSplit(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                      PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size,
                                      PyObject *const *kw_values, PyObject *kw_names) {
    Py_ssize_t kw_size = PyTuple_GET_SIZE(kw_names);
    Py_ssize_t kw_found;
    bool result;

    Py_ssize_t arg_count = function->m_args_keywords_count;

    if (unlikely(arg_count == 0 && function->m_args_simple && args_size + kw_size > 0)) {
#if PYTHON_VERSION < 0x300
        formatErrorNoArgumentAllowed(function, args_size + kw_size);
#else
        if (kw_size > 0) {
            formatErrorNoArgumentAllowedKwSplit(tstate, function, kw_names);
        } else {
            formatErrorNoArgumentAllowed(tstate, function, NULL, args_size);
        }
#endif

        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    Py_ssize_t kw_only_found = 0;
#endif
    if (function->m_args_star_dict_index != -1) {
#if PYTHON_VERSION < 0x300
        kw_found = handleKeywordArgsSplitWithStarDict(tstate, function, python_pars, kw_values, kw_names);
#else
        kw_found =
            handleKeywordArgsSplitWithStarDict(tstate, function, python_pars, &kw_only_found, kw_values, kw_names);
#endif
        if (unlikely(kw_found == -1)) {
            releaseParameters(function, python_pars);
            return false;
        }
    } else {
#if PYTHON_VERSION < 0x300
        kw_found = handleKeywordArgsSplit(tstate, function, python_pars, kw_values, kw_names);
#else
        kw_found = handleKeywordArgsSplit(tstate, function, python_pars, &kw_only_found, kw_values, kw_names);
#endif
        if (unlikely(kw_found == -1)) {
            releaseParameters(function, python_pars);
            return false;
        }
    }

#if PYTHON_VERSION < 0x270
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found, kw_size);
#elif PYTHON_VERSION < 0x300
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found);
#else
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found, kw_only_found);
#endif

    if (result == false) {
        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely(resolveKwOnlyDefaults(tstate, function, python_pars) == false)) {
        return false;
    }
#endif

    return true;
}

static bool parseArgumentsFull(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                               PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size, PyObject *kw) {
    Py_ssize_t kw_size = kw ? DICT_SIZE(kw) : 0;
    Py_ssize_t kw_found;
    bool result;

    Py_ssize_t arg_count = function->m_args_keywords_count;

    assert(kw == NULL || PyDict_CheckExact(kw));

    if (unlikely(arg_count == 0 && function->m_args_simple && args_size + kw_size > 0)) {
#if PYTHON_VERSION < 0x300
        formatErrorNoArgumentAllowed(function, args_size + kw_size);
#else
        formatErrorNoArgumentAllowed(tstate, function, kw_size > 0 ? kw : NULL, args_size);
#endif

        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    Py_ssize_t kw_only_found = 0;
#endif
    if (function->m_args_star_dict_index != -1) {
#if PYTHON_VERSION < 0x300
        kw_found = handleKeywordArgsWithStarDict(tstate, function, python_pars, kw);
#else
        kw_found = handleKeywordArgsWithStarDict(tstate, function, python_pars, &kw_only_found, kw);
#endif
        if (unlikely(kw_found == -1)) {
            releaseParameters(function, python_pars);
            return false;
        }
    } else if (kw == NULL || DICT_SIZE(kw) == 0) {
        kw_found = 0;
    } else {
#if PYTHON_VERSION < 0x300
        kw_found = handleKeywordArgs(tstate, function, python_pars, kw);
#else
        kw_found = handleKeywordArgs(tstate, function, python_pars, &kw_only_found, kw);
#endif
        if (unlikely(kw_found == -1)) {
            releaseParameters(function, python_pars);
            return false;
        }
    }

#if PYTHON_VERSION < 0x270
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found, kw_size);
#elif PYTHON_VERSION < 0x300
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found);
#else
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found, kw_only_found);
#endif

    if (result == false) {
        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely(resolveKwOnlyDefaults(tstate, function, python_pars) == false)) {
        return false;
    }
#endif

    return true;
}

PyObject *Nuitka_CallFunctionWithDefaults(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                          PyObject **python_pars, Py_ssize_t given) {
    assert(function->m_args_simple);
    assert(given <= function->m_args_positional_count);

    if (unlikely(!bindPositionalDefaults(function, python_pars, given, false))) {
#if PYTHON_VERSION < 0x270
        formatErrorTooFewArguments(tstate, function, 0, given);
#elif PYTHON_VERSION < 0x300
        formatErrorTooFewArguments(tstate, function, given);
#else
        formatErrorTooFewArguments(tstate, function, python_pars);
#endif
        releaseParameters(function, python_pars);
        return NULL;
    }

    return function->m_c_code(tstate, function, python_pars);
}

PyObject *Nuitka_CallLargeFunctionWithDefaults(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                               PyObject *obj, PyObject *const *args, Py_ssize_t args_size) {
    NUITKA_DYNAMIC_ARRAY_DECL(python_pars, PyObject *, function->m_args_positional_count);
    Py_ssize_t given = Nuitka_CopyPositionalArgs(python_pars, obj, args, args_size);
    return Nuitka_CallFunctionWithDefaults(tstate, function, python_pars, given);
}

PyObject *Nuitka_CallFunctionPosArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                     PyObject *const *args, Py_ssize_t args_size) {
    NUITKA_DYNAMIC_ARRAY_DECL(python_pars, PyObject *, function->m_args_overall_count);
    memset(python_pars, 0, function->m_args_overall_count * sizeof(PyObject *));

    if (unlikely(!parseArgumentsPos(tstate, function, python_pars, args, args_size))) {
        return NULL;
    }

    return function->m_c_code(tstate, function, python_pars);
}

PyObject *Nuitka_CallFunctionPosArgsKwArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                           PyObject *const *args, Py_ssize_t args_size, PyObject *kw) {
    NUITKA_DYNAMIC_ARRAY_DECL(python_pars, PyObject *, function->m_args_overall_count);
    memset(python_pars, 0, function->m_args_overall_count * sizeof(PyObject *));

    if (unlikely(!parseArgumentsFull(tstate, function, python_pars, args, args_size, kw))) {
        return NULL;
    }

    return function->m_c_code(tstate, function, python_pars);
}

PyObject *Nuitka_CallFunctionPosArgsKwSplit(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                            PyObject *const *args, Py_ssize_t args_size, PyObject *const *kw_values,
                                            PyObject *kw_names) {
    NUITKA_DYNAMIC_ARRAY_DECL(python_pars, PyObject *, function->m_args_overall_count);
    memset(python_pars, 0, function->m_args_overall_count * sizeof(PyObject *));

    if (unlikely(!parseArgumentsFullKwSplit(tstate, function, python_pars, args, args_size, kw_values, kw_names))) {
        return NULL;
    }

    return function->m_c_code(tstate, function, python_pars);
}

PyObject *Nuitka_CallMethodFunctionPosArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                           PyObject *obj, PyObject *const *args, Py_ssize_t args_size) {
    if (function->m_args_simple && args_size < function->m_args_positional_count) {
        return Nuitka_CallSimpleFunctionWithDefaults(tstate, function, obj, args, args_size);
    }

    NUITKA_DYNAMIC_ARRAY_DECL(python_pars, PyObject *, function->m_args_overall_count);
    memset(python_pars, 0, function->m_args_overall_count * sizeof(PyObject *));

    if (unlikely(!parseArgumentsMethodPos(tstate, function, python_pars, obj, args, args_size))) {
        return NULL;
    }

    return function->m_c_code(tstate, function, python_pars);
}

PyObject *Nuitka_CallMethodFunctionPosArgsKwArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                                 PyObject *obj, PyObject *const *args, Py_ssize_t args_size,
                                                 PyObject *kw) {
    PyObject *small_stack[_PY_FASTCALL_SMALL_STACK];
    PyObject **new_args;

    if (likely(args_size + 1 <= (Py_ssize_t)(sizeof(small_stack) / sizeof(small_stack[0])))) {
        new_args = small_stack;
    } else {
        size_t allocation_size = (args_size + 1) * sizeof(PyObject *);

        new_args = (PyObject **)NuitkaMem_Malloc(allocation_size);
        if (unlikely(new_args == NULL)) {
            return PyErr_NoMemory();
        }
    }

    new_args[0] = obj;
    if (args_size > 0) {
        memcpy(new_args + 1, args, args_size * sizeof(PyObject *));
    }

    // TODO: Specialize implementation for massive gains.
    PyObject *result = Nuitka_CallFunctionPosArgsKwArgs(tstate, function, new_args, args_size + 1, kw);

    if (unlikely(new_args != small_stack)) {
        NuitkaMem_Free(new_args);
    }

    return result;
}

static Py_ssize_t _handleVectorcallKeywordArgs(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                               PyObject **python_pars, Py_ssize_t *kw_only_found,
                                               PyObject *const *kw_names, PyObject *const *kw_values,
                                               Py_ssize_t kw_size) {
    Py_ssize_t keywords_count = function->m_args_keywords_count;

    Py_ssize_t keyword_after_index = function->m_args_positional_count;

    assert(function->m_args_star_dict_index == -1);

    Py_ssize_t kw_found = 0;
    Py_ssize_t duplicate_index = 0;

    for (Py_ssize_t pos = 0; pos < kw_size; pos++) {
        PyObject *key = kw_names[pos];

        if (unlikely(!checkKeywordType(key))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return -1;
        }

        bool found = false;

#if PYTHON_VERSION < 0x380
        Py_ssize_t kw_arg_start = 0;
#else
        Py_ssize_t kw_arg_start = function->m_args_pos_only_count;
#endif

        for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
            if (function->m_varnames[i] == key) {
                if (unlikely(python_pars[i] != NULL)) {
                    duplicate_index = i;
                    goto duplicate_keyword_error;
                }

                python_pars[i] = kw_values[pos];
                Py_INCREF(python_pars[i]);

                if (i >= keyword_after_index) {
                    *kw_only_found += 1;
                }

                found = true;
                break;
            }
        }

        if (found == false) {
            PyObject **var_names = function->m_varnames;

            for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    if (unlikely(python_pars[i] != NULL)) {
                        duplicate_index = i;
                        goto duplicate_keyword_error;
                    }

                    python_pars[i] = kw_values[pos];
                    Py_INCREF(python_pars[i]);

                    if (i >= keyword_after_index) {
                        *kw_only_found += 1;
                    }

                    found = true;
                    break;
                }
            }
        }

        if (unlikely(found == false)) {
#if PYTHON_VERSION >= 0x390
            for (Py_ssize_t j = pos + 1; j < kw_size; j++) {
                if (unlikely(!checkKeywordType(kw_names[j]))) {
                    formatErrorKeywordsMustBeString(tstate, function);
                    return -1;
                }
            }
#endif

            bool pos_only_error = false;

            for (Py_ssize_t i = 0; i < kw_arg_start; i++) {
                PyObject **var_names = function->m_varnames;
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    pos_only_error = true;
                    break;
                }
            }

            formatErrorUnexpectedKeyword(tstate, function, key, pos_only_error);

            return -1;
        }

        kw_found += 1;
    }

    return kw_found;

duplicate_keyword_error:
    formatErrorMultipleValuesGiven(tstate, function, duplicate_index);
    return -1;
}

static Py_ssize_t handleVectorcallKeywordArgsWithStarDict(PyThreadState *tstate,
                                                          struct Nuitka_FunctionObject const *function,
                                                          PyObject **python_pars, Py_ssize_t *kw_only_found,
                                                          PyObject *const *kw_names, PyObject *const *kw_values,
                                                          Py_ssize_t kw_size) {
    assert(function->m_args_star_dict_index != -1);

    Py_ssize_t kw_found = 0;
    Py_ssize_t duplicate_index = 0;
    Py_ssize_t keywords_count = function->m_args_keywords_count;
    Py_ssize_t keyword_after_index = function->m_args_positional_count;

    Py_ssize_t star_dict_index = function->m_args_star_dict_index;
    python_pars[star_dict_index] = MAKE_DICT_EMPTY(tstate);
    assert(python_pars[star_dict_index] != NULL);

    PyObject **var_names = function->m_varnames;

#if PYTHON_VERSION < 0x380
    Py_ssize_t kw_arg_start = 0;
#else
    Py_ssize_t kw_arg_start = function->m_args_pos_only_count;
#endif

    for (Py_ssize_t kw_index = 0; kw_index < kw_size; kw_index++) {
        PyObject *key = kw_names[kw_index];
        PyObject *value = kw_values[kw_index];
        bool found = false;

        if (unlikely(!checkKeywordType(key))) {
            formatErrorKeywordsMustBeString(tstate, function);
            return -1;
        }

        for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
            if (var_names[i] == key) {
                if (unlikely(python_pars[i] != NULL)) {
                    duplicate_index = i;
                    goto duplicate_keyword_error;
                }

                Py_INCREF(value);
                python_pars[i] = value;

                kw_found += 1;

                if (i >= keyword_after_index) {
                    *kw_only_found += 1;
                }

                found = true;
                break;
            }
        }

        if (found == false) {
            for (Py_ssize_t i = kw_arg_start; i < keywords_count; i++) {
                nuitka_bool eq = RICH_COMPARE_EQ_NBOOL_ARG_NAMES(var_names[i], key);

                if (unlikely(eq == NUITKA_BOOL_EXCEPTION)) {
                    return -1;
                }

                if (eq == NUITKA_BOOL_TRUE) {
                    if (unlikely(python_pars[i] != NULL)) {
                        duplicate_index = i;
                        goto duplicate_keyword_error;
                    }

                    Py_INCREF(value);
                    python_pars[i] = value;

                    kw_found += 1;

                    if (i >= keyword_after_index) {
                        *kw_only_found += 1;
                    }

                    found = true;
                    break;
                }
            }
        }

        if (found == false) {
            if (unlikely(DICT_SET_ITEM(tstate, python_pars[star_dict_index], key, value) == false)) {
                return -1;
            }
        }
    }

    return kw_found;

duplicate_keyword_error:
    formatErrorMultipleValuesGiven(tstate, function, duplicate_index);
    return -1;
}

static bool parseArgumentsVectorcall(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                     PyObject **python_pars, PyObject *const *args, Py_ssize_t args_size,
                                     PyObject *const *kw_names, Py_ssize_t kw_size) {
    Py_ssize_t kw_found;
    bool result;
    Py_ssize_t kw_only_found;

    Py_ssize_t arg_count = function->m_args_keywords_count;

    // TODO: Create different vectorcall slot entries for different function types for extra
    // performance.

    if (unlikely(arg_count == 0 && function->m_args_simple && args_size + kw_size > 0)) {
#if PYTHON_VERSION < 0x300
        formatErrorNoArgumentAllowed(function, args_size + kw_size);
#else
        if (kw_size == 0) {
            formatErrorTooManyArguments(tstate, function, args_size, 0);
        } else {
#if PYTHON_VERSION >= 0x390
            for (Py_ssize_t i = 0; i < kw_size; i++) {
                if (unlikely(!checkKeywordType(kw_names[i]))) {
                    formatErrorKeywordsMustBeString(tstate, function);
                    releaseParameters(function, python_pars);
                    return false;
                }
            }
#else
            if (unlikely(!checkKeywordType(kw_names[0]))) {
                formatErrorKeywordsMustBeString(tstate, function);
                releaseParameters(function, python_pars);
                return false;
            }
#endif

            formatErrorUnexpectedKeyword(tstate, function, kw_names[0], false);
        }
#endif

        releaseParameters(function, python_pars);
        return false;
    }

    kw_only_found = 0;
    if (function->m_args_star_dict_index != -1) {
        kw_found = handleVectorcallKeywordArgsWithStarDict(tstate, function, python_pars, &kw_only_found, kw_names,
                                                           &args[args_size], kw_size);
        if (unlikely(kw_found == -1)) {
            releaseParameters(function, python_pars);
            return false;
        }
    } else if (kw_size == 0) {
        kw_found = 0;
    } else {
        kw_found = _handleVectorcallKeywordArgs(tstate, function, python_pars, &kw_only_found, kw_names,
                                                &args[args_size], kw_size);

        if (unlikely(kw_found == -1)) {
            releaseParameters(function, python_pars);
            return false;
        }
    }

#if PYTHON_VERSION < 0x270
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found, kw_size);
#elif PYTHON_VERSION < 0x300
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found);
#else
    result = _handleArgumentsPlain(tstate, function, python_pars, args, args_size, kw_found, kw_only_found);
#endif

    if (result == false) {
        releaseParameters(function, python_pars);
        return false;
    }

#if PYTHON_VERSION >= 0x300
    if (unlikely(resolveKwOnlyDefaults(tstate, function, python_pars) == false)) {
        return false;
    }
#endif

    return true;
}

PyObject *Nuitka_CallFunctionVectorcall(PyThreadState *tstate, struct Nuitka_FunctionObject const *function,
                                        PyObject *const *args, Py_ssize_t args_size, PyObject *const *kw_names,
                                        Py_ssize_t kw_size) {
    if (kw_size == 0) {
        if (function->m_args_simple && args_size == function->m_args_positional_count) {
            for (Py_ssize_t i = 0; i < args_size; i++) {
                Py_INCREF(args[i]);
            }

            return function->m_c_code(tstate, function, (PyObject **)args);
        } else if (function->m_args_simple && args_size < function->m_args_positional_count) {
            return Nuitka_CallSimpleFunctionWithDefaults(tstate, function, NULL, args, args_size);
        }

        return Nuitka_CallFunctionPosArgs(tstate, function, args, args_size);
    }

    NUITKA_DYNAMIC_ARRAY_DECL(python_pars, PyObject *, function->m_args_overall_count);
    memset(python_pars, 0, function->m_args_overall_count * sizeof(PyObject *));

    if (unlikely(!parseArgumentsVectorcall(tstate, function, python_pars, args, args_size, kw_names, kw_size))) {
        return NULL;
    }
    return function->m_c_code(tstate, function, python_pars);
}

static PyObject *Nuitka_Function_tp_call(PyObject *self, PyObject *tuple_args, PyObject *kw) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    CHECK_OBJECT(tuple_args);
    assert(PyTuple_CheckExact(tuple_args));

    PyThreadState *tstate = PyThreadState_GET();

    if (kw == NULL) {
        return Nuitka_CallFunctionVectorcall(tstate, function, &PyTuple_GET_ITEM(tuple_args, 0),
                                             PyTuple_GET_SIZE(tuple_args), NULL, 0);
    } else {
        return Nuitka_CallFunctionPosArgsKwArgs(tstate, function, &PyTuple_GET_ITEM(tuple_args, 0),
                                                PyTuple_GET_SIZE(tuple_args), kw);
    }
}

#if PYTHON_VERSION >= 0x380 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_VECTORCALL_SLOT)
static PyObject *Nuitka_Function_tp_vectorcall(PyObject *self, PyObject *const *stack, size_t nargsf,
                                               PyObject *kw_names) {
    struct Nuitka_FunctionObject *function = (struct Nuitka_FunctionObject *)self;

    assert(kw_names == NULL || PyTuple_CheckExact(kw_names));
    Py_ssize_t kwargs_count = (kw_names == NULL) ? 0 : PyTuple_GET_SIZE(kw_names);

    Py_ssize_t nargs = PyVectorcall_NARGS(nargsf);
    assert(nargs >= 0);
    assert((nargs == 0 && kwargs_count == 0) || stack != NULL);

    if (unlikely(Py_EnterRecursiveCall((char *)" while calling a Python object"))) {
        return NULL;
    }

    PyThreadState *tstate = PyThreadState_GET();
    PyObject *result = Nuitka_CallFunctionVectorcall(tstate, function, stack, nargs,
                                                     kw_names ? &PyTuple_GET_ITEM(kw_names, 0) : NULL, kwargs_count);

    Py_LeaveRecursiveCall();

    return result;
}
#endif

#include "CompiledMethodType.c"

#include "CompiledGeneratorType.c"

#include "CompiledCellType.c"

#include "CompiledCodeHelpers.c"

#include "InspectPatcher.c"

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
