#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Helpers for code generation.

This dispatch building of expressions and statements, as well as providing
typical support functions to building parts.

"""

from contextlib import contextmanager

from nuitka.nodes.NodeMetaClasses import NuitkaNodeDesignError
from nuitka.options.Options import shallTraceExecution
from nuitka.PythonVersions import python_version
from nuitka.Tracing import printError

from .Emission import withSubCollector
from .ErrorCodes import getTakeReferenceCode
from .LabelCodes import getGotoCode, getLabelCode, getStatementTrace

_expression_dispatch_dict = {}


def getExpressionDispatchDict():
    return _expression_dispatch_dict


def addExpressionDispatchDict(dispatch_dict, update=False):
    for key, value in dispatch_dict.items():
        if key in _expression_dispatch_dict and not update:
            assert False, key

        _expression_dispatch_dict[key] = value


def generateExpressionCode(to_name, expression, emit, context, allow_none=False):
    try:
        _generateExpressionCode(
            to_name=to_name,
            expression=expression,
            emit=emit,
            context=context,
            allow_none=allow_none,
        )
    except Exception:
        printError(
            "Problem with %r at %s"
            % (
                expression,
                (
                    ""
                    if expression is None
                    else expression.getSourceReference().getAsString()
                ),
            )
        )
        raise


def _generateExpressionCode(to_name, expression, emit, context, allow_none=False):
    if expression is None and allow_none:
        return None

    # Make sure we don't generate code twice for any node, this uncovers bugs
    # where nodes are shared in the tree, which is not allowed.
    assert not hasattr(expression, "code_generated"), expression
    expression.code_generated = True

    try:
        code_generator = _expression_dispatch_dict[expression.kind]
    except KeyError:
        raise NuitkaNodeDesignError(
            expression.__class__.__name__,
            "Need to provide code generation as well",
            expression.kind,
        )

    with context.withCurrentSourceCodeReference(expression.getSourceReference()):
        code_generator(
            to_name=to_name, expression=expression, emit=emit, context=context
        )


def generateExpressionsCode(names, expressions, emit, context):
    assert len(names) == len(expressions)

    non_none_expressions = [
        expression for expression in expressions if expression is not None
    ]
    expr_index = 0
    total_expressions = len(non_none_expressions)

    result = []
    for name, expression in zip(names, expressions):
        if expression is not None:
            to_name = context.allocateTempName(name)

            generateExpressionCode(
                to_name=to_name, expression=expression, emit=emit, context=context
            )

            expr_index += 1
            if expr_index < total_expressions:
                promoteBorrowedValue(
                    value_name=to_name,
                    later_expressions=non_none_expressions[expr_index:],
                    emit=emit,
                    context=context,
                )
        else:
            to_name = None

        result.append(to_name)

    return result


def isObjectReferenceValue(value_name):
    """Check if a value itself holds an object reference, including dual types."""

    return value_name.getCType().holdsObjectReference()


def takeReferenceForValue(value_name, emit, context, cleanup_scope):
    """Make a generated value own a reference, so later writes cannot free it."""

    context.unregisterBorrowedValue(value_name)

    if isObjectReferenceValue(value_name) and value_name not in cleanup_scope:
        getTakeReferenceCode(value_name, emit)
        context.addCleanupTempNameToScope(
            tmp_name=value_name, cleanup_scope=cleanup_scope
        )


def promoteBorrowedValuesForVariable(variable, emit, context):
    """Protect currently held borrowed references before a write to the variable."""

    for value_name, cleanup_scope in context.getBorrowedValuesForVariable(
        variable=variable
    ):
        takeReferenceForValue(
            value_name=value_name,
            emit=emit,
            context=context,
            cleanup_scope=cleanup_scope,
        )


def _mayExpressionWriteVariable(expression, variable, may_be_released):
    """Check if an expression can rebind a variable a value borrows from.

    Module variables and variables with writers outside of the current scope
    can have their value released by arbitrary code, so any expression
    executing Python code may do so. For other variables only direct writes in
    the expression matter.
    """

    if may_be_released:
        return expression.mayHaveSideEffects()

    return doesExpressionWriteVariable(expression, variable)


def promoteBorrowedValueForControlFlowEscape(value_name, emit, context):
    """Protect a borrowed value against arbitrary Python code execution."""

    entry_point = context.getEntryPoint()

    for variable, cleanup_scope in tuple(context.getBorrowedValues(value_name)):
        if (
            variable.isModuleVariable()
            or variable.hasWritersOutsideOf(entry_point) is not False
        ):
            takeReferenceForValue(
                value_name=value_name,
                emit=emit,
                context=context,
                cleanup_scope=cleanup_scope,
            )
            return


def promoteBorrowedValue(value_name, later_expressions, emit, context):
    """Protect a generated value against writes from later expressions."""

    entry_point = context.getEntryPoint()

    for variable, cleanup_scope in context.getBorrowedValues(value_name):
        # TODO: Module variables should be able to tell if they have writes in
        # the program, so that ones without writes need no protection here.
        may_be_released = (
            variable.isModuleVariable()
            or variable.hasWritersOutsideOf(entry_point) is not False
        )

        for later_expression in later_expressions:
            if _mayExpressionWriteVariable(
                expression=later_expression,
                variable=variable,
                may_be_released=may_be_released,
            ):
                takeReferenceForValue(
                    value_name=value_name,
                    emit=emit,
                    context=context,
                    cleanup_scope=cleanup_scope,
                )

                return


def _isVariableWriteStatement(node):
    return (
        node.isStatementAssignmentVariable()
        or node.isStatementDelVariable()
        or node.isStatementReleaseVariable()
    )


def doesExpressionWriteVariable(expression, variable):
    """Check if an expression contains a write, delete, or release of 'variable'."""

    nodes = [expression]
    while nodes:
        node = nodes.pop()

        if _isVariableWriteStatement(node) and node.variable is variable:
            return True

        if node.isExpressionMakeAsyncgenObject():
            function_body = node.subnode_asyncgen_ref.getFunctionBody()
        elif node.isExpressionMakeCoroutineObject():
            function_body = node.subnode_coroutine_ref.getFunctionBody()
        elif node.isExpressionMakeGeneratorObject():
            function_body = node.subnode_generator_ref.getFunctionBody()
        else:
            function_body = None

        if function_body is not None and doesExpressionWriteVariable(
            expression=function_body, variable=variable
        ):
            return True

        nodes.extend(node.getVisitableNodes())

    return False


def promoteBorrowedValuesForExpressionWrites(expression, emit, context):
    """Protect borrowed references before conditionally executed writes.

    A write in a conditional expression only takes its reference on the path
    where it executes, while the release is emitted after the branches.
    """

    if not context.hasBorrowedValues():
        return

    promoted_variables = set()

    nodes = [expression]
    while nodes:
        node = nodes.pop()

        if _isVariableWriteStatement(node):
            variable = node.variable

            if variable not in promoted_variables:
                promoted_variables.add(variable)

                for value_name, cleanup_scope in context.getBorrowedValuesForVariable(
                    variable=variable
                ):
                    takeReferenceForValue(
                        value_name=value_name,
                        emit=emit,
                        context=context,
                        cleanup_scope=cleanup_scope,
                    )

        nodes.extend(node.getVisitableNodes())


@contextmanager
def withBorrowedValueScope(context):
    """Scope for borrowed references held while generating an expression."""

    context.pushBorrowedValueScope()

    try:
        yield
    finally:
        context.popBorrowedValueScope()


def generateChildExpressionsCode(expression, emit, context):
    named_children = tuple(expression.getVisitableNodesNamed())

    all_expressions = []
    for _child_name, child_value in named_children:
        if type(child_value) is tuple:
            all_expressions.extend(child_value)
        elif child_value is not None:
            all_expressions.append(child_value)

    expr_index = 0
    total_expressions = len(all_expressions)

    value_names = []

    for child_name, child_value in named_children:
        if type(child_value) is tuple:
            child_names = []

            for child_val in child_value:
                value_name = context.allocateTempName(child_name + "_value")

                generateExpressionCode(
                    to_name=value_name,
                    expression=child_val,
                    emit=emit,
                    context=context,
                )

                expr_index += 1
                if expr_index < total_expressions:
                    promoteBorrowedValue(
                        value_name=value_name,
                        later_expressions=all_expressions[expr_index:],
                        emit=emit,
                        context=context,
                    )

                child_names.append(value_name)

            value_names.append(tuple(child_names))
        elif child_value is not None:
            value_name = context.allocateTempName(child_name + "_value")

            generateExpressionCode(
                to_name=value_name, expression=child_value, emit=emit, context=context
            )

            expr_index += 1
            if expr_index < total_expressions:
                promoteBorrowedValue(
                    value_name=value_name,
                    later_expressions=all_expressions[expr_index:],
                    emit=emit,
                    context=context,
                )

            value_names.append(value_name)
        else:
            # Skip counter anyway, so temporary names remain aligned.
            context.skipTempName(child_name + "_value")

            value_names.append(None)

    return value_names


def generateChildExpressionCode(expression, emit, context, child_name=None):
    assert expression is not None

    if child_name is None:
        child_name = expression.getChildName()

    value_name = context.allocateTempName(
        child_name + "_value",
    )

    generateExpressionCode(
        to_name=value_name, expression=expression, emit=emit, context=context
    )

    return value_name


_statement_dispatch_dict = {}


def getStatementDispatchDict():
    return _statement_dispatch_dict


def setStatementDispatchDict(dispatch_dict, update=False):
    assert not _statement_dispatch_dict or update
    _statement_dispatch_dict.update(dispatch_dict)


def generateStatementCode(statement, emit, context):
    try:
        with withBorrowedValueScope(context):
            with context.withCurrentSourceCodeReference(statement.getSourceReference()):
                _statement_dispatch_dict[statement.kind](
                    statement=statement, emit=emit, context=context
                )

                assert not context.getCleanupTempNames(), (
                    statement.asXmlText(),
                    context.getCleanupTempNames(),
                )
    except Exception:
        printError(
            "Problem with %r at %s"
            % (statement, statement.getSourceReference().getAsString())
        )
        raise


def _generateStatementSequenceCode(statement_sequence, emit, context):
    if statement_sequence is None:
        return

    for statement in statement_sequence.subnode_statements:
        if shallTraceExecution():
            source_ref = statement.getSourceReference()

            statement_repr = repr(statement)
            source_repr = source_ref.getAsString()

            if python_version >= 0x300:
                statement_repr = statement_repr.encode("utf8")
                source_repr = source_repr.encode("utf8")

            emit(getStatementTrace(source_repr, statement_repr))

        if statement.isStatementsFrame():
            from .FrameCodes import generateStatementsFrameCode

            generateStatementsFrameCode(
                statement_sequence=statement, emit=emit, context=context
            )
        else:
            with withSubCollector(emit, context) as statement_emit:
                generateStatementCode(
                    statement=statement, emit=statement_emit, context=context
                )


def generateStatementSequenceCode(statement_sequence, emit, context, allow_none=False):
    if allow_none and statement_sequence is None:
        return None

    assert statement_sequence.kind == "STATEMENTS_SEQUENCE", statement_sequence

    _generateStatementSequenceCode(
        statement_sequence=statement_sequence, emit=emit, context=context
    )


def getBoolTypeName(expression):
    """Get the C type name to hold a boolean value of 'expression'.

    Notes:
        'nuitka_bool' is used when truth checking can raise, as plain 'bool'
        cannot represent the exception state.
    """

    if expression.mayRaiseExceptionBool(BaseException):
        return "nuitka_bool"

    return "bool"


def decideConversionCheckNeeded(to_name, expression):
    if to_name.c_type == "nuitka_bool":
        conversion_check = expression.mayRaiseExceptionBool(BaseException)
    else:
        conversion_check = False

    return conversion_check


@contextmanager
def withObjectCodeTemporaryAssignment(to_name, value_name, expression, emit, context):
    """Provide a 'PyObject *' temp for 'to_name' and convert on exit.

    Args:
        expression: Expression node or a bool indicating whether truth-value
            conversion may raise.
    """

    if to_name.c_type == "PyObject *":
        value_name = to_name
    else:
        value_name = context.allocateTempName(value_name)

    yield value_name

    if to_name is not value_name:
        if type(expression) is bool:
            needs_check = expression
        else:
            needs_check = decideConversionCheckNeeded(to_name, expression)

        to_name.getCType().emitAssignConversionCode(
            to_name=to_name,
            value_name=value_name,
            needs_check=needs_check,
            emit=emit,
            context=context,
        )


def assignConstantNoneResult(to_name, emit, context):
    # TODO: This is also in SetCode, and should be common for statement only
    # operations that return None in Python, but only in case of non-error
    to_name.getCType().emitAssignmentCodeFromConstant(
        to_name=to_name, constant=None, may_escape=False, emit=emit, context=context
    )

    # This assignment will not necessarily use it, and since it is borrowed,
    # debug mode would otherwise complain.
    if to_name.c_type == "nuitka_void":
        to_name.maybe_unused = True


class HelperCallHandle(object):
    def __init__(
        self,
        helper_name,
        target_type,
        helper_target,
        left_shape,
        helper_left,
        right_shape,
        helper_right,
    ):
        self.helper_name = helper_name
        self.target_type = target_type
        self.helper_target = helper_target
        self.left_shape = left_shape
        self.helper_left = helper_left
        self.right_shape = right_shape
        self.helper_right = helper_right

    def __str__(self):
        return self.helper_name

    def emitHelperCall(self, to_name, arg_names, ref_count, needs_check, emit, context):
        if (
            self.target_type is not None
            and self.target_type.helper_code != self.helper_target.helper_code
        ):
            value_name = context.allocateTempName(
                to_name.code_name + "_" + self.helper_target.helper_code.lower(),
                type_name=self.helper_target.c_type,
                unique=to_name.code_name == "tmp_unused",
            )
        else:
            value_name = to_name

        emit(
            "%s = %s(%s);"
            % (
                value_name,
                self.helper_name,
                ", ".join(
                    "%s%s"
                    % (
                        "&" if count == 0 and "INPLACE" in self.helper_name else "",
                        arg_name,
                    )
                    for count, arg_name in enumerate(arg_names)
                ),
            )
        )

        # TODO: Move helper calling to something separate.
        from .ErrorCodes import (
            getErrorExitCode,
            getReleaseCode,
            getReleaseCodes,
        )

        # TODO: Have a method to indicate these.
        if value_name.getCType().c_type != "bool":
            getErrorExitCode(
                check_name=value_name,
                release_names=arg_names,
                needs_check=needs_check,
                emit=emit,
                context=context,
            )
        else:
            getReleaseCodes(arg_names, emit, context)

        if ref_count:
            context.addCleanupTempName(value_name)

        if (
            self.target_type is not None
            and self.target_type.helper_code != self.helper_target.helper_code
        ):
            # spell-checker: ignore NVOID
            if self.target_type.helper_code in ("NBOOL", "NVOID", "CBOOL"):
                self.target_type.emitAssignConversionCode(
                    to_name=to_name,
                    value_name=value_name,
                    needs_check=needs_check,
                    emit=emit,
                    context=context,
                )

                # TODO: Push that release into the emitAssignConversionCode for higher efficiency
                # in code generation, or else error releases are done as well as later release.
                if ref_count:
                    getReleaseCode(value_name, emit, context)
            else:
                assert False, (
                    self.target_type.helper_code,
                    self.helper_target.helper_code,
                )


@contextmanager
def withCleanupFinally(name, release_name, needs_exception, emit, context):
    # We do not handle exceptions here, because they abort compilation anyway.
    # pylint: disable=contextmanager-generator-missing-cleanup
    assert not context.needsCleanup(release_name)

    if needs_exception:
        exception_target = context.allocateLabel("%s_exception" % name)
        old_exception_target = context.setExceptionEscape(exception_target)

    with withSubCollector(emit, context) as guarded_emit:
        yield guarded_emit

    assert not context.needsCleanup(release_name)
    context.addCleanupTempName(release_name)

    if needs_exception:
        context.setExceptionEscape(old_exception_target)

        emit("// Exception handling pass through code for %s:" % name)
        emit("if (0) {")
        getLabelCode(exception_target, emit)

        from .ErrorCodes import getErrorExitReleaseCode

        emit(getErrorExitReleaseCode(context))

        getGotoCode(old_exception_target, emit)

        emit("}")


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
