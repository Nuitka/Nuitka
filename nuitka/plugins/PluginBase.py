#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""
Plugins: Welcome to Nuitka! This is your shortest way to become part of it.

This is to provide the base class for all plugins. Some of which are part of
proper Nuitka, and some of which are waiting to be created and submitted for
inclusion by you.

The base class will serve as documentation. And it will point to examples of
it being used.
"""

import ast
import functools
import inspect
import os
import sys
import unittest

from nuitka.__past__ import iter_modules, unicode
from nuitka.containers.Namedtuples import makeNamedtupleClass
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.freezer.IncludedDataFiles import (
    makeIncludedDataDirectory,
    makeIncludedDataFile,
    makeIncludedEmptyDirectory,
    makeIncludedFrameworkDirectory,
    makeIncludedGeneratedDataFile,
    makeIncludedPackageDataFiles,
)
from nuitka.freezer.IncludedEntryPoints import (
    makeDllEntryPoint,
    makeExeEntryPoint,
)
from nuitka.ModuleRegistry import (
    addModuleInfluencingCondition,
    addModuleInfluencingDetection,
    addModuleInfluencingParameter,
    addModuleInfluencingVariable,
    getModuleInclusionInfoByName,
)
from nuitka.options.Experimental import isExperimental
from nuitka.options.Options import (
    getCompanyName,
    getFileVersion,
    getMacOSTargetArch,
    getModuleParameter,
    getProductFileVersion,
    getProductName,
    getProductVersion,
    isDeploymentMode,
    isDllMode,
    isOnefileMode,
    isOnefileTempDirMode,
    isStandaloneMode,
    shallMakeModule,
    shallShowExecutedCommands,
    shallUsePythonDebug,
)
from nuitka.PythonFlavors import (
    isAnacondaPython,
    isCygwinPython,
    isDebianPackagePython,
    isMonolithPy,
    isMSYS2PosixPython,
)
from nuitka.PythonVersions import (
    getTestExecutionPythonVersions,
    is32BitPython,
    python_version,
    python_version_full_str,
    python_version_str,
)
from nuitka.States import states
from nuitka.targets.Targets import getTargetSystemStaticLibPythonPath
from nuitka.Tracing import plugins_logger
from nuitka.utils.AppDirs import getAppdirsModule
from nuitka.utils.Distributions import (
    getCondaMetaDataVersion,
    getDistributionFromModuleName,
    getDistributionName,
    isDistributionCondaPackage,
)
from nuitka.utils.Execution import (
    NuitkaCalledProcessError,
    check_output,
    withEnvironmentVarsOverridden,
)
from nuitka.utils.FileOperations import (
    changeFilenameExtension,
    getFileContents,
    getNormalizedPath,
    getNormalizedPathJoin,
    getReportSourceReference,
)
from nuitka.utils.Importing import (
    getExtensionModuleSuffix,
    isBuiltinModuleName,
    withTemporarySysPathExtension,
)
from nuitka.utils.ModuleNames import (
    ModuleName,
    makeTriggerModuleName,
    post_module_load_trigger_name,
    pre_module_load_trigger_name,
)
from nuitka.utils.SharedLibraries import locateDLL, locateDLLsInDirectory
from nuitka.utils.SlotMetaClasses import getMetaClassBase
from nuitka.utils.Utils import (
    getArchitecture,
    isAIX,
    isAndroidBasedLinux,
    isBSD,
    isFreeBSD,
    isLinux,
    isMacOS,
    isNetBSD,
    isOpenBSD,
    isPosix,
    isPosixWindows,
    isSunOS,
    isWin32Windows,
    withNoWarning,
)

from .Hooks import (
    decideAnnotations,
    decideAssertions,
    decideDocStringsForModuleName,
    registerDecisionCompilation,
)

_warned_unused_plugins = set()

# TODO: Could share data cache with meta data nodes
_package_versions = {}

# Populated during plugin instance creation from their tags given by
# "getEvaluationConditionControlTags" value.
control_tags = {}

_context_dict = None

# Populated when "constants" and "variables" yaml sections get evaluated.
_module_config_constants = {}
_module_config_variables = {}


def _getImportLibModule():
    try:
        import importlib
    except ImportError:
        return None
    else:
        return importlib


def _makeEvaluationContext(logger, full_name, config_module_name, config_name):
    context = TagContext(
        logger=logger,
        full_name=full_name,
        config_module_name=config_module_name,
        config_name=config_name,
    )
    context.update(control_tags)

    context.update(_getEvaluationContext())

    return context


def _getEvaluationContext():
    # Using global here, as this is really a singleton, in the form of a module,
    # pylint: disable=global-statement
    global _context_dict

    if _context_dict is None:
        _context_dict = {
            "macos": isMacOS(),
            "win32": isWin32Windows(),
            "posix": isPosix(),
            "posix_windows": isPosixWindows(),
            "linux": isLinux(),
            "bsd": isBSD(),
            "freebsd": isFreeBSD(),
            "openbsd": isOpenBSD(),
            "netbsd": isNetBSD(),
            "aix": isAIX(),
            "sunos": isSunOS(),
            "android": isAndroidBasedLinux(),
            "android32": isAndroidBasedLinux() and is32BitPython(),
            "android64": isAndroidBasedLinux() and not is32BitPython(),
            "anaconda": isAnacondaPython(),
            "is_conda_package": _isCondaPackage,
            "debian_python": isDebianPackagePython(),
            "monolithpy": isMonolithPy(),
            "cygwin": isCygwinPython(),
            "msys2_posix": isMSYS2PosixPython(),
            "standalone": isStandaloneMode(),
            "onefile": isOnefileMode(),
            "onefile_cached": not isOnefileTempDirMode(),
            "module_mode": shallMakeModule(),
            "dll_mode": isDllMode(),
            "deployment": isDeploymentMode(),
            # Version information
            "company": getCompanyName(),
            "product": getProductName(),
            "file_version": getFileVersion(),
            "product_version": getProductVersion(),
            "combined_version": getProductFileVersion(),
            # Querying package versions.
            "version": _getPackageVersion,
            "version_str": _getPackageVersionStr,
            "get_dist_name": _getDistributionNameFromPackageName,
            "plugin": _isPluginActive,
            # Iterating packages
            "iterate_modules": _iterate_module_names,
            # Locating package directories
            "get_module_directory": _getModuleDirectory,
            # Checking module presence
            "has_module": _hasModule,
            # Getting data files contents
            "get_data": _getPackageData,
            # Querying package properties
            "has_builtin_module": isBuiltinModuleName,
            # Architectures
            "arch_x86": getArchitecture() in ("x86", "i386", "i686"),
            "arch_amd64": getArchitecture() in ("x86_64", "amd64"),
            "arch_arm64": getArchitecture() in ("arm64", "aarch64"),
            # Frequent used modules
            "sys": sys,
            "os": os,
            "importlib": _getImportLibModule(),
            "appdirs": getAppdirsModule(),
            "unittest": unittest,
            # Python version string
            "python_version_str": python_version_str,
            "python_version_full_str": python_version_full_str,
            # Technical requirements
            "static_libpython": getTargetSystemStaticLibPythonPath(
                python_debug=shallUsePythonDebug()
            )
            is not None,
            # Builtins
            "True": True,
            "False": False,
            "None": None,
            "repr": repr,
            "len": len,
            "str": str,
            "bool": bool,
            "int": int,
            "tuple": tuple,
            "list": list,
            "dict": dict,
            "set": set,
            "getattr": getattr,
            "hasattr": hasattr,
            "frozenset": frozenset,
            "__import__": __import__,
        }

        versions = getTestExecutionPythonVersions()

        for version in versions:
            big, major = version.split(".")
            numeric_version = int(big) * 256 + int(major) * 16
            is_same_or_higher_version = python_version >= numeric_version

            _context_dict["python" + big + major + "_or_higher"] = (
                is_same_or_higher_version
            )
            _context_dict["before_python" + big + major] = not is_same_or_higher_version

        _context_dict["before_python3"] = python_version < 0x300
        _context_dict["python3_or_higher"] = python_version >= 0x300

        if not isMonolithPy():
            _context_dict["extension_std_suffix"] = getExtensionModuleSuffix(
                preferred=True
            )
            _context_dict["extension_suffix"] = getExtensionModuleSuffix(
                preferred=False
            )

    return _context_dict


def _convertVersionToTuple(distribution_name, version_str):
    def numberize(v):
        # For now, we ignore rc/post stuff, hoping it doesn't matter for us.
        return int("".join(d for d in v if d.isdigit()))

    # Anaconda uses placeholders in packages, and different ones come up for
    # pkg_resources and importlib_metadata
    if version_str in ("$PKG_VERSION", "-PKG-VERSION") and isAnacondaPython():
        version_str = getCondaMetaDataVersion(distribution_name)

    return tuple(numberize(d) for d in version_str.split("."))


def _getPackageNameFromDistributionName(distribution_name):
    # spell-checker: ignore objc,opencv,pyobjc

    if distribution_name in ("opencv-python", "opencv-python-headless"):
        return "cv2"
    elif distribution_name == "pyobjc":
        return "objc"
    else:
        return distribution_name


def _getDistributionNameFromPackageName(package_name):
    package_name = ModuleName(package_name)
    distribution = getDistributionFromModuleName(package_name)

    if distribution is None:
        return package_name.asString()
    else:
        return getDistributionName(distribution)


def _isCondaPackage(package_name):
    distribution_name = _getDistributionNameFromPackageName(package_name)

    return isDistributionCondaPackage(distribution_name)


def _getPackageVersion(distribution_name):
    if distribution_name not in _package_versions:
        try:
            if python_version >= 0x380:
                from importlib.metadata import version
            else:
                from importlib_metadata import version

            version_str = version(distribution_name)
            result = _convertVersionToTuple(
                distribution_name=distribution_name,
                version_str=version_str,
            )
        except ImportError:
            try:
                from pkg_resources import (
                    DistributionNotFound,
                    extern,
                    get_distribution,
                )
            except ImportError:
                result = None
            else:
                try:
                    version_str = get_distribution(distribution_name).version
                except DistributionNotFound:
                    result = None
                except extern.packaging.version.InvalidVersion:
                    result = None
                else:
                    result = _convertVersionToTuple(
                        distribution_name=distribution_name,
                        version_str=version_str,
                    )

        if result is None:
            # Fallback if nothing is available, which may happen if no package is installed,
            # but only source code is found.

            # Circular imports
            from nuitka.importing.Importing import getExtraSysPaths

            package_name = _getPackageNameFromDistributionName(distribution_name)
            extra_paths = getExtraSysPaths()

            try:
                with withTemporarySysPathExtension(extra_paths):
                    module = __import__(package_name)
            except ImportError:
                result = None
            else:
                result = _convertVersionToTuple(
                    distribution_name=distribution_name,
                    version_str=module.__version__,
                )

        _package_versions[distribution_name] = result

    return _package_versions[distribution_name]


def _getPackageVersionStr(distribution_name):
    version = _getPackageVersion(distribution_name)

    if version is not None:
        version = ".".join(str(d) for d in version)

    return version


def _getModuleDirectory(module_name):
    from nuitka.importing.Importing import locateModule

    _module_name, module_filename, _module_kind, _finding = locateModule(
        module_name=ModuleName(module_name), parent_package=None, level=0
    )

    return module_filename


def _hasModule(module_name):
    from nuitka.importing.Importing import hasModule

    return hasModule(module_name)


def _getPackageData(package_name, resource, default=None):

    from nuitka.utils.PackageResources import getPackageData

    try:
        return getPackageData(package_name=ModuleName(package_name), resource=resource)
    except FileNotFoundError:
        if default is not None:
            return default

        raise


def _iterate_module_names(package_name):
    package_name = ModuleName(package_name)
    package_path = _getModuleDirectory(module_name=package_name)

    result = []

    for module_info in iter_modules([package_path]):
        module_name = package_name.getChildNamed(module_info.name)
        result.append(module_name.asString())

        if module_info.ispkg:  # spell-checker: ignore ispkg
            result.extend(_iterate_module_names(package_name=module_name))

    return result


def _isPluginActive(plugin_name):
    from .Plugins import getUserActivatedPluginNames

    return plugin_name in getUserActivatedPluginNames()


# Workaround for "ast.literal_eval" not working properly for set literals
# before Python3.9, spell-checker: ignore elts
if python_version >= 0x390:
    _literal_eval = ast.literal_eval
else:

    class RewriteName(ast.NodeTransformer):
        @staticmethod
        def visit_Call(node):
            if node.func.id == "set" and node.args == node.keywords == []:
                if python_version >= 0x380:
                    return ast.Constant(
                        value=set(),
                    )
                else:
                    # TODO: For Python2 it doesn't work to parse sets literals,
                    # if we ever find we need them, we need to workaround that
                    # by maybe implementing it entirely.
                    return ast.Set(
                        # spell-checker: ignore elts
                        elts=[],
                    )

    def _literal_eval(value):
        if "set()" in value:
            value = ast.parse(value, mode="eval")
            RewriteName().visit(value)

        return ast.literal_eval(value)


class NuitkaPluginBase(getMetaClassBase("Plugin", require_slots=False)):
    """Nuitka base class for all plugins.

    Derive your plugin from 'NuitkaPluginBase' please.
    For instructions, see https://github.com/Nuitka/Nuitka/blob/develop/UserPlugin-Creation.rst

    Plugins allow to adapt Nuitka's behavior in a number of ways as explained
    below at the individual methods.

    It is used to deal with special requirements some packages may have (e.g. PyQt
    and tkinter), data files to be included (e.g. "certifi"), inserting hidden
    code, coping with otherwise undetectable needs, or issuing messages in
    certain situations.

    A plugin in general must be enabled to be used by Nuitka. This happens by
    specifying "--enable-plugin" (standard plugins) or by "--user-plugin" (user
    plugins) in the Nuitka command line. However, some plugins are always enabled
    and invisible to the user.

    Nuitka comes with a number of "standard" plugins to be enabled as needed.
    What they are can be displayed using "--plugin-list" option.

    User plugins may be specified (and implicitly enabled) using their Python
    script pathname.
    """

    # Standard plugins must provide this as a unique string which Nuitka
    # then uses to identify them.
    #
    # User plugins are identified by their path and implicitly activated.
    # They however still need to specify some arbitrary non-blank string here,
    # which does not equal the name of an inactivated standard plugin.
    # For working with options, user plugins must set this variable to
    # the script's path (use __file__, __module__ or __name__).
    plugin_name = None

    # Plugin callbacks are called in order of this value, with higher values
    # being called later. This is for plugins that must run after others, e.g.
    # signing must happen after compression and other binary modifications.
    plugin_priority = 0

    def onGeneratedSourceCode(self, source_dir, onefile):
        """Called after all C code has been generated.

        Args:
            source_dir: (str) directory where the C code is
            onefile: (bool) true if this is onefile bootstrap

        Returns:
            None
        """

    @staticmethod
    def isAlwaysEnabled():
        """Request to be always enabled.

        Notes:
            Setting this to true is only applicable to standard plugins. In
            this case, the plugin will be enabled upon Nuitka start-up. Any
            plugin detector class will then be ignored. Method isRelevant() may
            also be present and can be used to fine-control enabling the
            plugin: A to-be-enabled, but irrelevant plugin will still not be
            activated.
        Returns:
            True or False
        """
        return False

    @classmethod
    def isRelevant(cls):
        """Consider if the plugin is relevant.

        Notes:
            A plugin may only be a needed on a certain OS, or with some options,
            but this is only a class method, so you will not have much run time
            information.

        Returns:
            True or False

        """
        return not cls.isDeprecated()

    @classmethod
    def isDeprecated(cls):
        """Is this a deprecated plugin, i.e. one that has no use anymore."""
        return False

    @classmethod
    def isDetector(cls):
        """Is this a detection plugin, i.e. one which is only there to inform."""
        return hasattr(cls, "detector_for")

    @classmethod
    def hasCategory(cls, category):
        return category in cls.getCategories()

    @classmethod
    def getCategories(cls):
        plugin_category = getattr(cls, "plugin_category", None)

        if plugin_category is None:
            result = ()
        else:
            if isinstance(plugin_category, (tuple, list)):
                result = list(plugin_category)
            else:
                result = plugin_category.split(",")

        return OrderedSet(sorted(result))

    @classmethod
    def addPluginCommandLineOptions(cls, group):
        # Call group.add_option() here.
        pass

    def getContainerNamesAvailable(self):
        """Announce container files offered by this plugin.

        Notes:
            These names are usable with '--container=<name>' when no container
            file of that name is found in the built-in containers directory.
            This must not create any files, the actual container file is asked
            for with 'getContainerFileContents' only when it is selected.

        Returns:
            Iterable of container names offered by this plugin.
        """
        # Virtual method, pylint: disable=no-self-use
        return ()

    def getContainerFileContents(self, container_name):
        """Create the contents of a container file for an announced name.

        Args:
            container_name: name announced by 'getContainerNamesAvailable'.

        Returns:
            str, contents of the container file, or None if not provided.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onContainerSelection(self, container_name):
        """React to a container being selected for the compilation.

        Args:
            container_name: name of the container selected with '--container'.

        Notes:
            This can be used to warn about non-commercial containers, or to
            check for requirements of commercial container images.
        """

    def isRequiredImplicitImport(self, module, full_name):
        """Indicate whether an implicitly imported module should be accepted.

        Notes:
            You may negate importing a module specified as "implicit import",
            although this is an unexpected event.

        Args:
            module: the module object
            full_name: of the implicitly import module
        Returns:
            True or False
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return True

    def getImplicitImports(self, module):
        """Return the implicit imports for a given module (iterator).

        Args:
            module: the module object
        Yields:
            implicit imports for the module
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def getVariableConstantValue(self, module_name, variable_name):
        """Return a compile-time constant value for a module-level variable.

        Notes:
            During tree building, when a variable reference is being resolved,
            this hook is consulted. If a non-None value is returned, the
            variable reference is replaced with a compile-time constant of
            that value, enabling dead code elimination and static resolution
            of dynamic imports that depend on the variable.

        Args:
            module_name: full module name object
            variable_name: name of the variable being referenced

        Returns:
            A constant Python value (str, int, etc.) to use instead of the
            variable reference, or None to use the variable normally.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def getLazyImportTargets(self, module_name):
        """Return opt-in lazy-import target namespaces configured for 'module_name'.

        Returns:
            Iterable of module names ('ModuleName' or 'str'), or an empty tuple if none.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def onModuleSourceCode(self, module_name, source_filename, source_code):
        """Inspect or modify source code.

        Args:
            module_name: (str) name of module
            source_code: (str) its source code
        Returns:
            source_code (str)
        Notes:
            Default implementation forwards to `checkModuleSourceCode` which is
            going to allow simply checking the source code without the need to
            pass it back.
        """
        # Virtual method, pylint: disable=unused-argument
        self.checkModuleSourceCode(module_name, source_code)

        return source_code

    def checkModuleSourceCode(self, module_name, source_code):
        """Inspect source code.

        Args:
            module_name: (str) name of module
            source_code: (str) its source code
        Returns:
            None
        """

    def onFrozenModuleAst(self, module_name, source_filename, is_package, tree):
        """Inspect or modify the parsed AST of a frozen bytecode module in place.

        Notes:
            Called after built-in AST normalizations and before compiling the
            AST to bytecode.

        Args:
            module_name: (ModuleName) name of the module
            source_filename: (str) compile-time source filename
            is_package: (bool) True indicates a package
            tree: (ast.Module) parsed AST to inspect or modify in place
        """

    def onFrozenModuleBytecode(self, module_name, is_package, bytecode):
        """Inspect or modify frozen module byte code.

        Args:
            module_name: (str) name of module
            is_package: (bool) True indicates a package
            bytecode: (bytes) byte code
        Returns:
            bytecode (bytes)
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return bytecode

    @staticmethod
    def getJITDecoratorRegistrations():
        """Return JIT decorator handling registrations.

        Notes:
            Names are fully qualified, e.g. "numba.jit". Imported names are
            resolved against their import statement, so "from numba import
            jit" matches "numba.jit" as well.

            Registrations are tuples of decorator name and action. The action
            is either "bytecode", or a tuple of "callback" and a callback
            function. The callback is called with the registered decorator
            name, the containing module, the start and end line, a callable
            returning the module's source lines, and its AST node.

        Returns:
            tuple of decorator name and action tuples, where action is
            "bytecode" or a tuple of "callback" and a callback function.
        """
        return ()

    @staticmethod
    def createPreModuleLoadCode(module):
        """Create code to execute before importing a module.

        Notes:
            Called by @onModuleDiscovered.

        Args:
            module: the module object
        Returns:
            None (does not apply, default)
            tuple (code, documentary string)
            tuple (code, documentary string, flags)
        """
        # Virtual method, pylint: disable=unused-argument
        return None

    @staticmethod
    def createPostModuleLoadCode(module):
        """Create code to execute after loading to a module.

        Notes:
            Called by @onModuleDiscovered.

        Args:
            module: the module object

        Returns:
            None (does not apply, default)
            tuple (code, documentary string)
            tuple (code, documentary string, flags)
        """
        # Virtual method, pylint: disable=unused-argument
        return None

    @staticmethod
    def createFakeModuleDependency(module):
        """Create module to depend on.

        Notes:
            Called by @onModuleDiscovered.

        Args:
            module: the module object

        Returns:
            None (does not apply, default)
            FakeModuleDescription(module_name, source_code, source_filename, reason)
            tuple(module_name, source_code, source_filename, reason)
            iterable of those
        """
        # Virtual method, pylint: disable=unused-argument
        return None

    def createVirtualModule(self, module_name):
        """Create a virtual module for a module name that was not found.

        Notes:
            Called when module location returns "not-found", to give plugins a
            chance to provide generated source code for a module that only
            exists at runtime, e.g. "gi.repository.Gtk".

        Args:
            module_name: full module name that was not found.

        Returns:
            None (does not apply, default)
            FakeModuleDescription(module_name, source_code, source_filename, reason)
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    @staticmethod
    def hasPreModuleLoadCode(module_name):
        return (
            getModuleInclusionInfoByName(
                makeTriggerModuleName(module_name, pre_module_load_trigger_name)
            )
            is not None
        )

    @staticmethod
    def hasPostModuleLoadCode(module_name):
        return (
            getModuleInclusionInfoByName(
                makeTriggerModuleName(module_name, post_module_load_trigger_name)
            )
            is not None
        )

    def onModuleDiscovered(self, module):
        """Called when a module has been discovered and added.

        Notes:
            Notification hook only. To run code before or after loading a
            module, implement 'createPreModuleLoadCode' or
            'createPostModuleLoadCode' instead.

        Args:
            module: module object
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def getPackageExtraScanPaths(self, package_name, package_dir):
        """Provide extra directories to consider submodules to live in.

        Args:
            package_name: full package name
            package_dir: candidate directory path of the package

        Returns:
            Iterable of directory paths; non-existent ones are ignored.
        """

        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def onModuleEncounter(
        self, using_module_name, module_name, module_filename, module_kind
    ):
        """Decide whether to include an encountered module.

        Notes:
            Conflicting boolean decisions from multiple plugins abort
            compilation with an error.

        Args:
            using_module_name: importing module name, or None if user-selected
            module_name: full module name
            module_filename: module path
            module_kind: module kind, e.g. 'py' or 'extension'

        Returns:
            None for no opinion (default), or tuple '(bool, reason)' with a
            reason sentence ending in a period.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onModuleUsageLookAhead(
        self, module_name, module_filename, module_kind, get_module_source
    ):
        """React to tentative recursion of a module coming up.

        For definite usage, use onModuleRecursion where it's a fact and
        happening next. This may be a usage that is later optimized away
        and doesn't impact anything. The main usage is to setup e.g.
        hard imports as a factory, e.g. with detectable lazy loaders.

        Args:
            module_name: full module name
            module_filename: filename
            module_kind: one of "py", "extension" (shared library)
            get_module_source: callable to get module source code if any
        Returns:
            None
        """

    def onModuleRecursion(
        self,
        module_name,
        module_filename,
        module_kind,
        using_module_name,
        source_ref,
        reason,
    ):
        """React to recursion of a module coming up.

        Args:
            module_name: full module name
            module_filename: filename
            module_kind: one of "py", "extension" (shared library)
            using_module_name: name of module that does the usage (None if it is a user choice)
            source_ref: code making the import (None if it is a user choice)
        Returns:
            None
        """

    def onCompilationStartChecks(self):
        """The compilation is setup, locating modules if expected to work.

        Args:
            None
        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use

    def onModuleInitialSet(self):
        """Provide extra modules to the initial root module set.

        Args:
            None
        Returns:
            Iterable of modules, may yield.
        """
        # Virtual method, pylint: disable=no-self-use
        return ()

    def onIncompleteModuleSet(self, module_names):
        """Provide extra modules during the optimization module loop.

        Args:
            module_names - tuple of module names
        Returns:
            Iterable yielding `config_module_name, module_to_add`
        Notes:
            You can use this to conditionally add modules inside optimization passes,
            but for dependencies of modules, use getImplicitImports, to assign the
            dependency to the module that uses it.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def onModuleCompleteSet(self, module_set):
        """Inspect the final set of included modules after recursion completes.

        Notes:
            Read-only notification for warnings, error checks, or preparing
            later stages; the module set cannot be modified here.

        Args:
            module_set: immutable tuple of included module objects
        """

    def onModuleCompleteSetGUI(self, module_set, plugin_binding_name):
        from .Plugins import getOtherGUIBindingNames, getQtBindingNames

        for module in module_set:
            module_name = module.getFullName()

            if module_name == plugin_binding_name:
                continue

            if module_name in getOtherGUIBindingNames():
                if plugin_binding_name in getQtBindingNames():
                    recommendation = "Use '--nofollow-import-to=%s'" % module_name

                    if module_name in getQtBindingNames():
                        problem = "conflicts with"
                    else:
                        problem = "is redundant with"
                else:
                    recommendation = "Use '--enable-plugin=no-qt'"
                    problem = "is redundant with"

                self.warning(
                    """\
Unwanted import of '%(unwanted)s' that %(problem)s '%(binding_name)s' encountered. \
%(recommendation)s or uninstall it for best compatibility with pure Python execution."""
                    % {
                        "unwanted": module_name,
                        "binding_name": plugin_binding_name,
                        "recommendation": recommendation,
                        "problem": problem,
                    }
                )

    def locateModule(self, module_name):
        """Provide a filename / -path for a to-be-imported module.

        Args:
            module_name: (str or ModuleName) full name of module
        Returns:
            filename for module
        """

        from nuitka.importing.Importing import locateModule

        _module_name, module_filename, _module_kind, _finding = locateModule(
            module_name=ModuleName(module_name), parent_package=None, level=0
        )

        return module_filename

    @classmethod
    def locateDLL(cls, dll_name):
        """Locate a DLL by name."""
        return locateDLL(dll_name)

    @classmethod
    def locateDLLsInDirectory(cls, directory):
        """Locate all DLLs in a folder

        Returns:
            list of (filename, filename_relative, dll_extension)
        """
        return locateDLLsInDirectory(directory)

    def makeDllEntryPoint(
        self, source_path, dest_path, module_name, package_name, reason
    ):
        """Create an entry point, as expected to be provided by getExtraDlls."""
        return makeDllEntryPoint(
            logger=self,
            source_path=source_path,
            dest_path=dest_path,
            module_name=module_name,
            package_name=package_name,
            reason=reason,
        )

    def makeExeEntryPoint(
        self, source_path, dest_path, module_name, package_name, reason
    ):
        """Create an entry point, as expected to be provided by getExtraDlls."""
        return makeExeEntryPoint(
            logger=self,
            source_path=source_path,
            dest_path=dest_path,
            module_name=module_name,
            package_name=package_name,
            reason=reason,
        )

    def reportFileCount(self, module_name, count, section=None):
        if count:
            msg = "Found %d %s DLLs from %s%s installation." % (
                count,
                "file" if count < 2 else "files",
                "" if not section else ("'%s' " % section),
                module_name.asString(),
            )

            self.info(msg)

    def getExtraDlls(self, module):
        """Provide IncludedEntryPoint named tuples describing extra needs of the module.

        Args:
            module: the module object needing the binaries
        Returns:
            yields IncludedEntryPoint objects

        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def onCopiedDLL(self, dll_filename):
        """Chance for a plugin to modify DLLs after copy, e.g. to compress it, remove attributes, etc.

        Args:
            dll_filename: the filename of the DLL

        Notes:
            Do not remove or add any files in this method, this will not work well, there
            is e.g. getExtraDLLs API to add things. This is only for post processing as
            described above.

        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def getModuleSpecificDllPaths(self, module_name):
        """Provide a list of directories, where DLLs should be searched for this package (or module).

        Args:
            module_name: name of a package or module, for which the DLL path addition applies.
        Returns:
            iterable of paths
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def getModuleSysPathAdditions(self, module_name):
        """Provide a list of directories, that should be considered in 'PYTHONPATH' when this module is used.

        Args:
            module_name: name of a package or module
        Returns:
            iterable of paths
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def removeDllDependencies(self, dll_filename, dll_filenames):
        """Yield any DLLs / shared libraries not to be included in distribution.

        Args:
            dll_filename: DLL name
            dll_filenames: list of DLLs
        Yields:
            yielded filenames to exclude
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def considerDataFiles(self, module):
        """Yield data files to include for a module.

        Args:
            module: module object that may need extra data files

        Yields:
            'IncludedDataFile' instances (created via 'makeIncludedDataFile',
            'makeIncludedDataDirectory', 'makeIncludedGeneratedDataFile',
            'makeIncludedPackageDataFiles', etc.), or generators yielding them.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def isAcceptableMissingDLL(self, package_name, dll_basename):
        """Check if a missing DLL is acceptable to the plugin.

        Args:
            package_name: name of the package using the DLL
            dll_basename : basename of the DLL, i.e. no suffix
        Returns:
            None (no opinion for that file), True (yes) or False (no)
        """

        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def makeIncludedDataFile(self, source_path, dest_path, reason, tags=""):
        return makeIncludedDataFile(
            source_path=source_path,
            dest_path=dest_path,
            reason=reason,
            tracer=self,
            tags=tags,
        )

    def makeIncludedGeneratedDataFile(self, data, dest_path, reason, tags=""):
        return makeIncludedGeneratedDataFile(
            data=data, dest_path=dest_path, reason=reason, tracer=self, tags=tags
        )

    def makeIncludedDataDirectory(
        self,
        source_path,
        dest_path,
        reason,
        tags="",
        ignore_dirs=(),
        ignore_filenames=(),
        ignore_suffixes=(),
        only_suffixes=(),
        normalize=True,
        raw=False,
    ):
        return makeIncludedDataDirectory(
            source_path=source_path,
            dest_path=dest_path,
            reason=reason,
            tracer=self,
            tags=tags,
            ignore_dirs=ignore_dirs,
            ignore_filenames=ignore_filenames,
            ignore_suffixes=ignore_suffixes,
            only_suffixes=only_suffixes,
            normalize=normalize,
            raw=raw,
        )

    def makeIncludedFrameworkDirectory(self, source_path, dest_path, reason, tags=""):
        return makeIncludedFrameworkDirectory(
            self,
            source_path=source_path,
            dest_path=dest_path,
            reason=reason,
            tags=tags,
        )

    def makeIncludedEmptyDirectory(self, dest_path, reason, tags):
        return makeIncludedEmptyDirectory(
            dest_path=dest_path,
            reason=reason,
            tracer=self,
            tags=tags,
        )

    def makeIncludedPackageDataFiles(
        self, package_name, package_directory, pattern, reason, tags
    ):
        return makeIncludedPackageDataFiles(
            tracer=self,
            package_name=ModuleName(package_name),
            package_directory=package_directory,
            pattern=pattern,
            reason=reason,
            tags=tags,
        )

    def updateDataFileTags(self, included_datafile):
        """Add or remove data file tags."""

    def onDataFileTags(self, included_datafile):
        """Action on data file tags."""

    def onDllTags(self, included_entry_point):
        """Action on DLL tags."""

    def onBeforeCodeParsing(self):
        """Prepare for code parsing, normally not needed."""

    def onStandaloneDistributionFinished(self, dist_dir):
        """Called after successfully creating a standalone distribution.

        Note:
            It is up to the plugin to take subsequent action. Examples are:
            insert additional information (license, copyright, company or
            application description), create installation material, further
            folder clean-up, start downstream applications etc.

        Args:
            dist_dir: the created distribution folder

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onOnefileFinished(self, filename):
        """Called after successfully creating a onefile executable.

        Note:
            It is up to the plugin to take subsequent action. Examples are:
            insert additional information (license, copyright, company or
            application description), create installation material, further
            folder clean-up, start downstream applications etc.

        Args:
            filename: the created onefile executable

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onBootstrapBinary(self, filename):
        """Called after successfully creating a bootstrap binary, but without payload.

        Args:
            filename: the created bootstrap binary, will be modified later

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onStandaloneBinary(self, filename):
        """Called after successfully creating a standalone binary.

        Args:
            filename: the created standalone binary

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onPostProcessingResources(self, result_filename, onefile):
        """Called during post-processing to embed Windows resources or similar attachments.

        Args:
            result_filename: the created binary (module, accelerated exe, dist exe, onefile exe)
            onefile: (bool) whether it is the onefile bootstrap

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onFinalResult(self, filename):
        """Called after successfully finishing a compilation.

        Note:
            Plugins normally don't need this, and what filename is will be
            heavily dependent on compilation modes. Actions can be take here,
            e.g. commercial plugins output generated keys near that executable
            path.
        Args:
            filename: the created binary (module, accelerated exe, dist exe, onefile exe)

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onFinalResultFinished(self, filename):
        """Called after all plugins are done with modifying the final result.

        Note:
            Plugins may still change the binary in "onFinalResult", e.g. by
            signing or compressing it, here it is final. Use this for what
            must see it as it is delivered, e.g. a checksum of it.
        Args:
            filename: the created binary (module, accelerated exe, dist exe, onefile exe)

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def onInstallerOutput(self, filename):
        """Called after an installer has been created.

        Args:
            filename: the created installer, setup executable or DMG file

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def suppressUnknownImportWarning(self, importing, module_name, source_ref):
        """Decide whether to suppress an unknown-import warning.

        Args:
            importing: module object performing the import
            module_name: full name of the unlocated module
            source_ref: 'SourceCodeReference' of the import

        Returns:
            bool, True to suppress the warning.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return False

    def decideCompilation(self, module_name):
        """Decide whether to C-compile a module or include it as bytecode.

        Notes:
            All active plugins are checked; conflicting non-None decisions
            abort compilation with an error.

        Args:
            module_name: full module name

        Returns:
            'compiled', 'bytecode', or None for no opinion (default).
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def registerDecisionCompilation(self, module_name, decision):
        """Register a decision whether to C compile a module or include as bytecode.

        Notes:
            Registers the decision statically to be considered during compilation.

        Args:
            module_name: (str) name of module
            decision: "compiled" or "bytecode"
        """
        registerDecisionCompilation(
            plugin_name=self.plugin_name, module_name=module_name, decision=decision
        )

    def decideRecompileExtensionModules(self, module_name):
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def decideAnnotations(self, module_name):
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def decideDocStrings(self, module_name):
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def decideAssertions(self, module_name):
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def decideBytecodeLineNumbers(self, module_name):
        """Decide whether to keep line numbers in bytecode for a module.

        Notes:
            Returning False also removes PEP 657 column numbers on Python
            3.11+, so 'decideBytecodeColumnNumbers' is not queried for that
            module.

        Args:
            module_name: name of the module being compiled to bytecode

        Returns:
            True to keep line numbers, False to normalize them to line 1,
            or None to abstain and let the default policy apply.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def decideBytecodeColumnNumbers(self, module_name):
        """Decide whether to keep PEP 657 column numbers in bytecode for a module.

        Notes:
            Only queried on Python 3.11+ when bytecode line numbers are kept
            for the module.

        Args:
            module_name: name of the module being compiled to bytecode

        Returns:
            True to keep column numbers, False to omit them,
            or None to abstain and let the default policy apply.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def decideNeedsFrameLocalsProxy(self, module_name, code_qualname):
        """Decide whether a function or class needs a frame locals proxy.

        Args:
            module_name: name of the module containing it
            code_qualname: qualified name of the function or class

        Returns:
            True if a frame locals proxy is needed, None for no opinion
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def getPreprocessorSymbols(self, onefile):
        """Decide which C defines to be used in compilation.

        Notes:
            The plugins can each contribute, but are hopefully using
            a namespace for their defines.

        Args:
            onefile: bool, True if onefile compilation mode

        Returns:
            None for no defines, otherwise dictionary of key to be
            defined, and non-None values if any, i.e. no "-Dkey" only
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        # spell-checker: ignore -Dkey
        return None

    def getBuildDefinitions(self):
        """Decide C source defines to be used in compilation.

        Notes:
            Make sure to use a namespace for your defines, and prefer
            `getPreprocessorSymbols` if you can.

        Returns:
            dict or None for no values
        """
        # Virtual method, pylint: disable=no-self-use
        return None

    def getExtraIncludeDirectories(self):
        """Decide which extra directories to use for C includes in compilation.

        Returns:
            List of directories or None by default
        """

        # Virtual method, pylint: disable=no-self-use
        return None

    @classmethod
    def getPluginDataFilesDir(cls):
        """Helper function that returns path, where data files for the plugin are stored."""
        plugin_filename = getNormalizedPath(sys.modules[cls.__module__].__file__)
        return changeFilenameExtension(plugin_filename, "")

    def getPluginDataFileContents(self, filename):
        """Helper function that returns contents of a plugin data file."""
        return getFileContents(
            getNormalizedPathJoin(
                self.getPluginDataFilesDir(),
                filename,
            )
        )

    @staticmethod
    def getReportSourceReference(source_ref):
        """Format a source reference suitable for user output."""
        return getReportSourceReference(source_ref)

    def onMetaPathLoaderEntryTemplate(self, module, template_args):
        """Modify template arguments for meta path loader entry generation.

        Args:
            module: the module node
            template_args: dict of template arguments (mutated in-place),
                e.g. 'flags' (list), 'module_name', 'file_path', etc.
        """

    def getModuleIncludes(self, context):
        """Return extra include header names for a module's C file.

        Args:
            context: the module code generation context being compiled

        Returns:
            Iterable of header filenames.
        """

        # Virtual method, pylint: disable=no-self-use,unused-argument
        return ()

    def getExtraCodeFiles(self):
        """Add extra code files to the compilation.

        Notes:
            This is generally a bad idea to use unless you absolutely
            know what you are doing.

        Returns:
            None for no extra codes, otherwise dictionary of key to be
            filename, and value to be source code.
        """

        # Virtual method, pylint: disable=no-self-use
        return None

    def getExtraLinkLibraries(self):
        """Decide which link library should be added.

        Notes:
            Names provided multiple times, e.g. by multiple plugins are
            only added once.

        Returns:
            None for no extra link library, otherwise the name as a **str**
            or an iterable of names of link libraries.
        """

        # Virtual method, pylint: disable=no-self-use
        return None

    def getExtraLinkDirectories(self):
        """Decide which link directories should be added.

        Notes:
            Directories provided multiple times, e.g. by multiple plugins are
            only added once.

        Returns:
            None for no extra link directory, otherwise the name as a **str**
            or an iterable of names of link directories.
        """

        # Virtual method, pylint: disable=no-self-use
        return None

    def warnUnusedPlugin(self, message, key=None):
        """An inactive plugin may issue a warning if it believes this may be wrong.

        Returns:
            None
        """
        if key is None:
            key = self.plugin_name, message
        else:
            key = self.plugin_name, key

        if key not in _warned_unused_plugins:
            _warned_unused_plugins.add(key)

            plugins_logger.warning(
                "Use '--enable-plugin=%s' for: %s" % (self.plugin_name, message)
            )

    def onDataComposerRun(self):
        """Internal use only.

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use
        return None

    def onDataComposerResult(self, blob_filenames):
        """Internal use only.

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def encodeDataComposerName(self, data_name):
        """Internal use only.

        Returns:
            None
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    _runtime_information_cache = {}

    def queryRuntimeInformationMultiple(
        self, info_name, setup_codes, values, warn_import_error=True
    ):
        # TODO: Visit all usages of queryRuntimeInformationMultiple to decide if
        # warn_import_error=True should be passed for callers where the
        # setup_code importing a module is expected to potentially fail, then
        # remove the default argument.

        # Rather complicated error handling, pylint: disable=too-many-branches

        info_name = self.plugin_name + "_" + info_name
        info_name = info_name.replace("-", "_").replace(".", "_")

        if info_name in self._runtime_information_cache:
            return self._runtime_information_cache[info_name]

        keys = []
        query_codes = ['_result_stdout.write("-*-" * 15 + "\\n")']

        for key, value_expression in values:
            keys.append(key)

            query_codes.append(
                '_result_stdout.write(repr(%s) + "\\n")' % value_expression
            )
            query_codes.append('_result_stdout.write("-" * 27 + "\\n")')

        query_codes.append("_result_stdout.flush()")

        if type(setup_codes) is str:
            setup_codes = setup_codes.splitlines()

        if not setup_codes:
            setup_codes = ("pass",)

        cmd = (
            r"""
from __future__ import print_function
from __future__ import absolute_import
import os,sys

_result_stdout = sys.stdout
if sys.version_info[0] >= 3:
    _dummy_file = open(os.devnull, "w", encoding="utf8", errors="ignore")
else:
    _dummy_file = open(os.devnull, "w")
sys.stdout = _dummy_file

try:
%(setup_codes)s
except ImportError as e:
    sys.stderr.write("\n%%s" %% repr(e))
    sys.exit(38)

if sys.version_info[0] >= 3:
    import builtins
else:
    import __builtin__ as builtins

_orig_import = builtins.__import__

def _import_hook(*args, **kwargs):
    old_stdout = sys.stdout
    old_stderr = sys.stderr

    sys.stdout = _dummy_file
    sys.stderr = _dummy_file

    try:
        return _orig_import(*args, **kwargs)
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr

builtins.__import__ = _import_hook

try:
%(query_codes)s
except Exception as e:
    sys.stderr.write("\n%%s" %% repr(e))
    sys.exit(39)
"""
            % {
                "setup_codes": "\n".join("   %s" % line for line in setup_codes),
                "query_codes": "\n".join("   %s" % line for line in query_codes),
            }
        ).strip()

        if shallShowExecutedCommands():
            self.info("Executing query command:\n%s" % cmd, keep_format=True)

        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf8"

        command = [sys.executable, "-c", cmd]

        if isMacOS():
            command = ["arch", "-" + getMacOSTargetArch()] + command

        try:
            feedback = check_output(command, env=env)
        except NuitkaCalledProcessError as e:
            if e.returncode == 38:
                if warn_import_error:
                    self.warning(
                        "Import error (not installed or broken?) during compile time command execution: %s"
                        % e.stderr.splitlines()[-1]
                    )

                return None

            if states.is_debug:
                self.info(cmd, keep_format=True)

            if e.returncode == 39:
                # TODO: Recognize the ModuleNotFoundError or ImportError exceptions
                # and output the missing module.
                self.warning(
                    "Exception during compile time command execution: %s"
                    % e.stderr.splitlines()[-1]
                )

                return None

            raise

        if str is not bytes:  # We want to work with strings, that's hopefully OK.
            feedback = feedback.decode("utf8")

        if shallShowExecutedCommands():
            self.info("Result of query command:\n%s" % feedback)

        # Ignore Windows newlines difference.
        feedback = [line.strip() for line in feedback.splitlines()]

        while feedback and feedback[0] == "-*-" * 15:
            feedback.pop(0)

        if feedback.count("-" * 27) != len(keys):
            return self.sysexit(
                "Error, mismatch in output retrieving %r information." % info_name
            )

        feedback = [line for line in feedback if line != "-" * 27]

        NamedtupleResultClass = makeNamedtupleClass(info_name, keys)

        try:
            self._runtime_information_cache[info_name] = NamedtupleResultClass(
                *(_literal_eval(value) for value in feedback)
            )
        except ValueError:
            return self.sysexit(
                "Error, non-constant values in output retrieving %r information."
                % info_name
            )

        return self._runtime_information_cache[info_name]

    def queryRuntimeInformationSingle(self, setup_codes, value, info_name=None):
        if info_name is None:
            info_name = "temp_info_for_" + self.plugin_name.replace("-", "_")

        return self.queryRuntimeInformationMultiple(
            info_name=info_name,
            setup_codes=setup_codes,
            values=(("key", value),),
        ).key

    def onFunctionBodyParsing(
        self, module_name, function_qualname, function_name, body
    ):
        """Provide a different function body for the function of that module.

        Should return a boolean, indicating if any actual change was done.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return False

    def onClassBodyParsing(self, module_name, class_name, node):
        """Provide a different class body for the class of that module.

        Should return a boolean, indicating if any actual change was done.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return False

    def decideBytecodeCache(self, module_name):
        """Decide whether the bytecode of a module may be cached.

        Returns:
            False to prevent caching the module's bytecode, None for no opinion.
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def getCacheContributionValues(self, module_name):
        """Provide values that represent the include of a plugin on the compilation.

        This must be used to invalidate cache results, e.g. when using the
        onFunctionBodyParsing function, and other things, that do not directly
        affect the source code. The plugin name is automatically added to the
        values given, so plugins only need to provide their specific values.
        """
        # Virtual method, pylint: disable=unused-argument
        return ()

    def getExtraConstantDefaultPopulation(self):
        """Provide extra global constant values to code generation."""
        # Virtual method, pylint: disable=no-self-use
        return ()

    def decideAllowOutsideDependencies(self, module_name):
        """Decide if outside of Python dependencies are allowed.

        Returns:
            None (no opinion for that module), True (yes) or False (no)
        """
        # Virtual method, pylint: disable=no-self-use,unused-argument
        return None

    def getReportData(self, make_report_path):
        """Provide key/value pairs of data for reporting purposes.

        Args:
            make_report_path: Function to make a path report friendly, plugins
                should use it for path values.

        Returns:
            Iterable of tuples with key and value.
        """
        # Virtual method, pylint: disable=unused-argument
        return ()

    @staticmethod
    def getReportRedactedOptions():
        """Provide option name patterns with values redacted in reports."""
        return ()

    @staticmethod
    def getPackageVersion(module_name):
        """Provide package version of a distribution."""
        distribution_name = _getDistributionNameFromPackageName(module_name)

        return _getPackageVersion(distribution_name)

    def getEvaluationConditionControlTags(self):
        # Virtual method, pylint: disable=no-self-use
        return {}

    @staticmethod
    def isValueForEvaluation(expression):
        return '"' in expression or "'" in expression or "(" in expression

    def evaluateExpressionOrConstant(
        self,
        full_name,
        expression,
        config_name,
        extra_context,
        single_value,
        config_module_name=None,
    ):
        if self.isValueForEvaluation(expression):
            return self.evaluateExpression(
                config_module_name=config_module_name,
                module_name=full_name,
                expression=expression,
                config_name=config_name,
                extra_context=extra_context,
                single_value=single_value,
            )
        else:
            return expression

    def getExpressionConstants(self, full_name):
        if full_name not in _module_config_constants:
            constants = {}

            for count, constant_config in enumerate(
                self.config.get(full_name, section="constants"), start=1
            ):
                declarations = constant_config.get("declarations")

                if declarations:
                    for constant_name, constant_value in declarations.items():
                        constants[constant_name] = self.evaluateExpressionOrConstant(
                            full_name=full_name,
                            expression=constant_value,
                            config_name="constants config #%d" % count,
                            extra_context=None,
                            single_value=False,
                        )

            _module_config_constants[full_name] = constants

        return _module_config_constants[full_name]

    def getExpressionVariables(self, full_name):
        if full_name not in _module_config_variables:
            variables = {}

            for count, variable_config in enumerate(
                self.config.get(full_name, section="variables"), start=1
            ):
                environment = variable_config.get("environment", {})
                setup_codes = variable_config.get("setup_code", ())
                if type(setup_codes) is str:
                    setup_codes = setup_codes.splitlines()
                else:
                    setup_codes = list(setup_codes)
                declarations = variable_config.get("declarations", {})

                if len(declarations) < 1:
                    return self.sysexit(
                        "Error, no variable 'declarations' for %s makes no sense."
                        % full_name
                    )

                setup_codes[0:0] = (
                    "%s=%r" % (constant_name, constant_value)
                    for (
                        constant_name,
                        constant_value,
                    ) in self.getExpressionConstants(full_name=full_name).items()
                )

                env_variables = {}

                for env_name, env_value in environment.items():
                    env_variables[env_name] = self.evaluateExpressionOrConstant(
                        full_name=full_name,
                        expression=env_value,
                        config_name="variables config #%d" % count,
                        extra_context=None,
                        single_value=True,
                    )

                with withEnvironmentVarsOverridden(env_variables):
                    info = self.queryRuntimeInformationMultiple(
                        "%s_variables_%s" % (full_name.asString(), count),
                        setup_codes=setup_codes,
                        values=tuple(declarations.items()),
                    )

                if isExperimental("display-yaml-variables"):
                    self.info("Evaluated %r" % info)

                if info is None:
                    return self.sysexit(
                        "Error, failed to evaluate variables for '%s'." % full_name
                    )

                variables.update(info.asDict())

            _module_config_variables[full_name] = variables

        return _module_config_variables[full_name]

    def _makeConfigEvaluationContext(
        self,
        config_module_name,
        module_name,
        config_name,
    ):
        context = _makeEvaluationContext(
            logger=self,
            full_name=module_name,
            config_module_name=config_module_name,
            config_name=config_name,
        )

        def get_variable(variable_name):
            assert type(variable_name) is str, variable_name

            result = self.getExpressionVariables(full_name=config_module_name)[
                variable_name
            ]

            addModuleInfluencingVariable(
                module_name=module_name,
                config_module_name=config_module_name,
                plugin_name=self.plugin_name,
                variable_name=variable_name,
                control_tags=context.used_tags,
                result=result,
            )

            return result

        def get_constant(constant_name):
            assert type(constant_name) is str, constant_name

            return self.getExpressionConstants(full_name=config_module_name)[
                constant_name
            ]

        context["get_constant"] = get_constant
        context["get_variable"] = get_variable

        def get_parameter(parameter_name, default):
            result = getModuleParameter(config_module_name, parameter_name)

            if result is None:
                result = default

            self.addModuleInfluencingParameter(
                module_name=module_name,
                parameter_name=parameter_name,
                condition_tags_used=context.used_tags,
                result=result,
                config_module_name=config_module_name,
            )

            return result

        context["get_parameter"] = get_parameter

        return context

    def evaluateExpression(
        self,
        config_module_name,
        module_name,
        expression,
        config_name,
        extra_context,
        single_value,
    ):
        module_name = ModuleName(module_name)
        if config_module_name is None:
            config_module_name = module_name
        else:
            config_module_name = ModuleName(config_module_name)

        context = self._makeConfigEvaluationContext(
            config_module_name=config_module_name,
            module_name=module_name,
            config_name=config_name,
        )

        if extra_context:
            context.update(extra_context)

        with withNoWarning():
            # We trust the yaml files, pylint: disable=eval-used
            try:
                result = eval(expression, context)
            except Exception as e:  # Catch all the things, pylint: disable=broad-except
                if states.is_debug:
                    raise

                return self.sysexit(
                    "Error, failed to evaluate expression %r in this context, exception was '%r'."
                    % (expression, e)
                )

        if type(result) not in (str, unicode):
            if single_value:
                self._checkStrResult(
                    value=result, expression=expression, full_name=config_module_name
                )
            else:
                self._checkSequenceResult(
                    value=result, expression=expression, full_name=config_module_name
                )

                for v in result:
                    self._checkStrResult(
                        value=v, expression=expression, full_name=config_module_name
                    )

                # Make it immutable in case it's a list.
                result = tuple(result)

        return result

    def _checkStrResult(self, value, expression, full_name):
        if type(value) not in (str, unicode):
            return self.sysexit(
                """\
Error, expression '%s' for module '%s' did not evaluate to 'str', 'tuple[str]' or 'list[str]' result, but '%s'"""
                % (expression, full_name, type(value))
            )

    def _checkSequenceResult(self, value, expression, full_name):
        if type(value) not in (tuple, list):
            return self.sysexit(
                """\
Error, expression '%s' for module '%s' did not evaluate to 'tuple[str]' or 'list[str]' result."""
                % (expression, full_name)
            )

    def evaluateCondition(
        self,
        full_name,
        condition,
        config_module_name=None,
    ):
        # Note: Caching makes no sense yet, this should all be very fast and
        # cache themselves. TODO: Allow plugins to also update control tag
        # values during later actions, not only at plugin creation.
        if condition == "True":
            return True
        if condition == "False":
            return False

        full_name = ModuleName(full_name)
        if config_module_name is None:
            config_module_name = full_name
        else:
            config_module_name = ModuleName(config_module_name)

        # TODO: Maybe add module name to config name?
        context = self._makeConfigEvaluationContext(
            config_module_name=config_module_name,
            module_name=full_name,
            config_name="'when' configuration",
        )

        with withNoWarning():
            # We trust the yaml files, pylint: disable=eval-used
            try:
                result = eval(condition, context)
            except Exception as e:  # Catch all the things, pylint: disable=broad-except
                if states.is_debug:
                    raise

                return self.sysexit(
                    "Error, failed to evaluate condition '%s' in this context, exception was '%s'."
                    % (condition, e)
                )

        if type(result) is not bool:
            return self.sysexit(
                "Error, condition '%s' for module '%s' did not evaluate to boolean result."
                % (condition, config_module_name)
            )

        addModuleInfluencingCondition(
            module_name=full_name,
            config_module_name=config_module_name,
            plugin_name=self.plugin_name,
            condition=condition,
            control_tags=context.used_tags,
            result=result,
        )

        return result

    def addModuleInfluencingParameter(
        self,
        module_name,
        parameter_name,
        condition_tags_used,
        result,
        config_module_name=None,
    ):
        addModuleInfluencingParameter(
            module_name=module_name,
            config_module_name=config_module_name or module_name,
            plugin_name=self.plugin_name,
            parameter_name=parameter_name,
            condition_tags_used=condition_tags_used,
            result=result,
        )

    def addModuleInfluencingDetection(
        self, module_name, detection_name, detection_value
    ):
        addModuleInfluencingDetection(
            module_name=module_name,
            plugin_name=self.plugin_name,
            detection_name=detection_name,
            detection_value=detection_value,
        )

    @classmethod
    def warning(cls, message, **kwargs):
        # Doing keyword only arguments manually, to keep older Python compatibility, and avoid
        # user errors still.
        mnemonic = kwargs.pop("mnemonic", None)
        if kwargs:
            return plugins_logger.sysexit("Illegal keyword arguments for self.warning")

        plugins_logger.warning(cls.plugin_name + ": " + message, mnemonic=mnemonic)

    @classmethod
    def info(cls, message, keep_format=False):
        plugins_logger.info(message, prefix=cls.plugin_name, keep_format=keep_format)

    @classmethod
    def debug(cls, message, keep_format=False):
        if states.is_debug:
            cls.info(message, keep_format=keep_format)

    @classmethod
    def sysexit(cls, message, mnemonic=None, reporting=True):
        return plugins_logger.sysexit(
            cls.plugin_name + ": " + message, mnemonic=mnemonic, reporting=reporting
        )


class NuitkaDetectorPluginBase(NuitkaPluginBase):
    """Base class for detectors."""

    @classmethod
    def isRelevant(cls):
        """Always relevant by default."""
        return True

    # Needs to be another plugin.
    detector_for = None


class NuitkaNamespaceDetectorPluginBase(NuitkaDetectorPluginBase):
    """Base class for a detector just waiting for a namespace to appear."""

    def _checkFor(self, module_name):
        for detector_namespace in self.detector_namespaces:
            if module_name.hasNamespace(detector_namespace):
                self.warnUnusedPlugin("Missing '%s' support." % detector_namespace)

    # TODO: This actually would be done best when the module set is complete, as
    # in theory, this module using it could become unused again.
    def onModuleDiscovered(self, module):
        """This method checks whether detected plugin is required for a module."""
        self._checkFor(module_name=module.getFullName())

    def onModuleEncounter(
        self, using_module_name, module_name, module_filename, module_kind
    ):
        if shallMakeModule():
            self._checkFor(module_name=module_name)

    # Should be a tuple
    detector_namespaces = ()


class TagContext(dict):
    def __init__(self, logger, full_name, config_module_name, config_name):
        dict.__init__(self)

        self.logger = logger
        self.full_name = full_name
        self.config_module_name = config_module_name
        self.config_name = config_name

        self.used_tags = OrderedSet()
        self.used_variables = OrderedSet()

    def __getitem__(self, key):
        try:
            self.used_tags.add(key)

            return dict.__getitem__(self, key)
        except KeyError:
            if key.startswith("use_"):
                return False

            if key == "no_asserts":
                return decideAssertions(self.full_name) is False

            if key == "no_docstrings":
                return decideDocStringsForModuleName(self.full_name) is False

            if key == "no_annotations":
                return decideAnnotations(self.full_name) is False

            return self.logger.sysexit(
                "Identifier '%s' in %s of module '%s' is unknown."
                % (key, self.config_name, self.config_module_name)
            )


def standalone_only(func):
    """For plugins that have functionality that should be done in standalone mode only."""

    @functools.wraps(func)
    def wrapped(*args, **kwargs):
        if isStandaloneMode():
            return func(*args, **kwargs)
        else:
            if inspect.isgeneratorfunction(func):
                return ()
            else:
                return None

    return wrapped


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
