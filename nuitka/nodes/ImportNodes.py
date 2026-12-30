#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nodes related to importing modules or names."""

import sys

from nuitka.__past__ import long, unicode, xrange
from nuitka.code_generation.Reports import onMissingTrust
from nuitka.HardImportRegistry import (
    addModuleSingleAttributeNodeFactory,
    getHardModuleConstant,
    getHardModuleTrust,
    hard_modules_aliases,
    hard_modules_limited,
    hard_modules_non_stdlib,
    hard_modules_stdlib,
    isHardModule,
    isHardModuleDynamic,
    isHardModuleWithoutSideEffect,
    trust_constant,
    trust_importable,
    trust_may_exist,
    trust_node,
    trust_node_factory,
    trust_undefined,
)
from nuitka.importing.Importing import (
    isPackageDir,
    isPackageModuleName,
    isRaisingBuiltinModule,
    locateModule,
    makeModuleUsageAttempt,
    makeParentModuleUsagesAttempts,
)
from nuitka.importing.ImportResolving import resolveModuleName
from nuitka.importing.Recursion import decideRecursion
from nuitka.importing.StandardLibrary import isStandardLibraryPath
from nuitka.options.Options import (
    isStandaloneMode,
    shallMakeModule,
    shallWarnUnusualCode,
)
from nuitka.plugins.Hooks import getLazyImportTargets, onModuleUsageLookAhead
from nuitka.Policies import decideImportLoweringToFixed
from nuitka.PythonVersions import python_version
from nuitka.specs.BuiltinParameterSpecs import (
    BuiltinParameterSpec,
    extractBuiltinArgs,
)
from nuitka.Tracing import unusual_logger
from nuitka.utils.Importing import (
    frozen_modules_with_import_side_effects,
    isBuiltinModuleName,
)
from nuitka.utils.ModuleNames import ModuleName, checkModuleName
from nuitka.utils.Utils import withNoDeprecationWarning, withWarningRemoved

from .BuiltinOpenNodes import makeBuiltinOpenRefNode
from .ChildrenHavingMixins import (
    ChildrenExpressionBuiltinImportMixin,
    ChildrenExpressionImportlibImportModuleCallMixin,
    ChildrenExpressionImportlibReloadCallMixin,
    ChildrenExpressionImportlibUtilFindSpecCallMixin,
    ChildrenExpressionImportNameMixin,
)
from .ExpressionBases import ExpressionBase
from .ImportHardNodes import (
    ExpressionImportHardBase,
    ExpressionImportModuleMixin,
    ExpressionImportModuleNameHardExists,
    ExpressionImportModuleNameHardExistsSpecificBase,
    ExpressionImportModuleNameHardMaybeExists,
)
from .LocalsScopes import GlobalsDictHandle
from .ModuleAttributeNodes import getCompileTimeModuleOrPackageName
from .NodeMakingHelpers import (
    makeConstantReplacementNode,
    makeRaiseExceptionReplacementExpression,
    makeRaiseImportErrorReplacementExpression,
    wrapExpressionWithSideEffects,
)
from .shapes.BuiltinTypeShapes import tshape_module, tshape_module_builtin
from .StatementBasesGenerated import StatementImportStarBase


def makeExpressionImportModuleNameHard(
    module_name, import_name, module_guaranteed, source_ref
):
    if getHardModuleTrust(module_name, import_name) is trust_undefined:
        return ExpressionImportModuleNameHardMaybeExists(
            module_name=module_name,
            import_name=import_name,
            module_guaranteed=module_guaranteed,
            source_ref=source_ref,
        )
    else:
        return ExpressionImportModuleNameHardExists(
            module_name=module_name,
            import_name=import_name,
            module_guaranteed=module_guaranteed,
            source_ref=source_ref,
        )


def _mergeExtraModuleUsages(module_usages, module_name, extra_module_usages):
    # Extra usages for the module itself replace the usage that was created from
    # the module name, as they know how the module was found originally, e.g.
    # from a relative import.
    if any(
        extra_module_usage.module_name == module_name
        for extra_module_usage in extra_module_usages
    ):
        module_usages = tuple(
            usage for usage in module_usages if usage.module_name != module_name
        )

    return module_usages + extra_module_usages


def _getFromlistModuleNames(extra_module_usages, module):
    # These are the fromlist submodules that have to be imported to emulate the
    # fromlist handling of "__import__", where the module allows to check for
    # attribute values that make the imports unnecessary.
    fromlist_module_usages = tuple(
        extra_module_usage
        for extra_module_usage in extra_module_usages
        if extra_module_usage.reason == "import fromlist"
    )

    if not fromlist_module_usages:
        return ()

    result = []

    for extra_module_usage in fromlist_module_usages:
        if extra_module_usage.finding == "not-found":
            # The fromlist handling checks for the attribute first, and does
            # not import a submodule, if the module has the attribute already,
            # e.g. a function of that name.
            if module is not None and hasattr(
                module, extra_module_usage.module_name.getBasename()
            ):
                continue

        result.append(extra_module_usage.module_name)

    return tuple(result)


def _isLazyImportTarget(targets, module_name, fromlist_module_names):
    if module_name.hasOneOfNamespaces(targets):
        return True

    return bool(fromlist_module_names) and all(
        child_name.hasOneOfNamespaces(targets) for child_name in fromlist_module_names
    )


class ExpressionImportAllowanceMixin(object):
    # pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, using_module_name):
        self.using_module_name = using_module_name

        if self.finding == "not-found":
            self.allowed = False
        elif self.module_kind == "built-in" or self.module_name in hard_modules_stdlib:
            self.allowed = True
        else:
            self.allowed, _reason = decideRecursion(
                using_module_name=self.using_module_name,
                module_filename=self.module_filename,
                module_name=self.module_name,
                module_kind=self.module_kind,
            )

            # In case of hard imports, that are not forbidden explicitly, allow their use
            # anyway.
            if self.allowed is None and self.isExpressionImportModuleHard():
                self.allowed = True


class ExpressionImportModuleFixed(ExpressionImportModuleMixin, ExpressionBase):
    """Compile-time resolved import of a known module name.

    Created from built-in imports and 'importlib.import_module' calls whose
    target module was resolved at compile time.

    TODO: Ask the module body if it raises exceptions, so we can return
    'False' for modules that are known to never fail importing.
    """

    # pylint: disable=too-many-instance-attributes
    kind = "EXPRESSION_IMPORT_MODULE_FIXED"

    @staticmethod
    def mayRaiseException(exception_type):
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True

    __slots__ = (
        "module_name",
        "value_name",
        "extra_module_usages",
        "module_usages",
        "found_module_name",
        "found_module_filename",
        "module_kind",
        "finding",
        "fromlist_module_names",
    )

    def __init__(self, module_name, value_name, extra_module_usages, source_ref):
        ExpressionBase.__init__(self, source_ref)

        self.module_name = ModuleName(module_name)
        self.value_name = ModuleName(value_name)

        self.extra_module_usages = tuple(extra_module_usages)

        self.fromlist_module_names = _getFromlistModuleNames(
            extra_module_usages=self.extra_module_usages,
            module=None,
        )

        (
            self.found_module_name,
            self.found_module_filename,
            self.module_kind,
            self.finding,
        ) = locateModule(
            module_name=self.module_name,
            parent_package=None,
            level=0,
        )

        self.module_usages = _mergeExtraModuleUsages(
            module_usages=makeParentModuleUsagesAttempts(
                makeModuleUsageAttempt(
                    module_name=self.found_module_name,
                    filename=self.found_module_filename,
                    finding=self.finding,
                    module_kind=self.module_kind,
                    level=0,
                    source_ref=self.source_ref,
                    reason="import",
                )
            ),
            module_name=self.found_module_name,
            extra_module_usages=self.extra_module_usages,
        )

    def finalize(self):
        del self.parent

    def getDetails(self):
        return {
            "module_name": self.module_name,
            "value_name": self.value_name,
            "extra_module_usages": self.extra_module_usages,
        }

    def getDetailsForDisplay(self):
        return {"module_name": self.module_name, "value_name": self.value_name}

    def getFromlistModuleNames(self):
        return self.fromlist_module_names

    def getModuleName(self):
        return self.module_name

    def getFoundModuleName(self):
        return self.found_module_name

    def getValueName(self):
        return self.value_name

    @staticmethod
    def mayHaveSideEffects():
        # TODO: For included modules, we might be able to tell, not not done now.
        return True

    def getTypeShape(self):
        # TODO: This ought to be dead code, built-in modules have their own nodes now
        # and may only be hard imports, but not this.
        if self.module_name in sys.builtin_module_names:
            return tshape_module_builtin
        else:
            return tshape_module

    def getModuleUsageAttempts(self):
        return self.module_usages

    def computeExpressionRaw(self, trace_collection):
        if self.mayRaiseException(BaseException):
            trace_collection.onExceptionRaiseExit(BaseException)

        if self.mayHaveSideEffects():
            trace_collection.onControlFlowEscape(self)

        trace_collection.onModuleUsageAttempts(self.getModuleUsageAttempts())

        return self, None, None

    def _makeLazyFromlistChildUsage(self, import_name, source_ref):
        child_name = self.module_name.getChildNamed(import_name)

        if self.found_module_filename is not None and isPackageDir(
            self.found_module_filename
        ):
            (
                child_found_name,
                child_filename,
                child_kind,
                child_finding,
            ) = locateModule(
                module_name=ModuleName(import_name),
                parent_package=self.module_name,
                level=1,
            )

            return makeModuleUsageAttempt(
                module_name=child_found_name,
                filename=child_filename,
                module_kind=child_kind,
                finding=child_finding,
                level=1,
                source_ref=source_ref,
                reason="import fromlist",
            )
        elif self.module_kind == "built-in" and isBuiltinModuleName(child_name):
            return makeModuleUsageAttempt(
                module_name=child_name,
                filename=None,
                module_kind="built-in",
                finding="absolute",
                level=1,
                source_ref=source_ref,
                reason="import fromlist",
            )
        else:
            return None

    def computeExpressionImportName(self, import_node, import_name, trace_collection):
        if (
            not import_node.isLazyImport()
            and self.module_name == self.value_name
            and trace_collection.getOwner().isCompiledPythonModule()
        ):
            targets = getLazyImportTargets(
                module_name=trace_collection.getOwner().getFullName()
            )

            if targets and not isHardModule(self.module_name):
                child_name = self.module_name.getChildNamed(import_name)

                if not isHardModule(child_name) and child_name.hasOneOfNamespaces(
                    targets
                ):
                    child_usage = self._makeLazyFromlistChildUsage(
                        import_name=import_name,
                        source_ref=import_node.source_ref,
                    )

                    if child_usage is not None:
                        trace_collection.onExceptionRaiseExit(BaseException)
                        trace_collection.onControlFlowEscape(self)

                        lazy_module = ExpressionImportModuleFixedLazy(
                            module_name=self.module_name,
                            value_name=self.value_name,
                            extra_module_usages=(child_usage,),
                            source_ref=self.source_ref,
                        )

                        return (
                            ExpressionImportNameLazy(
                                module=lazy_module,
                                import_name=import_name,
                                source_ref=import_node.source_ref,
                            ),
                            "new_expression",
                            "Lowered import name '%s' of module '%s' to lazy import."
                            % (import_name, self.module_name),
                        )

        # TODO: For include modules, something might be possible here, consider self.allowance
        # when that is implemented.
        return ExpressionBase.computeExpressionImportName(
            self,
            import_node=import_node,
            import_name=import_name,
            trace_collection=trace_collection,
        )


class ExpressionImportModuleFixedLazy(ExpressionImportModuleFixed):
    """Opt-in lazy top-level fixed import eligible for forward propagation."""

    kind = "EXPRESSION_IMPORT_MODULE_FIXED_LAZY"

    __slots__ = ()

    @staticmethod
    def isLazyImport():
        return True

    def computeExpressionImportName(self, import_node, import_name, trace_collection):
        if not import_node.isLazyImport():
            assert import_node.subnode_module is self, import_node
            trace_collection.onExceptionRaiseExit(BaseException)
            trace_collection.onControlFlowEscape(self)

            trimmed_extra_module_usages = tuple(
                usage
                for usage in self.extra_module_usages
                if usage.reason != "import fromlist"
                or usage.module_name.getBasename() == import_name
            )

            if len(trimmed_extra_module_usages) != len(self.extra_module_usages):
                module = ExpressionImportModuleFixedLazy(
                    module_name=self.module_name,
                    value_name=self.value_name,
                    extra_module_usages=trimmed_extra_module_usages,
                    source_ref=self.source_ref,
                )
            else:
                module = self

            return (
                ExpressionImportNameLazy(
                    module=module,
                    import_name=import_name,
                    source_ref=import_node.source_ref,
                ),
                "new_expression",
                "Lowered import name '%s' of lazy module '%s' to lazy import."
                % (import_name, self.module_name),
            )

        return ExpressionBase.computeExpressionImportName(
            self,
            import_node=import_node,
            import_name=import_name,
            trace_collection=trace_collection,
        )


class ExpressionImportModuleBuiltin(ExpressionImportModuleMixin, ExpressionBase):
    """Compile-time resolved import of a built-in module."""

    kind = "EXPRESSION_IMPORT_MODULE_BUILTIN"

    __slots__ = (
        "module_name",
        "value_name",
        "extra_module_usages",
        "module_kind",
        "builtin_module",
        "module_usages",
        "fromlist_module_names",
    )

    def __init__(self, module_name, value_name, extra_module_usages, source_ref):
        ExpressionBase.__init__(self, source_ref)

        self.module_name = ModuleName(module_name)
        self.value_name = ModuleName(value_name)

        self.extra_module_usages = tuple(extra_module_usages)

        # Frozen modules are Python code executed at import, e.g. "__hello__"
        # prints a message, so only ones without such side effects are imported
        # at compile time to check their names.
        if self.module_name.hasOneOfNamespaces(frozen_modules_with_import_side_effects):
            self.builtin_module = None
        else:
            # If a built-in module cannot be imported, e.g. an optional
            # extension module in a broken installation, its names are unknown.
            try:
                __import__(self.module_name.asString())
            except Exception:  # pylint: disable=broad-exception-caught
                self.builtin_module = None
            else:
                self.builtin_module = sys.modules.get(self.value_name.asString())

        self.fromlist_module_names = _getFromlistModuleNames(
            extra_module_usages=self.extra_module_usages,
            module=self.builtin_module,
        )

        _module_name, _module_filename, module_kind, finding = locateModule(
            module_name=self.module_name,
            parent_package=None,
            level=0,
        )

        assert _module_name == self.module_name, _module_name
        assert module_kind == "built-in", module_kind
        assert finding == "absolute", finding

        self.module_kind = module_kind

        self.module_usages = _mergeExtraModuleUsages(
            module_usages=makeParentModuleUsagesAttempts(
                makeModuleUsageAttempt(
                    module_name=self.module_name,
                    filename=None,
                    finding=finding,
                    module_kind=module_kind,
                    level=0,
                    source_ref=self.source_ref,
                    reason="import",
                )
            ),
            module_name=self.module_name,
            extra_module_usages=self.extra_module_usages,
        )

    @staticmethod
    def getTypeShape():
        return tshape_module_builtin

    def mayRaiseExceptionImportName(self, exception_type, import_name):
        return self.builtin_module is None or not hasattr(
            self.builtin_module, import_name
        )

    def finalize(self):
        del self.parent

    def getDetails(self):
        return {
            "module_name": self.module_name,
            "value_name": self.value_name,
            "extra_module_usages": self.extra_module_usages,
        }

    def getFromlistModuleNames(self):
        return self.fromlist_module_names

    def getModuleName(self):
        return self.module_name

    def getFoundModuleName(self):
        return self.module_name

    def getValueName(self):
        return self.value_name

    @staticmethod
    def mayHaveSideEffects():
        return True

    def mayRaiseException(self, exception_type):
        return isRaisingBuiltinModule(self.module_name) is not False

    def mayRaiseExceptionOperation(self):
        return isRaisingBuiltinModule(self.module_name) is not False

    def getModuleUsageAttempts(self):
        return self.module_usages

    def computeExpressionRaw(self, trace_collection):
        if self.mayRaiseException(BaseException):
            trace_collection.onExceptionRaiseExit(BaseException)

        trace_collection.onModuleUsageAttempts(self.getModuleUsageAttempts())

        return self, None, None

    def computeExpressionImportName(self, import_node, import_name, trace_collection):
        # TODO: For include modules, something might be possible here, consider self.allowance
        # when that is implemented.
        return ExpressionBase.computeExpressionImportName(
            self,
            import_node=import_node,
            import_name=import_name,
            trace_collection=trace_collection,
        )


class ExpressionImportModuleHard(
    ExpressionImportAllowanceMixin,
    ExpressionImportModuleMixin,
    ExpressionImportHardBase,
):
    """Hard-coded module import (e.g. '__future__'), created directly or via optimization."""

    kind = "EXPRESSION_IMPORT_MODULE_HARD"

    __slots__ = (
        "using_module_name",
        "value_name",
        "extra_module_usages",
        "module",
        "allowed",
        "guaranteed",
        "is_package",
        "fromlist_module_names",
    )

    def __init__(
        self,
        using_module_name,
        module_name,
        value_name,
        extra_module_usages,
        source_ref,
    ):
        ExpressionImportHardBase.__init__(
            self, module_name=module_name, source_ref=source_ref
        )

        self.value_name = value_name

        self.extra_module_usages = tuple(extra_module_usages)

        self.module_usages = _mergeExtraModuleUsages(
            module_usages=self.module_usages,
            module_name=self.module_name,
            extra_module_usages=self.extra_module_usages,
        )

        ExpressionImportAllowanceMixin.__init__(
            self, using_module_name=using_module_name
        )

        if self.finding != "not-found" and isHardModuleWithoutSideEffect(
            self.module_name
        ):
            if self.module_name == "pkg_resources":
                with withWarningRemoved(UserWarning):
                    __import__(self.module_name.asString())
            else:
                with withNoDeprecationWarning():
                    __import__(self.module_name.asString())
            self.module = sys.modules[self.value_name]

            self.is_package = hasattr(self.module, "__path__")
        else:
            self.module = None

            # TODO: This is actually wrong for many packages, but for scipy, we
            # use it to make it work for a hotfix, before taking the resolution
            # to a new code base.
            self.is_package = self.module_name.hasNamespace(
                "scipy"
            ) and isPackageModuleName(self.module_name)

        self.fromlist_module_names = _getFromlistModuleNames(
            extra_module_usages=self.extra_module_usages,
            module=self.module,
        )

        self.guaranteed = self.allowed and (
            not shallMakeModule() or self.module_name not in hard_modules_non_stdlib
        )

    @staticmethod
    def isExpressionImportModuleHard():
        return True

    @staticmethod
    def hasVeryTrustedValue():
        return True

    def finalize(self):
        del self.parent

    def getDetails(self):
        return {
            "using_module_name": self.using_module_name,
            "module_name": self.module_name,
            "value_name": self.value_name,
            "extra_module_usages": self.extra_module_usages,
        }

    def getDetailsForDisplay(self):
        return {
            "using_module_name": self.using_module_name,
            "module_name": self.module_name,
            "value_name": self.value_name,
        }

    def getFromlistModuleNames(self):
        return self.fromlist_module_names

    def getModuleName(self):
        return self.module_name

    def getValueName(self):
        return self.value_name

    def mayHaveSideEffects(self):
        if self.module is None or not self.guaranteed:
            return True

        # Importing a parent-bound submodule (e.g. 'import importlib.resources')
        # populates 'sys.modules' and binds the attribute onto its parent package.
        if self.module_name != self.value_name:
            return True

        # The fromlist submodule imports execute module code, even if the
        # module itself is guaranteed to be importable. They can also fail,
        # matching the pre-imports emitted by code generation.
        return bool(self.fromlist_module_names)

    def mayRaiseException(self, exception_type):
        return self.mayRaiseExceptionOperation()

    def mayRaiseExceptionOperation(self):
        return (
            not self.allowed
            or self.module is None
            or not self.guaranteed
            or bool(self.fromlist_module_names)
        )

    def getTypeShape(self):
        if self.module_name in sys.builtin_module_names:
            return tshape_module_builtin
        else:
            return tshape_module

    def computeExpressionRaw(self, trace_collection):
        if self.mayRaiseException(BaseException):
            trace_collection.onExceptionRaiseExit(BaseException)

        trace_collection.onModuleUsageAttempts(self.getModuleUsageAttempts())

        return self, None, None

    def computeExpressionImportName(self, import_node, import_name, trace_collection):
        return self._computeExpressionAttribute(
            lookup_node=import_node,
            attribute_name=import_name,
            trace_collection=trace_collection,
            is_import=True,
        )

    @staticmethod
    def _getImportNameErrorString(module, module_name, name):
        if python_version < 0x300:
            return "cannot import name %s" % name
        elif python_version < 0x370:
            return "cannot import name %r" % name
        elif isStandaloneMode():
            return "cannot import name %r from %r" % (name, module_name.asString())
        else:
            return "cannot import name %r from %r (%s)" % (
                name,
                module_name.asString(),
                module.__file__ if hasattr(module, "__file__") else "unknown location",
            )

    def _makeRaiseExceptionReplacementExpression(
        self, lookup_node, attribute_name, is_import
    ):
        if is_import:
            return makeRaiseExceptionReplacementExpression(
                expression=lookup_node,
                exception_type="ImportError",
                exception_value=self._getImportNameErrorString(
                    self.module, self.value_name, attribute_name
                ),
            )
        else:
            return makeRaiseExceptionReplacementExpression(
                expression=lookup_node,
                exception_type="AttributeError",
                # TODO: Not the right error message
                exception_value=self._getImportNameErrorString(
                    self.module, self.value_name, attribute_name
                ),
            )

    def _computeExpressionAttribute(
        self, lookup_node, attribute_name, trace_collection, is_import
    ):
        # pylint: disable=too-many-branches,too-many-return-statements

        if self.allowed:
            full_name = self.value_name.getChildNamed(attribute_name)
            full_name = ModuleName(hard_modules_aliases.get(full_name, full_name))

            if isHardModuleDynamic(full_name):
                # Dynamically registered hard modules are only hard imports
                # by name. Their parent attributes can be replaced at run
                # time (e.g. by extension modules publishing submodules).
                trace_collection.onExceptionRaiseExit(BaseException)
                return lookup_node, None, None

            if isHardModule(full_name):
                trace_collection.onExceptionRaiseExit(BaseException)

                new_node = ExpressionImportModuleHard(
                    using_module_name=self.using_module_name,
                    module_name=full_name,
                    value_name=full_name,
                    extra_module_usages=(),
                    source_ref=lookup_node.source_ref,
                )

                return (
                    new_node,
                    "new_expression",
                    "Hard module '%s' submodule '%s' pre-computed."
                    % (self.value_name, attribute_name),
                )

            trust = getHardModuleTrust(self.value_name, attribute_name)
            constant_value = None

            if trust is trust_constant:
                constant_available, constant_value = getHardModuleConstant(
                    module_name=self.value_name,
                    attribute_name=attribute_name,
                )

                if not constant_available:
                    trust = trust_undefined

            if trust is trust_importable:
                # TODO: Change this is a hard module import itself, currently these are not all trusted
                # themselves yet. We do not have to indicate exception, but it makes no sense to annotate
                # that here at this point.
                trace_collection.onExceptionRaiseExit(BaseException)
            elif trust is trust_may_exist:
                trace_collection.onExceptionRaiseExit(BaseException)
            elif (
                trust is not trust_undefined
                and self.module is not None
                and not hasattr(self.module, attribute_name)
            ):
                # TODO: Unify with below branches.
                trace_collection.onExceptionRaiseExit(ImportError)

                new_node = self._makeRaiseExceptionReplacementExpression(
                    lookup_node=lookup_node,
                    attribute_name=attribute_name,
                    is_import=is_import,
                )

                return (
                    new_node,
                    "new_raise",
                    "Hard module '%s' attribute missing '%s* pre-computed."
                    % (self.value_name, attribute_name),
                )
            else:
                if trust is trust_undefined:
                    if isHardModuleDynamic(self.value_name):
                        # Dynamic hard import registration does not establish
                        # trust in the module's attributes.
                        trace_collection.onExceptionRaiseExit(BaseException)
                        return lookup_node, None, None

                    # Need to attempt module imports if this is for an import
                    # lookup of code like "from value_name import attribute_name".
                    if self.is_package:
                        full_name = self.value_name.getChildNamed(attribute_name)

                        (
                            _sub_module_name,
                            _sub_module_filename,
                            _sub_module_kind,
                            finding,
                        ) = locateModule(
                            module_name=full_name,
                            parent_package=None,
                            level=0,
                        )

                        if finding != "not-found":
                            trace_collection.onExceptionRaiseExit(ImportError)

                            result = makeExpressionImportModuleFixed(
                                using_module_name=self.getParentModule().getFullName(),
                                module_name=full_name,
                                value_name=full_name,
                                extra_module_usages=(),
                                source_ref=lookup_node.getSourceReference(),
                            )

                            return (
                                result,
                                "new_expression",
                                "Attribute lookup '%s' of hard module '%s' becomes hard module name import."
                                % (self.value_name, attribute_name),
                            )

                    trace_collection.onExceptionRaiseExit(ImportError)

                    onMissingTrust(
                        "Hard module '%s' attribute '%s' missing trust config for existing value.",
                        lookup_node.getSourceReference(),
                        self.value_name,
                        attribute_name,
                    )
                elif trust is trust_constant:
                    return (
                        makeConstantReplacementNode(
                            constant=constant_value,
                            node=lookup_node,
                            user_provided=True,
                        ),
                        "new_constant",
                        "Hard module '%s' imported '%s' pre-computed to constant value."
                        % (self.value_name, attribute_name),
                    )
                elif trust is trust_node:
                    # TODO: Unify with other branches.
                    trace_collection.onExceptionRaiseExit(ImportError)

                    result = trust_node_factory[self.value_name, attribute_name](
                        source_ref=lookup_node.source_ref
                    )

                    return (
                        result,
                        "new_expression",
                        "Attribute lookup '%s' of hard module '%s' becomes node '%s'."
                        % (self.value_name, attribute_name, result.kind),
                    )
                else:
                    result = makeExpressionImportModuleNameHard(
                        module_name=self.value_name,
                        import_name=attribute_name,
                        module_guaranteed=self.guaranteed,
                        source_ref=lookup_node.getSourceReference(),
                    )

                    return (
                        result,
                        "new_expression",
                        "Attribute lookup '%s' of hard module '%s' becomes hard module name import."
                        % (self.value_name, attribute_name),
                    )

        else:
            # Nothing can be known, but lets not do control flow escape, that is just
            # too unlikely.
            trace_collection.onExceptionRaiseExit(BaseException)

        return lookup_node, None, None

    def computeExpressionAttribute(self, lookup_node, attribute_name, trace_collection):
        return self._computeExpressionAttribute(
            lookup_node=lookup_node,
            attribute_name=attribute_name,
            trace_collection=trace_collection,
            is_import=False,
        )

    def hasShapeTrustedAttributes(self):
        return True


importlib_import_module_spec = BuiltinParameterSpec(
    "importlib.import_module", ("name", "package"), default_count=1
)

importlib_reload_spec = BuiltinParameterSpec(
    "importlib.reload", ("module",), default_count=0
)

importlib_util_find_spec_spec = BuiltinParameterSpec(
    "importlib.util.find_spec", ("name", "package"), default_count=1
)


class ExpressionImportlibImportModuleRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    kind = "EXPRESSION_IMPORTLIB_IMPORT_MODULE_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib",
            import_name="import_module",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibImportModuleCall,
            builtin_spec=importlib_import_module_spec,
        )

        return result, "new_expression", "Call of 'importlib.import_module' recognized."


class ExpressionImportlibReloadRef(ExpressionImportModuleNameHardExistsSpecificBase):
    kind = "EXPRESSION_IMPORTLIB_RELOAD_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib",
            import_name="reload",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibReloadCall,
            builtin_spec=importlib_reload_spec,
        )

        return result, "new_expression", "Call of 'importlib.reload' recognized."


class ExpressionImportlibReloadCall(
    ChildrenExpressionImportlibReloadCallMixin, ExpressionBase
):
    kind = "EXPRESSION_IMPORTLIB_RELOAD_CALL"

    named_children = ("module",)

    def __init__(self, module, source_ref):
        ChildrenExpressionImportlibReloadCallMixin.__init__(self, module=module)

        ExpressionBase.__init__(self, source_ref)

    @staticmethod
    def mayHaveSideEffects():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True

    @staticmethod
    def mayRaiseException(exception_type):
        return True

    def computeExpression(self, trace_collection):
        trace_collection.onControlFlowEscape(self)
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None


def _resolveImportLibArgs(module_name, package_name):
    if module_name.startswith("."):
        if not package_name:
            # TODO: Static exception should be created and warned about, Python2/Python3 differ.
            return None

        level = 0
        for character in module_name:
            if character != ".":
                break
            level += 1
        module_name = module_name[level:]

        dot = len(package_name)
        for _i in xrange(level, 1, -1):
            try:
                dot = package_name.rindex(".", 0, dot)
            except ValueError:
                # TODO: Static exception should be created and warned about.
                return None

        package_name = package_name[:dot]
        if module_name == "":
            return package_name
        else:
            return "%s.%s" % (package_name, module_name)

    return module_name


def _resolveImportModuleStringArg(node):
    if node is None:
        return None

    # Non-internal modules in runtime name mode may be loaded under an arbitrary
    # parent package at runtime, so keep relative importlib.import_module calls
    # dynamic for them.
    if (
        node.isExpressionModuleAttributeNameRef()
        or node.isExpressionModuleAttributePackageRef()
    ) and not node.getVariable().getModule().isInternalModule():
        return None

    return getCompileTimeModuleOrPackageName(node)


class ExpressionImportlibUtilFindSpecRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    kind = "EXPRESSION_IMPORTLIB_UTIL_FIND_SPEC_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.util",
            import_name="find_spec",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibUtilFindSpecCall,
            builtin_spec=importlib_util_find_spec_spec,
        )

        return (
            result,
            "new_expression",
            "Call of 'importlib.util.find_spec' recognized.",
        )


class ExpressionImportlibUtilFindSpecCall(
    ChildrenExpressionImportlibUtilFindSpecCallMixin, ExpressionBase
):
    kind = "EXPRESSION_IMPORTLIB_UTIL_FIND_SPEC_CALL"

    named_children = ("name", "package|optional")

    __slots__ = ("module_name",)

    def __init__(self, name, package, source_ref):
        ChildrenExpressionImportlibUtilFindSpecCallMixin.__init__(
            self,
            name=name,
            package=package,
        )

        ExpressionBase.__init__(self, source_ref)

        self.module_name = None

    def _resolveModuleName(self):
        name_value = getCompileTimeModuleOrPackageName(self.subnode_name)

        if not name_value:
            return None

        if name_value.startswith("."):
            package_value = getCompileTimeModuleOrPackageName(self.subnode_package)
            resolved = _resolveImportLibArgs(name_value, package_value)
        else:
            resolved = name_value

        if resolved and checkModuleName(resolved):
            return ModuleName(resolved)

        return None

    def getModuleName(self):
        if self.module_name is None:
            self.module_name = self._resolveModuleName()

        return self.module_name

    @staticmethod
    def mayHaveSideEffects():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True

    @staticmethod
    def mayRaiseException(exception_type):
        return True

    def computeExpression(self, trace_collection):
        if self.module_name is None:
            self.module_name = self._resolveModuleName()

        trace_collection.onControlFlowEscape(self)
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None


class ExpressionImportlibImportModuleCall(
    ChildrenExpressionImportlibImportModuleCallMixin, ExpressionBase
):
    kind = "EXPRESSION_IMPORTLIB_IMPORT_MODULE_CALL"

    named_children = "name", "package|optional"

    def __init__(self, name, package, source_ref):
        ChildrenExpressionImportlibImportModuleCallMixin.__init__(
            self,
            name=name,
            package=package,
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        module_name = self.subnode_name
        package_name = self.subnode_package

        imported_module_name = _resolveImportModuleStringArg(module_name)

        if imported_module_name is not None:
            if package_name is None or package_name.isExpressionConstantNoneRef():
                imported_package_name = None
                package_resolved = True
            else:
                imported_package_name = _resolveImportModuleStringArg(package_name)
                package_resolved = imported_package_name is not None

            if package_resolved:
                resolved_module_name = _resolveImportLibArgs(
                    imported_module_name, imported_package_name
                )

                if resolved_module_name is not None:
                    trace_collection.onExceptionRaiseExit(BaseException)

                    result = makeExpressionImportModuleFixed(
                        using_module_name=self.getParentModule().getFullName(),
                        module_name=resolved_module_name,
                        value_name=resolved_module_name,
                        extra_module_usages=(),
                        source_ref=self.source_ref,
                    )

                    return (
                        result,
                        "new_expression",
                        "Resolved importlib.import_module call to import of '%s'."
                        % resolved_module_name,
                    )

        # TODO: This is special for this node, need to support for call base of hard imports.
        trace_collection.onControlFlowEscape(self)
        trace_collection.onExceptionRaiseExit(BaseException)

        # TODO: May return a module or module variable reference of some sort in
        # the future with embedded modules.
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


addModuleSingleAttributeNodeFactory(
    "importlib", "import_module", ExpressionImportlibImportModuleRef
)

addModuleSingleAttributeNodeFactory("importlib", "reload", ExpressionImportlibReloadRef)

if python_version >= 0x300:
    # In Python3 "io.open" is the same function as "open", therefore we handle
    # it as such, so that file tracing for embedded data files applies to it
    # as well.
    addModuleSingleAttributeNodeFactory("io", "open", makeBuiltinOpenRefNode)

    addModuleSingleAttributeNodeFactory(
        "importlib.util", "find_spec", ExpressionImportlibUtilFindSpecRef
    )


def _makeParentImportModuleUsages(module_name, source_ref):
    for parent_package_name in module_name.getParentPackageNames():
        (
            _parent_package_name,
            parent_module_filename,
            parent_module_kind,
            parent_module_finding,
        ) = locateModule(
            module_name=parent_package_name,
            parent_package=None,
            level=0,
        )

        yield makeModuleUsageAttempt(
            module_name=parent_package_name,
            filename=parent_module_filename,
            finding=parent_module_finding,
            module_kind=parent_module_kind,
            level=0,
            source_ref=source_ref,
            reason="import path parent",
        )


class ExpressionBuiltinImport(ChildrenExpressionBuiltinImportMixin, ExpressionBase):
    __slots__ = (
        "follow_attempted",
        "finding",
        "module_kind",
        "used_modules",
        "found_module_name",
    )

    kind = "EXPRESSION_BUILTIN_IMPORT"

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    named_children = (
        "name|setter",
        "globals_arg|optional",
        "locals_arg|optional",
        "fromlist|optional",
        "level|optional",
    )

    def __init__(self, name, globals_arg, locals_arg, fromlist, level, source_ref):
        ChildrenExpressionBuiltinImportMixin.__init__(
            self,
            name=name,
            globals_arg=globals_arg,
            locals_arg=locals_arg,
            fromlist=fromlist,
            level=level,
        )

        ExpressionBase.__init__(self, source_ref)

        self.follow_attempted = False

        # Includes submodule imports from 'fromlist'.
        self.used_modules = []

        self.finding = None

        self.module_kind = None

        self.found_module_name = None

    def _getLevelValue(self):
        parent_module = self.getParentModule()
        level = self.subnode_level

        if level is None:
            return 0 if parent_module.getFutureSpec().isAbsoluteImport() else -1
        elif not level.isCompileTimeConstant():
            return None
        else:
            level_value = level.getCompileTimeConstant()

            # TODO: Catch this as a static error maybe.
            if type(level_value) not in (int, long):
                return None

            return level_value

    def _attemptFollow(self, module_name):
        # pylint: disable=too-many-branches
        level_value = self._getLevelValue()
        if level_value is None:
            return

        parent_module = self.getParentModule()

        if level_value != 0:
            parent_package = parent_module.getFullName()
            if not parent_module.isCompiledPythonPackage():
                parent_package = parent_package.getPackageName()
        else:
            parent_package = None

        module_name_resolved = resolveModuleName(module_name)
        if module_name_resolved != module_name:
            module_name = module_name_resolved

            self.setChildName(
                makeConstantReplacementNode(
                    constant=module_name.asString(),
                    node=self.subnode_name,
                    user_provided=True,
                )
            )

        module_name = ModuleName(module_name)
        (
            module_name_found,
            module_filename,
            self.module_kind,
            self.finding,
        ) = locateModule(
            module_name=ModuleName(module_name),
            parent_package=parent_package,
            level=level_value,
        )

        # Allow for the import look ahead, to change what modules are
        # considered hard imports.
        onModuleUsageLookAhead(
            module_name=module_name_found,
            module_filename=module_filename,
            module_kind=self.module_kind,
        )

        if module_name_found.getTopLevelPackageName() != "":
            self.used_modules = makeParentModuleUsagesAttempts(
                makeModuleUsageAttempt(
                    module_name=module_name_found,
                    filename=module_filename,
                    module_kind=self.module_kind,
                    finding=self.finding,
                    level=level_value,
                    source_ref=self.source_ref,
                    reason="import",
                )
            )

        if self.finding != "not-found":
            module_name = module_name_found
            self.found_module_name = module_name_found

            import_list = self.subnode_fromlist

            if import_list is not None:
                if import_list.isCompileTimeConstant():
                    import_list = import_list.getCompileTimeConstant()

                if type(import_list) not in (tuple, list):
                    import_list = None

            if (
                module_filename is not None
                and import_list
                and isPackageDir(module_filename)
            ):
                for import_item in import_list:
                    if import_item == "*":
                        continue

                    (
                        name_import_module_name,
                        name_import_module_filename,
                        name_import_module_kind,
                        name_import_finding,
                    ) = locateModule(
                        module_name=ModuleName(import_item),
                        parent_package=module_name,
                        level=1,
                    )

                    self.used_modules = list(self.used_modules)

                    self.used_modules.append(
                        makeModuleUsageAttempt(
                            module_name=name_import_module_name,
                            filename=name_import_module_filename,
                            module_kind=name_import_module_kind,
                            finding=name_import_finding,
                            level=1,
                            source_ref=self.source_ref,
                            reason="import fromlist",
                        )
                    )

                self.used_modules = tuple(self.used_modules)
            elif self.module_kind == "built-in" and import_list:
                # Frozen packages can have frozen submodules, which a fromlist
                # import has to import before looking up the value.
                for import_item in import_list:
                    if import_item == "*":
                        continue

                    child_name = module_name.getChildNamed(import_item)

                    if not isBuiltinModuleName(child_name):
                        continue

                    self.used_modules = list(self.used_modules)

                    self.used_modules.append(
                        makeModuleUsageAttempt(
                            module_name=child_name,
                            filename=None,
                            module_kind="built-in",
                            finding="absolute",
                            level=1,
                            source_ref=self.source_ref,
                            reason="import fromlist",
                        )
                    )

                self.used_modules = tuple(self.used_modules)

            return module_filename
        else:
            return None

    def _getImportedValueName(self, imported_module_name):
        from_list_truth = (
            self.subnode_fromlist is not None and self.subnode_fromlist.getTruthValue()
        )

        if from_list_truth is True:
            return imported_module_name
        elif self._isRelativeImport():
            requested_name = self.subnode_name.getCompileTimeConstant()

            result = imported_module_name
            for _ in xrange(requested_name.count(".")):
                result = result.getPackageName()

            return result
        else:
            return imported_module_name.getTopLevelPackageName()

    def _isFromlistConstant(self):
        return (
            self.subnode_fromlist is None
            or self.subnode_fromlist.isCompileTimeConstant()
        )

    def _isRelativeImport(self):
        if self.finding == "relative":
            return True

        level_value = self._getLevelValue()
        return level_value is not None and level_value > 0

    def _hasBuiltinGlobals(self):
        return (
            self.subnode_globals_arg is not None
            and self.subnode_globals_arg.isExpressionBuiltinGlobals()
        )

    def _getLoweredExtraModuleUsages(self):
        # Parent package usages are re-created by the replacement node, only the
        # module itself and its fromlist entries have to be given to it. Found
        # fromlist submodules are made imported by the replacement node, to
        # replace the fromlist handling of "__import__".
        return tuple(
            usage
            for usage in self.used_modules
            if usage.reason in ("import", "import fromlist")
        )

    def _getLoweredFixedImport(self, trace_collection):
        # With a runtime fromlist, neither the value name nor the submodule
        # imports it causes can be determined, so no lowering is attempted.
        if not self._isFromlistConstant():
            return None

        is_relative = self._isRelativeImport()

        if is_relative and not self._hasBuiltinGlobals():
            return None

        if is_relative or (
            self.subnode_fromlist is not None and self.subnode_fromlist.getTruthValue()
        ):
            # Relative and "from" imports give the resolved module.
            module_name = self.found_module_name
        else:
            # An "import" statement binds the top level package of the requested
            # name, which can differ from the resolved module for aliases like
            # "os.path" that points to "ntpath".
            module_name = ModuleName(self.subnode_name.getCompileTimeConstant())

        using_module_name = self.getParentModule().getFullName()
        value_name = self._getImportedValueName(module_name)
        extra_module_usages = self._getLoweredExtraModuleUsages()
        resolved_module_name = resolveModuleName(module_name)

        targets = (
            getLazyImportTargets(module_name=using_module_name)
            if not isHardModule(resolved_module_name)
            and trace_collection.getOwner().isCompiledPythonModule()
            else ()
        )

        if targets and _isLazyImportTarget(
            targets=targets,
            module_name=resolved_module_name,
            fromlist_module_names=_getFromlistModuleNames(
                extra_module_usages=extra_module_usages,
                module=None,
            ),
        ):
            result = ExpressionImportModuleFixedLazy(
                module_name=resolved_module_name,
                value_name=resolveModuleName(value_name),
                extra_module_usages=extra_module_usages,
                source_ref=self.source_ref,
            )
        else:
            if targets:
                extra_module_usages = tuple(
                    usage
                    for usage in extra_module_usages
                    if usage.reason != "import fromlist"
                    or isHardModule(usage.module_name)
                    or not usage.module_name.hasOneOfNamespaces(targets)
                )

            result = makeExpressionImportModuleFixed(
                using_module_name=using_module_name,
                module_name=module_name,
                value_name=value_name,
                extra_module_usages=extra_module_usages,
                source_ref=self.source_ref,
            )

        return wrapExpressionWithSideEffects(
            side_effects=self.getVisitableNodes(),
            old_node=self,
            new_node=result,
        )

    def _computeStringModuleNameImport(
        self, imported_module_name, module_filename, trace_collection
    ):
        # pylint: disable=too-many-branches
        if (
            self.finding == "relative"
            and self._isFromlistConstant()
            and self._hasBuiltinGlobals()
        ):
            parent_module = self.getParentModule()

            parent_package = parent_module.getFullName()
            if not parent_module.isCompiledPythonPackage():
                parent_package = parent_package.getPackageName()

            level_value = abs(self._getLevelValue())
            level_value -= 1

            while level_value > 0:
                parent_package = parent_package.getPackageName()
                level_value -= 1

            if parent_package is not None:
                if imported_module_name != "":
                    candidate_module_name = parent_package.getChildNamed(
                        imported_module_name
                    )
                else:
                    candidate_module_name = parent_package

                if (
                    candidate_module_name in hard_modules_non_stdlib
                    or module_filename is None
                    or isStandardLibraryPath(module_filename)
                ):
                    result = ExpressionImportModuleHard(
                        using_module_name=self.getParentModule().getFullName(),
                        module_name=candidate_module_name,
                        value_name=self._getImportedValueName(candidate_module_name),
                        extra_module_usages=self._getLoweredExtraModuleUsages(),
                        source_ref=self.source_ref,
                    )

                    result = wrapExpressionWithSideEffects(
                        side_effects=self.getVisitableNodes(),
                        old_node=self,
                        new_node=result,
                    )

                    return (
                        result,
                        "new_expression",
                        "Lowered import %s module '%s' to hard import."
                        % (
                            (
                                "hard import"
                                if candidate_module_name in hard_modules_non_stdlib
                                else "standard library"
                            ),
                            candidate_module_name.asString(),
                        ),
                    )

        imported_module_name = resolveModuleName(imported_module_name)

        if (
            self.finding in ("absolute", "virtual")
            and isHardModule(imported_module_name)
            and self._isFromlistConstant()
        ):
            if (
                imported_module_name in hard_modules_non_stdlib
                or module_filename is None
                or isStandardLibraryPath(module_filename)
            ):
                result = ExpressionImportModuleHard(
                    using_module_name=self.getParentModule().getFullName(),
                    module_name=imported_module_name,
                    value_name=self._getImportedValueName(imported_module_name),
                    extra_module_usages=self._getLoweredExtraModuleUsages(),
                    source_ref=self.source_ref,
                )

                result = wrapExpressionWithSideEffects(
                    side_effects=self.getVisitableNodes(),
                    old_node=self,
                    new_node=result,
                )

                return (
                    result,
                    "new_expression",
                    "Lowered import %s module '%s' to hard import."
                    % (
                        (
                            "hard import"
                            if imported_module_name in hard_modules_non_stdlib
                            else "standard library"
                        ),
                        imported_module_name.asString(),
                    ),
                )
            elif shallWarnUnusualCode():
                unusual_logger.warning(
                    "%s: Standard library module '%s' used from outside path %r."
                    % (
                        self.source_ref.getAsString(),
                        imported_module_name.asString(),
                        module_filename,
                    )
                )

        if (
            self.finding == "absolute"
            and self.module_kind == "built-in"
            and self._isFromlistConstant()
            and isBuiltinModuleName(imported_module_name)
        ):
            result = makeExpressionImportModuleBuiltin(
                using_module_name=self.getParentModule().getFullName(),
                module_name=imported_module_name,
                value_name=self._getImportedValueName(imported_module_name),
                extra_module_usages=self._getLoweredExtraModuleUsages(),
                source_ref=self.source_ref,
            )

            result = wrapExpressionWithSideEffects(
                side_effects=self.getVisitableNodes(),
                old_node=self,
                new_node=result,
            )

            return (
                result,
                "new_expression",
                "Lowered import of built-in module '%s' to built-in import."
                % imported_module_name.asString(),
            )

        if self.finding == "not-found":
            if imported_module_name in hard_modules_limited:
                result = makeRaiseImportErrorReplacementExpression(
                    expression=self, module_name=imported_module_name
                )

                return (
                    result,
                    "new_raise",
                    "Lowered import of missing standard library module '%s' to hard import."
                    % imported_module_name.asString(),
                )

        elif self.used_modules and decideImportLoweringToFixed(self.found_module_name):
            result = self._getLoweredFixedImport(trace_collection=trace_collection)

            if result is not None:
                return (
                    result,
                    "new_expression",
                    "Lowered import of module '%s' to fixed import."
                    % self.found_module_name.asString(),
                )

        return None

    def computeExpression(self, trace_collection):
        if self.follow_attempted:
            if self.finding == "not-found":
                trace_collection.onExceptionRaiseExit(BaseException)
            else:
                # If we know it exists, only RuntimeError shall occur.
                trace_collection.onExceptionRaiseExit(RuntimeError)

            trace_collection.onModuleUsageAttempts(self.used_modules)

            return self, None, None

        trace_collection.onExceptionRaiseExit(BaseException)

        module_name = self.subnode_name

        if module_name.isCompileTimeConstant():
            imported_module_name = module_name.getCompileTimeConstant()

            module_filename = self._attemptFollow(module_name=imported_module_name)
            self.follow_attempted = True

            trace_collection.onModuleUsageAttempts(self.used_modules)

            if type(imported_module_name) in (str, unicode):
                lowered = self._computeStringModuleNameImport(
                    imported_module_name=imported_module_name,
                    module_filename=module_filename,
                    trace_collection=trace_collection,
                )
                if lowered is not None:
                    return lowered
            else:
                # TODO: This doesn't preserve side effects.
                (
                    new_node,
                    change_tags,
                    message,
                ) = trace_collection.getCompileTimeComputationResult(
                    node=self,
                    computation=lambda: __import__(
                        module_name.getCompileTimeConstant()
                    ),
                    description="Replaced '__import__' call with non-string module name argument.",
                )

                assert change_tags == "new_raise", module_name

                return new_node, change_tags, message

        # Doing this twice does no harm, as usage attempts are stored in a set.
        trace_collection.onModuleUsageAttempts(self.used_modules)

        # TODO: May return a module or module variable reference of some sort in
        # the future with embedded modules.
        return self, None, None

    # TODO: Add computeExpressionImportName

    @staticmethod
    def mayRaiseException(exception_type):
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class StatementImportStar(StatementImportStarBase):
    kind = "STATEMENT_IMPORT_STAR"

    named_children = ("module",)
    node_attributes = ("target_scope",)
    auto_compute_handling = "post_init,operation"

    def postInitNode(self):
        # TODO: Abstract these things in some better way, and do not make it permanent.
        if type(self.target_scope) is GlobalsDictHandle:
            self.target_scope.markAsEscaped()

    def getTargetDictScope(self):
        return self.target_scope

    def setTargetDictScope(self, target_scope):
        self.target_scope = target_scope

    def computeStatementOperation(self, trace_collection):
        trace_collection.onLocalsDictEscaped(self.target_scope)
        trace_collection.removeAllKnowledge()

        # Iterating '__all__' may raise arbitrary exceptions.
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def mayRaiseException(exception_type):
        # TODO: Check '__all__' if it can really raise.
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True

    @staticmethod
    def getStatementNiceName():
        return "star import statement"


class ExpressionImportName(ChildrenExpressionImportNameMixin, ExpressionBase):
    kind = "EXPRESSION_IMPORT_NAME"

    named_children = ("module",)

    __slots__ = ("import_name",)

    def __init__(self, module, import_name, source_ref):
        ChildrenExpressionImportNameMixin.__init__(self, module=module)

        ExpressionBase.__init__(self, source_ref)

        self.import_name = import_name

        assert module is not None

    def getImportName(self):
        return self.import_name

    def getDetails(self):
        return {"import_name": self.import_name}

    @staticmethod
    def isExpressionImportName():
        return True

    def computeExpression(self, trace_collection):
        return self.subnode_module.computeExpressionImportName(
            import_node=self,
            import_name=self.import_name,
            trace_collection=trace_collection,
        )

    def mayRaiseException(self, exception_type):
        return self.subnode_module.mayRaiseException(
            exception_type
        ) or self.subnode_module.mayRaiseExceptionImportName(
            exception_type=exception_type, import_name=self.import_name
        )

    def mayRaiseExceptionOperation(self):
        return self.subnode_module.mayRaiseExceptionImportName(
            exception_type=BaseException, import_name=self.import_name
        )


class ExpressionImportNameLazy(ExpressionImportName):
    """Opt-in lazy top-level import name eligible for forward propagation."""

    kind = "EXPRESSION_IMPORT_NAME_LAZY"

    __slots__ = ()

    @staticmethod
    def isLazyImport():
        return True

    def computeExpressionImportName(self, import_node, import_name, trace_collection):
        if not import_node.isLazyImport():
            assert import_node.subnode_module is self, import_node
            trace_collection.onExceptionRaiseExit(BaseException)
            trace_collection.onControlFlowEscape(self)

            return (
                ExpressionImportNameLazy(
                    module=self,
                    import_name=import_name,
                    source_ref=import_node.source_ref,
                ),
                "new_expression",
                "Lowered import name '%s' of lazy import to lazy import." % import_name,
            )

        return ExpressionImportName.computeExpressionImportName(
            self,
            import_node=import_node,
            import_name=import_name,
            trace_collection=trace_collection,
        )


def makeExpressionImportModuleFixed(
    using_module_name, module_name, value_name, extra_module_usages, source_ref
):
    module_name = resolveModuleName(module_name)
    value_name = resolveModuleName(value_name)

    if isHardModule(module_name):
        return ExpressionImportModuleHard(
            using_module_name=using_module_name,
            module_name=module_name,
            value_name=value_name,
            extra_module_usages=extra_module_usages,
            source_ref=source_ref,
        )
    else:
        return ExpressionImportModuleFixed(
            module_name=module_name,
            value_name=value_name,
            extra_module_usages=extra_module_usages,
            source_ref=source_ref,
        )


def makeExpressionImportModuleBuiltin(
    using_module_name, module_name, value_name, extra_module_usages, source_ref
):
    module_name = resolveModuleName(module_name)
    value_name = resolveModuleName(value_name)

    if isHardModule(module_name):
        return ExpressionImportModuleHard(
            using_module_name=using_module_name,
            module_name=module_name,
            value_name=value_name,
            extra_module_usages=extra_module_usages,
            source_ref=source_ref,
        )
    else:
        return ExpressionImportModuleBuiltin(
            module_name=module_name,
            value_name=value_name,
            extra_module_usages=extra_module_usages,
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
