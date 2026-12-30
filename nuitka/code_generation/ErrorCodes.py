#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Error codes

These are the helper functions that will emit the error exit codes. They
can abstractly check conditions or values directly. The release of statement
temporaries from context is automatic.

Also formatting errors is done here, avoiding PyErr_Format as much as
possible.

And releasing of values, as this is what the error case commonly does.

"""

from nuitka.PythonVersions import python_version
from nuitka.States import states

from .DeferredReleaseCodes import (
    emitDeferredRelease,
    getDeferredReleaseErrorCode,
)
from .LineNumberCodes import getErrorLineNumberUpdateCode
from .templates.CodeTemplatesExceptions import (
    template_error_catch_exception,
    template_error_catch_fetched_exception,
    template_error_format_name_error_exception,
    template_error_format_string_exception,
)


def getErrorExitReleaseCode(context):
    temp_release = []

    for tmp_name in context.getCleanupTempNames():
        temp_release.append("Py_DECREF(%s);" % tmp_name)

        # The shared function exception exit releases the return value as
        # well, so it must not point to the released object anymore.
        if tmp_name.code_name == "tmp_return_value":
            temp_release.append("%s = NULL;" % tmp_name)

        if context.isDeferredReleaseName(tmp_name):
            deferred_code = getDeferredReleaseErrorCode(
                context=context,
                tmp_name=tmp_name,
                release_info=context.getDeferredReleaseNames()[tmp_name],
            )

            if deferred_code is not None:
                temp_release.append(deferred_code)

    temp_release = "\n".join(temp_release)

    (
        keeper_exception_state_name,
        _keeper_lineno,
    ) = context.getExceptionKeeperVariables()

    if keeper_exception_state_name is not None:
        temp_release += (
            "\nRELEASE_ERROR_OCCURRED_STATE(&%s);" % keeper_exception_state_name
        )

    return temp_release


def getErrorExitBoolCode(
    condition,
    emit,
    context,
    release_names=(),
    release_name=None,
    fetched_exception=False,
    needs_check=True,
):
    """Emit error exit code based on a condition.

    'release_name' and 'release_names' are mutually exclusive; 'release_names'
    allows 'None' entries.
    """
    assert not condition.endswith(";")

    if release_names:
        assert not release_name
    elif release_name is not None:
        assert type(release_name) is not tuple
        release_names = (release_name,)

    normal_release_names = []
    deferred_release_names = []

    for tmp_name in release_names:
        if context.isDeferredReleaseName(tmp_name):
            deferred_release_names.append(tmp_name)
        else:
            normal_release_names.append(tmp_name)

    if not needs_check:
        getAssertionCode("!(%s)" % condition, emit)

        getReleaseCodes(normal_release_names, emit, context)
        getReleaseCodes(deferred_release_names, emit, context)

        return

    getReleaseCodes(normal_release_names, emit, context)

    (
        exception_state_name,
        _exception_lineno,
    ) = context.getExceptionVariableDescriptions()

    if fetched_exception:
        emit(
            template_error_catch_fetched_exception
            % {
                "condition": condition,
                "exception_state_name": exception_state_name,
                "exception_exit": context.getExceptionEscape(),
                "release_temps": getErrorExitReleaseCode(context),
                "line_number_code": getErrorLineNumberUpdateCode(context),
            }
        )
    else:
        emit(
            template_error_catch_exception
            % {
                "condition": condition,
                "exception_state_name": exception_state_name,
                "exception_exit": context.getExceptionEscape(),
                "release_temps": getErrorExitReleaseCode(context),
                "line_number_code": getErrorLineNumberUpdateCode(context),
            }
        )

    getReleaseCodes(deferred_release_names, emit, context)


def getErrorExitRaiseCode(condition, set_exception, emit, context):
    emit(
        template_error_format_string_exception
        % {
            "condition": condition,
            "exception_exit": context.getExceptionEscape(),
            "set_exception": set_exception,
            "release_temps": getErrorExitReleaseCode(context),
            "line_number_code": getErrorLineNumberUpdateCode(context),
        }
    )


def getRaiseExceptionStateCode(exception_type_name, exception_message, context):
    (
        exception_state_name,
        _exception_lineno,
    ) = context.getExceptionVariableDescriptions()

    return (
        'SET_EXCEPTION_PRESERVATION_STATE_FROM_TYPE0_STR(tstate, &%s, PyExc_%s, "%s");'
        % (exception_state_name, exception_type_name, exception_message)
    )


def getErrorExitCode(
    check_name,
    emit,
    context,
    release_names=(),
    release_name=None,
    fetched_exception=False,
    needs_check=True,
):
    """Emit error exit code by checking 'check_name'.

    'release_name' and 'release_names' are mutually exclusive.
    """
    getErrorExitBoolCode(
        condition=check_name.getCType().getExceptionCheckCondition(check_name),
        release_names=release_names,
        release_name=release_name,
        needs_check=needs_check,
        fetched_exception=fetched_exception,
        emit=emit,
        context=context,
    )


def getTakeReferenceCode(value_name, emit):
    value_name.getCType().getTakeReferenceCode(value_name=value_name, emit=emit)


def getReleaseCode(release_name, emit, context):
    context.unregisterBorrowedValue(release_name)

    if context.needsCleanup(release_name):
        release_name.getCType().getReleaseCode(
            value_name=release_name, needs_check=False, emit=emit
        )

        context.removeCleanupTempName(release_name)

        if context.isDeferredReleaseName(release_name):
            emitDeferredRelease(emit=emit, context=context, tmp_name=release_name)


def getReleaseCodes(release_names, emit, context):
    for release_name in release_names:
        getReleaseCode(release_name=release_name, emit=emit, context=context)


def getMustNotGetHereCode(reason, emit):
    emit("""\
NUITKA_CANNOT_GET_HERE("%s");
return NULL;""" % reason)


def getAssertionCode(check, emit):
    emit("assert(%s);" % check)


def _getFrameVariableErrorCode(
    variable,
    exception_state_name,
    keeper_exception_state_code,
    frame_identifier,
    context,
):
    """Get the exception setting for a variable with a frame, or 'None'.

    The variable name is resolved from the frame's code object, using the
    local variable index or the closure variable index, depending on where
    the variable is found, so no string constant is needed.
    """
    owner = variable.getOwner()

    if owner.isExpressionOutlineFunctionBase():
        owner = owner.getEntryPoint()

    user = context.getOwner().getEntryPoint()

    if owner is not user:
        assert frame_identifier is not None

        freevar_names = user.getCodeObject().getFreeVarNames()

        if variable.getName() in freevar_names:
            return (
                "Nuitka_Frame_FormatUnboundClosureError(tstate, &%s, %s, %s, %d);"
                % (
                    exception_state_name,
                    keeper_exception_state_code,
                    frame_identifier,
                    freevar_names.index(variable.getName()),
                )
            )

    if frame_identifier is not None:
        frame_variables = context.getFrameVariables()

        if variable in frame_variables:
            return "Nuitka_Frame_FormatUnboundLocalError(tstate, &%s, %s, %s, %d);" % (
                exception_state_name,
                keeper_exception_state_code,
                frame_identifier,
                frame_variables.index(variable),
            )

    return None


def _getSimpleVariableErrorCode(variable, exception_state_name, context):
    variable_owner = variable.getOwner()

    if variable_owner.isExpressionOutlineFunctionBase():
        variable_entry_point = variable_owner.getEntryPoint()
    else:
        variable_entry_point = variable_owner

    if variable_entry_point is context.getOwner().getEntryPoint():
        return (
            """\
SET_EXCEPTION_PRESERVATION_STATE_FROM_TYPE0_STR(
    tstate, &%s, PyExc_UnboundLocalError, "local variable referenced before assignment");"""
            % exception_state_name
        )

    return (
        """\
SET_EXCEPTION_PRESERVATION_STATE_FROM_TYPE0_STR(
    tstate, &%s, PyExc_NameError, "free variable referenced before assignment in enclosing scope");"""
        % exception_state_name
    )


def getLocalVariableReferenceErrorCode(variable, condition, emit, context):
    (
        exception_state_name,
        _exception_lineno,
    ) = context.getExceptionVariableDescriptions()

    (
        keeper_exception_state_name,
        _keeper_lineno,
    ) = context.getExceptionKeeperVariables()

    if keeper_exception_state_name is not None:
        keeper_exception_state_code = "&%s" % keeper_exception_state_name
    else:
        keeper_exception_state_code = "NULL"

    frame_identifier = context.getFrameHandle()

    if states.is_full_compat:
        frame_error_code = _getFrameVariableErrorCode(
            variable=variable,
            exception_state_name=exception_state_name,
            keeper_exception_state_code=keeper_exception_state_code,
            frame_identifier=frame_identifier,
            context=context,
        )

        # Without a frame or frame variables, only frame-less outline code,
        # e.g. comprehensions, remains, and it still needs a proper error
        # message.
        if frame_error_code is None:
            variable_owner = variable.getOwner()

            if variable_owner.isExpressionOutlineFunctionBase():
                variable_entry_point = variable_owner.getEntryPoint()
            else:
                variable_entry_point = variable_owner

            # This is the known frame-less outline situation: the variable
            # belongs to the outline that is currently being generated, and
            # the parent entry point frame is the one in use.
            if (
                frame_identifier is not None
                and context.getOwner() is variable_owner
                and variable_owner.isExpressionOutlineFunctionBase()
                and variable_entry_point is context.getOwner().getEntryPoint()
            ):
                frame_error_code = (
                    "Nuitka_FormatUnboundLocalError(tstate, &%s, %s, %s);"
                    % (
                        exception_state_name,
                        keeper_exception_state_code,
                        context.getConstantCode(constant=variable.getName()),
                    )
                )
            else:
                assert frame_error_code is not None, variable
    else:
        frame_error_code = _getSimpleVariableErrorCode(
            variable=variable,
            exception_state_name=exception_state_name,
            context=context,
        )

    getErrorExitRaiseCode(
        condition=condition,
        set_exception=frame_error_code,
        emit=emit,
        context=context,
    )


def getSuperRuntimeErrorCode(condition, error_message, emit, context):
    (
        exception_state_name,
        _exception_lineno,
    ) = context.getExceptionVariableDescriptions()

    getErrorExitRaiseCode(
        condition=condition,
        set_exception="Nuitka_SetSuperRuntimeErrorState(tstate, &%s, %s);"
        % (
            exception_state_name,
            context.getConstantCode(error_message),
        ),
        emit=emit,
        context=context,
    )


# TODO: Get rid of this function entirely.
def getNameReferenceErrorCode(variable_name, condition, emit, context):
    helper_code = "RAISE_CURRENT_EXCEPTION_NAME_ERROR"

    if python_version < 0x300:
        owner = context.getOwner()

        if not owner.isCompiledPythonModule() and not owner.isExpressionClassBodyBase():
            helper_code = "RAISE_CURRENT_EXCEPTION_GLOBAL_NAME_ERROR"

    (
        exception_state_name,
        _exception_lineno,
    ) = context.getExceptionVariableDescriptions()

    emit(
        template_error_format_name_error_exception
        % {
            "condition": condition,
            "exception_exit": context.getExceptionEscape(),
            "raise_name_error_helper": helper_code,
            "variable_name": context.getConstantCode(variable_name),
            "release_temps": getErrorExitReleaseCode(context),
            "line_number_code": getErrorLineNumberUpdateCode(context),
            "exception_state_name": exception_state_name,
        }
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
