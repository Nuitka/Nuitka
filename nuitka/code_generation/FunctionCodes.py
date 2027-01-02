#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Code to generate and interact with compiled function objects."""

from nuitka.PythonVersions import python_version
from nuitka.Tracing import code_generation_logger
from nuitka.utils.CStrings import encodePythonIdentifierToC

from .AnnotateFunctionCodes import (
    generateAnnotateFunctionCreationCode,
    isBytecodeBackedFunction,
)
from .c_types.CTypePyObjectPointers import (
    CTypeCellObject,
    CTypePyCellObject,
    CTypePyObjectPtr,
    CTypePyObjectPtrPtr,
)
from .CodeHelpers import (
    decideConversionCheckNeeded,
    generateExpressionCode,
    generateStatementSequenceCode,
    promoteBorrowedValue,
    withBorrowedValueScope,
    withObjectCodeTemporaryAssignment,
)
from .CodeObjectCodes import getCodeObjectAccessCode
from .Contexts import PythonFunctionOutlineContext
from .Emission import SourceCodeCollector
from .ErrorCodes import (
    getErrorExitCode,
    getMustNotGetHereCode,
    getReleaseCodes,
)
from .Indentation import indented
from .LabelCodes import getGotoCode, getLabelCode
from .ModuleCodes import getModuleAccessCode
from .PythonAPICodes import (
    generateCAPIObjectCode,
    getReferenceExportCode,
    makeArgDescFromExpression,
)
from .PythonSourceCodeGeneration import (
    PythonSourceGenerationError,
    getFunctionEntryPointIdentifier,
    getFunctionMakerIdentifier,
)
from .templates.CodeTemplatesFunction import (
    function_direct_body_template,
    template_function_body,
    template_function_direct_declaration,
    template_function_exception_exit,
    template_function_make_declaration,
    template_function_return_exit,
    template_make_function,
    template_maker_function_body,
)
from .TupleCodes import getTupleCreationCode
from .VariableCodes import (
    decideLocalVariableCodeType,
    getClosureCopyCode,
    getLocalVariableDeclaration,
)


def getFunctionQualnameObj(owner, context):
    """Get code to pass to function alike object creation for qualname.

    If identical to the name, NULL is returned instead.
    """

    if owner.isExpressionFunctionBody():
        min_version = 0x300
    else:
        min_version = 0x350

    if python_version < min_version:
        return "NULL"

    function_qualname = owner.getFunctionQualname()

    if function_qualname == owner.getFunctionName():
        return "NULL"
    else:
        return context.getConstantCode(constant=function_qualname)


def getFunctionCreationArgs(
    defaults_name,
    kw_defaults_name,
    annotations_name,
    closure_variables,
    type_params_name,
):
    result = ["PyThreadState *tstate"]

    if defaults_name is not None:
        result.append("PyObject *defaults")

    if kw_defaults_name is not None:
        result.append("PyObject *kw_defaults")

    if annotations_name is not None:
        result.append("PyObject *annotations")

    if closure_variables:
        result.append("struct Nuitka_CellObject **closure")

    if type_params_name is not None:
        result.append("PyObject *type_params")

    return result


def getFunctionMakerDecl(
    function_identifier,
    closure_variables,
    defaults_name,
    kw_defaults_name,
    annotations_name,
    type_params_name,
):
    function_creation_args = getFunctionCreationArgs(
        defaults_name=defaults_name,
        kw_defaults_name=kw_defaults_name,
        annotations_name=annotations_name,
        closure_variables=closure_variables,
        type_params_name=type_params_name,
    )

    return template_function_make_declaration % {
        "function_identifier": function_identifier,
        "function_creation_args": ", ".join(function_creation_args),
    }


def getFunctionMakerCode(
    function_body,
    function_identifier,
    closure_variables,
    defaults_name,
    kw_defaults_name,
    annotations_name,
    function_doc,
    type_params_name,
    context,
):
    # pylint: disable=too-many-locals
    function_creation_args = getFunctionCreationArgs(
        defaults_name=defaults_name,
        kw_defaults_name=kw_defaults_name,
        annotations_name=annotations_name,
        closure_variables=closure_variables,
        type_params_name=type_params_name,
    )

    if function_doc is None:
        function_doc = "NULL"
    else:
        function_doc = context.getConstantCode(constant=function_doc)

    (
        is_constant_returning,
        constant_return_value,
    ) = function_body.getConstantReturnValue()

    if is_constant_returning:
        function_impl_identifier = "NULL"

        if constant_return_value is None:
            # Default value in the function struct, no explicit setup needed.
            constant_return_code = ""
        elif constant_return_value is True:
            constant_return_code = "Nuitka_Function_EnableConstReturnTrue(result);"
        elif constant_return_value is False:
            constant_return_code = "Nuitka_Function_EnableConstReturnFalse(result);"
        else:
            constant_return_code = (
                "Nuitka_Function_EnableConstReturnGeneric(result, %s);"
                % context.getConstantCode(constant_return_value)
            )
    else:
        function_impl_identifier = getFunctionEntryPointIdentifier(
            function_identifier=function_identifier
        )
        constant_return_code = ""

    function_maker_identifier = getFunctionMakerIdentifier(
        function_identifier=function_identifier
    )

    module_identifier = getModuleAccessCode(context=context)

    result = template_maker_function_body % {
        "function_name_obj": context.getConstantCode(
            constant=function_body.getFunctionName()
        ),
        "function_qualname_obj": getFunctionQualnameObj(function_body, context),
        "function_maker_identifier": function_maker_identifier,
        "function_impl_identifier": function_impl_identifier,
        "function_creation_args": ", ".join(function_creation_args),
        "code_identifier": getCodeObjectAccessCode(
            code_object=function_body.getCodeObject(), context=context
        ),
        "function_doc": function_doc,
        "defaults": "defaults" if defaults_name else "NULL",
        "kw_defaults": "kw_defaults" if kw_defaults_name else "NULL",
        "annotations": "annotations" if annotations_name else "NULL",
        "closure_count": len(closure_variables),
        "closure_name": "closure" if closure_variables else "NULL",
        "module_identifier": module_identifier,
        "constant_return_code": indented(constant_return_code),
        "type_params": "type_params" if type_params_name else "NULL",
    }

    # TODO: Make it optional, only dill plugin really uses that table to
    # transport the C code implementation pointers.
    if function_impl_identifier != "NULL":
        function_key = None
        if python_version >= 0x300 and context.getModuleName() in (
            "__main__",
            "__parents_main__",
        ):
            # Spawn compiles the same script with a different module name and
            # can optimize away different functions and closure variables.
            function_key = "%s:%d:%s" % (
                function_identifier[len(context.getModuleCodeName()) :],
                function_body.getCodeObject().getLineNumber(),
                ",".join(
                    encodePythonIdentifierToC(variable.getName())
                    for variable in closure_variables
                ),
            )
        context.addFunctionCreationInfo((function_impl_identifier, function_key))

    return result


def generateFunctionCreationCode(to_name, expression, emit, context):
    # pylint: disable=too-many-locals

    function_body = expression.subnode_function_ref.getFunctionBody()

    if isBytecodeBackedFunction(function_body):
        try:
            generateAnnotateFunctionCreationCode(
                to_name=to_name,
                expression=expression,
                emit=emit,
                context=context,
            )
        except PythonSourceGenerationError as e:
            return code_generation_logger.sysexit(
                """\
Error, bytecode-to-compiled fallback was not decided for annotate function '%s' at %s: %s"""
                % (
                    function_body.getFunctionQualname(),
                    expression.getSourceReference().getAsString(),
                    e,
                )
            )

        return

    defaults = expression.subnode_defaults
    kw_defaults = expression.subnode_kw_defaults
    annotations = expression.subnode_annotations
    defaults_first = not expression.kw_defaults_before_defaults

    assert function_body.needsCreation(), function_body

    def handleKwDefaults():
        if kw_defaults:
            kw_defaults_name = context.allocateTempName("kw_defaults")

            assert not kw_defaults.isExpressionConstantDictEmptyRef(), kw_defaults

            generateExpressionCode(
                to_name=kw_defaults_name,
                expression=kw_defaults,
                emit=emit,
                context=context,
            )
        else:
            kw_defaults_name = None

        return kw_defaults_name

    def handleDefaults():
        if defaults:
            defaults_name = context.allocateTempName("defaults")

            getTupleCreationCode(
                to_name=defaults_name, elements=defaults, emit=emit, context=context
            )
        else:
            defaults_name = None

        return defaults_name

    if defaults_first:
        defaults_name = handleDefaults()
        kw_defaults_name = handleKwDefaults()
    else:
        kw_defaults_name = handleKwDefaults()
        defaults_name = handleDefaults()

    if annotations:
        annotations_name = context.allocateTempName("annotations")

        generateExpressionCode(
            to_name=annotations_name, expression=annotations, emit=emit, context=context
        )
    else:
        annotations_name = None

    if expression.subnode_type_params:
        type_params_name = context.allocateTempName("type_params")

        generateExpressionCode(
            to_name=type_params_name,
            expression=expression.subnode_type_params,
            emit=emit,
            context=context,
        )
    else:
        type_params_name = None

    function_identifier = function_body.getCodeName()

    if not context.hasHelperCode(function_identifier):
        closure_variables = function_body.getClosureVariables()

        maker_code = getFunctionMakerCode(
            function_body=function_body,
            function_identifier=function_identifier,
            closure_variables=closure_variables,
            defaults_name=defaults_name,
            kw_defaults_name=kw_defaults_name,
            annotations_name=annotations_name,
            function_doc=function_body.getDoc(),
            type_params_name=type_params_name,
            context=context,
        )

        context.addHelperCode(function_identifier, maker_code)

        function_decl = getFunctionMakerDecl(
            function_identifier=function_body.getCodeName(),
            closure_variables=closure_variables,
            defaults_name=defaults_name,
            kw_defaults_name=kw_defaults_name,
            annotations_name=annotations_name,
            type_params_name=type_params_name,
        )

        context.addDeclaration(function_identifier, function_decl)

    with withObjectCodeTemporaryAssignment(
        to_name, "function_result", expression, emit, context
    ) as result_name:
        getFunctionCreationCode(
            to_name=result_name,
            function_identifier=function_body.getCodeName(),
            defaults_name=defaults_name,
            kw_defaults_name=kw_defaults_name,
            annotations_name=annotations_name,
            closure_variables=expression.getClosureVariableVersions(),
            type_params_name=type_params_name,
            emit=emit,
            context=context,
        )

        getReleaseCodes(
            release_names=(annotations_name, type_params_name),
            emit=emit,
            context=context,
        )


def getFunctionCreationCode(
    to_name,
    function_identifier,
    defaults_name,
    kw_defaults_name,
    annotations_name,
    closure_variables,
    type_params_name,
    emit,
    context,
):
    args = ["tstate"]

    if defaults_name is not None:
        getReferenceExportCode(defaults_name, emit, context)
        args.append(defaults_name)

    if kw_defaults_name is not None:
        getReferenceExportCode(kw_defaults_name, emit, context)
        args.append(kw_defaults_name)

    if annotations_name is not None:
        getReferenceExportCode(annotations_name, emit, context)
        args.append(annotations_name)

    closure_name, closure_copy = getClosureCopyCode(
        closure_variables=closure_variables, context=context
    )

    if closure_name:
        args.append(closure_name)

    if type_params_name:
        getReferenceExportCode(type_params_name, emit, context)
        args.append(type_params_name)

    function_maker_identifier = getFunctionMakerIdentifier(
        function_identifier=function_identifier
    )

    emit(
        template_make_function
        % {
            "to_name": to_name,
            "function_maker_identifier": function_maker_identifier,
            "args": ", ".join(str(arg) for arg in args),
            "closure_copy": indented(closure_copy),
        }
    )

    if context.needsCleanup(defaults_name):
        context.removeCleanupTempName(defaults_name)
    if context.needsCleanup(kw_defaults_name):
        context.removeCleanupTempName(kw_defaults_name)
    if context.needsCleanup(annotations_name):
        context.removeCleanupTempName(annotations_name)
    if context.needsCleanup(type_params_name):
        context.removeCleanupTempName(type_params_name)

    context.addCleanupTempName(to_name)


def getDirectFunctionCallCode(
    to_name,
    function_identifier,
    arg_names,
    closure_variables,
    needs_check,
    emit,
    context,
):
    function_identifier = getFunctionEntryPointIdentifier(
        function_identifier=function_identifier
    )

    suffix_args = []

    # TODO: Does this still have to be a triple, we are stopping to use
    # versions later in the game.
    for closure_variable, variable_trace in closure_variables:
        variable_declaration = getLocalVariableDeclaration(
            context=context, variable=closure_variable, variable_trace=variable_trace
        )

        variable_c_type = variable_declaration.getCType()

        suffix_args.append(
            variable_c_type.getVariableArgReferencePassingCode(variable_declaration)
        )

    # TODO: We ought to not assume references for direct calls, or make a
    # profile if an argument needs a reference at all. Most functions don't
    # bother to release a called argument by "del" or assignment to it. We
    # could well know that ahead of time.
    for arg_name in arg_names:
        if context.needsCleanup(arg_name):
            context.removeCleanupTempName(arg_name)
        else:
            emit("Py_INCREF(%s);" % arg_name)

    if arg_names:
        emit(
            """
{
    PyObject *dir_call_args[] = {%s};
    %s = %s(tstate, dir_call_args%s%s);
}"""
            % (
                ", ".join(str(arg_name) for arg_name in arg_names),
                to_name,
                function_identifier,
                ", " if suffix_args else "",
                ", ".join(str(arg) for arg in suffix_args),
            )
        )
    else:
        emit(
            "%s = %s(tstate, NULL%s%s);"
            % (
                to_name,
                function_identifier,
                ", " if suffix_args else "",
                ", ".join(str(arg) for arg in suffix_args),
            )
        )

    # Arguments are owned to the called in direct function call.
    for arg_name in arg_names:
        if context.needsCleanup(arg_name):
            context.removeCleanupTempName(arg_name)

        context.unregisterBorrowedValue(arg_name)

    getErrorExitCode(
        check_name=to_name, emit=emit, needs_check=needs_check, context=context
    )

    context.addCleanupTempName(to_name)


def getFunctionDirectDecl(function_identifier, closure_variables, file_scope, context):
    parameter_objects_decl = ["PyObject **python_pars"]

    for closure_variable in closure_variables:
        variable_declaration = getLocalVariableDeclaration(
            context=context,
            variable=closure_variable,
            variable_trace=None,  # TODO: See other uses of None
        )

        variable_c_type = variable_declaration.getCType()

        parameter_objects_decl.append(
            variable_c_type.getVariableArgDeclarationCode(variable_declaration)
        )

    result = template_function_direct_declaration % {
        "file_scope": file_scope,
        "function_identifier": function_identifier,
        "direct_call_arg_spec": ", ".join(parameter_objects_decl),
    }

    return result


def setupFunctionLocalVariables(
    context,
    parameters,
    local_variables,
    closure_variables,
    user_variables,
    outline_variables,
    temp_variables,
):
    # pylint: disable=too-many-branches,too-many-locals
    if parameters is not None:
        for count, variable in enumerate(parameters.getAllVariables()):
            variable_code_name, variable_c_type = decideLocalVariableCodeType(
                context=context, variable=variable
            )

            variable_declaration = (
                context.variable_storage.addVariableDeclarationFrameLocal(
                    variable_c_type.c_type,
                    variable_code_name,
                    variable_c_type.getInitValue("python_pars[%d]" % count),
                )
            )

            context.setVariableType(variable, variable_declaration)

    # Outline local variables are not frame variables, they belong to an
    # inlined nested scope, so they must not become members of the frame
    # locals struct. In generator contexts the top storage is the heap struct
    # anyway, so they still survive yields.
    for variable in outline_variables:
        variable_code_name, variable_c_type = decideLocalVariableCodeType(
            context=context, variable=variable
        )

        if variable_c_type in (CTypeCellObject, CTypePyCellObject):
            init_value = "NULL"
        else:
            init_value = variable_c_type.getInitValue(None)

        context.variable_storage.addVariableDeclarationTop(
            variable_c_type.c_type, variable_code_name, init_value
        )

    for variable in sorted(temp_variables, key=lambda variable: variable.getName()):
        variable_code_name, variable_c_type = decideLocalVariableCodeType(
            context=context, variable=variable
        )

        context.variable_storage.addVariableDeclarationTop(
            variable_c_type.c_type,
            variable_code_name,
            variable_c_type.getInitValue(None),
        )

    # Closure variable declarations must be in closure_variables order, since
    # they are indexed with "getClosureVariableIndex" (m_closure order).
    for closure_variable in closure_variables:
        variable_code_name, variable_c_type = decideLocalVariableCodeType(
            context=context, variable=closure_variable
        )

        context.variable_storage.addVariableDeclarationClosure(
            variable_c_type.c_type, variable_code_name
        )

        assert variable_c_type in (
            CTypeCellObject,
            CTypePyCellObject,
            CTypePyObjectPtrPtr,
        ), variable_c_type

    # Frame members must be declared in frame variable order (co_varnames),
    # because the type description walkers derive the member offsets from it.
    # Closure members are interleaved with locals there, and closures that are
    # not frame variables, e.g. pass-through closures, get no member at all.
    function_body = context.getOwner()

    is_creator = False

    if function_body.isExpressionFunctionBody():
        code_object = function_body.getCodeObject()

        is_creator = code_object is not None and code_object.getCodeObjectKind() in (
            "Generator",
            "Coroutine",
            "Asyncgen",
        )

    add_closure_members = not is_creator and (
        function_body.isExpressionGeneratorObjectBody()
        or function_body.isExpressionCoroutineObjectBody()
        or function_body.isExpressionAsyncgenObjectBody()
        or function_body.needsFrame()
    )

    user_variables = set(user_variables)
    closure_variables = set(closure_variables)

    declared_variables = set()

    if parameters is not None:
        declared_variables.update(parameters.getAllVariables())

    for variable in local_variables:
        if variable in declared_variables:
            continue

        if variable in user_variables:
            variable_code_name, variable_c_type = decideLocalVariableCodeType(
                context=context, variable=variable
            )

            variable_declaration = (
                context.variable_storage.addVariableDeclarationFrameLocal(
                    variable_c_type.c_type,
                    variable_code_name,
                    variable_c_type.getInitValue(None),
                )
            )

            context.setVariableType(variable, variable_declaration)
            declared_variables.add(variable)
        elif (
            add_closure_members
            and variable in closure_variables
            and not variable.isTempVariable()
        ):
            variable_code_name, variable_c_type = decideLocalVariableCodeType(
                context=context, variable=variable
            )

            struct_member_name = "closure_" + variable.getVariableCodeName()

            # The struct member holds the cell pointer, or for direct calls the
            # pointed object, so the walkers can read it like an object.
            struct_declaration = (
                context.variable_storage.addVariableDeclarationFrameLocal(
                    variable_c_type.getStructStorageCType(),
                    struct_member_name,
                    variable_c_type.getStructInitValueCode(variable_code_name),
                )
            )

            context.setVariableType(variable, struct_declaration)
            declared_variables.add(variable)


def finalizeFunctionLocalVariables(context):
    function_cleanup = []

    # TODO: Many times it will not be necessary to release locals dict, because
    # they already were, but our tracing doesn't yet allow us to know.
    for locals_declaration in sorted(context.getLocalsDictNames(), key=str):
        function_cleanup.append(
            "Py_XDECREF(%(locals_dict)s);\n" % {"locals_dict": locals_declaration}
        )

    for variable in context.getOwner().getFunctionVariablesWithAutoReleases():
        variable_declaration = getLocalVariableDeclaration(
            context=context,
            variable=variable,
            variable_trace=None,  # TODO: See other uses of None.
        )
        function_cleanup.append("CHECK_OBJECT(%s);" % variable_declaration)
        function_cleanup.append("Py_DECREF(%s);" % variable_declaration)

    return function_cleanup


def finalizeFunctionExceptionLocalVariables(context, function_cleanup):
    # A "return" value that was assigned before an exception unwound the
    # function, e.g. because a "finally" block or a context manager exit raised,
    # would otherwise leak, as it is only passed to the caller on the normal
    # return exit. The "function_cleanup" is a list that is also used for the
    # normal return exit, so concatenate rather than append.
    if context.hasTempName("return_value"):
        return function_cleanup + ["Py_XDECREF(%s);" % context.getReturnValueName()]

    return function_cleanup


def getFunctionCode(
    context,
    function_identifier,
    parameters,
    closure_variables,
    user_variables,
    outline_variables,
    temp_variables,
    local_variables,
    function_doc,
    file_scope,
    needs_exception_exit,
):
    try:
        return _getFunctionCode(
            context=context,
            function_identifier=function_identifier,
            parameters=parameters,
            closure_variables=closure_variables,
            user_variables=user_variables,
            outline_variables=outline_variables,
            temp_variables=temp_variables,
            local_variables=local_variables,
            function_doc=function_doc,
            file_scope=file_scope,
            needs_exception_exit=needs_exception_exit,
        )
    except Exception:
        code_generation_logger.warning(
            "Problem creating function code %r." % function_identifier
        )
        raise


def _getForceCStringResultHelper(function_body):
    """Get the C helper converting forced C results for 'Format.STRING'."""
    if function_body.hasFlag("generic"):
        return "Nuitka_FormatEvaluateStringResult"

    assert function_body.hasFlag("annotate"), function_body

    return "Nuitka_FormatAnnotateStringResult"


def _emitForceCAnnotateFormatPrologue(parameters, emit, context):
    assert python_version >= 0x3E0
    param_variables = parameters.getAllVariables()
    assert len(param_variables) == 1, param_variables

    format_variable = param_variables[0]
    format_decl = getLocalVariableDeclaration(
        context=context, variable=format_variable, variable_trace=None
    )
    assert format_decl.getCType() is CTypePyObjectPtr, format_decl.getCType()

    const_1 = context.getConstantCode(constant=1)

    emit(
        """\
NUITKA_MAY_BE_UNUSED int force_c_format = Nuitka_NormalizeForceCAnnotateFormat(tstate, %(format_decl)s);
if (unlikely(force_c_format < 0)) {
    Py_DECREF(%(format_decl)s);
    return NULL;
}
if (%(format_decl)s != %(const_1)s) {
    Py_DECREF(%(format_decl)s);
    Py_INCREF(%(const_1)s);
    %(format_decl)s = %(const_1)s;
}"""
        % {
            "format_decl": format_decl,
            "const_1": const_1,
        }
    )


def _getForceCStringResultCleanup(function_body):
    if not function_body.hasFlag("force_c"):
        return []

    string_result_helper = _getForceCStringResultHelper(function_body)

    return ["""\
if (unlikely(force_c_format == 4)) {
    tmp_return_value = %(helper)s(tstate, tmp_return_value);
    if (unlikely(tmp_return_value == NULL)) {
        return NULL;
    }
}""" % {"helper": string_result_helper}]


def _getFunctionCode(
    context,
    function_identifier,
    parameters,
    closure_variables,
    user_variables,
    outline_variables,
    temp_variables,
    local_variables,
    function_doc,
    file_scope,
    needs_exception_exit,
):
    # pylint: disable=too-many-locals

    setupFunctionLocalVariables(
        context=context,
        parameters=parameters,
        local_variables=local_variables,
        closure_variables=closure_variables,
        user_variables=user_variables,
        outline_variables=outline_variables,
        temp_variables=temp_variables,
    )

    function_codes = SourceCodeCollector()

    function_body = context.getOwner()

    if function_body.hasFlag("force_c"):
        _emitForceCAnnotateFormatPrologue(
            parameters=parameters,
            emit=function_codes,
            context=context,
        )

    generateStatementSequenceCode(
        statement_sequence=function_body.subnode_body,
        allow_none=True,
        emit=function_codes,
        context=context,
    )

    function_cleanup = finalizeFunctionLocalVariables(context=context)

    function_locals = context.variable_storage.makeCFunctionLevelDeclarations()

    struct_decls = context.variable_storage.makeCStructLevelDeclarations()
    struct_inits = context.variable_storage.makeCStructInits()

    struct_definition = ""
    if struct_decls or struct_inits:
        struct_type_name = context.variable_storage.struct_type_name
        assert struct_type_name is not None

        struct_definition = "%s {\n%s\n} NUITKA_MAY_ALIAS;\n\n" % (
            struct_type_name,
            indented(struct_decls),
        )

        struct_instance = [
            "%s %s;" % (struct_type_name, context.variable_storage.struct_name)
        ]
        struct_instance.extend(struct_inits)
        function_locals = struct_instance + function_locals

    function_doc = context.getConstantCode(constant=function_doc)

    result = struct_definition

    emit = SourceCodeCollector()

    getMustNotGetHereCode(
        reason="Return statement must have exited already.", emit=emit
    )

    function_exit = indented(emit) + "\n\n"
    del emit

    if needs_exception_exit:
        (
            exception_state_name,
            _exception_lineno,
        ) = context.getExceptionVariableDescriptions()

        function_exit += template_function_exception_exit % {
            "function_cleanup": indented(
                finalizeFunctionExceptionLocalVariables(
                    context=context, function_cleanup=function_cleanup
                )
            ),
            "exception_state_name": exception_state_name,
        }

    if context.hasTempName("return_value"):
        if function_body.needsReturnExit():
            return_cleanup = function_cleanup + _getForceCStringResultCleanup(
                function_body
            )

            function_exit += template_function_return_exit % {
                "function_cleanup": indented(return_cleanup)
            }
        else:
            # The return value is set, but never used, e.g. when returns are
            # only in a "finally" block that raises, and cannot complete.
            context.variable_storage.getVariableDeclarationTop(
                "tmp_return_value"
            ).maybe_unused = True

    if context.isForCreatedFunction():
        parameter_objects_decl = ["struct Nuitka_FunctionObject const *self"]
    else:
        parameter_objects_decl = []

    parameter_objects_decl.append("PyObject **python_pars")

    if context.isForDirectCall():
        for closure_variable in closure_variables:
            variable_declaration = getLocalVariableDeclaration(
                context=context,
                variable=closure_variable,
                variable_trace=None,  # TODO: See other uses of None.
            )

            variable_c_type = variable_declaration.getCType()

            parameter_objects_decl.append(
                variable_c_type.getVariableArgDeclarationCode(variable_declaration)
            )

        result += function_direct_body_template % {
            "file_scope": file_scope,
            "function_identifier": function_identifier,
            "direct_call_arg_spec": ", ".join(parameter_objects_decl),
            "function_locals": indented(function_locals),
            "function_body": indented(function_codes),
            "function_exit": function_exit,
        }
    else:
        result += template_function_body % {
            "function_identifier": function_identifier,
            "parameter_objects_decl": ", ".join(parameter_objects_decl),
            "function_locals": indented(function_locals),
            "function_body": indented(function_codes),
            "function_exit": function_exit,
        }

    return result


def getExportScopeCode(cross_module):
    if cross_module:
        return "NUITKA_CROSS_MODULE"
    else:
        return "NUITKA_LOCAL_MODULE"


def generateFunctionCallCode(to_name, expression, emit, context):
    assert expression.subnode_function.isExpressionFunctionCreation()

    function_body = expression.subnode_function.subnode_function_ref.getFunctionBody()
    function_identifier = function_body.getCodeName()

    argument_values = expression.subnode_values

    arg_names = []

    with withBorrowedValueScope(context):
        for count, arg_value in enumerate(argument_values):
            arg_name = context.allocateTempName("direct_call_arg%d" % (count + 1))

            generateExpressionCode(
                to_name=arg_name, expression=arg_value, emit=emit, context=context
            )

            promoteBorrowedValue(
                value_name=arg_name,
                later_expressions=argument_values[count + 1 :],
                emit=emit,
                context=context,
            )

            arg_names.append(arg_name)

    context.setCurrentSourceCodeReference(expression.getCompatibleSourceReference())

    with withObjectCodeTemporaryAssignment(
        to_name, "call_result", expression, emit, context
    ) as value_name:
        getDirectFunctionCallCode(
            to_name=value_name,
            function_identifier=function_identifier,
            arg_names=arg_names,
            closure_variables=expression.getClosureVariableVersions(),
            needs_check=expression.subnode_function.subnode_function_ref.getFunctionBody().mayRaiseException(
                BaseException
            ),
            emit=emit,
            context=context,
        )


def generateFunctionOutlineCode(to_name, expression, emit, context):
    # pylint: disable=too-many-locals
    assert (
        expression.isExpressionOutlineBody()
        or expression.isExpressionOutlineFunctionBase()
    )

    if expression.isExpressionOutlineFunctionBase():
        context = PythonFunctionOutlineContext(parent=context, outline=expression)

        for variable in expression.getUserLocalVariables():
            variable_declaration = getLocalVariableDeclaration(
                context=context, variable=variable, variable_trace=None
            )

            if variable_declaration.getCType() in (CTypeCellObject, CTypePyCellObject):
                emit(
                    "%s = %s;"
                    % (
                        variable_declaration,
                        variable_declaration.getCType().getInitValue(None),
                    )
                )

    return_target = context.allocateLabel("outline_result")
    old_return_target = context.setReturnTarget(return_target)
    old_return_release_mode = context.setReturnReleaseMode(False)

    # TODO: Put the return value name as that to_name.c_type too.

    if (
        expression.isExpressionOutlineFunctionBase()
        and expression.subnode_body.mayRaiseException(BaseException)
    ):
        exception_target = context.allocateLabel("outline_exception")
        old_exception_target = context.setExceptionEscape(exception_target)
    else:
        exception_target = None
        old_exception_target = None

    with withObjectCodeTemporaryAssignment(
        to_name, "outline_return_value", expression, emit, context
    ) as return_value_name:
        old_return_value_name = context.setReturnValueName(return_value_name)

        generateStatementSequenceCode(
            statement_sequence=expression.subnode_body,
            emit=emit,
            context=context,
            allow_none=False,
        )

        context.addCleanupTempName(return_value_name)

        getMustNotGetHereCode(
            reason="Return statement must have exited already.", emit=emit
        )

        if exception_target is not None:
            getLabelCode(exception_target, emit)

            # The exception line number of the outline is handed over to the
            # parent, so that tracebacks show the class statement line for
            # class bodies, and the comprehension line for comprehensions,
            # rather than the line inside of them.
            (
                _outline_exception_state_name,
                outline_exception_lineno,
            ) = context.getExceptionVariableDescriptions()
            (
                _parent_exception_state_name,
                parent_exception_lineno,
            ) = context.parent.getExceptionVariableDescriptions()

            emit("%s = %s;" % (parent_exception_lineno, outline_exception_lineno))
            getGotoCode(old_exception_target, emit)

            context.setExceptionEscape(old_exception_target)

        # TODO: An outline that cannot return, could be converted probably into
        # something else, maybe mere side effects.
        if expression.needsReturnExit():
            getLabelCode(return_target, emit)

    context.setReturnTarget(old_return_target)
    context.setReturnReleaseMode(old_return_release_mode)
    context.setReturnValueName(old_return_value_name)


def generateFunctionErrorStrCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        # TODO: Inline _PyObject_FunctionStr.
        capi="_PyObject_FunctionStr",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


#     Part of "Nuitka", an optimizing Python compiler that is compatible and
#     integrates with CPython, but also works on its own.
#
#     Licensed under the GNU Affero General Public License, Version 3 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        https://www.gnu.org/licenses/agpl-3.0.txt
#
#     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
#     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
