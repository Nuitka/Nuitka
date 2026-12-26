#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Helper functions for parsing the AST nodes and building the Nuitka node tree."""

import __future__

import ast

from nuitka.Constants import createConstantDict
from nuitka.Errors import CodeTooComplexCode
from nuitka.nodes.CallNodes import makeExpressionCall
from nuitka.nodes.CodeObjectSpecs import CodeObjectSpecModule
from nuitka.nodes.ConstantRefNodes import makeConstantRefNode
from nuitka.nodes.ContainerMakingNodes import makeExpressionMakeTupleOrConstant
from nuitka.nodes.DictionaryNodes import makeExpressionMakeDict
from nuitka.nodes.FrameNodes import (
    StatementsFrameAsyncgen,
    StatementsFrameClass,
    StatementsFrameCoroutine,
    StatementsFrameFunction,
    StatementsFrameGenerator,
    StatementsFrameModule,
)
from nuitka.nodes.KeyValuePairNodes import (
    makeKeyValuePairExpressionsFromKwArgs,
)
from nuitka.nodes.NodeBases import NodeBase
from nuitka.nodes.NodeMakingHelpers import (
    mergeStatements,
    mergeStatementsWithNone,
)
from nuitka.nodes.StatementNodes import StatementsSequence
from nuitka.plugins.Hooks import decideDocStrings, decideNeedsFrameLocalsProxy
from nuitka.PythonVersions import python_version
from nuitka.States import states
from nuitka.Tracing import optimization_logger, printLine

from .SyntaxErrors import checkDebugNameAssignment


def dump(node):
    printLine(ast.dump(node))


def getKind(node):
    return node.__class__.__name__.rsplit(".", 1)[-1]


def getClassBodyForDeferredScope(provider, require_annotation_scope):
    """Return the enclosing class body that provides names to a deferred scope.

    Notes:
        Annotation scopes (type aliases, type variables, and deferred
        annotations) resolve names in the enclosing class namespace first,
        unlike normal nested functions, comprehensions, and generators.

    Args:
        provider: Variable provider to start walking upward from.
        require_annotation_scope: Require traversing an annotation scope before
            matching the class body ('True' during closure resolution, 'False'
            before constructing the annotation scope).
    """
    current = provider
    seen_annotation_scope = not require_annotation_scope

    while not current.isCompiledPythonModule():
        if current.isExpressionClassBodyBase():
            return current if seen_annotation_scope else None

        if current.isExpressionFunctionBody():
            if (
                current.hasFlag("type_alias")
                or current.hasFlag("typevar")
                or current.hasFlag("annotate")
            ):
                seen_annotation_scope = True
            else:
                return None
        elif current.isExpressionOutlineFunction():
            if current.hasFlag("contraction"):
                # Comprehensions inside an annotation scope within a class are
                # separate scopes in CPython and do not see the class dict.
                return None
        else:
            # Generator expressions, coroutines, and async generators do not
            # see the enclosing class namespace in CPython.
            return None

        current = current.getParentVariableProvider()

    return None


def extractDocFromBody(node, module):
    body = node.body
    doc = None

    # Work around "ast.get_docstring" breakage.
    if body and getKind(body[0]) == "Expr":
        if getKind(body[0].value) == "Str":  # python3.7 or earlier
            doc = body[0].value.s
            body = body[1:]
        elif getKind(body[0].value) == "Constant":  # python3.8
            # Only strings should be used, but all other constants can immediately be ignored,
            # it seems that e.g. Ellipsis is common.
            if type(body[0].value.value) is str:
                doc = body[0].value.value
            body = body[1:]

        if decideDocStrings(module) is False:
            doc = None

    if doc is not None and python_version >= 0x3D0:
        if "\n" not in doc:
            doc = doc.expandtabs().lstrip(" ")
        else:
            # Apply the host CPython compiler's doc string indentation handling,
            # which we can only access this way.
            doc = compile(
                ast.Module(body=[node.body[0]], type_ignores=[]),
                "<docstring>",
                "exec",
                dont_inherit=True,
                optimize=0,
            ).co_consts[0]

    return body, doc


def parseSourceCodeToAst(source_code, module_name, filename, line_offset):
    # Workaround: ast.parse cannot cope with some situations where a file is not
    # terminated by a new line.
    if not source_code.endswith("\n"):
        source_code = source_code + "\n"

    try:
        body = ast.parse(source_code, filename)
    except RuntimeError as e:
        if "maximum recursion depth" in e.args[0]:
            raise CodeTooComplexCode(module_name, filename)

        raise

    assert getKind(body) == "Module"

    if line_offset > 0:
        ast.increment_lineno(body, line_offset)

    return body


def detectFunctionBodyKind(nodes, start_value=None):
    # pylint: disable=too-many-branches,too-many-statements

    indications = set()
    if start_value is not None:
        indications.add(start_value)

    flags = set()

    def _checkComprehensionGenerators(generators, flags_only):
        if python_version < 0x3B0:
            _check(generators[0].iter, flags_only)
            _check(generators[0].target, True)
            for if_child in generators[0].ifs:
                _check(if_child, True)
            for child in generators[1:]:
                _check(child, True)
        else:
            for child in generators:
                _check(child, flags_only)

    def _check(node, flags_only):
        node_class = node.__class__

        if not flags_only:
            if node_class is ast.Yield or (
                python_version >= 0x300 and node_class is ast.YieldFrom
            ):
                indications.add("Generator")
            elif python_version >= 0x350 and node_class in (ast.Await, ast.AsyncWith):
                indications.add("Coroutine")

        # Recurse to children, but do not cross scope boundary doing so.
        if node_class is ast.ClassDef:
            for name, field in ast.iter_fields(node):
                if name in ("name", "body"):
                    pass
                elif name in ("bases", "decorator_list", "keywords", "type_params"):
                    for child in field:
                        _check(child, flags_only)
                elif name in ("starargs", "kwargs"):  # spell-checker: ignore starargs
                    if field is not None:
                        _check(field, flags_only)
                else:
                    assert False, (name, field, ast.dump(node))
        elif node_class in (ast.FunctionDef, ast.Lambda) or (
            python_version >= 0x350 and node_class is ast.AsyncFunctionDef
        ):
            for name, field in ast.iter_fields(node):
                if name in ("name", "body"):
                    pass
                elif name in ("bases", "decorator_list", "type_params"):
                    for child in field:
                        _check(child, flags_only)
                elif name == "args":
                    for child in field.defaults:
                        _check(child, flags_only)

                    if python_version >= 0x300:
                        for child in node.args.kw_defaults:
                            if child is not None:
                                _check(child, flags_only)

                        for child in node.args.args:
                            if child.annotation is not None:
                                _check(child.annotation, flags_only)

                elif name == "returns":
                    if field is not None:
                        _check(field, flags_only)
                elif name == "type_comment":
                    # Python3.8: We don't have structure here.
                    assert field is None or type(field) is str
                else:
                    assert False, (name, field, ast.dump(node))
        elif node_class is ast.GeneratorExp:
            # Only the first iterable is evaluated in the enclosing scope;
            # the generator body has its own scope.
            _check(node.generators[0].iter, flags_only)
        elif node_class is ast.ListComp and python_version >= 0x300:
            for name, field in ast.iter_fields(node):
                if name in ("name", "body", "comparators"):
                    pass
                elif name == "generators":
                    _checkComprehensionGenerators(field, flags_only)
                elif name in ("body", "elt"):
                    _check(field, flags_only or python_version < 0x3B0)
                else:
                    assert False, (name, field, ast.dump(node))
        elif python_version >= 0x270 and node_class is ast.SetComp:
            for name, field in ast.iter_fields(node):
                if name in ("name", "body", "comparators"):
                    pass
                elif name == "elt":
                    _check(field, flags_only or python_version < 0x3B0)
                elif name == "generators":
                    _checkComprehensionGenerators(field, flags_only)
                else:
                    assert False, (name, field, ast.dump(node))
        elif python_version >= 0x270 and node_class is ast.DictComp:
            for name, field in ast.iter_fields(node):
                if name in ("name", "body", "comparators"):
                    pass
                elif name in ("key", "value"):
                    if field is not None:
                        _check(field, flags_only or python_version < 0x3B0)
                elif name == "generators":
                    _checkComprehensionGenerators(field, flags_only)
                else:
                    assert False, (name, field, ast.dump(node))
        elif node_class is ast.comprehension:
            for name, field in ast.iter_fields(node):
                if name == "name":
                    pass
                elif name == "target":
                    _check(field, flags_only)
                elif name == "iter":
                    # Top level generator expression's first iterator is evaluated
                    # in the enclosing scope, not inside the generator expression.
                    if node is not nodes[0]:
                        _check(field, flags_only)
                elif name == "ifs":
                    for child in field:
                        _check(child, flags_only)
                elif name == "is_async":
                    if field and not flags_only:
                        indications.add("Coroutine")
                else:
                    assert False, (name, field, ast.dump(node))
        elif node_class is ast.Name:
            if python_version >= 0x300 and node.id == "super":
                flags.add("has_super")
        elif python_version < 0x300 and node_class is ast.Exec:
            flags.add("has_exec")

            if node.globals is None:
                flags.add("has_unqualified_exec")

            for child in ast.iter_child_nodes(node):
                _check(child, flags_only)
        elif python_version < 0x300 and node_class is ast.ImportFrom:
            for import_desc in node.names:
                if import_desc.name[0] == "*":
                    flags.add("has_exec")
            for child in ast.iter_child_nodes(node):
                _check(child, flags_only)
        else:
            for child in ast.iter_child_nodes(node):
                _check(child, flags_only)

    for node in nodes:
        _check(node, False)

    if indications:
        if "Coroutine" in indications and "Generator" in indications:
            function_kind = "Asyncgen"
        else:
            assert len(indications) == 1, indications
            function_kind = indications.pop()
    else:
        function_kind = "Function"

    return function_kind, flags


build_nodes_args3 = None
build_nodes_args2 = None
build_nodes_args1 = None


def setBuildingDispatchers(path_args3, path_args2, path_args1):
    # Break cyclic dependency at initialization time, pylint: disable=global-statement
    global build_nodes_args3, build_nodes_args2, build_nodes_args1

    build_nodes_args3 = path_args3
    build_nodes_args2 = path_args2
    build_nodes_args1 = path_args1


def buildNode(provider, node, source_ref, allow_none=False):
    # pylint: disable=too-many-branches

    if node is None and allow_none:
        return None

    try:
        kind = getKind(node)

        if hasattr(node, "lineno"):
            source_ref = source_ref.atLineNumber(node.lineno)

        if kind in (
            "FunctionDef",
            "AsyncFunctionDef",
            "ClassDef",
            "TypeVar",
            "ParamSpec",
            "TypeVarTuple",
        ):
            checkDebugNameAssignment(name=node.name, source_ref=source_ref)

        if kind in build_nodes_args3:
            result = build_nodes_args3[kind](
                provider=provider, node=node, source_ref=source_ref
            )
        elif kind in build_nodes_args2:
            result = build_nodes_args2[kind](node=node, source_ref=source_ref)
        elif kind in build_nodes_args1:
            result = build_nodes_args1[kind](source_ref=source_ref)
        elif kind == "Pass":
            result = None
        else:
            assert False, ast.dump(node)

        if result is None and allow_none:
            return None

        assert isinstance(result, NodeBase), result

        return result
    except SyntaxError:
        raise
    except RuntimeError:
        # Very likely the stack overflow, which we will turn into too complex
        # code exception, don't warn about it with a code dump then.
        raise
    except KeyboardInterrupt:
        # User interrupting is not a problem with the source, but tell where
        # we got interrupted.
        optimization_logger.info("Interrupted at '%s'." % source_ref)
        raise
    except SystemExit:
        optimization_logger.warning("Problem at '%s'." % source_ref.getAsString())
        raise
    except Exception:
        optimization_logger.warning(
            "Problem at '%s' with %s." % (source_ref.getAsString(), ast.dump(node))
        )
        raise


def buildNodeList(provider, nodes, source_ref, allow_none=False):
    if nodes is not None:
        result = []

        for node in nodes:
            if hasattr(node, "lineno"):
                node_source_ref = source_ref.atLineNumber(node.lineno)
            else:
                node_source_ref = source_ref

            entry = buildNode(provider, node, node_source_ref, allow_none)

            if entry is not None:
                result.append(entry)

        return result
    else:
        return []


def buildNodeTuple(provider, nodes, source_ref, allow_none=False):
    if nodes is not None:
        result = []

        for node in nodes:
            if hasattr(node, "lineno"):
                node_source_ref = source_ref.atLineNumber(node.lineno)
            else:
                node_source_ref = source_ref

            entry = buildNode(provider, node, node_source_ref, allow_none)

            if entry is not None:
                result.append(entry)

        return tuple(result)
    else:
        return ()


_host_node = None


def buildAnnotationNode(provider, node, source_ref):
    if (
        python_version >= 0x370
        and provider.getParentModule().getFutureSpec().isFutureAnnotations()
    ):
        # pylint: disable=global-statement
        global _host_node

        if _host_node is None:
            _host_node = ast.parse("x:1")

        _host_node.body[0].annotation = node

        r = compile(
            _host_node,
            "<annotations>",
            "exec",
            __future__.CO_FUTURE_ANNOTATIONS,
            dont_inherit=True,
        )

        # In Python 3.7/3.8 there is no accessible "ast.unparse", so compile
        # with CO_FUTURE_ANNOTATIONS and exec to extract the stringified
        # annotation, pylint: disable=exec-used
        m = {}
        exec(r, m)

        value = m["__annotations__"]["x"]

        if states.is_debug and python_version >= 0x390:
            # TODO: In Python3.9+, we should only use ast.unparse
            assert value == ast.unparse(node)

        return makeConstantRefNode(constant=value, source_ref=source_ref)

    return buildNode(provider, node, source_ref)


def makeModuleFrame(module, statements, source_ref):
    assert module.isCompiledPythonModule()
    assert source_ref.getLineNumber() == 1

    return StatementsFrameModule(
        statements=tuple(statements),
        code_object=CodeObjectSpecModule(
            module_name=module.getFullName(),
            co_filename=module.getRunTimeFilename(),
            future_spec=module.getFutureSpec(),
        ),
        owner_code_name=module.getCodeName(),
        source_ref=source_ref,
    )


def collectConditionalAnnotationIndices(statements):
    """Collect indices for annotations inside conditional blocks.

    This mirrors the CPython implementation of PEP 649, where annotations
    that are only conditionally executed register an index in a set, and
    the annotation function only includes such annotations if the index
    was registered when the statement executed.
    """
    result = {}
    next_index = [0]

    def visitStatements(statements, in_conditional):
        for statement in statements:
            kind = getKind(statement)

            if kind == "AnnAssign":
                if in_conditional and getKind(statement.target) == "Name":
                    result[statement] = next_index[0]
                    next_index[0] += 1
            elif kind in ("If", "For", "AsyncFor", "While"):
                visitStatements(statement.body, True)
                visitStatements(statement.orelse, True)
            elif kind in ("With", "AsyncWith"):
                visitStatements(statement.body, True)
            elif kind in ("Try", "TryStar"):
                visitStatements(statement.body, True)

                for handler in statement.handlers:
                    visitStatements(handler.body, True)

                visitStatements(statement.orelse, True)
                visitStatements(statement.finalbody, True)
            elif kind == "Match":
                for case in statement.cases:
                    visitStatements(case.body, True)

            # Nested functions and classes have their own annotation scopes,
            # so they are deliberately not descended into here.

    visitStatements(statements, False)

    return result


def buildStatementsNode(provider, nodes, source_ref):
    if nodes is None:
        return None

    statements = buildNodeList(provider, nodes, source_ref, allow_none=True)
    statements = mergeStatements(statements)

    if not statements:
        return None
    else:
        return StatementsSequence(statements=statements, source_ref=source_ref)


def buildFrameNode(provider, nodes, code_object, source_ref):
    if nodes is None:
        return None

    statements = buildNodeList(provider, nodes, source_ref, allow_none=True)
    statements = mergeStatements(statements)

    if not statements:
        return None

    if provider.isExpressionOutlineFunction():
        provider = provider.getParentVariableProvider()

    needs_frame_locals_proxy = decideNeedsFrameLocalsProxy(
        module_name=provider.getParentModule().getFullName(),
        code_qualname=code_object.getCodeObjectQualname(),
    )

    if provider.isExpressionFunctionBody():
        result = StatementsFrameFunction(
            statements=statements,
            code_object=code_object,
            owner_code_name=provider.getCodeName(),
            needs_frame_locals=needs_frame_locals_proxy,
            source_ref=source_ref,
        )
    elif provider.isExpressionClassBodyBase():
        result = StatementsFrameClass(
            statements=statements,
            code_object=code_object,
            owner_code_name=provider.getCodeName(),
            locals_scope=provider.getLocalsScope(),
            needs_frame_locals=False,
            source_ref=source_ref,
        )
    elif provider.isExpressionGeneratorObjectBody():
        result = StatementsFrameGenerator(
            statements=statements,
            code_object=code_object,
            owner_code_name=provider.getCodeName(),
            needs_frame_locals=needs_frame_locals_proxy,
            source_ref=source_ref,
        )
    elif provider.isExpressionCoroutineObjectBody():
        result = StatementsFrameCoroutine(
            statements=statements,
            code_object=code_object,
            owner_code_name=provider.getCodeName(),
            needs_frame_locals=needs_frame_locals_proxy,
            source_ref=source_ref,
        )
    elif provider.isExpressionAsyncgenObjectBody():
        result = StatementsFrameAsyncgen(
            statements=statements,
            code_object=code_object,
            owner_code_name=provider.getCodeName(),
            needs_frame_locals=needs_frame_locals_proxy,
            source_ref=source_ref,
        )
    else:
        assert False, provider

    return result


def makeStatementsSequenceOrStatement(statements, source_ref):
    """Make a statement sequence, but only if more than one statement."""

    if len(statements) > 1:
        return StatementsSequence(
            statements=mergeStatements(statements), source_ref=source_ref
        )
    else:
        return statements[0]


def makeStatementsSequence(statements, source_ref):
    if statements:
        return StatementsSequence(
            statements=mergeStatements(statements),
            source_ref=source_ref,
        )
    else:
        return None


def makeStatementsSequenceWithNone(statements, source_ref):
    statements = mergeStatementsWithNone(statements)

    if statements:
        return StatementsSequence(
            statements=statements,
            source_ref=source_ref,
        )
    else:
        return None


def makeStatementsSequenceFromStatement(statement):
    if statement is not None:
        return StatementsSequence(
            statements=mergeStatementsWithNone((statement,)),
            source_ref=statement.getSourceReference(),
        )
    else:
        return None


def makeStatementsSequenceFromStatements(*statements):
    assert statements
    assert None not in statements

    statements = mergeStatementsWithNone(statements)

    return StatementsSequence(
        statements=statements, source_ref=statements[0].getSourceReference()
    )


def makeDictCreationOrConstant2(keys, values, source_ref):
    assert len(keys) == len(values)
    for value in values:
        if not value.isExpressionConstantRef():
            constant = False
            break
    else:
        constant = True

    if constant:
        # Pre-size the constant dict so no rehashing occurs and the constant
        # matches CPython's layout before marshaling.
        result = makeConstantRefNode(
            constant=createConstantDict(
                keys=keys, values=[value.getCompileTimeConstant() for value in values]
            ),
            user_provided=True,
            source_ref=source_ref,
        )
    else:
        result = makeExpressionMakeDict(
            pairs=makeKeyValuePairExpressionsFromKwArgs(zip(keys, values)),
            source_ref=source_ref,
        )

    if values:
        result.setCompatibleSourceReference(
            source_ref=values[-1].getCompatibleSourceReference()
        )

    return result


def getStatementsAppended(statement_sequence, statements):
    return makeStatementsSequence(
        statements=(statement_sequence, statements),
        source_ref=statement_sequence.getSourceReference(),
    )


def getStatementsPrepended(statement_sequence, statements):
    return makeStatementsSequence(
        statements=(statements, statement_sequence),
        source_ref=statement_sequence.getSourceReference(),
    )


def _mangleWithClassName(name, class_name):
    class_name = class_name.lstrip("_")

    if not class_name:
        return name
    else:
        return "_%s%s" % (class_name, name)


def mangleName(name, owner):
    """Mangle private names with leading '__' for class and PEP 695 class scopes."""

    if not name.startswith("__") or name.endswith("__"):
        return name

    current = owner
    while not current.isCompiledPythonModule():
        if current.isExpressionClassBodyBase():
            return _mangleWithClassName(name, current.getName())

        if current.isExpressionOutlineFunction():
            type_param_mangling = current.getTypeParamMangling()
            if type_param_mangling is not None:
                class_name, type_param_names = type_param_mangling

                # CPython 3.12.0 through 3.12.3 mangle all private names in a
                # generic class's type-parameter scope with the class name,
                # see gh-119311, fixed in 3.12.4.
                if python_version < 0x3C4:
                    return _mangleWithClassName(name, class_name)

                # CPython (PEP 695) resets private name mangling inside a
                # generic class's type-parameter scope; only that class's own
                # type parameters are mangled with its class name. Generic
                # functions and type aliases keep the enclosing class's mangling.
                if name in type_param_names:
                    return _mangleWithClassName(name, class_name)
                else:
                    return name

        current = current.getParentVariableProvider()

    return name


def makeCallNode(called, *args, **kwargs):
    source_ref = args[-1]

    if len(args) > 1:
        args = makeExpressionMakeTupleOrConstant(
            elements=args[:-1], user_provided=True, source_ref=source_ref
        )
    else:
        args = None

    if kwargs:
        kwargs = makeDictCreationOrConstant2(
            keys=tuple(kwargs.keys()),
            values=tuple(kwargs.values()),
            source_ref=source_ref,
        )
    else:
        kwargs = None

    return makeExpressionCall(
        called=called, args=args, kw=kwargs, source_ref=source_ref
    )


build_contexts = [None]


def pushBuildContext(value):
    build_contexts.append(value)


def popBuildContext():
    del build_contexts[-1]


def getBuildContext():
    return build_contexts[-1]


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
