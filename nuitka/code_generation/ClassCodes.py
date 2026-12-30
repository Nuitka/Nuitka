#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Code generation for class creation, metaclass selection, and 'super'."""

from nuitka.PythonVersions import python_version

from .AttributeCodes import getAttributeLookupCode
from .CodeHelpers import (
    decideConversionCheckNeeded,
    generateChildExpressionCode,
    generateChildExpressionsCode,
    generateExpressionCode,
    promoteBorrowedValueForControlFlowEscape,
    withBorrowedValueScope,
    withObjectCodeTemporaryAssignment,
)
from .ErrorCodes import getErrorExitCode, getReleaseCode
from .LineNumberCodes import emitLineNumberUpdateCode
from .LocalsDictCodes import assignDictOrMappingItem
from .PgoCodes import checkPGOValueShape
from .PythonAPICodes import (
    CArg,
    generateCAPIObjectCode,
    getCAPIObjectCode,
    makeArgDescFromExpression,
)
from .VariableCodes import (
    generateVariableReferenceCodeForSuperArgument,
    getLocalVariableDeclaration,
)


def generateSelectMetaclassCode(to_name, expression, emit, context):
    assert python_version >= 0x300

    generateCAPIObjectCode(
        to_name=to_name,
        capi="SELECT_METACLASS",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateBuiltinSuper1Code(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="BUILTIN_SUPER2",
        tstate=True,
        arg_desc=(CArg(context.getModuleDictCodeName()),)
        + makeArgDescFromExpression(expression)
        + (CArg("NULL"),),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        none_null=True,
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateBuiltinSuperCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi=(
            "BUILTIN_SUPER2"
            if expression.isExpressionBuiltinSuper2()
            else "BUILTIN_SUPER0"
        ),
        tstate=True,
        arg_desc=(CArg(context.getModuleDictCodeName()),)
        + makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        none_null=True,
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def _generateSuperImplicitArgumentCode(expression, error_message, emit, context):
    argument_name = context.allocateTempName("super_argument")

    if (
        expression.isExpressionVariableRefOrTempVariableRef()
        and not expression.getVariable().isModuleVariable()
        and expression.mayRaiseException(BaseException)
    ):
        generateVariableReferenceCodeForSuperArgument(
            to_name=argument_name,
            expression=expression,
            error_message=error_message,
            emit=emit,
            context=context,
        )
    else:
        generateExpressionCode(
            to_name=argument_name, expression=expression, emit=emit, context=context
        )

    return argument_name


def generateCallSuper0Code(to_name, expression, emit, context):
    with withBorrowedValueScope(context):
        called_name = generateChildExpressionCode(
            expression=expression.subnode_called, emit=emit, context=context
        )
        promoteBorrowedValueForControlFlowEscape(
            value_name=called_name, emit=emit, context=context
        )

        emitLineNumberUpdateCode(expression, emit, context)

        with withObjectCodeTemporaryAssignment(
            to_name, "super_call_result", expression, emit, context
        ) as result_name:
            emit("if (Nuitka_IsSuperCallable(%s)) {" % called_name)

            if expression.error_message is not None:
                emit(
                    "%s = CALL_SUPER0_ERROR(tstate, %s);"
                    % (
                        result_name,
                        context.getConstantCode(expression.error_message),
                    )
                )
            else:
                object_name = _generateSuperImplicitArgumentCode(
                    expression=expression.subnode_object_arg,
                    error_message="super(): arg[0] deleted",
                    emit=emit,
                    context=context,
                )
                type_name = _generateSuperImplicitArgumentCode(
                    expression=expression.subnode_type_arg,
                    error_message="super(): empty __class__ cell",
                    emit=emit,
                    context=context,
                )

                promoteBorrowedValueForControlFlowEscape(
                    value_name=object_name, emit=emit, context=context
                )
                promoteBorrowedValueForControlFlowEscape(
                    value_name=type_name, emit=emit, context=context
                )

                emit(
                    "%s = CALL_SUPER0(tstate, %s, %s, %s);"
                    % (result_name, called_name, type_name, object_name)
                )

                getReleaseCode(object_name, emit, context)
                getReleaseCode(type_name, emit, context)

            emit("} else {")
            emit("%s = CALL_FUNCTION_NO_ARGS(tstate, %s);" % (result_name, called_name))
            emit("}")

            getErrorExitCode(
                check_name=result_name,
                release_name=called_name,
                needs_check=expression.mayRaiseExceptionOperation(),
                emit=emit,
                context=context,
            )

            context.addCleanupTempName(result_name)


def generateTypeOperationPrepareCode(to_name, expression, emit, context):
    type_name, args_name, kwargs_name = generateChildExpressionsCode(
        expression=expression, emit=emit, context=context
    )

    prepare_func_name = context.allocateTempName("prepare_func")

    getAttributeLookupCode(
        to_name=prepare_func_name,
        source_name=type_name,
        attribute_name="__prepare__",
        needs_check=False,
        emit=emit,
        context=context,
    )

    getCAPIObjectCode(
        to_name=to_name,
        capi="CALL_FUNCTION",
        arg_names=(
            "tstate",
            prepare_func_name,
            "const_tuple_empty" if args_name is None else args_name,
            "NULL" if kwargs_name is None else kwargs_name,
        ),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        ref_count=1,
        release_names=(prepare_func_name, type_name, args_name, kwargs_name),
        emit=emit,
        context=context,
    )


def _generateClassCellAssignments(
    expression, dict_name, class_dict_cell_name, emit, context
):
    if python_version >= 0x360 and expression.class_variable.isSharedTechnically():
        class_cell = getLocalVariableDeclaration(
            context, expression.class_variable, None
        )
        assert class_cell.c_type == "PyCellObject *"
        class_cell_name = "(PyObject *)%s" % class_cell
    else:
        class_cell_name = None

    # A custom namespace can observe the order of the two cell assignments.
    for key, cell_name in (
        ("__classdictcell__", class_dict_cell_name),
        ("__classcell__", class_cell_name),
    ):
        if cell_name is None:
            continue

        assignDictOrMappingItem(
            target_name=dict_name,
            key_name=context.getConstantCode(constant=key),
            value_name=cell_name,
            is_dict_shape=expression.subnode_dict_arg.hasShapeDictionaryExact(),
            may_raise=expression.mayRaiseExceptionOperation(),
            emit=emit,
            context=context,
        )

    return class_cell_name


def generateCallMetaclassCode(to_name, expression, emit, context):
    (
        metaclass_name,
        name_name,
        bases_name,
        dict_name,
        class_decl_dict_name,
        class_dict_cell_name,
    ) = generateChildExpressionsCode(expression=expression, emit=emit, context=context)

    class_cell_name = _generateClassCellAssignments(
        expression=expression,
        dict_name=dict_name,
        class_dict_cell_name=class_dict_cell_name,
        emit=emit,
        context=context,
    )

    args_name = context.allocateTempName("metaclass_args")
    emit(
        "%s = MAKE_TUPLE3(tstate, %s, %s, %s);"
        % (args_name, name_name, bases_name, dict_name)
    )
    context.addCleanupTempName(args_name)

    arg_names = (
        "tstate",
        metaclass_name,
        args_name,
        "NULL" if class_decl_dict_name is None else class_decl_dict_name,
    )
    if class_cell_name is None:
        capi = "CALL_FUNCTION"
    else:
        capi = "CALL_METACLASS_WITH_CLASS_CELL"
        arg_names += (class_cell_name,)

    getCAPIObjectCode(
        to_name=to_name,
        capi=capi,
        arg_names=arg_names,
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        ref_count=1,
        release_names=(
            metaclass_name,
            name_name,
            bases_name,
            dict_name,
            args_name,
            class_decl_dict_name,
        ),
        emit=emit,
        context=context,
    )


def _shallUseClassPrepareResultOnce(expression, context):
    """Is the class only created once per program run?

    This is the case when the class creation is not inside a loop and its
    entry point is the module, i.e. only module level code is executed exactly
    once per run.
    """
    return (
        expression.getContainingLoopNode() is None
        and context.getOwner().getEntryPoint().isCompiledPythonModule()
    )


def generateCallClassPrepareCode(to_name, expression, emit, context):
    assert expression.pgo_policy in (
        None,
        "ignore",
        "assertion",
        "exception",
    ), expression.pgo_policy

    # When the start value is trusted and the call is not executed, the
    # recorded value is used as the class namespace, with plain dicts being
    # data, so the "__prepare__" call is assumed to have no relevant side
    # effects. Custom mappings keep the call.
    if expression.pgo_policy == "ignore":
        assert expression.expected_value is not None

        to_name.getCType().emitAssignmentCodeFromConstant(
            to_name=to_name,
            constant=expression.expected_value,
            may_escape=True,
            emit=emit,
            context=context,
        )
    else:
        generateExpressionCode(
            to_name=to_name,
            expression=expression.subnode_called,
            emit=emit,
            context=context,
        )

        if _shallUseClassPrepareResultOnce(expression=expression, context=context):
            probe_function = "PGO_onProbeClassPrepareResultOnce"
        else:
            probe_function = "PGO_onProbeClassPrepareResult"

        emit('%s(tstate, "%s", %s);' % (probe_function, expression.code_name, to_name))

        if expression.pgo_policy in ("assertion", "exception"):
            assert expression.expected_value is not None

            checkPGOValueShape(
                type_shape_to_check=expression.getTypeShape(),
                value_name=to_name,
                description="'__prepare__' result",
                may_raise=expression.mayRaiseExceptionOperation(),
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
