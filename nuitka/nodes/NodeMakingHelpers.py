#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Helpers for creating nodes, often to replace existing nodes during optimization."""

import re
import string

from nuitka.__past__ import GenericAlias, UnionType, frozendict, long, unicode
from nuitka.Builtins import builtin_names
from nuitka.Constants import isConstant
from nuitka.options import Options
from nuitka.PythonVersions import python_version
from nuitka.States import states
from nuitka.Tracing import my_print, unusual_logger

from .shapes.StandardShapes import (
    ShapeLargeConstantValue,
    ShapeLargeConstantValueRange,
)

# Limits for compile time constant folding, values taken from CPython.
MAX_INT_SIZE = 128  # bits
MAX_COLLECTION_SIZE = 256  # items
MAX_STR_SIZE = 4096  # characters
MAX_TOTAL_ITEMS = 1024  # including nested collections

_INT_TYPES = (int, long, bool)


def _isSameStrOrBytesOperand(value, other):
    if type(other) is type(value):
        return True

    if str is bytes:
        return type(other) in (str, unicode)

    return type(value) is bytes and type(other) is bytearray


def getLargeConstantShapeForPadding(value, width, fillchar, type_shape):
    if fillchar is not None and (
        (
            type(fillchar) is not type(value)
            and not (
                str is not bytes
                and type(value) is bytes
                and type(fillchar) is bytearray
            )
        )
        or len(fillchar) != 1
    ):
        return None

    if type(width) in _INT_TYPES and width > MAX_STR_SIZE and width > len(value):
        return ShapeLargeConstantValue(size=width, shape=type_shape)

    return None


def getLargeConstantShapeForExpandtabs(value, tabsize, type_shape):
    if type(tabsize) not in _INT_TYPES or tabsize <= 1:
        return None

    tab_count = value.count(b"\t" if type(value) is bytes else "\t")
    if tab_count == 0:
        return None

    max_size = len(value) + tab_count * (tabsize - 1)
    if max_size > MAX_STR_SIZE:
        return ShapeLargeConstantValueRange(
            min_size=len(value),
            max_size=max_size,
            shape=type_shape,
        )

    return None


def getLargeConstantShapeForReplace(value, old, new, count, type_shape):
    if (
        not _isSameStrOrBytesOperand(value, old)
        or not _isSameStrOrBytesOperand(value, new)
        or (count is not None and (type(count) not in _INT_TYPES or count == 0))
    ):
        return None

    growth = len(new) - len(old)
    if growth <= 0:
        return None

    if old:
        if type(old) is type(value):
            replacements = value.count(old)
            is_exact = True
        else:
            replacements = len(value) // len(old)
            is_exact = False
    else:
        replacements = len(value) + 1
        is_exact = True

    if count is not None and 0 < count < replacements:
        replacements = count

    if replacements == 0:
        return None

    max_size = len(value) + replacements * growth
    if max_size <= MAX_STR_SIZE:
        return None

    if is_exact:
        return ShapeLargeConstantValue(size=max_size, shape=type_shape)

    return ShapeLargeConstantValueRange(
        min_size=len(value),
        max_size=max_size,
        shape=type_shape,
    )


def getLargeConstantShapeForJoin(value, iterable, type_shape):
    if type(iterable) not in (
        tuple,
        list,
        set,
        frozenset,
        dict,
        frozendict,
        str,
        bytes,
        unicode,
    ):
        return None

    item_count = len(iterable)
    if item_count <= 1:
        return None

    total_size = (item_count - 1) * len(value)

    for item in iterable:
        if not _isSameStrOrBytesOperand(value, item):
            return None

        total_size += len(item)

    if total_size > MAX_STR_SIZE:
        return ShapeLargeConstantValue(size=total_size, shape=type_shape)

    return None


def getLargeConstantShapeForTranslate(value, table, type_shape):
    if str is bytes or type(value) is not str:
        return None

    if type(table) in (dict, frozendict):
        replacements = table.values()
    elif type(table) in (list, tuple):
        replacements = table
    else:
        return None

    max_len = 1
    for replacement in replacements:
        if type(replacement) is str and len(replacement) > max_len:
            max_len = len(replacement)

    max_size = len(value) * max_len
    if max_len > 1 and max_size > MAX_STR_SIZE:
        return ShapeLargeConstantValueRange(
            min_size=0,
            max_size=max_size,
            shape=type_shape,
        )

    return None


_string_formatter = string.Formatter()
_str_format_spec_re = re.compile(
    r"\A((?:.?[<>=^])?[+\- ]?z?#?0?)(\d*)([_,]?)(?:\.(\d+))?([_,]?[a-zA-Z%]?)\Z",
    re.DOTALL,
)


def _resolveFormatFieldName(field_name, auto_arg_index):
    first_sep = len(field_name)
    for sep in (".", "["):
        pos = field_name.find(sep)
        if pos != -1 and pos < first_sep:
            first_sep = pos

    head = field_name[:first_sep]
    if head == "":
        if python_version < 0x270 or auto_arg_index[0] is False:
            raise ValueError("cannot switch from manual to automatic field numbering")

        field_name = "%d%s" % (auto_arg_index[0], field_name)
        auto_arg_index[0] += 1
    elif head.isdigit():
        if auto_arg_index[0]:
            raise ValueError("cannot switch from automatic to manual field numbering")

        auto_arg_index[0] = False

    return field_name


def _estimateFormatFieldSize(value, format_spec):
    match = _str_format_spec_re.match(format_spec)
    if match is None:
        return None

    prefix, width_str, grouping, precision_str, suffix = match.groups()
    width = int(width_str) if width_str else 0
    precision = int(precision_str) if precision_str is not None else None
    has_large_precision = (
        precision is not None
        and precision > MAX_STR_SIZE
        and type(value) not in (str, unicode)
    )

    if width <= MAX_STR_SIZE and not has_large_precision:
        formatted = format(value, format_spec)
        return len(formatted), len(formatted), formatted

    probe_len = len(
        format(
            value,
            prefix
            + ("1" if width > MAX_STR_SIZE else width_str)
            + grouping
            + (
                ""
                if precision_str is None
                else (".1" if has_large_precision else "." + precision_str)
            )
            + suffix,
        )
    )
    max_width = width + 1 if grouping or suffix == "n" else width

    if has_large_precision:
        # Complex formats both real and imaginary parts, and grouping can add separators.
        return (
            max(width, 1),
            max(
                max_width,
                probe_len
                + (precision * 3 if type(value) is complex else precision * 2),
            ),
            None,
        )

    return max(width, probe_len), max(max_width, probe_len), None


def _resolveFormatSpec(format_spec, context, depth):
    if not format_spec:
        return "", 0

    spec_result = _estimateFormatSize(
        format_string=format_spec,
        context=context,
        depth=depth + 1,
    )
    if spec_result is None:
        return None

    _spec_min, spec_max, resolved_spec = spec_result
    if resolved_spec is None or spec_max > MAX_STR_SIZE:
        return None, spec_max

    return resolved_spec, 0


def _estimateFormatField(field_name, format_spec, conversion, context, depth):
    args, kwargs, auto_arg_index = context
    value, _ = _string_formatter.get_field(
        _resolveFormatFieldName(field_name, auto_arg_index), args, kwargs
    )
    value = _string_formatter.convert_field(value, conversion)

    spec_info = _resolveFormatSpec(format_spec, context, depth)
    if spec_info is None:
        raise ValueError("Invalid format specifier")

    resolved_spec, large_spec_size = spec_info
    if resolved_spec is None:
        return 0, large_spec_size, None

    field_result = _estimateFormatFieldSize(value, resolved_spec)
    if field_result is None:
        raise ValueError("Invalid format specifier")

    return field_result


def _estimateFormatSize(format_string, context, depth):
    min_size = 0
    max_size = 0
    parts = [] if depth > 0 else None

    try:
        for (
            literal_text,
            field_name,
            format_spec,
            conversion,
        ) in _string_formatter.parse(format_string):
            if literal_text:
                min_size += len(literal_text)
                max_size += len(literal_text)

                if parts is not None:
                    parts.append(literal_text)

            if field_name is None:
                continue

            if depth >= 2:
                raise ValueError("Max string recursion exceeded")

            field_min, field_max, formatted = _estimateFormatField(
                field_name, format_spec, conversion, context, depth
            )
            min_size += field_min
            max_size += field_max

            if parts is not None:
                if formatted is None or max_size > MAX_STR_SIZE:
                    parts = None
                else:
                    parts.append(formatted)
    except Exception:  # pylint: disable=broad-except
        return (0, max_size, None) if max_size > MAX_STR_SIZE else None

    return min_size, max_size, ("".join(parts) if parts is not None else None)


def getLargeConstantShapeForFormat(format_string, args, kwargs, type_shape):
    if type(format_string) is not str:
        return None

    for key in kwargs:
        if type(key) is not str and not (str is bytes and type(key) is unicode):
            return None

    result = _estimateFormatSize(
        format_string=format_string,
        context=(args, kwargs, [0]),
        depth=0,
    )
    if result is None:
        return None

    min_size, max_size, _ = result
    if max_size <= MAX_STR_SIZE:
        return None

    if min_size == max_size:
        return ShapeLargeConstantValue(size=max_size, shape=type_shape)

    return ShapeLargeConstantValueRange(
        min_size=min_size,
        max_size=max_size,
        shape=type_shape,
    )


def makeConstantReplacementNode(constant, node, user_provided):
    from .ConstantRefNodes import makeConstantRefNode

    return makeConstantRefNode(
        constant=constant, source_ref=node.source_ref, user_provided=user_provided
    )


def makeRaiseExceptionReplacementExpression(
    expression, exception_type, exception_value, no_warning=False
):
    from .ExceptionNodes import (
        ExpressionRaiseException,
        makeBuiltinMakeExceptionNode,
    )

    source_ref = expression.source_ref

    assert type(exception_type) is str

    if not no_warning and Options.shallWarnImplicitRaises():
        unusual_logger.warning(
            '%s: Will always raise exception: "%s(%s)"'
            % (
                source_ref.getAsString(),
                exception_type,
                exception_value,
            )
        )

    if type(exception_value) is not tuple:
        exception_value = (exception_value,)

    args = tuple(
        makeConstantReplacementNode(
            constant=element, node=expression, user_provided=False
        )
        for element in exception_value
    )

    result = ExpressionRaiseException(
        exception_type=makeBuiltinMakeExceptionNode(
            exception_name=exception_type,
            args=args,
            for_raise=False,
            source_ref=source_ref,
        ),
        source_ref=source_ref,
    )

    return result


def makeRaiseExceptionReplacementStatement(
    statement, exception_type, exception_value, no_warning=False
):
    from .ExceptionNodes import (
        StatementRaiseException,
        makeBuiltinMakeExceptionNode,
    )

    source_ref = statement.getSourceReference()

    assert type(exception_type) is str

    if not no_warning and Options.shallWarnImplicitRaises():
        unusual_logger.warning(
            '%s: Will always raise exception: "%s(%s)"'
            % (
                source_ref.getAsString(),
                exception_type,
                exception_value,
            )
        )

    result = StatementRaiseException(
        exception_type=makeBuiltinMakeExceptionNode(
            exception_name=exception_type,
            args=(
                makeConstantReplacementNode(
                    constant=exception_value, node=statement, user_provided=False
                ),
            ),
            for_raise=False,
            source_ref=source_ref,
        ),
        exception_value=None,
        exception_cause=None,
        exception_trace=None,
        source_ref=source_ref,
    )

    return result


def makeRaiseExceptionReplacementExpressionFromInstance(expression, exception):
    assert isinstance(exception, Exception)
    assert not isinstance(exception, MemoryError)

    return makeRaiseExceptionReplacementExpression(
        expression=expression,
        exception_type=exception.__class__.__name__,
        exception_value=exception.args,
    )


def makeRaiseExceptionStatementFromInstance(exception, source_ref):
    assert isinstance(exception, Exception)

    from .ConstantRefNodes import makeConstantRefNode
    from .ExceptionNodes import (
        StatementRaiseException,
        makeBuiltinMakeExceptionNode,
    )

    args_value = tuple(
        makeConstantRefNode(constant=arg, source_ref=source_ref, user_provided=False)
        for arg in exception.args
    )

    return StatementRaiseException(
        exception_type=makeBuiltinMakeExceptionNode(
            exception_name=exception.__class__.__name__,
            args=args_value,
            for_raise=False,
            source_ref=source_ref,
        ),
        exception_value=None,
        exception_cause=None,
        exception_trace=None,
        source_ref=source_ref,
    )


def makeRaiseExceptionExpressionFromTemplate(
    exception_type, template, template_args, source_ref
):
    from .ConstantRefNodes import makeConstantRefNode
    from .ContainerMakingNodes import makeExpressionMakeTupleOrConstant
    from .ExceptionNodes import (
        ExpressionRaiseException,
        makeBuiltinMakeExceptionNode,
    )
    from .OperatorNodes import makeBinaryOperationNode

    if type(template_args) is tuple:
        assert template.replace("%%", "").count("%") == len(template_args), template

        template_args = makeExpressionMakeTupleOrConstant(
            elements=template_args, user_provided=False, source_ref=source_ref
        )
    else:
        assert template.replace("%%", "").count("%") == 1, template

    return ExpressionRaiseException(
        exception_type=makeBuiltinMakeExceptionNode(
            exception_name=exception_type,
            args=(
                makeBinaryOperationNode(
                    operator="Mod",
                    left=makeConstantRefNode(
                        constant=template, source_ref=source_ref, user_provided=True
                    ),
                    right=template_args,
                    source_ref=source_ref,
                ),
            ),
            for_raise=False,
            source_ref=source_ref,
        ),
        source_ref=source_ref,
    )


def makeRaiseTypeErrorExceptionReplacementFromTemplateAndValue(
    template, operation, original_node, value_node
):
    shape = value_node.getTypeShape()

    type_name = shape.getTypeName()

    arg_count = template.count("%s")
    assert template.count("%") == arg_count, template

    if arg_count == 0:
        assert states.is_full_compat and python_version < 0x300, template

        result = makeRaiseExceptionReplacementExpressionFromInstance(
            expression=original_node,
            exception=TypeError(template),
        )

        result = wrapExpressionWithNodeSideEffects(new_node=result, old_node=value_node)
    else:
        assert arg_count == 1, template

        if type_name is not None:
            result = makeRaiseExceptionReplacementExpressionFromInstance(
                expression=original_node,
                exception=TypeError(template % type_name),
            )

            result = wrapExpressionWithNodeSideEffects(
                new_node=result, old_node=value_node
            )
        else:
            from .AttributeNodes import makeExpressionAttributeLookup
            from .TypeNodes import ExpressionBuiltinType1

            source_ref = original_node.getSourceReference()

            result = makeRaiseExceptionExpressionFromTemplate(
                exception_type="TypeError",
                template=template,
                template_args=makeExpressionAttributeLookup(
                    expression=ExpressionBuiltinType1(
                        value=value_node, source_ref=source_ref
                    ),
                    attribute_name="__name__",
                    source_ref=source_ref,
                ),
                source_ref=source_ref,
            )

    return (
        result,
        "new_raise",
        "Raising for use of '%s' on %s '%s'."
        % (
            operation,
            "type" if type_name is not None else "shape",
            type_name if type_name is not None else shape.__name__,
        ),
    )


def makeCompileTimeConstantReplacementNode(value, node, user_provided):
    if isConstant(value):
        return makeConstantReplacementNode(
            constant=value, node=node, user_provided=user_provided
        )
    elif type(value) is type:
        if value.__name__ in builtin_names:
            from .BuiltinRefNodes import makeExpressionBuiltinRef

            return makeExpressionBuiltinRef(
                builtin_name=value.__name__,
                locals_scope=None,
                source_ref=node.getSourceReference(),
                module_name=None,
            )
        else:
            return node
    elif GenericAlias is not None and isinstance(value, GenericAlias):
        from .BuiltinTypeNodes import ExpressionConstantGenericAlias

        return ExpressionConstantGenericAlias(
            generic_alias=value,
            source_ref=node.getSourceReference(),
        )
    elif UnionType is not None and isinstance(value, UnionType):
        from .BuiltinTypeNodes import ExpressionConstantUnionType

        return ExpressionConstantUnionType(
            union_type=value,
            source_ref=node.getSourceReference(),
        )
    else:
        return node


def getComputationResult(node, computation, description, user_provided):
    """Execute 'computation' and return a constant or static raise replacement tuple."""
    # pylint: disable=broad-except
    try:
        result = computation()
    except MemoryError:
        # Host memory limits must not bake a static MemoryError into compiled code.
        return node, None, None
    except Exception as e:
        new_node = makeRaiseExceptionReplacementExpressionFromInstance(
            expression=node, exception=e
        )

        change_tags = "new_raise"
        change_desc = description + " Predicted to raise an exception."
    else:
        new_node = makeCompileTimeConstantReplacementNode(
            value=result, node=node, user_provided=user_provided
        )

        if states.is_debug:
            assert new_node is not node, (node, result)

        if new_node is not node:
            change_tags = "new_constant"
            change_desc = description + " Predicted constant result."
        else:
            change_tags = None
            change_desc = None

    return new_node, change_tags, change_desc


def makeStatementExpressionOnlyReplacementNode(expression, node):
    from .StatementNodes import StatementExpressionOnly

    return StatementExpressionOnly(
        expression=expression, source_ref=node.getSourceReference()
    )


def mergeStatements(statements):
    """Flatten nested statement sequences without unwrapping frame sequences."""
    merged_statements = []

    for statement in statements:
        if type(statement) in (tuple, list):
            merged_statements += mergeStatements(statement)
        elif statement.isStatementsSequenceButNotFrame():
            merged_statements.extend(statement.subnode_statements)
        else:
            merged_statements.append(statement)

    return tuple(merged_statements)


def mergeStatementsWithNone(statements):
    """Flatten nested statement sequences, dropping 'None' entries without unwrapping frames."""
    merged_statements = []

    for statement in statements:
        if statement is None:
            pass
        elif type(statement) in (tuple, list):
            merged_statements += mergeStatementsWithNone(statement)
        elif statement.isStatementsSequenceButNotFrame():
            merged_statements.extend(statement.subnode_statements)
        else:
            merged_statements.append(statement)

    return tuple(merged_statements)


def makeStatementsSequenceReplacementNode(statements, node):
    from .StatementNodes import StatementsSequence

    return StatementsSequence(
        statements=mergeStatements(statements), source_ref=node.getSourceReference()
    )


def wrapExpressionWithSideEffects(side_effects, old_node, new_node):
    from .SideEffectNodes import ExpressionSideEffects

    if side_effects:
        try:
            side_effects = sum(
                (
                    side_effect.extractSideEffects()
                    for side_effect in side_effects
                    if side_effect.mayHaveSideEffects()
                ),
                (),
            )
        except AttributeError:
            my_print("Problem with side effects:", side_effects)
            raise

        if side_effects:
            if new_node.isExpressionSideEffects():
                side_effects += new_node.subnode_side_effects
                new_node = new_node.subnode_expression

            new_node = ExpressionSideEffects(
                expression=new_node,
                side_effects=side_effects,
                source_ref=old_node.getSourceReference(),
            )

    return new_node


def wrapExpressionWithNodeSideEffects(new_node, old_node):
    return wrapExpressionWithSideEffects(
        side_effects=old_node.extractSideEffects(), old_node=old_node, new_node=new_node
    )


def wrapStatementWithSideEffects(new_node, old_node, allow_none=False):
    assert new_node is not None or allow_none

    side_effects = old_node.extractSideEffects()

    if side_effects:
        from .StatementNodes import StatementExpressionOnly

        side_effects = tuple(
            StatementExpressionOnly(
                expression=side_effect, source_ref=side_effect.getSourceReference()
            )
            for side_effect in side_effects
        )

        if new_node is not None:
            new_node = makeStatementsSequenceReplacementNode(
                statements=side_effects + (new_node,), node=old_node
            )
        else:
            new_node = makeStatementsSequenceReplacementNode(
                statements=side_effects, node=old_node
            )

    return new_node


def makeStatementOnlyNodesFromExpressions(expressions):
    from .StatementNodes import StatementExpressionOnly, StatementsSequence

    statements = tuple(
        StatementExpressionOnly(
            expression=expression, source_ref=expression.getSourceReference()
        )
        for expression in expressions
    )

    if not statements:
        return None
    elif len(statements) == 1:
        return statements[0]
    else:
        return StatementsSequence(
            statements=statements, source_ref=statements[0].getSourceReference()
        )


def makeVariableRefNode(variable, source_ref):
    if variable.isTempVariable():
        from .VariableRefNodes import ExpressionTempVariableRef

        return ExpressionTempVariableRef(variable=variable, source_ref=source_ref)
    else:
        from .VariableRefNodes import ExpressionVariableRef

        return ExpressionVariableRef(variable=variable, source_ref=source_ref)


def makeExpressionBuiltinLocals(locals_scope, source_ref):
    if locals_scope.isModuleScope():
        from .GlobalsLocalsNodes import ExpressionBuiltinGlobals

        return ExpressionBuiltinGlobals(source_ref=source_ref)
    else:
        from .GlobalsLocalsNodes import (
            ExpressionBuiltinLocalsCopy,
            ExpressionBuiltinLocalsRef,
            ExpressionBuiltinLocalsUpdated,
        )

        if locals_scope.isClassScope():
            return ExpressionBuiltinLocalsRef(
                locals_scope=locals_scope, source_ref=source_ref
            )
        elif python_version >= 0x3D0:
            assert locals_scope.isFunctionScope(), locals_scope

            # Python 3.13 made "locals()" return a fresh snapshot in optimized
            # scopes rather than a dictionary that is updated and reused, see
            # PEP 667.
            return ExpressionBuiltinLocalsCopy(
                locals_scope=locals_scope, source_ref=source_ref
            )
        elif python_version >= 0x300 or locals_scope.isUnoptimizedFunctionScope():
            assert locals_scope.isFunctionScope(), locals_scope

            return ExpressionBuiltinLocalsUpdated(
                locals_scope=locals_scope, source_ref=source_ref
            )
        else:
            return ExpressionBuiltinLocalsCopy(
                locals_scope=locals_scope, source_ref=source_ref
            )


def makeRaiseImportErrorReplacementExpression(expression, module_name):
    return makeRaiseExceptionReplacementExpression(
        expression=expression,
        exception_type=(
            "ModuleNotFoundError" if python_version >= 0x360 else "ImportError"
        ),
        exception_value=module_name.asString(),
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
