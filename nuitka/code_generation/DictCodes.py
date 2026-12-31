#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Code generation for dictionaries."""

from nuitka.__past__ import unicode
from nuitka.PythonVersions import python_version
from nuitka.States import states
from nuitka.utils.Jinja2 import renderTemplateFromString

from .CallCodes import getCallCodePosArgsQuick
from .CodeHelpers import (
    assignConstantNoneResult,
    decideConversionCheckNeeded,
    generateChildExpressionCode,
    generateChildExpressionsCode,
    generateExpressionCode,
    promoteBorrowedValue,
    promoteBorrowedValueForControlFlowEscape,
    withBorrowedValueScope,
    withCleanupFinally,
    withObjectCodeTemporaryAssignment,
    withSubCollector,
)
from .DeferredReleaseCodes import checkDeferredReleaseUse
from .ErrorCodes import (
    getErrorExitBoolCode,
    getErrorExitCode,
    getErrorExitReleaseCode,
    getReleaseCode,
    getReleaseCodes,
)
from .LabelCodes import getGotoCode, getLabelCode
from .PythonAPICodes import (
    generateCAPIBoolCode,
    generateCAPIErrorCode,
    generateCAPIObjectCode,
    generateCAPIObjectCode0,
    getCAPIBoolCode,
    getCAPIErrorCode,
    getCAPIObjectCode,
    makeArgDescFromExpression,
)


def _generateBuiltinDictValueCode(to_name, expression, emit, context):
    if expression.subnode_pos_arg:
        seq_name = context.allocateTempName("dict_seq")

        generateExpressionCode(
            to_name=seq_name,
            expression=expression.subnode_pos_arg,
            emit=emit,
            context=context,
            allow_none=True,
        )
    else:
        seq_name = None

    if expression.subnode_pairs:
        if seq_name is None:
            getDictionaryCreationCode(
                to_name=to_name,
                pairs=expression.subnode_pairs,
                emit=emit,
                context=context,
            )

            dict_name = None
        else:
            dict_name = context.allocateTempName("dict_arg")

            getDictionaryCreationCode(
                to_name=dict_name,
                pairs=expression.subnode_pairs,
                emit=emit,
                context=context,
            )
    else:
        dict_name = None

    if seq_name is not None:
        getCAPIObjectCode(
            to_name=to_name,
            capi="TO_DICT",
            arg_names=(
                "tstate",
                seq_name,
                "NULL" if dict_name is None else dict_name,
            ),
            may_raise=expression.mayRaiseExceptionOperation(),
            conversion_check=False,
            ref_count=1,
            release_names=(seq_name, dict_name),
            emit=emit,
            context=context,
        )


def generateBuiltinDictCode(to_name, expression, emit, context):
    with withObjectCodeTemporaryAssignment(
        to_name, "dict_value", expression, emit, context
    ) as value_name:
        _generateBuiltinDictValueCode(
            to_name=value_name, expression=expression, emit=emit, context=context
        )


def generateBuiltinFrozendictCode(to_name, expression, emit, context):
    dict_name = context.allocateTempName("frozendict_dict")

    _generateBuiltinDictValueCode(
        to_name=dict_name, expression=expression, emit=emit, context=context
    )

    getCAPIObjectCode(
        to_name=to_name,
        capi="PyFrozenDict_New",
        arg_names=(dict_name,),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        ref_count=1,
        release_names=(dict_name,),
        emit=emit,
        context=context,
    )


def generateDictionaryCreationCode(to_name, expression, emit, context):
    with withObjectCodeTemporaryAssignment(
        to_name, "dict_result", expression, emit, context
    ) as value_name:
        getDictionaryCreationCode(
            to_name=value_name,
            pairs=expression.subnode_pairs,
            emit=emit,
            context=context,
        )


def _hasOnlyUnicodeKeys(pairs):
    for pair in pairs:
        key_node = pair.getKeyNode()

        if (
            not key_node.isCompileTimeConstant()
            or key_node.getCompileTimeConstantType() is not unicode
        ):
            return False

    return True


def getDictionaryCreationCode(to_name, pairs, emit, context):
    with withBorrowedValueScope(context):
        _getDictionaryCreationCode(
            to_name=to_name, pairs=pairs, emit=emit, context=context
        )


def _getDictSetItemName(value_needs_release):
    if value_needs_release:
        return (
            "DICT_SET_ITEM_UNTRACKED1" if python_version >= 0x3E0 else "DICT_SET_ITEM1"
        )

    return "DICT_SET_ITEM_UNTRACKED" if python_version >= 0x3E0 else "DICT_SET_ITEM"


def _emitDictSetItemCode(
    to_name,
    dict_key_name,
    dict_value_name,
    key_needs_release,
    value_needs_release,
    needs_check,
    emit,
    context,
):
    set_item_name = _getDictSetItemName(value_needs_release)

    infallible = not needs_check
    res_name = None

    if infallible:
        emit(
            "%s_INFALLIBLE(tstate, %s, %s, %s);"
            % (set_item_name, to_name, dict_key_name, dict_value_name)
        )
    else:
        res_name = context.getBoolResName()

        emit(
            "%s = %s(tstate, %s, %s, %s);"
            % (res_name, set_item_name, to_name, dict_key_name, dict_value_name)
        )

    if key_needs_release:
        emit("Py_DECREF(%s);" % dict_key_name)

    context.unregisterBorrowedValue(dict_key_name)
    context.unregisterBorrowedValue(dict_value_name)

    if not infallible:
        getErrorExitBoolCode(
            condition="%s == false" % res_name,
            needs_check=needs_check,
            emit=emit,
            context=context,
        )


def _emitDictSetItemFromArrayCode(
    to_name, dict_items_name, pair_index, needs_check, emit, context
):
    set_item_name = _getDictSetItemName(value_needs_release=False)

    key_code = "%s[%d]" % (dict_items_name, pair_index * 2)
    value_code = "%s[%d]" % (dict_items_name, pair_index * 2 + 1)

    if not needs_check:
        emit(
            "%s_INFALLIBLE(tstate, %s, %s, %s);"
            % (set_item_name, to_name, key_code, value_code)
        )
    else:
        res_name = context.getBoolResName()

        emit(
            "%s = %s(tstate, %s, %s, %s);"
            % (res_name, set_item_name, to_name, key_code, value_code)
        )

        getErrorExitBoolCode(
            condition="%s == false" % res_name,
            needs_check=needs_check,
            emit=emit,
            context=context,
        )


def _getDictItemsReleaseCode(dict_items_name, item_count, use_xdecref, emit):
    emit(
        "Nuitka_ObjectArray_%s(%s, %d);"
        % ("XDECREF" if use_xdecref else "DECREF", dict_items_name, item_count)
    )


def _generateStagedDictionaryItemsCode(dict_items_name, pairs, emit, context):
    dict_element_name = context.allocateTempName("dict_element")

    for count, pair in enumerate(pairs):
        for index, expression in (
            (count * 2, pair.getKeyNode()),
            (count * 2 + 1, pair.getValueNode()),
        ):
            generateExpressionCode(
                to_name=dict_element_name,
                expression=expression,
                emit=emit,
                context=context,
            )

            checkDeferredReleaseUse(
                usage="dict",
                tmp_name=dict_element_name,
                context=context,
                detail=expression.getSourceReference().getAsString(),
            )

            if context.needsCleanup(dict_element_name):
                context.removeCleanupTempName(dict_element_name)
                emit(
                    "Nuitka_ObjectArray_SET_ITEM(%s, %d, %s);"
                    % (dict_items_name, index, dict_element_name)
                )
            else:
                emit(
                    "Nuitka_ObjectArray_SET_ITEM0(%s, %d, %s);"
                    % (dict_items_name, index, dict_element_name)
                )

            context.unregisterBorrowedValue(dict_element_name)


def _getStagedDictionaryCreationCode(to_name, pairs, is_hashable_key, emit, context):
    assert not context.needsCleanup(to_name)

    needs_exception_exit = not all(is_hashable_key) or any(
        pair.mayRaiseException(BaseException) for pair in pairs
    )

    if needs_exception_exit:
        exception_target = context.allocateLabel("dict_build_exception")
        outer_exception_target = context.allocateLabel("dict_build_exception_pass")
        old_exception_target = context.setExceptionEscape(exception_target)

    with withSubCollector(emit, context) as staged_emit:
        dict_items_name = context.allocateTempName(
            "dict_items", type_name="PyObject *[%d]" % (len(pairs) * 2)
        )

        if needs_exception_exit:
            staged_emit(
                "memset(%s, 0, sizeof(%s));" % (dict_items_name, dict_items_name)
            )
            staged_emit("%s = NULL;" % to_name)

        _generateStagedDictionaryItemsCode(
            dict_items_name=dict_items_name,
            pairs=pairs,
            emit=staged_emit,
            context=context,
        )

        staged_emit("%s = MAKE_DICT_PRESIZED(tstate, %d);" % (to_name, len(pairs)))

        for count in range(len(pairs)):
            _emitDictSetItemFromArrayCode(
                to_name=to_name,
                dict_items_name=dict_items_name,
                pair_index=count,
                needs_check=not is_hashable_key[count],
                emit=staged_emit,
                context=context,
            )

        _getDictItemsReleaseCode(
            dict_items_name=dict_items_name,
            item_count=len(pairs) * 2,
            use_xdecref=False,
            emit=staged_emit,
        )

        if needs_exception_exit:
            staged_emit("// Exception handling pass through code for dict_build:")
            staged_emit("if (0) {")
            getLabelCode(exception_target, staged_emit)
            staged_emit("Py_XDECREF(%s);" % to_name)
            staged_emit("%s = NULL;" % to_name)
            _getDictItemsReleaseCode(
                dict_items_name=dict_items_name,
                item_count=len(pairs) * 2,
                use_xdecref=True,
                emit=staged_emit,
            )
            getGotoCode(outer_exception_target, staged_emit)
            staged_emit("}")

    if needs_exception_exit:
        context.setExceptionEscape(old_exception_target)

        emit("// Exception handling pass through code for dict_build:")
        emit("if (0) {")
        getLabelCode(outer_exception_target, emit)

        release_code = getErrorExitReleaseCode(context)
        if release_code:
            emit(release_code)

        getGotoCode(old_exception_target, emit)
        emit("}")

    context.addCleanupTempName(to_name)


def _getDictionaryCreationCode(to_name, pairs, emit, context):
    # pylint: disable=too-many-locals

    pairs_count = len(pairs)
    assert pairs_count > 0

    is_hashable_key = [pair.isKeyKnownToBeHashable() for pair in pairs]

    # Since Python 3.5, dict displays evaluate all keys and values before
    # hashing/inserting any keys into the dictionary.
    if (
        python_version >= 0x350
        and pairs_count > 1
        and any(
            pair.mayKeyHaveHashSideEffects() or not pair.isKeyCompileTimeConstant()
            for pair in pairs[:-1]
        )
    ):
        _getStagedDictionaryCreationCode(
            to_name=to_name,
            pairs=pairs,
            is_hashable_key=is_hashable_key,
            emit=emit,
            context=context,
        )
        return

    # Unique per dictionary, they might be nested, but used for all of them.
    dict_key_name = context.allocateTempName("dict_key")
    dict_value_name = context.allocateTempName("dict_value")

    if all(is_hashable_key):
        for pair in pairs[1:]:
            if pair.mayRaiseException(BaseException):
                needs_exception_exit = True
                break
        else:
            needs_exception_exit = False
    else:
        needs_exception_exit = True

    def generateValueCode(dict_value_name, pair):
        value_node = pair.getValueNode()

        generateExpressionCode(
            to_name=dict_value_name,
            expression=value_node,
            emit=emit,
            context=context,
        )

        checkDeferredReleaseUse(
            usage="dict",
            tmp_name=dict_value_name,
            context=context,
            detail=value_node.getSourceReference().getAsString(),
        )

    # TODO: There must be a way to avoid using a node like getKeyNode does, to
    # create the pair creation code, maybe this kind of virtual constants can
    # be asked, but then this code should be shared.
    def generateKeyCode(dict_key_name, pair):
        key_node = pair.getKeyNode()

        generateExpressionCode(
            to_name=dict_key_name,
            expression=key_node,
            emit=emit,
            context=context,
        )

        checkDeferredReleaseUse(
            usage="dict",
            tmp_name=dict_key_name,
            context=context,
            detail=key_node.getSourceReference().getAsString(),
        )

    def generatePairCode(pair, key_may_escape):
        # Strange as it is, CPython 3.5 and before evaluated the key/value pairs
        # strictly in order, but for each pair, the value first.
        if python_version < 0x350:
            generateValueCode(dict_value_name, pair)
            promoteBorrowedValue(
                value_name=dict_value_name,
                later_expressions=(pair.getKeyNode(),),
                emit=emit,
                context=context,
            )
            generateKeyCode(dict_key_name, pair)
        else:
            generateKeyCode(dict_key_name, pair)
            promoteBorrowedValue(
                value_name=dict_key_name,
                later_expressions=(pair.getValueNode(),),
                emit=emit,
                context=context,
            )
            generateValueCode(dict_value_name, pair)

        if (
            key_may_escape
            or pair.mayKeyHaveHashSideEffects()
            or (pairs_count > 1 and not pair.isKeyCompileTimeConstant())
        ):
            key_may_escape = True
            promoteBorrowedValueForControlFlowEscape(
                value_name=dict_key_name, emit=emit, context=context
            )
            promoteBorrowedValueForControlFlowEscape(
                value_name=dict_value_name, emit=emit, context=context
            )

        key_needs_release = context.needsCleanup(dict_key_name)
        if key_needs_release:
            context.removeCleanupTempName(dict_key_name)

        value_needs_release = context.needsCleanup(dict_value_name)
        if value_needs_release:
            context.removeCleanupTempName(dict_value_name)

        return key_needs_release, value_needs_release, key_may_escape

    key_needs_release, value_needs_release, key_may_escape = generatePairCode(
        pairs[0], False
    )

    if python_version >= 0x3B0 and _hasOnlyUnicodeKeys(pairs):
        emit("%s = MAKE_DICT_PRESIZED_UNICODE(tstate, %d);" % (to_name, pairs_count))
    else:
        emit("%s = MAKE_DICT_PRESIZED(tstate, %d);" % (to_name, pairs_count))

    with withCleanupFinally(
        "dict_build", to_name, needs_exception_exit, emit, context
    ) as guarded_emit:
        emit = guarded_emit

        for count, pair in enumerate(pairs):
            if count > 0:
                key_needs_release, value_needs_release, key_may_escape = (
                    generatePairCode(pair, key_may_escape)
                )

            _emitDictSetItemCode(
                to_name=to_name,
                dict_key_name=dict_key_name,
                dict_value_name=dict_value_name,
                key_needs_release=key_needs_release,
                value_needs_release=value_needs_release,
                needs_check=not is_hashable_key[count],
                emit=emit,
                context=context,
            )


def generateDictOperationUpdateCode(statement, emit, context):
    value_arg_name = context.allocateTempName("dictupdate_value", unique=True)
    generateExpressionCode(
        to_name=value_arg_name,
        expression=statement.subnode_value,
        emit=emit,
        context=context,
    )
    promoteBorrowedValue(
        value_name=value_arg_name,
        later_expressions=(statement.subnode_dict_arg,),
        emit=emit,
        context=context,
    )

    dict_arg_name = context.allocateTempName("dictupdate_dict", unique=True)
    generateExpressionCode(
        to_name=dict_arg_name,
        expression=statement.subnode_dict_arg,
        emit=emit,
        context=context,
    )

    with context.withCurrentSourceCodeReference(statement.getSourceReference()):
        emit("assert(PyDict_Check(%s));" % dict_arg_name)
        getCAPIErrorCode(
            capi="DICT_UNPACK_FROM",
            arg_names=("tstate", dict_arg_name, value_arg_name),
            may_raise=statement.mayRaiseExceptionOperation(),
            release_names=(dict_arg_name, value_arg_name),
            res_type="int_nonzero",
            emit=emit,
            context=context,
        )


def generateDictOperationItemCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_GET_ITEM_WITH_ERROR",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationGet2Code(to_name, expression, emit, context):
    dict_name, key_name = generateChildExpressionsCode(
        expression=expression, emit=emit, context=context
    )

    with withObjectCodeTemporaryAssignment(
        to_name, "dict_value", expression, emit, context
    ) as value_name:
        emit(
            renderTemplateFromString(
                r"""
{% if expression.known_hashable_key %}
%(value_name)s = DICT_GET_ITEM1(tstate, %(dict_name)s, %(key_name)s);
if (%(value_name)s == NULL) {
{% else %}
%(value_name)s = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, %(dict_name)s, %(key_name)s);
if (%(value_name)s == NULL && !HAS_ERROR_OCCURRED(tstate)) {
{% endif %}
    %(value_name)s = Py_None;
    Py_INCREF_IMMORTAL(%(value_name)s);
}
""",
                expression=expression,
            )
            % {
                "value_name": value_name,
                "dict_name": dict_name,
                "key_name": key_name,
            }
        )

        getErrorExitCode(
            check_name=value_name,
            release_names=(dict_name, key_name),
            needs_check=not expression.known_hashable_key,
            emit=emit,
            context=context,
        )

        context.addCleanupTempName(value_name)


def generateDictOperationGet3Code(to_name, expression, emit, context):
    dict_name, key_name, default_name = generateChildExpressionsCode(
        expression=expression, emit=emit, context=context
    )

    with withObjectCodeTemporaryAssignment(
        to_name, "dict_value", expression, emit, context
    ) as value_name:
        emit(
            renderTemplateFromString(
                r"""
{% if expression.known_hashable_key %}
%(value_name)s = DICT_GET_ITEM1(tstate, %(dict_name)s, %(key_name)s);
if (%(value_name)s == NULL) {
{% else %}
%(value_name)s = DICT_GET_ITEM_WITH_HASH_ERROR1(tstate, %(dict_name)s, %(key_name)s);
if (%(value_name)s == NULL && !HAS_ERROR_OCCURRED(tstate)) {
{% endif %}
    %(value_name)s = %(default_name)s;
    Py_INCREF(%(value_name)s);
}

""",
                expression=expression,
            )
            % {
                "value_name": value_name,
                "dict_name": dict_name,
                "key_name": key_name,
                "default_name": default_name,
            }
        )

        getErrorExitCode(
            check_name=value_name,
            release_names=(dict_name, key_name, default_name),
            needs_check=not expression.known_hashable_key,
            emit=emit,
            context=context,
        )

        context.addCleanupTempName(value_name)


def generateDictOperationSetdefault2Code(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_SETDEFAULT2",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationSetdefault3Code(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_SETDEFAULT3",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationPop2Code(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_POP2",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationPop3Code(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_POP3",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationPopitemCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_POPITEM",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def _generateDictOperationUpdateCommonCode(
    dict_name, iterable_name, release_dict, expression, emit, context
):
    res_name = context.getIntResName()

    emit("assert(PyDict_Check(%s));" % dict_name)

    emit(
        renderTemplateFromString(
            r"""
{% if has_keys_attribute == None %}
{% if is_python2 %}
if (HAS_ATTR_BOOL(tstate, %(iterable_name)s, const_str_plain_keys)) {
    %(res_name)s = DICT_UPDATE_FROM(tstate, %(dict_name)s, %(iterable_name)s);
} else {
    %(res_name)s = DICT_UPDATE_FROM_SEQ(tstate, %(dict_name)s, %(iterable_name)s);
}
{% else %}
%(res_name)s = HAS_ATTR_BOOL2(tstate, %(iterable_name)s, const_str_plain_keys);

if (%(res_name)s == 1) {
    %(res_name)s = DICT_UPDATE_FROM(tstate, %(dict_name)s, %(iterable_name)s);
} else if (%(res_name)s == 0) {
    %(res_name)s = DICT_UPDATE_FROM_SEQ(tstate, %(dict_name)s, %(iterable_name)s);
}
{% endif %}
{% elif has_keys_attribute == True %}
    %(res_name)s = DICT_UPDATE_FROM(tstate, %(dict_name)s, %(iterable_name)s);
{% else %}
    %(res_name)s = DICT_UPDATE_FROM_SEQ(tstate, %(dict_name)s, %(iterable_name)s);
{% endif %}
""",
            has_keys_attribute=expression.subnode_iterable.isKnownToHaveAttribute(
                "keys"
            ),
            is_python2=python_version < 0x300,
        )
        % {
            "res_name": res_name,
            "dict_name": dict_name,
            "iterable_name": iterable_name,
        }
    )

    if release_dict:
        release_names = (dict_name, iterable_name)
    else:
        release_names = (iterable_name,)

    getErrorExitBoolCode(
        condition="%s != 0" % res_name,
        release_names=release_names,
        needs_check=expression.mayRaiseExceptionOperation(),
        emit=emit,
        context=context,
    )


def generateDictOperationUpdate2Code(to_name, expression, emit, context):
    dict_name, iterable_name = generateChildExpressionsCode(
        expression=expression, emit=emit, context=context
    )

    _generateDictOperationUpdateCommonCode(
        dict_name=dict_name,
        iterable_name=iterable_name,
        release_dict=True,
        expression=expression,
        emit=emit,
        context=context,
    )

    assignConstantNoneResult(to_name, emit, context)


def generateDictOperationUpdate3Code(to_name, expression, emit, context):
    dict_name = generateChildExpressionCode(
        expression=expression.subnode_dict_arg, emit=emit, context=context
    )

    emit("assert(PyDict_Check(%s));" % dict_name)

    if expression.isExpressionDictOperationUpdate3():
        iterable_name = generateChildExpressionCode(
            expression=expression.subnode_iterable, emit=emit, context=context
        )

        _generateDictOperationUpdateCommonCode(
            dict_name=dict_name,
            iterable_name=iterable_name,
            release_dict=False,
            expression=expression,
            emit=emit,
            context=context,
        )

    dict_key_name = context.allocateTempName("dictupdate3_key")
    dict_value_name = context.allocateTempName("dictupdate3_value")

    for pair in expression.subnode_pairs:
        generateExpressionCode(
            to_name=dict_key_name,
            expression=pair.getKeyNode(),
            emit=emit,
            context=context,
        )

        generateExpressionCode(
            to_name=dict_value_name,
            expression=pair.getValueNode(),
            emit=emit,
            context=context,
        )

        if pair.isKnownToBeHashable():
            emit(
                "DICT_SET_ITEM_INFALLIBLE(tstate, %s, %s, %s);"
                % (dict_name, dict_key_name, dict_value_name)
            )

            getReleaseCodes(
                (dict_key_name, dict_value_name), emit=emit, context=context
            )
        else:
            res_name = context.getBoolResName()

            emit(
                "%s = DICT_SET_ITEM(tstate, %s, %s, %s);"
                % (res_name, dict_name, dict_key_name, dict_value_name)
            )

            getErrorExitBoolCode(
                condition="%s == false" % res_name,
                needs_check=True,
                release_names=(dict_key_name, dict_value_name),
                emit=emit,
                context=context,
            )

    getReleaseCode(
        release_name=dict_name,
        emit=emit,
        context=context,
    )

    assignConstantNoneResult(to_name, emit, context)


def generateMappingKeysIteratorCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi=(
            "DICT_MAPPING_KEYS_ITERATOR_315"
            if expression.isExpressionMappingKeysIteratorSince315()
            else "DICT_MAPPING_KEYS_ITERATOR"
        ),
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictCheckBuiltinIterationCode(to_name, expression, emit, context):
    generateCAPIBoolCode(
        to_name=to_name,
        capi="DICT_CHECK_BUILTIN_ITERATION",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        res_type="bool",
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictSubclassCopyCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_SUBCLASS_COPY",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationCopyCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_COPY",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationClearCode(to_name, expression, emit, context):
    generateCAPIObjectCode0(
        to_name=None,
        capi="DICT_CLEAR",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )

    assignConstantNoneResult(to_name, emit, context)


def generateDictOperationItemsCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_ITEMS",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationIteritemsCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_ITERITEMS",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationViewitemsCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_VIEWITEMS",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationKeysCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_KEYS",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationIterkeysCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_ITERKEYS",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationViewkeysCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_VIEWKEYS",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationValuesCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_VALUES",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationFromkeysRefCode(to_name, expression, emit, context):
    # TODO: Could also be done with generic code derived from a method object.

    with withObjectCodeTemporaryAssignment(
        to_name, "dict_fromkeys_function_ref", expression, emit, context
    ) as result_name:
        emit("%s = dict_builtin_fromkeys;" % result_name)


def generateDictOperationFromkeys2Code(to_name, expression, emit, context):
    (iterable_name,) = generateChildExpressionsCode(
        expression=expression, emit=emit, context=context
    )

    with withObjectCodeTemporaryAssignment(
        to_name, "dict_fromkeys_value", expression, emit, context
    ) as result_name:
        getCallCodePosArgsQuick(
            to_name=result_name,
            called_name="dict_builtin_fromkeys",
            expression=expression,
            arg_names=(iterable_name,),
            emit=emit,
            context=context,
        )


def generateDictOperationFromkeys3Code(to_name, expression, emit, context):
    iterable_name, value_name = generateChildExpressionsCode(
        expression=expression, emit=emit, context=context
    )

    with withObjectCodeTemporaryAssignment(
        to_name, "dict_fromkeys_value", expression, emit, context
    ) as result_name:
        getCallCodePosArgsQuick(
            to_name=result_name,
            called_name="dict_builtin_fromkeys",
            expression=expression,
            arg_names=(iterable_name, value_name),
            emit=emit,
            context=context,
        )


def generateDictOperationItervaluesCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_ITERVALUES",
        tstate=True,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationViewvaluesCode(to_name, expression, emit, context):
    generateCAPIObjectCode(
        to_name=to_name,
        capi="DICT_VIEWVALUES",
        tstate=False,
        arg_desc=makeArgDescFromExpression(expression),
        may_raise=expression.mayRaiseExceptionOperation(),
        conversion_check=decideConversionCheckNeeded(to_name, expression),
        source_ref=expression.getCompatibleSourceReference(),
        emit=emit,
        context=context,
    )


def generateDictOperationInCode(to_name, expression, emit, context):
    if expression.isExpressionDictOperationHaskey():
        dict_name, key_name = generateChildExpressionsCode(
            expression=expression, emit=emit, context=context
        )
    else:
        key_name, dict_name = generateChildExpressionsCode(
            expression=expression, emit=emit, context=context
        )

    getCAPIBoolCode(
        to_name=to_name,
        capi="DICT_HAS_ITEM",
        arg_names=("tstate", dict_name, key_name),
        may_raise=expression.mayRaiseExceptionOperation(),
        inverted=expression.isExpressionDictOperationNotIn(),
        release_names=(dict_name, key_name),
        emit=emit,
        context=context,
    )


def generateDictOperationSetCode(statement, emit, context):
    value_arg_name = context.allocateTempName("dictset_value", unique=True)
    generateExpressionCode(
        to_name=value_arg_name,
        expression=statement.subnode_value,
        emit=emit,
        context=context,
    )
    promoteBorrowedValue(
        value_name=value_arg_name,
        later_expressions=(statement.subnode_dict_arg, statement.subnode_key),
        emit=emit,
        context=context,
    )

    dict_arg_name = context.allocateTempName("dictset_dict", unique=True)
    generateExpressionCode(
        to_name=dict_arg_name,
        expression=statement.subnode_dict_arg,
        emit=emit,
        context=context,
    )
    promoteBorrowedValue(
        value_name=dict_arg_name,
        later_expressions=(statement.subnode_key,),
        emit=emit,
        context=context,
    )

    key_arg_name = context.allocateTempName("dictset_key", unique=True)
    generateExpressionCode(
        to_name=key_arg_name,
        expression=statement.subnode_key,
        emit=emit,
        context=context,
    )
    context.setCurrentSourceCodeReference(statement.getSourceReference())

    if statement.subnode_key.isKnownToBeHashable():
        emit("""\
assert(PyDict_CheckExact(%s));
DICT_SET_ITEM_INFALLIBLE(tstate, %s, %s, %s);
""" % (dict_arg_name, dict_arg_name, key_arg_name, value_arg_name))

        getReleaseCodes(
            (value_arg_name, dict_arg_name, key_arg_name), emit=emit, context=context
        )
    else:
        emit("assert(PyDict_CheckExact(%s));" % dict_arg_name)
        getCAPIErrorCode(
            capi="DICT_SET_ITEM",
            arg_names=("tstate", dict_arg_name, key_arg_name, value_arg_name),
            may_raise=True,
            release_names=(value_arg_name, dict_arg_name, key_arg_name),
            emit=emit,
            context=context,
        )


def generateDictOperationSetCodeKeyValue(statement, emit, context):
    key_arg_name = context.allocateTempName("dictset38_key")
    generateExpressionCode(
        to_name=key_arg_name,
        expression=statement.subnode_key,
        emit=emit,
        context=context,
    )
    promoteBorrowedValue(
        value_name=key_arg_name,
        later_expressions=(statement.subnode_value, statement.subnode_dict_arg),
        emit=emit,
        context=context,
    )

    value_arg_name = context.allocateTempName("dictset38_value")
    generateExpressionCode(
        to_name=value_arg_name,
        expression=statement.subnode_value,
        emit=emit,
        context=context,
    )
    promoteBorrowedValue(
        value_name=value_arg_name,
        later_expressions=(statement.subnode_dict_arg,),
        emit=emit,
        context=context,
    )

    dict_arg_name = context.allocateTempName("dictset38_dict")
    generateExpressionCode(
        to_name=dict_arg_name,
        expression=statement.subnode_dict_arg,
        emit=emit,
        context=context,
    )

    context.setCurrentSourceCodeReference(statement.getSourceReference())

    if statement.subnode_key.isKnownToBeHashable():
        emit("""\
assert(PyDict_CheckExact(%s));
DICT_SET_ITEM_INFALLIBLE(tstate, %s, %s, %s);
""" % (dict_arg_name, dict_arg_name, key_arg_name, value_arg_name))

        getReleaseCodes(
            (value_arg_name, dict_arg_name, key_arg_name), emit=emit, context=context
        )
    else:
        emit("assert(PyDict_CheckExact(%s));" % dict_arg_name)
        getCAPIErrorCode(
            capi="DICT_SET_ITEM",
            arg_names=("tstate", dict_arg_name, key_arg_name, value_arg_name),
            may_raise=True,
            release_names=(value_arg_name, dict_arg_name, key_arg_name),
            emit=emit,
            context=context,
        )


def generateDictOperationRemoveCode(statement, emit, context):
    generateCAPIErrorCode(
        capi="DICT_REMOVE_ITEM",
        tstate=True,
        arg_desc=makeArgDescFromExpression(statement),
        may_raise=statement.mayRaiseExceptionOperation(),
        source_ref=(
            statement.subnode_key.getSourceReference()
            if states.is_full_compat
            else statement.getSourceReference()
        ),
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
