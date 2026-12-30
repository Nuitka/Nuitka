#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Frame codes

This is about frame stacks and their management. There are different kinds
of frames for different uses.
"""

from nuitka.PythonVersions import python_version
from nuitka.utils.Jinja2 import renderTemplateFromString

from .CodeHelpers import _generateStatementSequenceCode
from .CodeObjectCodes import getCodeObjectAccessCode
from .Emission import SourceCodeCollector
from .Indentation import indented
from .LabelCodes import getGotoCode, getLabelCode
from .LineNumberCodes import getSourceCodeReferenceLineNumber
from .ModuleCodes import getModuleAccessCode
from .templates.CodeTemplatesFrames import (
    template_frame_attach_locals,
    template_frame_guard_generator_exception_handler,
    template_frame_guard_generator_return_handler,
    template_frame_guard_normal_exception_handler,
    template_frame_guard_normal_main_block,
    template_frame_guard_normal_return_handler,
)

_frame_locals_proxy_used = False


def hasFrameLocalsProxy():
    """Whether any frame of the program can publish a FrameLocalsProxy."""
    return _frame_locals_proxy_used


def _getFrameVariableIndicators(context):
    frame_variables = context.frame_variables_stack[-1]
    frame_var_types = context.frame_variable_types

    return [
        frame_var_types[variable][1] if variable in frame_var_types else "N"
        for variable in frame_variables
    ]


def _searchLocalVariableByName(local_variables, variable_name):
    for local_variable in local_variables:
        if local_variable.getName() == variable_name:
            return local_variable

    return None


def _getFrameCacheClaimIdentifier(frame_identifier):
    """The variable name for the cache claim of a frame.

    Notes:
        Nested frames, e.g. class bodies inside functions, share the C
        function with their parent, so their claim variable must not shadow
        the one of the parent frame, which MSVC warns about with C4456. The
        frame handle names are already unique per C function, so the claim
        variable name is derived from them.
    """
    return "cache_claim_%s" % frame_identifier.code_name


def generateStatementsFrameCode(statement_sequence, emit, context):
    # TODO: Merge standard and generator frame varieties once generators can be
    # inlined.
    # pylint: disable=too-many-locals
    context.pushCleanupScope()

    code_object = statement_sequence.getCodeObject()
    code_object_access_code = getCodeObjectAccessCode(
        code_object=code_object, context=context
    )

    parent_exception_exit = context.getExceptionEscape()

    if context.getFrameHandle() is not None:
        real_parent_exception_exit = parent_exception_exit
        parent_exception_exit = context.allocateLabel("nested_frame_exit")

    context.pushFrameHandle(
        statement_sequence.getFrameCodeName(), statement_sequence.hasStructureMember()
    )

    context.setExceptionEscape(context.allocateLabel("frame_exception_exit"))

    needs_preserve = statement_sequence.needsFrameExceptionPreserving()

    if statement_sequence.mayReturn():
        parent_return_exit = context.getReturnTarget()

        context.setReturnTarget(context.allocateLabel("frame_return_exit"))
    else:
        parent_return_exit = None

    # We need to define that all the variables needs to be pushed. We do not
    # have a flag that says "always NULL" for variables. With efficient NULL
    # passing however (not at all, TODO), that doesn't matter much.
    provider = statement_sequence.getParentVariableProvider()
    local_variables = provider.getLocalVariables()

    context.pushFrameVariables(
        tuple(
            _searchLocalVariableByName(local_variables, variable_name)
            for variable_name in code_object.getVarNames()
        )
    )

    local_emit = SourceCodeCollector()

    _generateStatementSequenceCode(
        statement_sequence=statement_sequence, emit=local_emit, context=context
    )

    if statement_sequence.mayRaiseException(BaseException):
        frame_exception_exit = context.getExceptionEscape()
    else:
        frame_exception_exit = None

    if parent_return_exit is not None:
        frame_return_exit = context.getReturnTarget()
    else:
        frame_return_exit = None

    if statement_sequence.hasStructureMember():
        # TODO: This case should also care about "needs_preserve", as for
        # Python3 it is actually not a stub of empty code.

        # TODO: Rename "code_identifier" to "code_object_access_code" in these
        # functions and make it work with function call result properly and not
        # have to be a variable name.
        getFrameGuardGeneratorCode(
            frame_node=statement_sequence,
            code_identifier=code_object_access_code,
            codes=local_emit,
            parent_exception_exit=parent_exception_exit,
            frame_exception_exit=frame_exception_exit,
            parent_return_exit=parent_return_exit,
            frame_return_exit=frame_return_exit,
            emit=emit,
            context=context,
        )
    else:
        getFrameGuardHeavyCode(
            frame_node=statement_sequence,
            code_identifier=code_object_access_code,
            parent_exception_exit=parent_exception_exit,
            parent_return_exit=parent_return_exit,
            frame_exception_exit=frame_exception_exit,
            frame_return_exit=frame_return_exit,
            codes=local_emit,
            needs_preserve=needs_preserve,
            emit=emit,
            context=context,
        )

    context.popFrameVariables()
    context.popFrameHandle()

    if context.getFrameHandle() is not None:
        label = context.allocateLabel("skip_nested_handling")
        getGotoCode(label, emit)
        getLabelCode(parent_exception_exit, emit)

        # The nested frame used its own exception line number, give the
        # caller the line of the frame statement instead, which is what
        # CPython does for class bodies. This is done with the frame's own
        # line variable, which is then handed over by the outline escape.
        frame_source_ref = statement_sequence.getSourceReference()

        if not frame_source_ref.isInternal():
            (
                _outline_exception_state_name,
                outline_exception_lineno,
            ) = context.getExceptionVariableDescriptions()

            emit(
                "%s = %d;"
                % (
                    outline_exception_lineno,
                    getSourceCodeReferenceLineNumber(frame_source_ref),
                )
            )

        getGotoCode(real_parent_exception_exit, emit)
        getLabelCode(label, emit)

        parent_exception_exit = real_parent_exception_exit

    context.popCleanupScope()

    context.setExceptionEscape(parent_exception_exit)

    if frame_return_exit is not None:
        context.setReturnTarget(parent_return_exit)


def getFrameAttachLocalsCode(frame_identifier):
    return template_frame_attach_locals % {
        "frame_identifier": frame_identifier,
    }


def getFrameAttachLocalsCopyCode(context, frame_identifier, type_description):
    struct_name = context.variable_storage.struct_name
    struct_type_name = context.variable_storage.struct_type_name

    return """\
*(%(struct_type_name)s *)NUITKA_FRAME_LOCALS_STORAGE(%(frame_identifier)s) = %(struct_name)s;
Nuitka_Frame_AttachLocalsCopied(
    %(frame_identifier)s,
    %(type_description)s
);""" % {
        "struct_type_name": struct_type_name,
        "frame_identifier": frame_identifier,
        "struct_name": struct_name,
        "type_description": type_description,
    }


def _getFrameGuardHeavyClassCode(
    frame_node, code_identifier, frame_identifier, context
):
    attach_locals_code = getFrameAttachLocalsCode(frame_identifier)
    module_identifier = getModuleAccessCode(context)
    locals_dict_name = context.variable_storage.getVariableDeclarationTop(
        frame_node.getLocalsScope().getCodeName()
    )
    use_locals_dict = locals_dict_name in context.getLocalsDictNames()

    make_frame_code = (
        """MAKE_CLASS_FRAME(tstate, %(code_identifier)s, %(module_identifier)s, NULL, 0, NULL)"""
        % {
            "code_identifier": code_identifier,
            "module_identifier": module_identifier,
        }
    )

    if use_locals_dict:
        frame_init_code = """\
Nuitka_Frame_AssignLocals(%(frame_identifier)s, %(locals_dict)s);
""" % {
            "frame_identifier": frame_identifier,
            "locals_dict": locals_dict_name,
        }
    elif python_version < 0x300:
        frame_init_code = """\
Nuitka_Frame_AssignLocals(%(frame_identifier)s, %(module_identifier)s);
""" % {
            "frame_identifier": frame_identifier,
            "module_identifier": module_identifier,
        }
    else:
        frame_init_code = ""

    if use_locals_dict or python_version < 0x300:
        frame_exit_code = """\
Nuitka_Frame_ClearLocals(%(frame_identifier)s);
""" % {
            "frame_identifier": frame_identifier,
        }
    else:
        frame_exit_code = ""

    return attach_locals_code, frame_init_code, frame_exit_code, make_frame_code


def _getFrameGuardHeavyFunctionCode(
    frame_node, code_identifier, frame_identifier, context
):
    # pylint: disable=global-statement
    global _frame_locals_proxy_used

    code_object = frame_node.getCodeObject()
    struct_declarations = context.variable_storage.makeCStructLevelDeclarations()

    if struct_declarations:
        indicators = _getFrameVariableIndicators(context)

        # The runtime walkers use the code object's co_nlocals as the
        # description length, so they must agree at build time already.
        assert len(indicators) == len(code_object.getVarNames())

        # A struct with only outline variables has no frame variables and
        # would produce an empty type description, which is invalid C.
        assert indicators, (
            "empty type description",
            frame_node,
            context.getOwner(),
            struct_declarations,
        )

        locals_size = "sizeof(%s)" % context.variable_storage.struct_name
        type_description = context.getTypeDescriptionCode("".join(indicators))
        locals_pointer = "&%s" % context.variable_storage.struct_name
    else:
        locals_size = "0"
        type_description = '""'
        locals_pointer = "NUITKA_FRAME_LOCALS_STORAGE(%s)" % frame_identifier

    frame_init_code = ""
    frame_exit_code = ""
    attach_locals_code = ""
    frame_type_description = "NULL"

    # Python 3.13+ has a locals proxy even for empty function frames.
    # Lack of a struct alone is not sufficient, e.g. for pass-through closures.
    if frame_node.needsFrameLocals() and (
        struct_declarations
        or (
            frame_node.needsFrameLocalsProxy()
            and not code_object.getVarNames()
            and not code_object.getFreeVarNames()
        )
    ):
        frame_type_description = type_description

        if frame_node.needsFrameLocalsProxy():
            assert python_version >= 0x3D0
            _frame_locals_proxy_used = True

        # A cached frame can have been cleared in the meantime, e.g.
        # by "frame.clear()", which resets the type description and
        # writability, so publish them again, not only the storage pointer.
        frame_init_code = """\
%(frame_identifier)s->m_type_description = %(type_description)s;
%(frame_identifier)s->m_locals_writable = %(locals_writable)d;
%(frame_identifier)s->m_locals_ptr = %(locals_pointer)s;""" % {
            "frame_identifier": frame_identifier,
            "type_description": type_description,
            "locals_writable": frame_node.needsFrameLocalsProxy(),
            "locals_pointer": locals_pointer,
        }

        if struct_declarations:
            attach_locals_code = getFrameAttachLocalsCode(frame_identifier)

            # On normal exit the frame is cached and nobody reads the stack
            # struct anymore; on the exception path the attach above has
            # already copied the values into the frame heap buffer.
            frame_exit_code = "%s->m_locals_ptr = NULL;" % frame_identifier
    elif struct_declarations:
        # The address is not published on the normal path, so the C
        # compiler can keep the locals in registers. At the exception exit
        # the struct is copied by value, which is not an address escape either.
        attach_locals_code = getFrameAttachLocalsCopyCode(
            context, frame_identifier, type_description
        )

    make_frame_code = """MAKE_FUNCTION_FRAME(tstate, %(code_identifier)s, %(module_identifier)s, %(locals_size)s, \
%(type_description)s)""" % {
        "code_identifier": code_identifier,
        "module_identifier": getModuleAccessCode(context),
        "locals_size": locals_size,
        "type_description": frame_type_description,
    }

    return attach_locals_code, frame_init_code, frame_exit_code, make_frame_code


def _getFrameGuardHeavyModuleCode(code_identifier, context):
    make_frame_code = (
        """MAKE_MODULE_FRAME(%(code_identifier)s, %(module_identifier)s)"""
        % {
            "code_identifier": code_identifier,
            "module_identifier": getModuleAccessCode(context),
        }
    )

    return "", "", "", make_frame_code


def getFrameGuardHeavyCode(
    frame_node,
    code_identifier,
    codes,
    parent_exception_exit,
    parent_return_exit,
    frame_exception_exit,
    frame_return_exit,
    needs_preserve,
    emit,
    context,
):
    # pylint: disable=too-many-locals

    no_exception_exit = context.allocateLabel("frame_no_exception")

    frame_identifier = context.getFrameHandle()
    # Inline class/outline bodies share their enclosing entry point. Cache
    # frames that can be reached again in a loop or a repeated function call.
    if (
        frame_node.getContainingLoopNode() is not None
        or not context.getEntryPoint().isCompiledPythonModule()
    ):
        frame_cache_identifier = context.variable_storage.addFrameCacheDeclaration(
            frame_identifier.code_name
        )
    else:
        frame_cache_identifier = None

    cache_claim_identifier = _getFrameCacheClaimIdentifier(frame_identifier)

    if frame_node.isStatementsFrameClass():
        (
            attach_locals_code,
            frame_init_code,
            frame_exit_code,
            make_frame_code,
        ) = _getFrameGuardHeavyClassCode(
            frame_node=frame_node,
            code_identifier=code_identifier,
            frame_identifier=frame_identifier,
            context=context,
        )
    elif frame_node.isStatementsFrameFunction():
        (
            attach_locals_code,
            frame_init_code,
            frame_exit_code,
            make_frame_code,
        ) = _getFrameGuardHeavyFunctionCode(
            frame_node=frame_node,
            code_identifier=code_identifier,
            frame_identifier=frame_identifier,
            context=context,
        )
    elif frame_node.isStatementsFrameModule():
        (
            attach_locals_code,
            frame_init_code,
            frame_exit_code,
            make_frame_code,
        ) = _getFrameGuardHeavyModuleCode(
            code_identifier=code_identifier, context=context
        )
    else:
        assert False, frame_node

    context_identifier = frame_node.getStructureMember()

    emit(
        renderTemplateFromString(
            template_frame_guard_normal_main_block,
            frame_identifier=frame_identifier,
            frame_cache_identifier=frame_cache_identifier,
            cache_claim_identifier=cache_claim_identifier,
            module_dict=context.getModuleDictCodeName(),
            codes=indented(codes),
            no_exception_exit=no_exception_exit,
            needs_preserve=needs_preserve,
            make_frame_code=make_frame_code,
            frame_init_code=frame_init_code,
            frame_exit_code=frame_exit_code,
            context_identifier=context_identifier,
            is_python3=python_version >= 0x300,
            store_exception=0x300 <= python_version < 0x370,
        )
    )

    if frame_return_exit is not None:
        emit(
            renderTemplateFromString(
                template_frame_guard_normal_return_handler,
                frame_identifier=frame_identifier,
                frame_cache_identifier=frame_cache_identifier,
                return_exit=parent_return_exit,
                frame_return_exit=frame_return_exit,
                needs_preserve=needs_preserve,
                frame_exit_code=frame_exit_code,
            )
        )

    if frame_exception_exit is not None:
        (
            exception_state_name,
            exception_lineno,
        ) = context.getExceptionVariableDescriptions()

        emit(
            renderTemplateFromString(
                template_frame_guard_normal_exception_handler,
                frame_identifier=context.getFrameHandle(),
                frame_cache_identifier=frame_cache_identifier,
                attach_locals_code=attach_locals_code,
                parent_exception_exit=parent_exception_exit,
                frame_exception_exit=frame_exception_exit,
                needs_preserve=needs_preserve,
                exception_state_name=exception_state_name,
                exception_lineno=exception_lineno,
            )
        )

    getLabelCode(no_exception_exit, emit)


def getFrameGuardGeneratorCode(
    frame_node,
    code_identifier,
    codes,
    parent_exception_exit,
    parent_return_exit,
    frame_exception_exit,
    frame_return_exit,
    emit,
    context,
):
    # pylint: disable=too-many-locals
    (
        exception_state_name,
        exception_lineno,
    ) = context.getExceptionVariableDescriptions()

    context_identifier = frame_node.getStructureMember()

    no_exception_exit = context.allocateLabel("frame_no_exception")

    frame_identifier = context.getFrameHandle()
    frame_cache_identifier = context.variable_storage.addFrameCacheDeclaration(
        frame_identifier.code_name
    )

    cache_claim_identifier = _getFrameCacheClaimIdentifier(frame_identifier)

    # TODO: Wire the FrameLocalsProxy to generator/coroutine/asyncgen frames by
    # emitting a type description and pointing m_locals_ptr at the generator
    # object's m_heap_storage. That storage is owned by the generator object, so
    # the frame must borrow (not release) those references, unlike the copy
    # detach of ordinary functions. Until then no type description is passed
    # (matching the resume-time MAKE_FUNCTION_FRAME in the generator type code).
    make_frame_code = (
        """MAKE_FUNCTION_FRAME(tstate, %(code_identifier)s, %(module_identifier)s, 0, NULL)"""
        % {
            "code_identifier": code_identifier,
            "module_identifier": getModuleAccessCode(context),
        }
    )
    is_generator = True

    frame_init_code = ""
    frame_exit_code = ""

    emit(
        renderTemplateFromString(
            template_frame_guard_normal_main_block,
            frame_identifier=frame_identifier,
            frame_cache_identifier=frame_cache_identifier,
            cache_claim_identifier=cache_claim_identifier,
            module_dict=context.getModuleDictCodeName(),
            context_identifier=context_identifier,
            codes=indented(codes),
            no_exception_exit=no_exception_exit,
            needs_preserve=False,  # TODO: Clears stuff
            make_frame_code=make_frame_code,
            frame_init_code=frame_init_code,
            frame_exit_code=frame_exit_code,
            is_generator=is_generator,
            is_python3=python_version >= 0x300,
            store_exception=0x300 <= python_version < 0x370,
        )
    )

    if frame_return_exit is not None:
        emit(
            template_frame_guard_generator_return_handler
            % {
                "context_identifier": context_identifier,
                "return_exit": parent_return_exit,
                "frame_return_exit": frame_return_exit,
            }
        )

    if frame_exception_exit is not None:
        emit(
            renderTemplateFromString(
                template_frame_guard_generator_exception_handler,
                context_identifier=context_identifier,
                frame_identifier=frame_identifier,
                frame_cache_identifier=frame_cache_identifier,
                exception_state_name=exception_state_name,
                exception_lineno=exception_lineno,
                attach_locals=getFrameAttachLocalsCode(frame_identifier),
                frame_exception_exit=frame_exception_exit,
                parent_exception_exit=parent_exception_exit,
            )
        )

    getLabelCode(no_exception_exit, emit)


def generateFramePreserveExceptionCode(statement, emit, context):
    if python_version < 0x300:
        emit(
            "PRESERVE_FRAME_EXCEPTION(tstate, %(frame_identifier)s);"
            % {"frame_identifier": context.getFrameHandle()}
        )
    else:
        preserver_id = statement.getPreserverId()

        assert preserver_id != 0, statement
        exception_preserved = context.addExceptionPreserverVariables(preserver_id)

        emit(
            "%(exception_preserved)s = GET_CURRENT_EXCEPTION(tstate);\n"
            % {
                "exception_preserved": exception_preserved,
            }
        )


def generateFrameRestoreExceptionCode(statement, emit, context):
    if python_version < 0x300:
        emit(
            "RESTORE_FRAME_EXCEPTION(%(frame_identifier)s);"
            % {"frame_identifier": context.getFrameHandle()}
        )
    else:
        preserver_id = statement.getPreserverId()

        exception_preserved = context.addExceptionPreserverVariables(preserver_id)

        emit(
            "SET_CURRENT_EXCEPTION(tstate, &%(exception_preserved)s);\n"
            % {
                "exception_preserved": exception_preserved,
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
