#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Variable closure taking.

This is the completion of variable object completion. The variables were not
immediately resolved to be bound to actual scopes, but are only now.

Only after this is executed, variable reference nodes can be considered
complete.
"""

from nuitka.nodes.FunctionNodes import MaybeLocalVariableUsage
from nuitka.nodes.LocalsDictNodes import (
    ExpressionClassMappingVariableRefOrFallback,
    ExpressionLocalsVariableRef,
    ExpressionLocalsVariableRefOrFallback,
    StatementLocalsDictOperationDel,
    StatementLocalsDictOperationSet,
)
from nuitka.nodes.NodeMakingHelpers import (
    makeConstantReplacementNode,
    mergeStatements,
)
from nuitka.nodes.OperatorNodes import makeExpressionOperationBinaryInplace
from nuitka.nodes.VariableAssignNodes import makeStatementAssignmentVariable
from nuitka.nodes.VariableDelNodes import makeStatementDelVariable
from nuitka.nodes.VariableRefNodes import (
    ExpressionTempVariableRef,
    ExpressionVariableRef,
    makeExpressionVariableRef,
)
from nuitka.plugins.Hooks import getVariableConstantValue
from nuitka.PythonVersions import (
    getErrorMessageExecWithNestedFunction,
    python_version,
)
from nuitka.Variables import isSharedAmongScopes, releaseSharedScopeInformation

from .Operations import VisitorNoopMixin, visitTree
from .ReformulationFunctionStatements import addFunctionVariableReleases
from .ReformulationTryFinallyStatements import makeTryFinallyReleaseStatement
from .SyntaxErrors import raiseSyntaxError


def _getClassBodyForDeferredScope(provider):
    """Return the enclosing class body if provider is an annotation scope in it.

    Annotation scopes (type aliases, type variables, and deferred annotations)
    resolve names in the class namespace first, unlike normal nested functions.
    """
    current = provider
    seen_annotation_scope = False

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
                # A normal function is a boundary, class variables are not
                # visible in it.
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


def _addModuleVariableToClosureChain(provider, variable):
    """Add a module variable to the closure chain up to the module.

    Needed when a module variable is used as a fallback in a class body,
    because each enclosing variable provider's trace collection must know it.
    """
    while not provider.isCompiledPythonModule():
        provider.addClosureVariable(variable)
        provider = provider.getParentVariableProvider()


# Note: We do the variable scope assignment, as an extra step from tree
# building, because tree building creates the tree without any consideration of
# evaluation order. And the ordered way these visitors are entered, will ensure
# this order.

# The main complexity is that there are two ways of visiting. One where variable
# lookups are to be done immediately, and one where it is delayed. This is
# basically class vs. function scope handling.


class VariableClosureLookupVisitorPhase1(VisitorNoopMixin):
    """Variable closure phase 1: Find assignments and early closure references.

    In class context, a reference to a variable must be obeyed immediately,
    so that "variable = variable" takes first "variable" as a closure and
    then adds a new local "variable" to override it from there on. For the
    not early closure case of a function, this will not be done and only
    assignments shall add local variables, and references will be ignored
    until phase 2.
    """

    @staticmethod
    def _handleNonLocal(node):
        for (
            non_local_names,
            user_provided,
            source_ref,
        ) in node.consumeNonlocalDeclarations():
            for non_local_name in non_local_names:
                variable = node.takeVariableForClosure(variable_name=non_local_name)

                if variable.isModuleVariable() and user_provided:
                    raiseSyntaxError(
                        "no binding for nonlocal '%s' found" % (non_local_name),
                        source_ref,
                    )

                if node.isExpressionClassBodyBase() and non_local_name == "__class__":
                    pass
                else:
                    node.getLocalsScope().registerClosureVariable(variable)

                variable.addVariableUser(node)

    @staticmethod
    def _handleQualnameSetup(node):
        if node.qualname_setup is not None:
            provider = node.qualname_provider

            while provider.isExpressionOutlineFunction():
                provider = provider.getParentVariableProvider()

            if node.isExpressionClassBodyBase():
                class_variable_name, qualname_assign = node.qualname_setup

                if provider.hasProvidedVariable(class_variable_name):
                    class_variable = provider.getVariableForReference(
                        class_variable_name
                    )

                    if class_variable.isModuleVariable():
                        qualname_node = qualname_assign.subnode_source

                        new_node = makeConstantReplacementNode(
                            constant=class_variable.getName(),
                            node=qualname_node,
                            user_provided=True,
                        )

                        parent = qualname_node.parent
                        qualname_node.finalize()
                        parent.replaceChild(qualname_node, new_node)

                        node.qualname_provider = node.getParentModule()
            else:
                if provider.hasProvidedVariable(node.qualname_setup):
                    function_variable = provider.getVariableForReference(
                        node.qualname_setup
                    )

                    if function_variable.isModuleVariable():
                        node.qualname_provider = node.getParentModule()

            # TODO: Actually for nested global classes, this approach
            # may not work, as their "qualname" will be wrong. In that
            # case a dedicated node for "qualname" references might be
            # needed.

            node.qualname_setup = None

    @staticmethod
    def _shouldUseLocalsDict(provider, variable_name):
        return provider.isExpressionClassBodyBase() and (
            not provider.hasProvidedVariable(variable_name)
            or provider.getProvidedVariable(variable_name).getOwner() is provider
        )

    @classmethod
    def _makeClassBodyVariableRef(cls, node, provider):
        variable_name = node.getVariableName()

        if not node.needsFallback():
            return ExpressionLocalsVariableRef(
                locals_scope=provider.getLocalsScope(),
                variable_name=variable_name,
                source_ref=node.source_ref,
            )

        # Names bound in the class body use LOAD_NAME with a fallback to the
        # module, not to a closure variable.
        if provider.getLocalsScope().hasBoundVariableName(variable_name) and (
            not provider.hasProvidedVariable(variable_name)
            or provider.getProvidedVariable(variable_name).getOwner() is provider
        ):
            variable = provider.getParentModule().getVariableForReference(
                variable_name=variable_name
            )

            _addModuleVariableToClosureChain(provider=provider, variable=variable)
        elif (
            provider.hasProvidedVariable(variable_name)
            and provider.getProvidedVariable(variable_name).getOwner() is provider
        ):
            # A class body's own implicit '__class__' cell is only visible to
            # nested scopes; references directly in the class body resolve in
            # the enclosing scope instead.
            variable = provider.getParentVariableProvider().getVariableForClosure(
                variable_name=variable_name
            )
            provider.addClosureVariable(variable)
        else:
            variable = provider.getVariableForReference(variable_name=variable_name)

        variable.addVariableUser(provider)

        return ExpressionLocalsVariableRefOrFallback(
            locals_scope=provider.getLocalsScope(),
            variable_name=variable_name,
            fallback=makeExpressionVariableRef(
                variable=variable,
                locals_scope=provider.getLocalsScope(),
                source_ref=node.source_ref,
            ),
            source_ref=node.source_ref,
        )

    def onLeaveNode(self, node):
        if node.isStatementAssignmentVariableName():
            variable_name = node.getVariableName()
            provider = node.provider

            # Classes always assign to locals dictionary except for closure
            # variables taken.
            if self._shouldUseLocalsDict(provider, variable_name):
                if node.subnode_source.isExpressionOperationInplace():
                    temp_scope = provider.allocateTempScope("class_inplace")

                    tmp_variable = provider.allocateTempVariable(
                        temp_scope=temp_scope, name="value", temp_type="object"
                    )

                    statements = mergeStatements(
                        statements=(
                            makeStatementAssignmentVariable(
                                variable=tmp_variable,
                                source=node.subnode_source.subnode_left,
                                source_ref=node.source_ref,
                            ),
                            makeTryFinallyReleaseStatement(
                                provider=provider,
                                tried=(
                                    makeStatementAssignmentVariable(
                                        variable=tmp_variable,
                                        source=makeExpressionOperationBinaryInplace(
                                            left=ExpressionTempVariableRef(
                                                variable=tmp_variable,
                                                source_ref=node.source_ref,
                                            ),
                                            right=node.subnode_source.subnode_right,
                                            operator=node.subnode_source.getOperator(),
                                            source_ref=node.source_ref,
                                        ),
                                        source_ref=node.source_ref,
                                    ),
                                    StatementLocalsDictOperationSet(
                                        locals_scope=provider.getLocalsScope(),
                                        variable_name=variable_name,
                                        source=ExpressionTempVariableRef(
                                            variable=tmp_variable,
                                            source_ref=node.source_ref,
                                        ),
                                        source_ref=node.source_ref,
                                    ),
                                ),
                                variables=(tmp_variable,),
                                source_ref=node.source_ref,
                            ),
                        )
                    )

                    node.parent.replaceStatement(node, statements)

                else:
                    new_node = StatementLocalsDictOperationSet(
                        locals_scope=provider.getLocalsScope(),
                        variable_name=variable_name,
                        source=node.subnode_source,
                        source_ref=node.source_ref,
                    )

                    node.parent.replaceChild(node, new_node)
            else:
                variable = provider.getVariableForAssignment(
                    variable_name=variable_name
                )

                new_node = makeStatementAssignmentVariable(
                    variable=variable,
                    source=node.subnode_source,
                    source_ref=node.source_ref,
                )

                variable.addVariableUser(provider)

                if variable.isModuleVariable():
                    if node.getParentVariableProvider() is not provider:
                        node.getParentVariableProvider().addClosureVariable(variable)

                node.parent.replaceChild(node, new_node)

            del node.parent
            del node.provider
        elif node.isStatementDelVariableName():
            variable_name = node.getVariableName()

            provider = node.provider

            if self._shouldUseLocalsDict(provider, variable_name):
                # Classes always assign to locals dictionary except for closure
                # variables taken.
                new_node = StatementLocalsDictOperationDel(
                    locals_scope=provider.getLocalsScope(),
                    variable_name=variable_name,
                    tolerant=node.tolerant,
                    source_ref=node.source_ref,
                )
            else:
                variable = provider.getVariableForAssignment(
                    variable_name=variable_name
                )

                new_node = makeStatementDelVariable(
                    variable=variable,
                    tolerant=node.tolerant,
                    source_ref=node.source_ref,
                )

                variable.addVariableUser(provider)

            parent = node.parent
            node.finalize()

            parent.replaceChild(node, new_node)

    def onEnterNode(self, node):
        # pylint: disable=too-many-branches

        if node.isExpressionVariableNameRef():
            # Check if a plugin wants to provide a compile-time constant
            # value for this variable reference, before any scope resolution.
            constant_value = getVariableConstantValue(
                module_name=node.getParentModule().getFullName(),
                variable_name=node.getVariableName(),
            )

            if constant_value is not None:
                new_node = makeConstantReplacementNode(
                    constant=constant_value,
                    node=node,
                    user_provided=True,
                )

                parent = node.parent
                node.finalize()

                parent.replaceChild(node, new_node)
                return

            provider = node.provider

            if provider.isExpressionClassBodyBase():
                new_node = self._makeClassBodyVariableRef(node=node, provider=provider)

                parent = node.parent
                node.finalize()

                parent.replaceChild(node, new_node)
        elif node.isExpressionTempVariableRef():
            if node.getVariable().getOwner() != node.getParentVariableProvider():
                node.getParentVariableProvider().addClosureVariable(node.getVariable())
        elif node.isExpressionGeneratorObjectBody():
            if python_version >= 0x300:
                self._handleNonLocal(node)
                self._handleQualnameSetup(node)
        elif (
            node.isExpressionCoroutineObjectBody()
            or node.isExpressionAsyncgenObjectBody()
            or node.isExpressionClassMappingBody()
        ):
            self._handleNonLocal(node)
            self._handleQualnameSetup(node)
        elif node.isExpressionFunctionBody():
            if python_version >= 0x300:
                self._handleNonLocal(node)
                self._handleQualnameSetup(node)
        elif node.isStatementLoopBreak() or node.isStatementLoopContinue():
            current = node

            while True:
                current = current.getParent()

                if current.isStatementLoop():
                    break

                if current.isParentVariableProvider():
                    if node.isStatementLoopContinue():
                        message = "'continue' not properly in loop"
                    else:
                        message = "'break' outside loop"

                    raiseSyntaxError(message, node.getSourceReference())


class VariableClosureLookupVisitorPhase2(VisitorNoopMixin):
    """Variable closure phase 2: Find assignments and references.

    In class context, a reference to a variable must be obeyed immediately,
    so that "variable = variable" takes first "variable" as a closure and
    then adds a new local "variable" to override it from there on.

    So, assignments for early closure, accesses will already have a
    variable set now, the others, only in this phase.
    """

    @staticmethod
    def _attachVariable(node, provider):
        variable_name = node.getVariableName()

        variable = provider.getVariableForReference(variable_name=variable_name)

        # Need to catch functions with "exec" and closure variables not allowed.
        if python_version < 0x300 and provider.isExpressionFunctionBodyBase():
            if variable.getOwner() is not provider:
                # Explicit globals are fine.
                if (
                    not variable.isModuleVariable()
                    or not provider.hasProvidedVariable(variable_name)
                    or variable.getOwner()
                    is not provider.getProvidedVariable(variable_name).getOwner()
                ):
                    parent_provider = provider.getParentVariableProvider()

                    while parent_provider.isExpressionClassBodyBase():
                        parent_provider = parent_provider.getParentVariableProvider()

                    if (
                        parent_provider.isExpressionFunctionBody()
                        and parent_provider.isUnqualifiedExec()
                    ):
                        raiseSyntaxError(
                            getErrorMessageExecWithNestedFunction()
                            % parent_provider.getName(),
                            node.getSourceReference(),
                            display_line=False,  # Wrong line anyway
                        )

        if variable.isModuleVariable():
            owner = node.getParentVariableProvider()

            while owner is not provider:
                owner.addClosureVariable(variable)

                owner = owner.getParentVariableProvider()

        return variable

    def _makeTypeParamsClassVariableRef(self, node, provider, class_body):
        assert node.needsFallback(), node
        variable_name = node.getVariableName()

        # In CPython, an explicit 'global' in the enclosing class body bypasses
        # the class dict for names not shadowed by this type-parameter scope.
        if (
            not provider.hasProvidedVariable(variable_name)
            and class_body.hasProvidedVariable(variable_name)
            and class_body.getProvidedVariable(variable_name).isModuleVariable()
        ):
            variable = class_body.getParentModule().getVariableForReference(
                variable_name=variable_name
            )
            _addModuleVariableToClosureChain(provider=provider, variable=variable)
            variable.addVariableUser(provider)

            return makeExpressionVariableRef(
                variable=variable,
                locals_scope=provider.getLocalsScope(),
                source_ref=node.source_ref,
            )

        # PEP 695 annotation scopes inside a class body check the enclosing
        # class namespace first; names bound in that class fall back to module
        # globals (unless provided by this type-parameter scope).
        if (
            not provider.hasProvidedVariable(variable_name)
            and class_body.getLocalsScope().hasBoundVariableName(variable_name)
            and not class_body.hasProvidedVariable(variable_name)
        ):
            variable = class_body.getParentModule().getVariableForReference(
                variable_name=variable_name
            )

            _addModuleVariableToClosureChain(provider=provider, variable=variable)
        else:
            variable = self._attachVariable(node, provider)

        variable.addVariableUser(provider)

        return ExpressionLocalsVariableRefOrFallback(
            locals_scope=class_body.getLocalsScope(),
            variable_name=variable_name,
            fallback=makeExpressionVariableRef(
                variable=variable,
                locals_scope=provider.getLocalsScope(),
                source_ref=node.source_ref,
            ),
            source_ref=node.source_ref,
        )

    def _makeDeferredClassVariableRef(self, node, provider, class_body):
        variable_name = node.getVariableName()

        # In CPython, an explicit 'global' in the enclosing class body takes
        # precedence over both the class dict and any inner type parameter.
        if (
            class_body.hasProvidedVariable(variable_name)
            and class_body.getProvidedVariable(variable_name).isModuleVariable()
        ):
            variable = class_body.getParentModule().getVariableForReference(
                variable_name=variable_name
            )
            _addModuleVariableToClosureChain(provider=provider, variable=variable)
            variable.addVariableUser(provider)

            return makeExpressionVariableRef(
                variable=variable,
                locals_scope=provider.getLocalsScope(),
                source_ref=node.source_ref,
            )

        # In CPython, names bound in the enclosing class body emit
        # LOAD_FROM_DICT_OR_GLOBALS (falling back to module globals rather than
        # any closure variable or type parameter), while unbound names emit
        # LOAD_FROM_DICT_OR_DEREF or LOAD_FROM_DICT_OR_GLOBALS.
        has_class_binding = class_body.getLocalsScope().hasBoundVariableName(
            variable_name
        ) and (
            not class_body.hasProvidedVariable(variable_name)
            or class_body.getProvidedVariable(variable_name).getOwner() is class_body
        )

        if has_class_binding and not provider.hasProvidedVariable(variable_name):
            variable = class_body.getParentModule().getVariableForReference(
                variable_name=variable_name
            )
            _addModuleVariableToClosureChain(provider=provider, variable=variable)
        else:
            variable = self._attachVariable(node, provider)

        variable.addVariableUser(provider)

        if not variable.isModuleVariable() and variable.getOwner() is provider:
            return makeExpressionVariableRef(
                variable=variable,
                locals_scope=provider.getLocalsScope(),
                source_ref=node.source_ref,
            )

        class_dict_variable = class_body.deferred_class_dict

        # The class namespace needs to be a closure variable of all deferred
        # scopes in between.
        current = provider

        while current is not class_body:
            if current.isExpressionFunctionBody():
                current.addClosureVariable(class_dict_variable)
                class_dict_variable.addVariableUser(current)

            current = current.getParentVariableProvider()

        return ExpressionClassMappingVariableRefOrFallback(
            mapping=ExpressionVariableRef(
                variable=class_dict_variable, source_ref=node.source_ref
            ),
            fallback=makeExpressionVariableRef(
                variable=variable,
                locals_scope=provider.getLocalsScope(),
                source_ref=node.source_ref,
            ),
            variable_name=variable_name,
            source_ref=node.source_ref,
        )

    def onEnterNode(self, node):
        if node.isExpressionVariableNameRef():
            provider = node.provider

            if (
                provider.isExpressionOutlineFunction()
                and provider.hasFlag("type_params")
                and provider.getParentVariableProvider().isExpressionClassBodyBase()
            ):
                new_node = self._makeTypeParamsClassVariableRef(
                    node=node,
                    provider=provider,
                    class_body=provider.getParentVariableProvider(),
                )
            else:
                class_body = _getClassBodyForDeferredScope(provider)

                if (
                    class_body is not None
                    and class_body.deferred_class_dict is not None
                ):
                    new_node = self._makeDeferredClassVariableRef(
                        node=node,
                        provider=provider,
                        class_body=class_body,
                    )
                else:
                    try:
                        variable = self._attachVariable(node, provider)
                    except MaybeLocalVariableUsage:
                        variable_name = node.getVariableName()

                        new_node = ExpressionLocalsVariableRefOrFallback(
                            locals_scope=provider.getLocalsScope(),
                            variable_name=variable_name,
                            fallback=makeExpressionVariableRef(
                                variable=node.getParentModule().getVariableForReference(
                                    variable_name
                                ),
                                locals_scope=provider.getLocalsScope(),
                                source_ref=node.source_ref,
                            ),
                            source_ref=node.source_ref,
                        )
                    else:
                        new_node = makeExpressionVariableRef(
                            variable=variable,
                            locals_scope=provider.getLocalsScope(),
                            source_ref=node.source_ref,
                        )

                        variable.addVariableUser(provider)

            parent = node.parent
            node.finalize()

            parent.replaceChild(node, new_node)


class VariableClosureLookupVisitorPhase3(VisitorNoopMixin):
    """Variable closure phase 3: Find errors and complete frame variables.

    In this phase, we can do some fix-ups and find errors. We might e.g.
    detect that a "del" was executed on a shared variable, which is not
    allowed for Python 2.x, so it must be caught. The parsing wouldn't do
    that.

    Also, frame objects for functions should learn their variable names.
    """

    def __init__(self, provider):
        self.provider = provider

    def onEnterNode(self, node):
        if python_version < 0x300 and node.isStatementDelVariable():
            variable = node.getVariable()

            if not variable.isModuleVariable() and isSharedAmongScopes(variable):
                raiseSyntaxError(
                    """\
can not delete variable '%s' referenced in nested scope""" % (variable.getName()),
                    node.getSourceReference(),
                )

            return

        if node.isStatementsFrame():
            node.updateLocalNames()
            return

        if node.isExpressionFunctionBodyBase():
            addFunctionVariableReleases(node)

            # Python3 is influenced by the mere use of a variable named as
            # "super". So we need to prepare ability to take closure.
            if node.hasFlag("has_super"):
                if not node.hasVariableName("__class__"):
                    class_var = node.takeVariableForClosure("__class__")
                    class_var.addVariableUser(node)

                    node.getLocalsScope().registerClosureVariable(class_var)
                    while node != class_var.getOwner():
                        node = node.getParentVariableProvider()
                        node.getLocalsScope().registerClosureVariable(class_var)

            return

        # Re-specialize generic variable assignments whose source was an
        # unresolved variable name reference during tree building.
        if node.isStatementAssignmentVariableGeneric():
            source = node.subnode_source

            if (
                source.isCompileTimeConstant()
                or source.isExpressionVariableRefOrTempVariableRef()
                or source.hasVeryTrustedValue()
                or source.getTypeShape().isShapeIterator()
            ):
                new_node = makeStatementAssignmentVariable(
                    source=node.subnode_source,
                    variable=node.variable,
                    variable_version=node.variable_version,
                    source_ref=node.source_ref,
                )

                assert (
                    not new_node.isStatementAssignmentVariableGeneric()
                ), node.source_ref

                node.parent.replaceChild(
                    node,
                    new_node,
                )

                return


def completeVariableClosures(tree):
    visitors = (
        VariableClosureLookupVisitorPhase1(),
        VariableClosureLookupVisitorPhase2(),
        VariableClosureLookupVisitorPhase3(tree),
    )

    for visitor in visitors:
        visitTree(tree, visitor)

    # Only used to detect syntax errors.
    releaseSharedScopeInformation(tree)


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
