#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Reformulation of function statements."""

from nuitka.nodes.AsyncgenNodes import (
    ExpressionAsyncgenObjectBody,
    ExpressionMakeAsyncgenObject,
)
from nuitka.nodes.BuiltinIteratorNodes import (
    ExpressionBuiltinIter1,
    ExpressionBuiltinIterForUnpack,
    StatementSpecialUnpackCheck,
)
from nuitka.nodes.BuiltinNextNodes import (
    ExpressionBuiltinNext1,
    ExpressionSpecialUnpack,
)
from nuitka.nodes.BuiltinRefNodes import (
    ExpressionBuiltinAnonymousRef,
    ExpressionBuiltinExceptionRef,
    makeExpressionBuiltinTypeRef,
)
from nuitka.nodes.CodeObjectSpecs import CodeObjectSpec
from nuitka.nodes.ComparisonNodes import (
    ExpressionComparisonGt,
    makeComparisonExpression,
)
from nuitka.nodes.ConditionalNodes import (
    ExpressionConditional,
    makeStatementConditional,
)
from nuitka.nodes.ConstantRefNodes import (
    ExpressionConstantIntRef,
    makeConstantRefNode,
)
from nuitka.nodes.ContainerMakingNodes import makeExpressionMakeTuple
from nuitka.nodes.CoroutineNodes import (
    ExpressionCoroutineObjectBody,
    ExpressionMakeCoroutineObject,
)
from nuitka.nodes.DictionaryNodes import makeExpressionMakeDict
from nuitka.nodes.ExceptionNodes import StatementRaiseException
from nuitka.nodes.FrameNodes import StatementsFrameFunction
from nuitka.nodes.FunctionNodes import (
    ExpressionFunctionBody,
    ExpressionFunctionRef,
    makeExpressionFunctionCreation,
)
from nuitka.nodes.GeneratorNodes import (
    ExpressionGeneratorObjectBody,
    ExpressionMakeGeneratorObject,
    StatementGeneratorReturnNone,
)
from nuitka.nodes.KeyValuePairNodes import (
    makeExpressionKeyValuePairConstantKey,
)
from nuitka.nodes.LocalsDictNodes import StatementSetLocalsDictionary
from nuitka.nodes.OperatorNodes import makeBinaryOperationNode
from nuitka.nodes.OutlineNodes import (
    ExpressionOutlineBody,
    ExpressionOutlineFunction,
)
from nuitka.nodes.ReturnNodes import StatementReturn, StatementReturnNone
from nuitka.nodes.TypeNodes import (
    ExpressionBuiltinType1,
    ExpressionSubtypeCheck,
)
from nuitka.nodes.VariableAssignNodes import makeStatementAssignmentVariable
from nuitka.nodes.VariableNameNodes import (
    ExpressionVariableNameRef,
    StatementAssignmentVariableName,
)
from nuitka.nodes.VariableRefNodes import (
    ExpressionTempVariableRef,
    ExpressionVariableRef,
)
from nuitka.options.Experimental import isExperimental
from nuitka.plugins.Hooks import (
    decideNeedsFrameLocalsProxy,
    onFunctionBodyParsing,
)
from nuitka.PythonVersions import python_version
from nuitka.specs.ParameterSpecs import ParameterSpec

from .FutureSpecState import getFutureSpec
from .JITCompilation import (
    buildBytecodeOrSourceFunction,
    decideFunctionCompilationMode,
)
from .ReformulationTryFinallyStatements import makeTryFinallyReleaseStatement
from .SyntaxErrors import checkDebugNameAssignment, raiseSyntaxError
from .TreeHelpers import (
    buildAnnotationNode,
    buildFrameNode,
    buildNode,
    buildNodeList,
    buildNodeTuple,
    detectFunctionBodyKind,
    extractDocFromBody,
    getClassBodyForDeferredScope,
    getKind,
    makeCallNode,
    makeDictCreationOrConstant2,
    makeStatementsSequenceFromStatement,
    makeStatementsSequenceFromStatements,
    mangleName,
)


def _insertFinalReturnStatement(function_statements_body, return_statement):
    if function_statements_body is None:
        function_statements_body = makeStatementsSequenceFromStatement(
            statement=return_statement
        )
    elif not function_statements_body.isStatementAborting():
        function_statements_body.setChildStatements(
            function_statements_body.subnode_statements + (return_statement,)
        )

    return function_statements_body


def _insertInitialSetLocalsDictStatement(function_body, function_statements_body):
    locals_statement = StatementSetLocalsDictionary(
        locals_scope=function_body.getLocalsScope(), source_ref=function_body.source_ref
    )

    if function_statements_body is None:
        function_statements_body = makeStatementsSequenceFromStatement(
            statement=locals_statement
        )
    else:
        function_statements_body.setChildStatements(
            (locals_statement,) + function_statements_body.subnode_statements
        )

    return function_statements_body


def _injectDecorator(decorators, inject, acceptable, source_ref):
    assert type(decorators) is list
    assert type(inject) is str
    assert type(acceptable) is tuple

    for decorator in decorators:
        if (
            decorator.isExpressionVariableNameRef()
            and decorator.getVariableName() in acceptable
        ):
            break
    else:
        decorators.append(
            makeExpressionBuiltinTypeRef(builtin_name=inject, source_ref=source_ref)
        )


def _maybeWrapClassMethod(provider, node, decorators, decorated_function, source_ref):
    if not provider.isExpressionClassBodyBase():
        return decorated_function

    if not (
        (python_version >= 0x360 and node.name == "__init_subclass__")
        or (python_version >= 0x370 and node.name == "__class_getitem__")
    ):
        return decorated_function

    # CPython's type_new wraps __init_subclass__ and __class_getitem__ in
    # classmethod only when the final class dict entry is a plain function.
    # For undecorated compiled functions that is always true, so wrap directly
    # to preserve optimization visibility.
    if not decorators:
        return makeCallNode(
            makeExpressionBuiltinTypeRef(
                builtin_name="classmethod", source_ref=source_ref
            ),
            decorated_function,
            source_ref,
        )

    # When decorators are present, only wrap if the decorated result is still
    # a function (e.g. @typing.override or a function wrapper), leaving
    # @staticmethod, @classmethod, and custom descriptors untouched.
    outline_body = ExpressionOutlineBody(
        provider=provider,
        name="wrap_classmethod",
        source_ref=source_ref,
    )

    tmp_func = outline_body.allocateTempVariable(
        temp_scope=None, name="decorated_func", temp_type="object"
    )

    outline_body.setChildBody(
        makeStatementsSequenceFromStatements(
            makeStatementAssignmentVariable(
                variable=tmp_func,
                source=decorated_function,
                source_ref=source_ref,
            ),
            makeTryFinallyReleaseStatement(
                provider=outline_body,
                tried=makeStatementConditional(
                    condition=ExpressionSubtypeCheck(
                        left=ExpressionBuiltinType1(
                            value=ExpressionTempVariableRef(
                                variable=tmp_func, source_ref=source_ref
                            ),
                            source_ref=source_ref,
                        ),
                        right=ExpressionBuiltinAnonymousRef(
                            builtin_name="function", source_ref=source_ref
                        ),
                        source_ref=source_ref,
                    ),
                    yes_branch=StatementReturn(
                        expression=makeCallNode(
                            makeExpressionBuiltinTypeRef(
                                builtin_name="classmethod", source_ref=source_ref
                            ),
                            ExpressionTempVariableRef(
                                variable=tmp_func, source_ref=source_ref
                            ),
                            source_ref,
                        ),
                        source_ref=source_ref,
                    ),
                    no_branch=StatementReturn(
                        expression=ExpressionTempVariableRef(
                            variable=tmp_func, source_ref=source_ref
                        ),
                        source_ref=source_ref,
                    ),
                    source_ref=source_ref,
                ),
                variables=(tmp_func,),
                source_ref=source_ref,
            ),
        )
    )

    return outline_body


def _getFunctionProvider(provider, node, source_ref):
    if python_version >= 0x3C0 and node.type_params:
        type_params_outline = ExpressionOutlineFunction(
            provider=provider,
            name="create_type_annotations",
            flags=frozenset(("type_params",)),
            type_params_owner_name=node.name,
            source_ref=source_ref,
        )
        type_variables = tuple(
            (
                type_param,
                type_params_outline.getVariableForAssignment(
                    variable_name=mangleName(type_param.name, type_params_outline)
                ),
            )
            for type_param in node.type_params
        )
        return type_params_outline, type_variables
    else:
        return provider, None


def _makeTypeParamsTuple(type_variables, source_ref):
    if type_variables:
        return makeExpressionMakeTuple(
            elements=tuple(
                ExpressionVariableRef(variable=type_param_var, source_ref=source_ref)
                for _, type_param_var in type_variables
            ),
            source_ref=source_ref,
        )
    else:
        return None


def _hoistFunctionDefaults(provider, defaults, kw_defaults, source_ref):
    outer_body = ExpressionOutlineBody(
        provider=provider, name="generic_function_defaults", source_ref=source_ref
    )
    outer_statements = []
    tmp_variables = []
    new_defaults = []

    for index, default_node in enumerate(defaults):
        tmp_default = outer_body.allocateTempVariable(
            temp_scope=None, name="default_%d" % index, temp_type="object"
        )
        outer_statements.append(
            makeStatementAssignmentVariable(
                source=default_node,
                variable=tmp_default,
                source_ref=default_node.source_ref,
            )
        )
        tmp_variables.append(tmp_default)
        new_defaults.append(
            ExpressionTempVariableRef(
                variable=tmp_default, source_ref=default_node.source_ref
            )
        )

    if kw_defaults is not None:
        tmp_kw_defaults = outer_body.allocateTempVariable(
            temp_scope=None, name="kw_defaults", temp_type="object"
        )
        outer_statements.append(
            makeStatementAssignmentVariable(
                source=kw_defaults,
                variable=tmp_kw_defaults,
                source_ref=kw_defaults.source_ref,
            )
        )
        tmp_variables.append(tmp_kw_defaults)
        kw_defaults = ExpressionTempVariableRef(
            variable=tmp_kw_defaults, source_ref=kw_defaults.source_ref
        )

    return outer_body, outer_statements, tmp_variables, tuple(new_defaults), kw_defaults


def _makeFunctionCreationWithTypeParams(
    provider,
    function_provider,
    type_variables,
    function_body,
    defaults,
    kw_defaults,
    annotations,
    source_ref,
):
    assert (
        kw_defaults is None or not kw_defaults.isExpressionConstantDictEmptyRef()
    ), kw_defaults

    type_params_tuple = _makeTypeParamsTuple(type_variables, source_ref)

    if not type_variables:
        return makeExpressionFunctionCreation(
            function_ref=ExpressionFunctionRef(
                function_body=function_body, source_ref=source_ref
            ),
            defaults=defaults,
            kw_defaults=kw_defaults,
            annotations=annotations,
            type_params=type_params_tuple,
            source_ref=source_ref,
        )

    if defaults or kw_defaults is not None:
        outer_body, outer_statements, tmp_variables, defaults, kw_defaults = (
            _hoistFunctionDefaults(
                provider=provider,
                defaults=defaults,
                kw_defaults=kw_defaults,
                source_ref=source_ref,
            )
        )
    else:
        outer_body = None
        outer_statements = None
        tmp_variables = None

    function_creation = makeExpressionFunctionCreation(
        function_ref=ExpressionFunctionRef(
            function_body=function_body, source_ref=source_ref
        ),
        defaults=defaults,
        kw_defaults=kw_defaults,
        annotations=annotations,
        type_params=type_params_tuple,
        source_ref=source_ref,
    )

    type_statements = [
        makeStatementAssignmentVariable(
            variable=type_param_var,
            source=buildNode(
                provider=function_provider,
                node=type_param,
                source_ref=source_ref,
            ),
            source_ref=source_ref,
        )
        for type_param, type_param_var in type_variables
    ]

    type_statements.append(StatementReturn(function_creation, source_ref))
    assert function_provider.isExpressionOutlineFunction()
    function_provider.setChildBody(
        makeStatementsSequenceFromStatements(type_statements)
    )

    if outer_body is not None:
        outer_statements.append(
            StatementReturn(expression=function_provider, source_ref=source_ref)
        )
        outer_body.setChildBody(
            makeStatementsSequenceFromStatement(
                statement=makeTryFinallyReleaseStatement(
                    provider=outer_body,
                    tried=makeStatementsSequenceFromStatements(outer_statements),
                    variables=tmp_variables,
                    source_ref=source_ref.atInternal(),
                )
            )
        )
        return outer_body
    else:
        return function_provider


def buildFunctionNode(provider, node, source_ref):
    # pylint: disable=too-many-locals

    assert getKind(node) == "FunctionDef"

    decorators = buildNodeList(
        provider=provider, nodes=reversed(node.decorator_list), source_ref=source_ref
    )

    compilation_mode, compilation_logger = decideFunctionCompilationMode(
        provider, node, decorators
    )

    onFunctionBodyParsing(provider=provider, function_name=node.name, body=node.body)

    if compilation_mode != "compiled":
        return buildBytecodeOrSourceFunction(
            provider=provider,
            node=node,
            function_name=mangleName(node.name, provider),
            compilation_mode=compilation_mode,
            source_ref=source_ref,
            logger=compilation_logger,
        )

    function_provider, type_variables = _getFunctionProvider(provider, node, source_ref)

    function_statement_nodes, function_doc = extractDocFromBody(
        node=node, module=provider.getParentModule()
    )

    function_kind, flags = detectFunctionBodyKind(nodes=function_statement_nodes)

    function_body, code_body, code_object = buildFunctionWithParsing(
        provider=function_provider,
        function_kind=function_kind,
        name=node.name,
        function_doc=function_doc,
        flags=flags,
        node=node,
        source_ref=source_ref,
    )

    if function_kind in ("Generator", "Coroutine"):
        if function_kind == "Coroutine":
            code_body = ExpressionCoroutineObjectBody(
                provider=function_body,
                name=node.name,
                code_object=code_object,
                flags=flags,
                auto_release=None,
                source_ref=source_ref,
            )

            maker_class = ExpressionMakeCoroutineObject
        else:
            code_body = ExpressionGeneratorObjectBody(
                provider=function_body,
                name=node.name,
                code_object=code_object,
                flags=flags,
                auto_release=None,
                source_ref=source_ref,
            )

            maker_class = ExpressionMakeGeneratorObject

        if python_version >= 0x300:
            code_body.qualname_provider = provider

        for variable in function_body.getProvidedVariables():
            code_body.getVariableForReference(variable.getName())

        function_body.setChildBody(
            makeStatementsSequenceFromStatement(
                statement=StatementReturn(
                    expression=maker_class(
                        ExpressionFunctionRef(
                            function_body=code_body, source_ref=source_ref
                        ),
                        source_ref=source_ref,
                    ),
                    source_ref=source_ref,
                )
            )
        )

    defaults = buildNodeTuple(
        provider=provider, nodes=node.args.defaults, source_ref=source_ref
    )

    kw_defaults = buildParameterKwDefaults(
        provider=provider,
        node=node,
        function_body=function_body,
        source_ref=source_ref,
    )

    function_statements_body = buildFrameNode(
        provider=code_body,
        nodes=function_statement_nodes,
        code_object=code_object,
        source_ref=source_ref,
    )

    if function_kind == "Function":
        function_statements_body = _insertFinalReturnStatement(
            function_statements_body=function_statements_body,
            return_statement=StatementReturnNone(source_ref=source_ref),
        )

    if "has_exec" in flags:
        function_statements_body = _insertInitialSetLocalsDictStatement(
            function_body=code_body, function_statements_body=function_statements_body
        )

    if function_statements_body.isStatementsFrame():
        function_statements_body = makeStatementsSequenceFromStatement(
            statement=function_statements_body
        )

    code_body.setChildBody(function_statements_body)

    annotations = buildParameterAnnotations(function_provider, node, source_ref)

    function_creation = _makeFunctionCreationWithTypeParams(
        provider=provider,
        function_provider=function_provider,
        type_variables=type_variables,
        function_body=function_body,
        defaults=defaults,
        kw_defaults=kw_defaults,
        annotations=annotations,
        source_ref=source_ref,
    )

    # Add the "staticmethod" decorator to __new__ methods if not provided.
    # CPython does this implicitly only for its own function type when
    # creating a class. We add it earlier so our optimization sees it and
    # compiled functions get the same treatment. Before Python 3.10,
    # 'staticmethod' objects are not callable, and 'enum' calls '__new__' from
    # the class namespace directly, so pre-wrapping would break enum classes
    # there.
    if (
        node.name == "__new__"
        and provider.isExpressionClassBodyBase()
        and (python_version < 0x300 or python_version >= 0x3A0)
    ):
        _injectDecorator(
            decorators, "staticmethod", ("staticmethod", "classmethod"), source_ref
        )

    decorated_function = function_creation
    for decorator in decorators:
        decorated_function = makeCallNode(
            decorator, decorated_function, decorator.getSourceReference()
        )

    decorated_function = _maybeWrapClassMethod(
        provider=provider,
        node=node,
        decorators=decorators,
        decorated_function=decorated_function,
        source_ref=source_ref,
    )

    result = StatementAssignmentVariableName(
        provider=provider,
        variable_name=mangleName(node.name, provider),
        source=decorated_function,
        source_ref=source_ref,
    )

    if python_version >= 0x300:
        function_body.qualname_setup = result.getVariableName()
        code_body.qualname_setup = result.getVariableName()

    return result


def buildAsyncFunctionNode(provider, node, source_ref):
    # pylint: disable=too-many-locals
    assert getKind(node) == "AsyncFunctionDef"

    decorators = buildNodeList(
        provider=provider, nodes=reversed(node.decorator_list), source_ref=source_ref
    )

    compilation_mode, compilation_logger = decideFunctionCompilationMode(
        provider, node, decorators
    )

    onFunctionBodyParsing(provider=provider, function_name=node.name, body=node.body)

    if compilation_mode != "compiled":
        return buildBytecodeOrSourceFunction(
            provider=provider,
            node=node,
            function_name=mangleName(node.name, provider),
            compilation_mode=compilation_mode,
            source_ref=source_ref,
            logger=compilation_logger,
        )

    function_provider, type_variables = _getFunctionProvider(provider, node, source_ref)

    function_statement_nodes, function_doc = extractDocFromBody(
        node=node, module=provider.getParentModule()
    )

    function_kind, flags = detectFunctionBodyKind(
        nodes=function_statement_nodes, start_value="Coroutine"
    )

    creator_function_body, _, code_object = buildFunctionWithParsing(
        provider=function_provider,
        function_kind=function_kind,
        name=node.name,
        function_doc=function_doc,
        flags=(),
        node=node,
        source_ref=source_ref,
    )

    if function_kind == "Coroutine":
        function_body = ExpressionCoroutineObjectBody(
            provider=creator_function_body,
            name=node.name,
            code_object=code_object,
            flags=flags,
            auto_release=None,
            source_ref=source_ref,
        )
    else:
        function_body = ExpressionAsyncgenObjectBody(
            provider=creator_function_body,
            name=node.name,
            code_object=code_object,
            flags=flags,
            auto_release=None,
            source_ref=source_ref,
        )

    function_body.qualname_provider = provider

    for variable in creator_function_body.getProvidedVariables():
        function_body.getVariableForReference(variable.getName())

    defaults = buildNodeTuple(
        provider=provider, nodes=node.args.defaults, source_ref=source_ref
    )

    function_statements_body = buildFrameNode(
        provider=function_body,
        nodes=function_statement_nodes,
        code_object=code_object,
        source_ref=source_ref,
    )

    function_statements_body = _insertFinalReturnStatement(
        function_statements_body=function_statements_body,
        return_statement=StatementGeneratorReturnNone(source_ref=source_ref),
    )

    if function_statements_body.isStatementsFrame():
        function_statements_body = makeStatementsSequenceFromStatement(
            statement=function_statements_body
        )

    function_body.setChildBody(function_statements_body)

    annotations = buildParameterAnnotations(function_provider, node, source_ref)

    kw_defaults = buildParameterKwDefaults(
        provider=provider,
        node=node,
        function_body=creator_function_body,
        source_ref=source_ref,
    )

    if function_kind == "Coroutine":
        creation_node = ExpressionMakeCoroutineObject(
            coroutine_ref=ExpressionFunctionRef(
                function_body=function_body, source_ref=source_ref
            ),
            source_ref=source_ref,
        )
    else:
        creation_node = ExpressionMakeAsyncgenObject(
            asyncgen_ref=ExpressionFunctionRef(
                function_body=function_body, source_ref=source_ref
            ),
            source_ref=source_ref,
        )

    creator_function_body.setChildBody(
        makeStatementsSequenceFromStatement(
            statement=StatementReturn(expression=creation_node, source_ref=source_ref)
        )
    )

    function_creation = _makeFunctionCreationWithTypeParams(
        provider=provider,
        function_provider=function_provider,
        type_variables=type_variables,
        function_body=creator_function_body,
        defaults=defaults,
        kw_defaults=kw_defaults,
        annotations=annotations,
        source_ref=source_ref,
    )

    decorated_function = function_creation
    for decorator in decorators:
        decorated_function = makeCallNode(
            decorator, decorated_function, decorator.getSourceReference()
        )

    decorated_function = _maybeWrapClassMethod(
        provider=provider,
        node=node,
        decorators=decorators,
        decorated_function=decorated_function,
        source_ref=source_ref,
    )

    result = StatementAssignmentVariableName(
        provider=provider,
        variable_name=mangleName(node.name, provider),
        source=decorated_function,
        source_ref=source_ref,
    )

    creator_function_body.qualname_setup = result.getVariableName()
    function_body.qualname_setup = result.getVariableName()

    # TODO: This may also apply to generators.
    creator_function_body.non_local_declarations = function_body.non_local_declarations

    return result


def buildParameterKwDefaults(provider, node, function_body, source_ref):
    if python_version >= 0x300:
        kw_only_names = function_body.getParameters().getKwOnlyParameterNames()

        if kw_only_names:
            keys = []
            values = []

            for kw_only_name, kw_default in zip(kw_only_names, node.args.kw_defaults):
                if kw_default is not None:
                    keys.append(kw_only_name)
                    values.append(buildNode(provider, kw_default, source_ref))

            if keys:
                return makeDictCreationOrConstant2(
                    keys=keys, values=values, source_ref=source_ref
                )

    return None


# The "python_source" flag marks functions that are generated from Python
# source rather than compiled C code, and the "python_closure" flag additionally
# marks those whose closures may be consumed by CPython, e.g. 'annotationlib'
# re-wrapping of deferred annotations, so their variables need real cells.
# Neither is specific to "annotate" functions.
_annotate_flags = frozenset(("annotate", "python_source", "python_closure"))


def makeDeferredAnnotateFunctionBody(provider, ast_nodes, source_ref):
    function_name = "__annotate__"

    class_body = getClassBodyForDeferredScope(provider, require_annotation_scope=False)

    if class_body is not None:
        # Ensure the enclosing class body captures its namespace for deferred lookups.
        class_body.getDeferredClassDictVariable()

    # Not using the CPython parameter name "format" here, since following
    # annotation values may reference a variable of that name, which would
    # wrongly resolve to the parameter. The parameter is only ever passed
    # positionally by "annotationlib" and the C API, so its name is internal,
    # and ".0" cannot be used in annotations at all.
    format_arg_name = ".0"

    parameters = ParameterSpec(
        ps_name=function_name,
        ps_normal_args=(),
        ps_list_star_arg=None,
        ps_dict_star_arg=None,
        ps_default_count=0,
        ps_kw_only_args=(),
        ps_pos_only_args=(format_arg_name,),
    )
    parent_module = provider.getParentModule()
    code_object = CodeObjectSpec(
        co_name=function_name,
        co_qualname=function_name,
        co_kind="Function",
        co_varnames=parameters.getParameterNames(),
        co_freevars=(),
        co_argcount=parameters.getArgumentCount(),
        co_posonlyargcount=parameters.getPosOnlyParameterCount(),
        co_kwonlyargcount=parameters.getKwOnlyParameterCount(),
        co_has_starlist=parameters.getStarListArgumentName() is not None,
        co_has_stardict=parameters.getStarDictArgumentName() is not None,
        co_filename=parent_module.getRunTimeFilename(),
        co_lineno=source_ref.getLineNumber(),
        future_spec=parent_module.getFutureSpec(),
    )

    flags = _annotate_flags
    if "has_super" in detectFunctionBodyKind(nodes=ast_nodes)[1]:
        flags = flags | frozenset(("has_super",))

    outer_body = ExpressionFunctionBody(
        provider=provider,
        name=function_name,
        code_object=code_object,
        flags=flags,
        doc=None,
        parameters=parameters,
        auto_release=None,
        code_prefix="function",
        source_ref=source_ref,
    )

    return_statement = StatementReturn(
        expression=makeConstantRefNode(
            constant=None, source_ref=source_ref, user_provided=False
        ),
        source_ref=source_ref,
    )

    body = makeStatementConditional(
        condition=ExpressionComparisonGt(
            ExpressionVariableNameRef(
                outer_body, format_arg_name, source_ref=source_ref
            ),
            ExpressionConstantIntRef(2, source_ref=source_ref),
            source_ref,
        ),
        yes_branch=StatementRaiseException(
            exception_type=ExpressionBuiltinExceptionRef(
                "NotImplementedError", source_ref=source_ref
            ),
            exception_value=None,
            exception_cause=None,
            exception_trace=None,
            source_ref=source_ref,
        ),
        no_branch=return_statement,
        source_ref=source_ref,
    )

    # The annotate function can reference closure variables in its annotation
    # values, so it must have a frame for unbound closure and local errors, and
    # for "f_locals" of the annotate function to be correct.
    body = StatementsFrameFunction(
        statements=(body,),
        code_object=code_object,
        owner_code_name=outer_body.getCodeName(),
        needs_frame_locals=decideNeedsFrameLocalsProxy(
            module_name=outer_body.getParentModule().getFullName(),
            code_qualname=code_object.getCodeObjectQualname(),
        ),
        source_ref=source_ref,
    )

    outer_body.setChildBody(makeStatementsSequenceFromStatement(statement=body))
    return outer_body, return_statement


def makeDeferredAnnotationsReturnExpression(outer_body, annotations, source_ref):
    """Build the annotations dictionary return expression.

    Notes:
        Unconditionally executed annotations become a simple dictionary, while
        conditionally executed ones (PEP 649) are only included if their index
        was registered in the '__conditional_annotations__' set of the class or
        module body when the statement executed.

    Args:
        annotations: Sequence of (key, value_node, conditional_index) tuples.
    """
    if all(conditional_index is None for _, _, conditional_index in annotations):
        keys = []
        values = []

        for key, value, _ in annotations:
            keys.append(key)
            values.append(value)

        return makeDictCreationOrConstant2(
            keys=keys, values=values, source_ref=source_ref
        )

    result = makeConstantRefNode(
        constant={}, source_ref=source_ref, user_provided=False
    )

    for key, value, conditional_index in annotations:
        annotations_dict = makeExpressionMakeDict(
            pairs=(makeExpressionKeyValuePairConstantKey(key=key, value=value),),
            source_ref=source_ref,
        )

        if conditional_index is not None:
            annotations_dict = ExpressionConditional(
                condition=makeComparisonExpression(
                    left=makeConstantRefNode(
                        constant=conditional_index,
                        source_ref=source_ref,
                        user_provided=False,
                    ),
                    right=ExpressionVariableNameRef(
                        provider=outer_body,
                        variable_name="__conditional_annotations__",
                        source_ref=source_ref,
                    ),
                    comparator="In",
                    source_ref=source_ref,
                ),
                expression_yes=annotations_dict,
                expression_no=makeConstantRefNode(
                    constant={}, source_ref=source_ref, user_provided=False
                ),
                source_ref=source_ref,
            )

        result = makeBinaryOperationNode(
            operator="BitOr",
            left=result,
            right=annotations_dict,
            source_ref=source_ref,
        )

    return result


def buildParameterAnnotations(provider, node, source_ref):
    # pylint: disable=too-many-branches,too-many-locals,too-many-statements
    # spell-checker: ignore elts,kwargannotation,kwonlyargs,posonlyargs,vararg
    # spell-checker: ignore varargannotation

    if not getFutureSpec().use_annotations:
        return None

    use_deferred = python_version >= 0x3E0 and not isExperimental(
        "no-deferred-annotation"
    )

    if use_deferred:
        annotation_specs = []

        def addAnnotation(key, ast_node):
            annotation_specs.append((mangleName(key, provider), ast_node, False))

        def addStarredAnnotation(key, ast_node):
            annotation_specs.append((mangleName(key, provider), ast_node, True))

    else:
        keys = []
        values = []

        def addAnnotation(key, value):
            keys.append(mangleName(key, provider))
            values.append(value)

    def _buildAnnotationValue(annot_provider, ast_node, is_starred):
        if is_starred:
            value = buildAnnotationNode(annot_provider, ast_node, source_ref)
            return ExpressionBuiltinNext1(
                value=ExpressionBuiltinIterForUnpack(value, source_ref),
                source_ref=source_ref,
            )
        else:
            return buildAnnotationNode(annot_provider, ast_node, source_ref)

    def extractArgAnnotation(arg):
        if getKind(arg) == "Name":
            assert arg.annotation is None
        elif getKind(arg) == "arg":
            if arg.annotation is not None:
                if python_version >= 0x3B0 and getKind(arg.annotation) == "Starred":
                    if use_deferred:
                        addStarredAnnotation(arg.arg, arg.annotation.value)
                    else:
                        addAnnotation(
                            key=arg.arg,
                            value=_buildAnnotationValue(
                                provider, arg.annotation.value, True
                            ),
                        )
                else:
                    if use_deferred:
                        addAnnotation(arg.arg, arg.annotation)
                    else:
                        addAnnotation(
                            key=arg.arg,
                            value=_buildAnnotationValue(
                                provider, arg.annotation, False
                            ),
                        )
        elif getKind(arg) == "Tuple":
            for sub_arg in arg.elts:
                extractArgAnnotation(sub_arg)
        else:
            assert False, getKind(arg)

    if python_version >= 0x380:
        for arg in node.args.posonlyargs:
            extractArgAnnotation(arg)

    for arg in node.args.args:
        extractArgAnnotation(arg)

    for arg in node.args.kwonlyargs:
        extractArgAnnotation(arg)

    if python_version < 0x300:
        if node.args.varargannotation is not None:
            if use_deferred:
                addAnnotation(node.args.vararg, node.args.varargannotation)
            else:
                addAnnotation(
                    key=node.args.vararg,
                    value=buildNode(provider, node.args.varargannotation, source_ref),
                )

        if node.args.kwargannotation is not None:
            if use_deferred:
                addAnnotation(node.args.kwarg, node.args.kwargannotation)
            else:
                addAnnotation(
                    key=node.args.kwarg,
                    value=buildNode(provider, node.args.kwargannotation, source_ref),
                )
    else:
        if node.args.vararg is not None:
            extractArgAnnotation(node.args.vararg)
        if node.args.kwarg is not None:
            extractArgAnnotation(node.args.kwarg)

    # Return value annotation (not there for lambdas)
    if hasattr(node, "returns") and node.returns is not None:
        if use_deferred:
            addAnnotation("return", node.returns)
        else:
            addAnnotation(
                key="return",
                value=buildAnnotationNode(provider, node.returns, source_ref),
            )

    if use_deferred:
        if annotation_specs:
            outer_body, return_statement = makeDeferredAnnotateFunctionBody(
                provider=provider,
                ast_nodes=[ast_node for _, ast_node, _ in annotation_specs],
                source_ref=source_ref,
            )

            keys = []
            values = []
            for key, ast_node, is_starred in annotation_specs:
                keys.append(key)
                values.append(_buildAnnotationValue(outer_body, ast_node, is_starred))

            annotations = makeDictCreationOrConstant2(
                keys=keys, values=values, source_ref=source_ref
            )
            return_statement.subnode_expression = annotations
            annotations.parent = return_statement

            return makeExpressionFunctionCreation(
                function_ref=ExpressionFunctionRef(
                    function_body=outer_body,
                    source_ref=source_ref,
                ),
                defaults=(),
                kw_defaults=None,
                annotations=None,
                type_params=None,
                source_ref=source_ref,
            )
        else:
            return None
    else:
        if keys:
            return makeDictCreationOrConstant2(
                keys=keys,
                values=values,
                source_ref=source_ref,
            )
        else:
            return None


def _wrapFunctionWithSpecialNestedArgs(
    name, outer_body, parameters, special_args, source_ref
):
    inner_name = name.strip("<>") + "$inner"
    iter_vars = []

    values = []

    statements = []

    def unpackFrom(source, arg_names):
        accesses = []

        sub_special_index = 0

        iter_var = outer_body.allocateTempVariable(
            temp_scope=None, name="arg_iter_%d" % len(iter_vars), temp_type="object"
        )
        iter_vars.append(iter_var)

        statements.append(
            makeStatementAssignmentVariable(
                variable=iter_var,
                source=ExpressionBuiltinIter1(value=source, source_ref=source_ref),
                source_ref=source_ref,
            )
        )

        for element_index, arg_name in enumerate(arg_names):
            if getKind(arg_name) == "Name":
                arg_var = outer_body.createProvidedVariable(arg_name.id)
                outer_body.getLocalsScope().registerProvidedVariable(arg_var)

                statements.append(
                    makeStatementAssignmentVariable(
                        variable=arg_var,
                        source=ExpressionSpecialUnpack(
                            value=ExpressionTempVariableRef(
                                variable=iter_var, source_ref=source_ref
                            ),
                            count=element_index + 1,
                            expected=len(arg_names),
                            starred=False,
                            source_ref=source_ref,
                        ),
                        source_ref=source_ref,
                    )
                )

                accesses.append(
                    ExpressionVariableRef(variable=arg_var, source_ref=source_ref)
                )
            elif getKind(arg_name) == "Tuple":
                accesses.extend(
                    unpackFrom(
                        source=ExpressionSpecialUnpack(
                            value=ExpressionTempVariableRef(
                                variable=iter_var, source_ref=source_ref
                            ),
                            count=element_index + 1,
                            expected=len(arg_names),
                            starred=False,
                            source_ref=source_ref,
                        ),
                        arg_names=arg_name.elts,
                    )
                )

                sub_special_index += 1
            else:
                assert False, arg_name

        statements.append(
            StatementSpecialUnpackCheck(
                iterator=ExpressionTempVariableRef(
                    variable=iter_var, source_ref=source_ref
                ),
                count=len(arg_names),
                source_ref=source_ref,
            )
        )

        return accesses

    for arg_name in parameters.getParameterNames():
        if arg_name.startswith("."):
            source = ExpressionVariableNameRef(
                provider=outer_body, variable_name=arg_name, source_ref=source_ref
            )

            values.extend(unpackFrom(source, special_args[arg_name]))
        else:
            values.append(
                ExpressionVariableNameRef(
                    provider=outer_body, variable_name=arg_name, source_ref=source_ref
                )
            )

    code_body = ExpressionOutlineFunction(
        provider=outer_body, name=inner_name, source_ref=source_ref
    )

    statements.append(StatementReturn(expression=code_body, source_ref=source_ref))

    outer_body.setChildBody(
        makeStatementsSequenceFromStatement(
            statement=makeTryFinallyReleaseStatement(
                provider=outer_body,
                tried=statements,
                variables=tuple(
                    sorted(
                        outer_body.getTempVariables(None),
                        key=lambda variable: variable.getName(),
                    )
                ),
                source_ref=source_ref,
            )
        )
    )

    return code_body


def buildFunctionWithParsing(
    provider, function_kind, name, function_doc, flags, node, source_ref
):
    # pylint: disable=too-many-locals

    kind = getKind(node)
    assert kind in ("FunctionDef", "Lambda", "AsyncFunctionDef"), (
        "unsupported for kind " + kind
    )

    def extractArg(arg):
        if arg is None:
            return None
        elif type(arg) is str:
            arg_name = arg
        elif getKind(arg) == "Name":
            arg_name = arg.id
        elif getKind(arg) == "arg":
            arg_name = arg.arg
        elif getKind(arg) == "Tuple":
            assert False
        else:
            assert False, getKind(arg)

        if python_version >= 0x270:
            checkDebugNameAssignment(name=arg_name, source_ref=source_ref)

        return mangleName(arg_name, provider)

    special_args = {}

    def extractNormalArgs(args):
        normal_args = []

        for arg in args:
            if type(arg) is not str and getKind(arg) == "Tuple":
                special_arg_name = ".%d" % (len(special_args) + 1)

                special_args[special_arg_name] = arg.elts
                normal_args.append(special_arg_name)
            else:
                normal_args.append(extractArg(arg))

        return normal_args

    parameters = ParameterSpec(
        ps_name=name,
        ps_normal_args=extractNormalArgs(node.args.args),
        ps_pos_only_args=(
            [extractArg(arg) for arg in node.args.posonlyargs]
            if python_version >= 0x380
            else ()
        ),
        ps_kw_only_args=(
            [extractArg(arg) for arg in node.args.kwonlyargs]
            if python_version >= 0x300
            else ()
        ),
        ps_list_star_arg=extractArg(node.args.vararg),
        ps_dict_star_arg=extractArg(node.args.kwarg),
        ps_default_count=len(node.args.defaults),
    )

    message = parameters.checkParametersValid()

    if message is not None:
        raiseSyntaxError(message, source_ref.atColumnNumber(node.col_offset))

    parent_module = provider.getParentModule()

    code_object = CodeObjectSpec(
        co_name=name,
        co_qualname=provider.getChildQualname(name),
        co_kind=function_kind,
        co_varnames=parameters.getParameterNames(),
        co_freevars=(),
        co_argcount=parameters.getArgumentCount(),
        co_posonlyargcount=parameters.getPosOnlyParameterCount(),
        co_kwonlyargcount=parameters.getKwOnlyParameterCount(),
        co_has_starlist=parameters.getStarListArgumentName() is not None,
        co_has_stardict=parameters.getStarDictArgumentName() is not None,
        co_filename=parent_module.getRunTimeFilename(),
        co_lineno=source_ref.getLineNumber(),
        future_spec=parent_module.getFutureSpec(),
    )

    outer_body = ExpressionFunctionBody(
        provider=provider,
        name=name,
        code_object=code_object,
        flags=flags,
        doc=function_doc,
        parameters=parameters,
        auto_release=None,
        code_prefix="function",
        source_ref=source_ref,
    )

    if special_args:
        code_body = _wrapFunctionWithSpecialNestedArgs(
            name=name,
            outer_body=outer_body,
            parameters=parameters,
            special_args=special_args,
            source_ref=source_ref,
        )

    else:
        code_body = outer_body

    return outer_body, code_body, code_object


def addFunctionVariableReleases(function):
    assert function.isExpressionFunctionBodyBase()

    release_variables = []

    source_ref = function.getSourceReference()

    for variable in function.getLocalVariables():
        if variable.getOwner() is not function:
            continue

        release_variables.append(variable)

    if release_variables:
        body = function.subnode_body

        if body is not None and body.isStatementsFrame():
            body = makeStatementsSequenceFromStatement(statement=body)

        body = makeTryFinallyReleaseStatement(
            provider=function,
            tried=body,
            variables=release_variables,
            source_ref=source_ref,
        )

        function.setChildBody(makeStatementsSequenceFromStatement(statement=body))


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
