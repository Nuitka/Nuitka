#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nodes for functions and their creations.

Creating a CPython function object via 'ExpressionFunctionCreation' is optional
when a function is only called directly.
"""

import inspect
import re

from nuitka.Constants import isConstantKnownRuntimeImmortal, isMutable
from nuitka.optimizations.TraceCollections import (
    TraceCollectionFunction,
    TraceCollectionPureFunction,
    withChangeIndicationsTo,
)
from nuitka.PythonVersions import python_version
from nuitka.specs.ParameterSpecs import (
    ParameterSpec,
    TooManyArguments,
    matchCall,
)
from nuitka.States import states
from nuitka.Tracing import optimization_logger, printError
from nuitka.tree.Extractions import (
    getClonedProvider,
    updateVariableUsage,
    withClonedProvider,
)
from nuitka.tree.Operations import VisitorNoopMixin, visitTree
from nuitka.tree.SourceHandling import readSourceLines
from nuitka.tree.TreeHelpers import makeDictCreationOrConstant2
from nuitka.utils.CStrings import decodePythonIdentifierFromC
from nuitka.Variables import updateVariablesFromCollection

from .ChildrenHavingMixins import (
    ChildrenExpressionFunctionBodyBaseMixin,
    ChildrenExpressionFunctionCallMixin,
    ChildrenExpressionFunctionCreationMixin,
    ChildrenExpressionFunctionCreationOldMixin,
)
from .CodeObjectSpecs import CodeObjectSpec
from .ContainerMakingNodes import makeExpressionMakeTupleOrConstant
from .ExpressionBases import ExpressionBase, ExpressionNoSideEffectsMixin
from .FutureSpecs import fromFlags
from .IndicatorMixins import (
    EntryPointMixin,
    MarkUnoptimizedFunctionIndicatorMixin,
)
from .LocalsScopes import getLocalsDictHandle
from .NodeBases import (
    ClosureGiverNodeMixin,
    ClosureTakerMixin,
    SideEffectsFromChildrenMixin,
)
from .NodeMakingHelpers import (
    makeRaiseExceptionReplacementExpressionFromInstance,
    wrapExpressionWithSideEffects,
)
from .shapes.BuiltinTypeShapes import tshape_function


class MaybeLocalVariableUsage(Exception):
    pass


class ExpressionFunctionBodyBase(
    ClosureTakerMixin,
    ClosureGiverNodeMixin,
    ChildrenExpressionFunctionBodyBaseMixin,
    ExpressionBase,
):
    # TODO: The code_prefix should be a class attribute instead.
    __slots__ = (
        "provider",
        "taken",
        "name",
        "code_prefix",
        "code_name",
        "uuids",
        "temp_variables",
        "temp_scopes",
        "preserver_id",
        "flags",
        "needs_c_code",
        "variable_user_variables",
    )

    if python_version >= 0x300:
        __slots__ += ("qualname_provider", "non_local_declarations")

    named_children = ("body|optional+setter",)

    def __init__(self, provider, name, body, code_prefix, flags, source_ref):
        while provider.isExpressionOutlineBody():
            provider = provider.getParentVariableProvider()

        ChildrenExpressionFunctionBodyBaseMixin.__init__(
            self,
            body=body,
        )

        ClosureTakerMixin.__init__(self, provider=provider)

        ClosureGiverNodeMixin.__init__(
            self,
            name=name,
            code_prefix=code_prefix,
        )

        ExpressionBase.__init__(self, source_ref)

        # Special things, "has_super" indicates presence of "super" in variable
        # usage, which modifies some behaviors.
        self.flags = flags or None

        self.needs_c_code = False
        self.variable_user_variables = None

        # Hack: This allows some APIs to work although this is not yet
        # officially a child yet. Important during building.
        self.parent = provider

        if python_version >= 0x300:
            # Python3: Might be overridden by global statement on the class name.
            # TODO: Make this class only code.
            self.qualname_provider = provider

            self.non_local_declarations = None

    def getCloneArgs(self):
        result = ChildrenExpressionFunctionBodyBaseMixin.getCloneArgs(self)
        result["name"] += "_clone"

        return result

    def finalize(self):
        self.removeVariableUsers()
        ChildrenExpressionFunctionBodyBaseMixin.finalize(self)

    def registerVariableUser(self, variable):
        if self.variable_user_variables is None:
            self.variable_user_variables = set()

        self.variable_user_variables.add(variable)

    def unregisterVariableUser(self, variable):
        if self.variable_user_variables is not None:
            self.variable_user_variables.discard(variable)

            if not self.variable_user_variables:
                self.variable_user_variables = None

    def removeVariableUsers(self):
        if self.variable_user_variables is not None:
            for variable in tuple(self.variable_user_variables):
                variable.removeVariableUser(self)

            self.variable_user_variables = None

    def updateTakenVariablesTranslations(self, variable_translations):
        old_taken = self.taken
        new_taken = set(
            variable_translations.get(variable, variable) for variable in old_taken
        )

        for variable in old_taken - new_taken:
            variable.removeVariableUser(self)

        self.taken = new_taken

        for variable in new_taken:
            variable.addVariableUser(self)

    @staticmethod
    def isExpressionFunctionBodyBase():
        return True

    def getEntryPoint(self):
        """Entry point for code.

        Normally ourselves. Only outlines will refer to their parent which
        technically owns them.
        """

        return self

    def needsReturnExit(self):
        """Does a return of the function body need an exit point.

        This is not the case if no return can complete, e.g. when all of them
        are contained in a 'finally' block that raises.
        """

        body = self.subnode_body

        return body is not None and body.mayReturn()

    def getContainingClassDictCreation(self):
        current = self

        while not current.isCompiledPythonModule():
            if current.isExpressionClassBodyBase():
                return current

            current = current.getParentVariableProvider()

        return None

    def hasFlag(self, flag):
        return self.flags is not None and flag in self.flags

    def markAsNeedsCCode(self):
        self.needs_c_code = True

    def needsCCode(self):
        return self.needs_c_code

    def addFlag(self, flag):
        if self.flags is None:
            self.flags = set()

        if isinstance(self.flags, frozenset):
            self.flags = set(self.flags)

        self.flags.add(flag)

    def discardFlag(self, flag):
        if self.flags is not None:
            if isinstance(self.flags, frozenset):
                self.flags = set(self.flags)

            self.flags.discard(flag)

    @staticmethod
    def isEarlyClosure():
        """Early closure taking means immediate binding of references.

        Normally it's good to lookup name references immediately, but not for
        functions. In case of a function body it is not allowed to do that,
        because a later assignment needs to be queried first. Nodes need to
        indicate via this if they would like to resolve references at the same
        time as assignments.
        """

        return False

    def getLocalsScope(self):
        return self.locals_scope

    # TODO: Dubious function doing to distinct things, should be moved to users.
    def hasVariableName(self, variable_name):
        return self.locals_scope.hasProvidedVariable(
            variable_name
        ) or self.hasTempVariable(variable_name)

    def getProvidedVariables(self):
        if self.locals_scope is not None:
            return self.locals_scope.getProvidedVariables()
        else:
            return ()

    def getLocalVariables(self):
        return [
            variable
            for variable in self.getProvidedVariables()
            if variable.isLocalVariable()
        ]

    def getUserLocalVariables(self):
        return [
            variable
            for variable in self.getProvidedVariables()
            if variable.isLocalVariable() and not variable.isParameterVariable()
            if variable.getOwner() is self
        ]

    def getOutlineLocalVariables(self):
        result = []

        outlines = self.getTraceCollection().getOutlineFunctions()

        if outlines is None:
            return result

        for outline in outlines:
            result.extend(outline.getUserLocalVariables())

        return result

    def removeClosureVariable(self, variable):
        assert not variable.isParameterVariable() or variable.getOwner() is not self

        self.locals_scope.unregisterClosureVariable(variable)

        self.taken.remove(variable)
        variable.removeVariableUser(self)

        self.code_object.removeFreeVarname(variable.getName())

    def removeModuleVariable(self, variable):
        assert variable.isModuleVariable()

        self.taken.remove(variable)
        variable.removeVariableUser(self)

    def hasClosureVariable(self, variable):
        return variable in self.taken

    def getVariableForAssignment(self, variable_name):
        if self.hasProvidedVariable(variable_name):
            result = self.getProvidedVariable(variable_name)
        elif self.hasTakenVariable(variable_name):
            result = self.getTakenVariable(variable_name)
        else:
            result = self.getProvidedVariable(variable_name)

        return result

    def registerVariableBinding(self, variable_name):
        """Register a name bound in this scope during tree building.

        This makes function locals known before early closure lookups of
        class bodies are resolved. Nonlocal names are left for phase 1 to
        take from their provider.
        """

        if not self.hasProvidedVariable(
            variable_name
        ) and not self.hasNonlocalDeclaration(variable_name):
            self.getProvidedVariable(variable_name)

    def getVariableForReference(self, variable_name):
        if self.hasProvidedVariable(variable_name):
            result = self.getProvidedVariable(variable_name)
        else:
            result = self.getClosureVariable(variable_name=variable_name)

            # Remember that we need that closure variable for something, so
            # we don't create it again all the time.
            # TODO: Why is this done inconsistently in function or locals scope.
            if result.isModuleVariable():
                self.addClosureVariable(result)
            else:
                self.locals_scope.registerClosureVariable(result)

            entry_point = self.getEntryPoint()

            # For "exec" containing/star import containing, we raise this exception to indicate
            # that instead of merely a variable, to be assigned, we need to replace with locals
            # dict access.
            if (
                python_version < 0x300
                and not entry_point.isExpressionClassBodyBase()
                and not entry_point.isPythonMainModule()
                and result.isModuleVariable()
                and entry_point.isUnoptimized()
            ):
                raise MaybeLocalVariableUsage

        return result

    def getVariableForClosure(self, variable_name):
        if self.hasProvidedVariable(variable_name):
            return self.getProvidedVariable(variable_name)

        return self.takeVariableForClosure(variable_name)

    def takeVariableForClosure(self, variable_name):
        result = self.provider.getVariableForClosure(variable_name)
        self.taken.add(result)
        return result

    def createProvidedVariable(self, variable_name):
        assert self.locals_scope, self

        return self.locals_scope.getLocalVariable(
            variable_name=variable_name, owner=self
        )

    def addNonlocalsDeclaration(self, names, user_provided, source_ref):
        """Add a nonlocal declared name.

        This happens during tree building, and is a Python3 only
        feature. We remember the names for later use through
        'consumeNonlocalDeclarations'.
        """
        if self.non_local_declarations is None:
            self.non_local_declarations = []

        self.non_local_declarations.append((names, user_provided, source_ref))

    def hasNonlocalDeclaration(self, variable_name):
        """Check if a name is declared nonlocal before declarations are consumed."""

        if python_version < 0x300 or self.non_local_declarations is None:
            return False

        for names, _user_provided, _source_ref in self.non_local_declarations:
            if variable_name in names:
                return True

        return False

    def consumeNonlocalDeclarations(self):
        result = self.non_local_declarations or ()
        self.non_local_declarations = None
        return result

    def getFunctionName(self):
        return self.name

    def getFunctionQualname(self):
        """Function '__qualname__' (introduced in CPython 3.3)."""

        function_name = self.getFunctionName()

        if python_version < 0x300:
            qualname_provider = self.getParentVariableProvider()
        else:
            qualname_provider = self.qualname_provider

        return qualname_provider.getChildQualname(function_name)

    def computeExpression(self, trace_collection):
        assert False

        return self, None, None

    def mayRaiseException(self, exception_type):
        body = self.subnode_body

        if body is None:
            return False
        else:
            return self.subnode_body.mayRaiseException(exception_type)

    def getFunctionInlineCost(self, values):
        """Cost of inlining this function with given arguments, or 'None' if not possible."""

        # pylint: disable=no-self-use,unused-argument
        return None

    def optimizeUnusedClosureVariables(self):
        """Gets called once module is complete, to consider giving up on closure variables."""

        # TODO: Use "self" in the future avoiding this uncertainty
        assert self.trace_collection.owner is self

        for closure_variable in self.getClosureVariables():
            # Need to take closure of those either way
            if (
                closure_variable.isParameterVariable()
                and self.isExpressionGeneratorObjectBody()
            ):
                continue

            if closure_variable.hasEmptyTracesFor(self.trace_collection.owner):
                self.trace_collection.signalChange(
                    "var_usage",
                    self.source_ref,
                    message="Remove unused closure variable '%s'."
                    % closure_variable.getName(),
                )

                self.removeClosureVariable(closure_variable)

    def optimizeUnusedVeryTrustedModuleVariables(self, very_trusted_module_variables):
        for module_variable in very_trusted_module_variables:
            if module_variable not in self.taken:
                continue

            if not module_variable.hasEmptyTracesFor(self.trace_collection.owner):
                continue

            self.trace_collection.signalChange(
                "var_usage",
                self.source_ref,
                message="Remove unused module variable '%s'."
                % module_variable.getName(),
            )

            self.removeModuleVariable(module_variable)

    def optimizeVariableReleases(self):
        for parameter_variable in self.getParameterVariablesWithManualRelease():
            read_only = parameter_variable.hasNoWritingTraces()

            if read_only:
                self.trace_collection.signalChange(
                    "var_usage",
                    self.source_ref,
                    message="Schedule removal releases of unassigned parameter variable '%s'."
                    % parameter_variable.getName(),
                )

                self.removeVariableReleases(parameter_variable)


class ExpressionFunctionEntryPointBase(EntryPointMixin, ExpressionFunctionBodyBase):
    __slots__ = ("trace_collection", "code_object", "locals_scope", "auto_release")

    def __init__(
        self, provider, name, code_object, code_prefix, flags, auto_release, source_ref
    ):
        ExpressionFunctionBodyBase.__init__(
            self,
            provider=provider,
            name=name,
            code_prefix=code_prefix,
            flags=flags,
            body=None,
            source_ref=source_ref,
        )

        EntryPointMixin.__init__(self)

        self.code_object = code_object

        provider.getParentModule().addFunction(self)

        if flags is not None and "has_exec" in flags:
            locals_kind = "python2_function_exec"
        else:
            locals_kind = "python_function"

        self.locals_scope = getLocalsDictHandle(
            "locals_%s" % self.getCodeName(), locals_kind, self
        )

        self.auto_release = auto_release or None

    def makeClone(self):
        assert False, self

    def getDetails(self):
        return {
            "provider": self.provider,
            "name": self.name,
            "code_object": self.code_object,
            "flags": None if self.flags is None else set(self.flags),
            "auto_release": (
                None if self.auto_release is None else set(self.auto_release)
            ),
        }

    def getDetailsForDisplay(self):
        result = {
            "name": self.getFunctionName(),
            "provider": self.provider.getCodeName(),
            "flags": self.flags,
            "auto_release": tuple(sorted(self.auto_release or ())),
        }

        if self.code_object:
            result.update(self.code_object.getDetails())

        return result

    def getCodeObject(self):
        return self.code_object

    def getChildQualname(self, function_name):
        return self.getFunctionQualname() + ".<locals>." + function_name

    def computeFunctionRaw(self, trace_collection):
        trace_collection = TraceCollectionFunction(
            parent=trace_collection,
            function_body=self,
            old_collection=self.trace_collection,
        )
        old_collection = self.setTraceCollection(trace_collection)

        self.computeFunction(trace_collection)

        updateVariablesFromCollection(old_collection, trace_collection, self.source_ref)

    def computeFunction(self, trace_collection):
        statements_sequence = self.subnode_body

        # TODO: Lift this restriction to only functions here and it code generation.
        if statements_sequence is not None and self.isExpressionFunctionBody():
            if statements_sequence.subnode_statements[0].isStatementReturnNone():
                statements_sequence.finalize()
                self.setChildBody(None)

                statements_sequence = None

        if statements_sequence is not None:
            result = statements_sequence.computeStatementsSequence(
                trace_collection=trace_collection
            )

            if result is not statements_sequence:
                self.setChildBody(result)

        self.trace_collection.performDelayedWork()

    def removeVariableReleases(self, variable):
        assert variable in self.locals_scope.providing.values(), (self, variable)

        if self.auto_release is None:
            self.auto_release = set()

        self.auto_release.add(variable)

    def getParameterVariablesWithManualRelease(self):
        """Return parameter variables that still use explicit release statements."""
        return tuple(
            variable
            for variable in self.locals_scope.getProvidedVariables()
            if not self.auto_release or variable not in self.auto_release
            if variable.isParameterVariable()
            if variable.getOwner() is self
        )

    def isAutoReleaseVariable(self, variable):
        return self.auto_release is not None and variable in self.auto_release

    def getFunctionVariablesWithAutoReleases(self):
        if self.auto_release is None:
            return ()

        return tuple(
            variable
            for variable in self.locals_scope.getProvidedVariables()
            if variable in self.auto_release
        )

    @staticmethod
    def getConstantReturnValue():
        """Return '(True, constant_value)' if common constant-return C code can be used, else '(False, False)'."""
        return False, False


class ExpressionFunctionBody(
    ExpressionNoSideEffectsMixin,
    MarkUnoptimizedFunctionIndicatorMixin,
    ExpressionFunctionEntryPointBase,
):
    # TODO: There should be more special ones than this general type in order to
    # not cover exec ones in the same object.

    kind = "EXPRESSION_FUNCTION_BODY"

    __slots__ = (
        "unoptimized_locals",
        "unqualified_exec",
        "doc",
        "needs_creation",
        "needs_direct",
        "cross_module_use",
        "parameters",
    )

    if python_version >= 0x300:
        __slots__ += ("qualname_setup",)

    def __init__(
        self,
        provider,
        name,
        code_object,
        doc,
        parameters,
        flags,
        auto_release,
        code_prefix,
        source_ref,
    ):
        ExpressionFunctionEntryPointBase.__init__(
            self,
            provider=provider,
            name=name,
            code_object=code_object,
            code_prefix=code_prefix,
            flags=flags,
            auto_release=auto_release,
            source_ref=source_ref,
        )

        MarkUnoptimizedFunctionIndicatorMixin.__init__(self, flags)

        self.doc = doc
        self.needs_creation = False
        self.needs_direct = False
        self.cross_module_use = False

        if python_version >= 0x300:
            self.qualname_setup = None

        self.parameters = parameters
        self.parameters.setOwner(self)

        for variable in self.parameters.getAllVariables():
            self.locals_scope.registerProvidedVariable(variable)

    def getDetails(self):
        result = ExpressionFunctionEntryPointBase.getDetails(self)
        result["doc"] = self.doc
        result["parameters"] = self.parameters
        result["code_prefix"] = self.code_prefix

        return result

    def getDetailsForDisplay(self):
        result = {
            "name": self.getFunctionName(),
            "provider": self.provider.getCodeName(),
            "flags": self.flags,
        }

        result.update(self.parameters.getDetails())

        if self.code_object:
            result.update(self.code_object.getDetails())

        if self.doc is not None:
            result["doc"] = self.doc

        return result

    @classmethod
    def fromXML(cls, provider, source_ref, **args):
        assert provider is not None

        parameter_spec_args = {}
        code_object_args = {}
        other_args = {}

        for key, value in args.items():
            if key.startswith("ps_"):
                parameter_spec_args[key] = value
            elif key.startswith("co_"):
                code_object_args[key] = value
            elif key == "code_flags":
                code_object_args["future_spec"] = fromFlags(args["code_flags"])
            else:
                other_args[key] = value

        parameters = ParameterSpec.fromDetails(**parameter_spec_args)
        code_object = CodeObjectSpec(**code_object_args)

        # The empty doc string and no doc string are distinguished by presence. The
        # most common case is going to be not present.
        if "doc" not in other_args:
            other_args["doc"] = None

        return cls(
            provider=provider,
            parameters=parameters,
            code_object=code_object,
            source_ref=source_ref,
            **other_args
        )

    @staticmethod
    def isExpressionFunctionBody():
        return True

    def getParent(self):
        assert False

    def getDoc(self):
        return self.doc

    def getParameters(self):
        return self.parameters

    def needsCreation(self):
        return self.needs_creation

    def markAsNeedsCreation(self):
        self.needs_creation = True

    def needsDirectCall(self):
        return self.needs_direct

    def markAsDirectlyCalled(self):
        self.needs_direct = True

    def isCrossModuleUsed(self):
        return self.cross_module_use

    def markAsCrossModuleUsed(self):
        self.cross_module_use = True

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        # TODO: Until we have something to re-order the arguments, we need to
        # skip this. For the immediate need, we avoid this complexity, as a
        # re-ordering will be needed.

        assert False, self

    @staticmethod
    def isCompileTimeConstant():
        # TODO: It's actually pretty much compile time accessible maybe, but that
        # would require extra effort.
        return False

    # TODO: This is an overload that contradicts no side effects, this might be
    # used by outside code, not removed, but we should investigate this.
    def mayRaiseException(self, exception_type):
        body = self.subnode_body

        return body is not None and body.mayRaiseException(exception_type)

    def getConstantReturnValue(self):
        body = self.subnode_body

        if body is None:
            return True, None

        first_statement = body.subnode_statements[0]

        if first_statement.isStatementReturnConstant():
            constant_value = first_statement.getConstant()

            # TODO: For mutable constants, we could also have something, but it would require an indicator
            # flag to make a deep copy. On Python 3.12+, generic constant return uses
            # Py_INCREF_IMMORTAL so the constant must also be immortal.
            if (
                isConstantKnownRuntimeImmortal(constant_value)
                if python_version >= 0x3C0
                else not isMutable(constant_value)
            ):
                return True, constant_value
            else:
                return False, False
        else:
            return False, False


class ExpressionFunctionPureBody(ExpressionFunctionBody):
    kind = "EXPRESSION_FUNCTION_PURE_BODY"

    __slots__ = ("optimization_done",)

    def __init__(
        self,
        provider,
        name,
        code_object,
        doc,
        parameters,
        flags,
        auto_release,
        code_prefix,
        source_ref,
    ):
        ExpressionFunctionBody.__init__(
            self,
            provider=provider,
            name=name,
            code_object=code_object,
            doc=doc,
            parameters=parameters,
            flags=flags,
            auto_release=auto_release,
            code_prefix=code_prefix,
            source_ref=source_ref,
        )

        self.optimization_done = False

    def computeFunctionRaw(self, trace_collection):
        if self.optimization_done:
            for function_body in self.trace_collection.getUsedFunctions():
                trace_collection.onUsedFunction(function_body)

            return

        def mySignal(tag, source_ref, change_desc):
            if states.is_verbose:
                optimization_logger.info(
                    "{source_ref} : {tags} : {message}".format(
                        source_ref=source_ref.getAsString(),
                        tags=tag,
                        message=(
                            change_desc()
                            if inspect.isfunction(change_desc)
                            else change_desc
                        ),
                    )
                )

            tags.add(tag)

        tags = set()

        while 1:
            trace_collection = TraceCollectionPureFunction(
                function_body=self, old_collection=self.trace_collection
            )
            old_collection = self.setTraceCollection(trace_collection)

            with withChangeIndicationsTo(mySignal):
                self.computeFunction(trace_collection)

            updateVariablesFromCollection(
                old_collection, trace_collection, self.source_ref
            )

            if tags:
                tags.clear()
            else:
                break

        self.optimization_done = True


class ExpressionFunctionPureInlineConstBody(ExpressionFunctionBody):
    kind = "EXPRESSION_FUNCTION_PURE_INLINE_CONST_BODY"

    def getFunctionInlineCost(self, values):
        return 0


def _makeFunctionBodyClone(
    function_body, new_provider, variable_translations, provider_translations=None
):
    """Make a clone of a function body whose provider scope was cloned.

    Notes:
        Function bodies are shared between clones of the expression tree they
        are contained in. When the enclosing scope is cloned, its variables
        change, and the closure variables of these bodies need to be
        translated to the clones as well.
    """

    flags = None if function_body.flags is None else set(function_body.flags)

    if function_body.isExpressionFunctionBody():
        result = function_body.__class__(
            provider=new_provider,
            name=function_body.name,
            code_object=function_body.code_object,
            doc=function_body.doc,
            parameters=function_body.parameters.makeClone(),
            flags=flags,
            auto_release=None,
            code_prefix=function_body.code_prefix,
            source_ref=function_body.source_ref,
        )

        assert not function_body.needs_creation, function_body
        assert not function_body.needs_direct, function_body

        parameter_variable_translations = dict(
            zip(
                function_body.parameters.getAllVariables(),
                result.parameters.getAllVariables(),
            )
        )
    elif (
        function_body.isExpressionGeneratorObjectBody()
        or function_body.isExpressionAsyncgenObjectBody()
        or function_body.isExpressionCoroutineObjectBody()
    ):
        result = function_body.__class__(
            provider=new_provider,
            name=function_body.name,
            code_object=function_body.code_object,
            flags=flags,
            auto_release=None,
            source_ref=function_body.source_ref,
        )

        parameter_variable_translations = {}
    else:
        return None

    if function_body.subnode_body is not None:
        with withClonedProvider(function_body, result):
            result.setChildBody(function_body.subnode_body.makeClone())

    all_variable_translations = dict(variable_translations)
    all_variable_translations.update(parameter_variable_translations)

    result.locals_scope, all_variable_translations = (
        function_body.locals_scope.makeCloneWithVariableTranslations(
            new_owner=result, variable_translations=all_variable_translations
        )
    )

    for temp_variable in function_body.getTempVariables(None):
        all_variable_translations[temp_variable] = result.createTempVariable(
            temp_name=temp_variable.getName(),
            temp_type=temp_variable.getVariableType(),
            outline=None,
        )

    if function_body.auto_release is not None:
        result.auto_release = set(
            all_variable_translations.get(variable, variable)
            for variable in function_body.auto_release
        )

    for variable in function_body.taken:
        result.taken.add(all_variable_translations.get(variable, variable))

    for variable in result.taken:
        variable.addVariableUser(result)

    if python_version >= 0x300:
        result.qualname_setup = function_body.qualname_setup

        if function_body.qualname_provider is not function_body.provider:
            qualname_provider = (
                provider_translations.get(
                    function_body.qualname_provider, function_body.qualname_provider
                )
                if provider_translations is not None
                else function_body.qualname_provider
            )
            result.qualname_provider = getClonedProvider(qualname_provider)

        if function_body.non_local_declarations is not None:
            result.non_local_declarations = list(function_body.non_local_declarations)

    updateVariableUsage(
        provider=result,
        old_locals_scope=function_body.locals_scope,
        new_locals_scope=result.locals_scope,
        variable_translations=all_variable_translations,
    )

    updateFunctionBodyReferences(
        provider=result,
        old_provider=function_body,
        variable_translations=all_variable_translations,
        code_name_translations={function_body.getCodeName(): result.getCodeName()},
        provider_translations=provider_translations,
    )

    return result


def _functionBodyUsesVariables(function_body, variable_translations):
    """Check if a function body or nested function bodies reference translated variables.

    During tree building (before VariableClosure runs), ``taken`` is still
    empty even though temporary or local variables from enclosing outlines are
    already referenced directly in the body AST.
    """
    if not variable_translations:
        return False

    seen = set()
    worklist = [function_body]

    while worklist:
        current_body = worklist.pop()

        if current_body in seen:
            continue
        seen.add(current_body)

        if any(variable in variable_translations for variable in current_body.taken):
            return True

        if current_body.auto_release is not None and any(
            variable in variable_translations for variable in current_body.auto_release
        ):
            return True

        if current_body.subnode_body is None:
            continue

        stack = [current_body.subnode_body]

        while stack:
            node = stack.pop()

            if hasattr(node, "variable") and node.variable in variable_translations:
                return True

            if (
                hasattr(node, "class_variable")
                and node.class_variable in variable_translations
            ):
                return True

            if node.isExpressionFunctionRef():
                worklist.append(node.getFunctionBody())

            stack.extend(node.getVisitableNodes())

    return False


def _isProviderWithinScope(provider, scope):
    current = provider

    while current is not None:
        if current is scope:
            return True

        current = current.getParentVariableProvider()

    return False


def _updateFunctionBodyInPlace(
    function_body,
    old_provider,
    variable_translations,
    code_name_translations,
    provider_translations,
):
    """Update a freshly cloned function body in place for an outer scope's translations."""
    if function_body.auto_release is not None:
        function_body.auto_release = set(
            variable_translations.get(variable, variable)
            for variable in function_body.auto_release
        )

    function_body.updateTakenVariablesTranslations(variable_translations)

    if function_body.locals_scope is not None:
        function_body.locals_scope.translateClosureVariables(variable_translations)

    if (
        python_version >= 0x300
        and provider_translations
        and function_body.qualname_provider in provider_translations
    ):
        function_body.qualname_provider = provider_translations[
            function_body.qualname_provider
        ]

    updateVariableUsage(
        provider=function_body,
        old_locals_scope=None,
        new_locals_scope=None,
        variable_translations=variable_translations,
    )

    updateFunctionBodyReferences(
        provider=function_body,
        old_provider=old_provider,
        variable_translations=variable_translations,
        code_name_translations=code_name_translations,
        provider_translations=provider_translations,
    )


class _FunctionBodyRefCloneVisitor(VisitorNoopMixin):
    """Update closure variables of function bodies referenced in a clone."""

    __slots__ = (
        "old_provider",
        "new_provider",
        "variable_translations",
        "code_name_translations",
        "provider_translations",
        "cloned_function_bodies",
    )

    def __init__(
        self,
        old_provider,
        new_provider,
        variable_translations,
        code_name_translations,
        provider_translations,
    ):
        self.old_provider = old_provider
        self.new_provider = new_provider
        self.variable_translations = variable_translations
        self.code_name_translations = code_name_translations
        self.provider_translations = provider_translations

        # Multiple references to one body must keep sharing a single clone.
        self.cloned_function_bodies = {}

    def onEnterNode(self, node):
        if node.isExpressionFunctionBodyBase():
            node.updateTakenVariablesTranslations(self.variable_translations)

            if node.locals_scope is not None:
                node.locals_scope.translateClosureVariables(self.variable_translations)
        elif node.isStatementsFrame():
            node.owner_code_name = self.code_name_translations.get(
                node.owner_code_name, node.owner_code_name
            )
        elif node.isExpressionFunctionQualnameRef():
            if node.function_body in self.provider_translations:
                node.function_body = self.provider_translations[node.function_body]
        elif node.isExpressionFunctionRef():
            function_body = node.getFunctionBody()
            body_provider = function_body.getParentVariableProvider()

            if body_provider is self.old_provider or _functionBodyUsesVariables(
                function_body, self.variable_translations
            ):
                if _isProviderWithinScope(body_provider, self.new_provider):
                    cache_key = (function_body, body_provider)

                    if cache_key not in self.cloned_function_bodies:
                        self.cloned_function_bodies[cache_key] = function_body

                        _updateFunctionBodyInPlace(
                            function_body=function_body,
                            old_provider=self.old_provider,
                            variable_translations=self.variable_translations,
                            code_name_translations=self.code_name_translations,
                            provider_translations=self.provider_translations,
                        )
                else:
                    new_provider = node.getParentVariableProvider()
                    cache_key = (function_body, new_provider)

                    if cache_key not in self.cloned_function_bodies:
                        self.cloned_function_bodies[cache_key] = _makeFunctionBodyClone(
                            function_body=function_body,
                            new_provider=new_provider,
                            variable_translations=self.variable_translations,
                            provider_translations=self.provider_translations,
                        )

                    function_body_clone = self.cloned_function_bodies[cache_key]

                    if function_body_clone is not None:
                        node.function_body = function_body_clone


def updateFunctionBodyReferences(
    provider,
    old_provider,
    variable_translations,
    code_name_translations,
    provider_translations=None,
):
    """Update function body references after cloning their scope."""
    assert (
        provider.isExpressionFunctionBodyBase() or provider.isExpressionOutlineBody()
    ), provider

    all_provider_translations = (
        {} if provider_translations is None else dict(provider_translations)
    )
    if (
        provider.isExpressionFunctionBodyBase()
        and old_provider not in all_provider_translations
    ):
        all_provider_translations[old_provider] = provider

    visitTree(
        provider,
        _FunctionBodyRefCloneVisitor(
            old_provider=old_provider,
            new_provider=provider,
            variable_translations=variable_translations,
            code_name_translations=code_name_translations,
            provider_translations=all_provider_translations,
        ),
    )


# TODO: Function direct call node ought to be here too.


def makeExpressionFunctionCreation(
    function_ref, defaults, kw_defaults, annotations, type_params, source_ref
):
    if kw_defaults is not None and kw_defaults.isExpressionConstantDictEmptyRef():
        kw_defaults = None

    assert function_ref.isExpressionFunctionRef()

    if python_version < 0x300:
        return ExpressionFunctionCreationOld(
            function_ref=function_ref,
            defaults=defaults,
            source_ref=source_ref,
        )
    else:
        return ExpressionFunctionCreation(
            function_ref=function_ref,
            defaults=defaults,
            kw_defaults=kw_defaults,
            annotations=annotations,
            type_params=type_params,
            source_ref=source_ref,
        )


class ExpressionFunctionCreationMixin(SideEffectsFromChildrenMixin):
    # pylint: disable=assigning-non-slot
    __slots__ = ()

    @staticmethod
    def isExpressionFunctionCreation():
        return True

    def getName(self):
        return self.subnode_function_ref.getName()

    @staticmethod
    def getTypeShape():
        return tshape_function

    @staticmethod
    def getTruthValue():
        return True

    @staticmethod
    def mayRaiseExceptionBool(exception_type):
        # pylint: disable=unused-argument
        return False

    @staticmethod
    def mayHaveSideEffectsBool():
        return False

    def computeExpression(self, trace_collection):
        self.variable_closure_traces = []

        for (
            closure_variable
        ) in self.subnode_function_ref.getFunctionBody().getClosureVariables():
            trace = trace_collection.getVariableCurrentTrace(closure_variable)
            trace.addNameUsage()

            self.variable_closure_traces.append((closure_variable, trace))

        kw_defaults = self.subnode_kw_defaults
        if kw_defaults is not None:
            kw_defaults.onContentEscapes(trace_collection)

        for default in self.subnode_defaults:
            default.onContentEscapes(trace_collection)

        # TODO: Function body may know something too.
        return self, None, None

    def mayRaiseException(self, exception_type):
        for default in self.subnode_defaults:
            if default.mayRaiseException(exception_type):
                return True

        kw_defaults = self.subnode_kw_defaults

        if kw_defaults is not None and kw_defaults.mayRaiseException(exception_type):
            return True

        annotations = self.subnode_annotations

        if annotations is not None and annotations.mayRaiseException(exception_type):
            return True

        type_params = self.subnode_type_params

        if type_params is not None and type_params.mayRaiseException(exception_type):
            return True

        return False

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        # TODO: Until we have something to re-order the keyword arguments, we
        # need to skip this. For the immediate need, we avoid this complexity,
        # as a re-ordering will be needed.
        if call_kw is not None and not call_kw.isExpressionConstantDictEmptyRef():
            return call_node, None, None

        if call_args is None:
            args_tuple = ()
        else:
            assert (
                call_args.isExpressionConstantTupleRef()
                or call_args.isExpressionMakeTuple()
            )

            args_tuple = call_args.getIterationValues()

        function_body = self.subnode_function_ref.getFunctionBody()

        call_spec = function_body.getParameters()

        try:
            args_dict = matchCall(
                func_name=self.getName(),
                args=call_spec.getArgumentNames(),
                kw_only_args=call_spec.getKwOnlyParameterNames(),
                star_list_arg=call_spec.getStarListArgumentName(),
                star_dict_arg=call_spec.getStarDictArgumentName(),
                star_list_single_arg=False,
                num_defaults=call_spec.getDefaultCount(),
                num_pos_only=call_spec.getPosOnlyParameterCount(),
                positional=args_tuple,
                pairs=(),
                simulator=None,
                example_arguments=None,
            )

            values = [args_dict[name] for name in call_spec.getParameterNames()]

            # TODO: Not handling default values either yet.
            if None in values:
                return call_node, None, None

            # TODO: This is probably something that the matchCall ought to do
            # for us, but that will need cleanups. Also these functions and
            # nodes ought to work with ordered dictionaries maybe.
            if call_spec.getStarDictArgumentName():
                values[-1] = makeDictCreationOrConstant2(
                    keys=[value[0] for value in values[-1]],
                    values=[value[1] for value in values[-1]],
                    source_ref=call_node.source_ref,
                )

                star_list_offset = -2
            else:
                star_list_offset = -1

            if call_spec.getStarListArgumentName():
                values[star_list_offset] = makeExpressionMakeTupleOrConstant(
                    elements=values[star_list_offset],
                    user_provided=False,
                    source_ref=call_node.source_ref,
                )

            side_effects = self.extractSideEffects()

            if (
                self.subnode_defaults
                or self.subnode_kw_defaults is not None
                or self.subnode_annotations is not None
                or self.subnode_type_params is not None
            ):
                function = makeExpressionFunctionCreation(
                    function_ref=self.subnode_function_ref,
                    defaults=(),
                    kw_defaults=None,
                    annotations=None,
                    type_params=None,
                    source_ref=self.source_ref,
                )
            else:
                function = self

            result = makeExpressionFunctionCall(
                function=function,
                values=values,
                source_ref=call_node.source_ref,
            )

            if side_effects:
                result = wrapExpressionWithSideEffects(
                    side_effects=side_effects,
                    old_node=call_node,
                    new_node=result,
                )

            return (
                result,
                "new_statements",  # TODO: More appropriate tag maybe.
                """\
Replaced call to created function body '%s' with direct function call."""
                % self.getName(),
            )

        except TooManyArguments as e:
            result = wrapExpressionWithSideEffects(
                new_node=makeRaiseExceptionReplacementExpressionFromInstance(
                    expression=call_node, exception=e.getRealException()
                ),
                old_node=call_node,
                side_effects=(
                    self.extractSideEffects() + call_node.extractSideEffectsPreCall()
                ),
            )

            return (
                result,
                "new_raise",  # TODO: More appropriate tag maybe.
                """Replaced call to created function body '%s' to argument \
error""" % self.getName(),
            )

    def getClosureVariableVersions(self):
        return self.variable_closure_traces


class ExpressionFunctionCreationOld(
    ExpressionFunctionCreationMixin,
    ChildrenExpressionFunctionCreationOldMixin,
    ExpressionBase,
):
    kind = "EXPRESSION_FUNCTION_CREATION_OLD"

    python_version_spec = "< 0x300"

    kw_defaults_before_defaults = True
    subnode_annotations = None
    subnode_kw_defaults = None
    subnode_type_params = None

    named_children = (
        "defaults|tuple",
        "function_ref",
    )

    __slots__ = ("variable_closure_traces",)

    def __init__(self, defaults, function_ref, source_ref):
        ChildrenExpressionFunctionCreationOldMixin.__init__(
            self,
            defaults=defaults,
            function_ref=function_ref,
        )

        ExpressionBase.__init__(self, source_ref)

        self.variable_closure_traces = None


class ExpressionFunctionCreation(
    ExpressionFunctionCreationMixin,
    ChildrenExpressionFunctionCreationMixin,
    ExpressionBase,
):
    kind = "EXPRESSION_FUNCTION_CREATION"

    python_version_spec = ">= 0x340"

    # CPython < 3.4 evaluated kw_defaults before defaults (bugs.python.org/issue16967).
    kw_defaults_before_defaults = False

    named_children = (
        "defaults|tuple",
        "kw_defaults|optional",
        "annotations|optional",
        "function_ref",
        "type_params|optional",
    )

    __slots__ = ("variable_closure_traces",)

    def __init__(
        self, defaults, kw_defaults, annotations, function_ref, type_params, source_ref
    ):
        ChildrenExpressionFunctionCreationMixin.__init__(
            self,
            kw_defaults=kw_defaults,
            defaults=defaults,
            annotations=annotations,
            function_ref=function_ref,
            type_params=type_params,
        )

        ExpressionBase.__init__(self, source_ref)

        self.variable_closure_traces = None


class ExpressionFunctionRef(ExpressionNoSideEffectsMixin, ExpressionBase):
    kind = "EXPRESSION_FUNCTION_REF"

    __slots__ = "function_body", "code_name", "function_source"

    def __init__(self, source_ref, function_body=None, code_name=None):
        assert function_body is not None or code_name is not None
        assert code_name != "None"

        ExpressionBase.__init__(self, source_ref)

        self.function_body = function_body
        self.code_name = code_name
        self.function_source = None

    def finalize(self):
        del self.parent
        del self.function_body
        del self.function_source

    def getName(self):
        return self.function_body.getName()

    def getDetails(self):
        return {
            "function_body": self.function_body,
            "code_name": self.code_name,
        }

    def getDetailsForDisplay(self):
        return {
            "code_name": (
                self.code_name
                if self.function_body is None
                else self.function_body.getCodeName()
            )
        }

    def getFunctionBody(self):
        if self.function_body is None:
            code_name = decodePythonIdentifierFromC(self.code_name)

            module_code_name, _ = code_name.split("$$$", 1)

            from nuitka.ModuleRegistry import getModuleFromCodeName

            module = getModuleFromCodeName(module_code_name)

            self.function_body = module.getFunctionFromCodeName(self.code_name)

        return self.function_body

    def computeExpressionRaw(self, trace_collection):
        trace_collection.onUsedFunction(self.getFunctionBody())

        # TODO: Function after collection may now know something.
        return self, None, None

    def getFunctionSourceCode(self):
        if self.function_source is None:
            try:
                lines = readSourceLines(self.getFunctionBody().source_ref)

                # This needs to match "inspect.findsource".
                pat = re.compile(
                    r"^(\s*def\s)|(\s*async\s+def\s)|(.*(?<!\w)lambda(:|\s))|^(\s*@)"
                )

                line_number = self.source_ref.line - 1

                while line_number > 0:
                    line = lines[line_number]

                    if pat.match(line):
                        break

                    line_number = line_number - 1

                self.function_source = (
                    "".join(inspect.getblock(lines[line_number:])),
                    line_number,
                )
            except Exception:
                printError(
                    "Problem with retrieving source code of '%s' at %s"
                    % (self.getFunctionSuperQualifiedName(), self.source_ref)
                )
                raise

        return self.function_source

    def getFunctionSuperQualifiedName(self):
        return "%s.%s" % (
            self.getParentModule().getFullName(),
            self.getFunctionBody().getFunctionQualname(),
        )


def makeExpressionFunctionCall(function, values, source_ref):
    assert function.isExpressionFunctionCreation()
    assert not function.subnode_defaults
    assert function.subnode_kw_defaults is None
    assert function.subnode_annotations is None
    assert function.subnode_type_params is None

    return ExpressionFunctionCall(
        function=function, values=tuple(values), source_ref=source_ref
    )


def _describeInlinedFunctionOutline(new_node):
    assert new_node.isExpressionOutlineFunction(), new_node
    return "changed_variable_usage", "in-lined function"


class ExpressionFunctionCall(ChildrenExpressionFunctionCallMixin, ExpressionBase):
    """Direct call to a created function body."""

    kind = "EXPRESSION_FUNCTION_CALL"

    __slots__ = ("variable_closure_traces",)

    named_children = ("function", "values|tuple")

    def __init__(self, function, values, source_ref):
        ChildrenExpressionFunctionCallMixin.__init__(
            self,
            function=function,
            values=values,
        )

        ExpressionBase.__init__(self, source_ref)

        self.variable_closure_traces = None

    def computeExpression(self, trace_collection):
        function = self.subnode_function
        function_body = function.subnode_function_ref.getFunctionBody()

        if function_body.mayRaiseException(BaseException):
            trace_collection.onExceptionRaiseExit(BaseException)

        values = self.subnode_values

        for value in values:
            value.onContentEscapes(trace_collection)

        cost = function_body.getFunctionInlineCost(values)

        if cost is not None and cost < 50:
            from nuitka.optimizations.FunctionInlining import (
                convertFunctionCallToOutline,
            )

            trace_collection.onDelayedWork(
                node=self,
                function=convertFunctionCallToOutline,
                old_desc="function call to '%s'" % function_body.getCodeName(),
                describe_new_node=_describeInlinedFunctionOutline,
            )

        self.variable_closure_traces = []

        for closure_variable in function_body.getClosureVariables():
            trace = trace_collection.getVariableCurrentTrace(closure_variable)
            trace.addNameUsage()

            self.variable_closure_traces.append((closure_variable, trace))

        return self, None, None

    def mayRaiseException(self, exception_type):
        function = self.subnode_function

        if function.subnode_function_ref.getFunctionBody().mayRaiseException(
            exception_type
        ):
            return True

        values = self.subnode_values

        for value in values:
            if value.mayRaiseException(exception_type):
                return True

        return False

    def getClosureVariableVersions(self):
        return self.variable_closure_traces

    def onContentEscapes(self, trace_collection):
        for value in self.subnode_values:
            value.onContentEscapes(trace_collection)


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
