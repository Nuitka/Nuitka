#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Reformulation of dictionary creations."""

from nuitka.nodes.DictionaryNodes import (
    StatementDictOperationUpdate,
    makeExpressionMakeDict,
    makeExpressionMakeDictOrConstant,
)
from nuitka.nodes.FunctionNodes import (
    ExpressionFunctionRef,
    makeExpressionFunctionCall,
    makeExpressionFunctionCreation,
)
from nuitka.nodes.KeyValuePairNodes import (
    makeExpressionKeyValuePair,
    makeExpressionKeyValuePairConstantKey,
    makeExpressionPairs,
)
from nuitka.nodes.StatementNodes import StatementExpressionOnly
from nuitka.PythonVersions import python_version

from .ComplexCallHelperFunctions import (
    getFunctionCallHelperDictionaryMerge,
    getFunctionCallHelperDictionaryValidate,
)
from .InternalModule import internal_source_ref, onceDecorator
from .ReformulationSequenceCreation import (
    makeContainerUnpackingCall,
    makeContainerUnpackingHelper,
    makeIncrementalUnpackingOutline,
)
from .TreeHelpers import buildNode, buildNodeTuple


def buildDictionaryNode(provider, node, source_ref):
    if python_version >= 0x350:
        for key in node.keys:
            if key is None:
                return buildDictionaryUnpacking(
                    provider=provider,
                    keys=node.keys,
                    values=node.values,
                    source_ref=source_ref,
                )

    return makeExpressionMakeDictOrConstant(
        pairs=makeExpressionPairs(
            keys=buildNodeTuple(provider, node.keys, source_ref),
            values=buildNodeTuple(provider, node.values, source_ref),
        ),
        user_provided=True,
        source_ref=source_ref,
    )


@onceDecorator
def _getDictUnpackingHelper():
    return makeContainerUnpackingHelper(
        helper_name="_unpack_dict",
        result_var_name="dict",
        empty_constant={},
        make_update_statement=lambda result_ref, item_ref: StatementDictOperationUpdate(
            dict_arg=result_ref,
            value=item_ref,
            source_ref=internal_source_ref,
        ),
    )


def buildDictionaryUnpackingArgs(provider, keys, values, source_ref):
    result = []

    for key, value in zip(keys, values):
        # TODO: We could be a lot cleverer about the dictionaries for non-starred
        # arguments, but lets get this to work first.
        if key is None:
            result.append(buildNode(provider, value, source_ref))
        elif type(key) is str:
            result.append(
                makeExpressionMakeDict(
                    pairs=(
                        makeExpressionKeyValuePairConstantKey(
                            key=key,
                            value=buildNode(provider, value, source_ref),
                        ),
                    ),
                    source_ref=source_ref,
                )
            )
        else:
            result.append(
                makeExpressionMakeDict(
                    pairs=(
                        makeExpressionKeyValuePair(
                            key=buildNode(provider, key, source_ref),
                            value=buildNode(provider, value, source_ref),
                        ),
                    ),
                    source_ref=source_ref,
                )
            )

    return tuple(result)


def _buildDictionaryUnpackingGroups(provider, keys, values, source_ref):
    """Build the same consecutive literal groups as CPython's BUILD_MAP."""

    pairs = []
    first = True

    for key, value in zip(keys, values):
        if key is None:
            if first or pairs:
                yield makeExpressionMakeDictOrConstant(
                    pairs=tuple(pairs), user_provided=True, source_ref=source_ref
                )
                pairs = []
                first = False

            yield buildNode(provider, value, source_ref)
        elif type(key) is str:
            pairs.append(
                makeExpressionKeyValuePairConstantKey(
                    key=key, value=buildNode(provider, value, source_ref)
                )
            )
        else:
            pairs.append(
                makeExpressionKeyValuePair(
                    key=buildNode(provider, key, source_ref),
                    value=buildNode(provider, value, source_ref),
                )
            )

    if first or pairs:
        yield makeExpressionMakeDictOrConstant(
            pairs=tuple(pairs), user_provided=True, source_ref=source_ref
        )


def _buildIncrementalDictionaryUnpacking(
    provider, keys, values, make_update_statement, source_ref
):
    groups = _buildDictionaryUnpackingGroups(
        provider=provider, keys=keys, values=values, source_ref=source_ref
    )

    initial = next(groups)

    def makeUpdates(makeResultRef):
        for group in groups:
            yield make_update_statement(makeResultRef(), group)

    return makeIncrementalUnpackingOutline(
        provider=provider,
        name="dict_unpacking",
        initial=initial,
        make_updates=makeUpdates,
        source_ref=source_ref,
    )


def _makeKeywordUnpackingHelperCall(helper, values, source_ref):
    return makeExpressionFunctionCall(
        function=makeExpressionFunctionCreation(
            function_ref=ExpressionFunctionRef(
                function_body=helper(), source_ref=source_ref
            ),
            defaults=(),
            kw_defaults=None,
            annotations=None,
            type_params=None,
            source_ref=source_ref,
        ),
        values=values,
        source_ref=source_ref,
    )


def buildKeywordUnpacking(provider, called, keys, values, source_ref, check_strings):
    """Merge each keyword group immediately, with call duplicate diagnostics."""

    def makeUpdate(target, group):
        return StatementExpressionOnly(
            expression=_makeKeywordUnpackingHelperCall(
                helper=getFunctionCallHelperDictionaryMerge,
                values=(called.makeClone(), target, group),
                source_ref=group.getSourceReference(),
            ),
            source_ref=group.getSourceReference(),
        )

    result = _buildIncrementalDictionaryUnpacking(
        provider=provider,
        keys=keys,
        values=values,
        make_update_statement=makeUpdate,
        source_ref=source_ref,
    )

    if check_strings:
        result = _makeKeywordUnpackingHelperCall(
            helper=getFunctionCallHelperDictionaryValidate,
            values=(called, result),
            source_ref=source_ref,
        )

    return result


def buildDictionaryUnpacking(provider, keys, values, source_ref):
    if python_version >= 0x390:
        return _buildIncrementalDictionaryUnpacking(
            provider=provider,
            keys=keys,
            values=values,
            make_update_statement=lambda target, group: StatementDictOperationUpdate(
                dict_arg=target, value=group, source_ref=group.getSourceReference()
            ),
            source_ref=source_ref,
        )
    else:
        helper_args = buildDictionaryUnpackingArgs(provider, keys, values, source_ref)

        return makeContainerUnpackingCall(
            helper_function=_getDictUnpackingHelper(),
            helper_args=helper_args,
            source_ref=source_ref,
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
