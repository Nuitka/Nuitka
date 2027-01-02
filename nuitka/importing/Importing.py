#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Locating modules and package source on disk.

The actual import of a module would already execute code that changes things.
Imagine a module that does ``os.system()``, it would be done during
compilation. People often connect to databases, and these kind of things, at
import time.

Therefore CPython exhibits the interfaces in an ``imp`` module in standard
library, which one can use those to know ahead of time, what file import would
load. For us unfortunately there is nothing in CPython that is easily
accessible and gives us this functionality for packages and search paths
exactly like CPython does, so we implement here a multi step search process
that is compatible.
"""

import collections
import os
import sys

from nuitka.__past__ import iter_modules
from nuitka.containers.Namedtuples import makeNamedtupleClass
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.Errors import NuitkaCodeDeficit
from nuitka.options.Options import (
    getMainEntryPointFilenames,
    getMainModuleName,
    getModuleForceNamespace,
    getOutputFolderName,
    getProjectName,
    hasPythonFlagNoCurrentDirectoryInPath,
    hasPythonFlagPackageMode,
    shallExplainImports,
)
from nuitka.OutputDirectories import getSourceDirectoryPath
from nuitka.plugins.Hooks import (
    createVirtualModule,
    decideRecompileExtensionModules,
    getPackageExtraScanPaths,
    suppressUnknownImportWarning,
)
from nuitka.PythonFlavors import isMonolithPy
from nuitka.PythonVersions import python_version
from nuitka.SourceCodeReferences import makeSourceReferenceFromFilename
from nuitka.States import states
from nuitka.Tracing import recursion_logger
from nuitka.tree.ReformulationMultidist import locateMultidistModule
from nuitka.utils.AppDirs import getCacheDir
from nuitka.utils.FileOperations import (
    areSamePaths,
    getFileContentsHash,
    getNormalizedAbsolutePath,
    getNormalizedPath,
    getNormalizedPathJoin,
    listDir,
    removeDirectory,
)
from nuitka.utils.Importing import (
    builtin_module_names,
    getExtensionModuleSuffixes,
    getModuleFilenameSuffixes,
    getModuleNameAndKindFromFilenameSuffix,
    getPackageDirFilename,
    hasPackageDirFilename,
    isBuiltinModuleName,
    withTemporarySysPathExtension,
)
from nuitka.utils.ModuleNames import ModuleName
from nuitka.utils.SharedLibraries import (
    hasUniversalOrMatchingMacOSArchitecture,
)
from nuitka.utils.Utils import (
    getLaunchingNuitkaProcessEnvironmentValue,
    isCaseInsensitiveOS,
    isMacOS,
    withNoDeprecationWarning,
)
from nuitka.utils.Zipfiles import getZipFile

from .FakeModules import (
    addVirtualModuleDescription,
    getFakeModulePlugin,
    locateFakeModule,
    locateVirtualModule,
)
from .IgnoreListing import isIgnoreListedNotExistingModule
from .ImportingResults import makeFindModuleResult
from .PreloadedPackages import getPreloadedPackagePath, isPreloadedPackagePath
from .StandardLibrary import isStandardLibraryPath

# Debug traces, enabled via --explain-imports
_debug_module_finding = None

# Do not add current directory to search path.
_safe_path = None


# Debug mode
def setupImportingFromOptions():
    """Set up the importing layer from giving options."""

    # singleton, pylint: disable=global-statement
    global _debug_module_finding
    _debug_module_finding = shallExplainImports()

    global _safe_path
    _safe_path = hasPythonFlagNoCurrentDirectoryInPath()

    global _setup_complete
    _setup_complete = True

    # Lets try and have this complete, please report failures.
    if states.is_debug and not isMonolithPy():
        _checkRaisingBuiltinComplete()

    if isMonolithPy():
        from nuitka.HardImportRegistry import (
            addModuleDynamicBuiltinHard,
            isHardModule,
        )

        for builtin_module_name in sorted(builtin_module_names):
            builtin_module_name = ModuleName(builtin_module_name)

            if not isHardModule(builtin_module_name):
                addModuleDynamicBuiltinHard(builtin_module_name)

    # The source directory is computable from the output folder name or the
    # project name. Generated main entry point files live there and must not be
    # usable to shadow the modules they import.
    if getOutputFolderName() is not None or getProjectName() is not None:
        source_dir = getSourceDirectoryPath(onefile=False, create=False)
    else:
        source_dir = None

    for filename in getMainEntryPointFilenames():
        # Inform the importing layer about the main script directory, so it can use
        # it when attempting to follow imports.

        main_dir = os.path.dirname(os.path.abspath(filename))

        if source_dir is not None and areSamePaths(source_dir, main_dir):
            continue

        addMainScriptDirectory(main_dir)


def _checkRaisingBuiltinComplete():
    for module_name in builtin_module_names:
        assert module_name in _stdlib_module_raises, module_name


warned_about = set()

# Directory where the main script lives. Should attempt to import from there.
_main_paths = OrderedSet()

# Flag indicating that importing layer setup has completed.
_setup_complete = False

# Additions to sys.paths from plugins.
_extra_paths = OrderedSet()

# Reason used for usage attempts that plugins decided as implicit imports, so
# these can be identified for caching and reporting.
_implicit_import_reason = "implicit import"


ModuleUsageAttempt = makeNamedtupleClass(
    "ModuleUsageAttempt",
    (
        "module_name",
        "filename",
        "module_kind",
        "finding",
        "level",
        "source_ref",
        "reason",
    ),
)


def isSyntheticModuleUsage(module_usage):
    """Check if a module usage attempt is synthetic.

    Notes:
        Synthetic usages, e.g. plugin provided implicit imports and standard
        library auto-inclusions, have no source code reference, they are not
        traced from module code.

    Args:
        module_usage: Module usage attempt to check.

    Returns:
        bool: True if this usage is synthetic.
    """
    return module_usage.source_ref is None


def _makeModuleUsageReason(reason):
    """Create the reason for a plugin provided module usage attempt.

    Args:
        reason: Reason provided by the plugin or None.

    Returns:
        str: Reason to use for the usage attempt.
    """
    if reason is not None:
        return "%s: %s" % (_implicit_import_reason, reason)

    return _implicit_import_reason


def makeSyntheticModuleUsageAttempt(
    module_name, filename, module_kind, finding, reason
):
    """Create a module usage attempt without a source code reference.

    Notes:
        These are not stored in the module cache, see
        'isSyntheticModuleUsage'.

    Args:
        module_name: Module name of the used module.
        filename: Filename of the used module.
        module_kind: Kind of the used module.
        finding: Finding of the used module.
        reason: Reason for the usage.

    Returns:
        ModuleUsageAttempt: The synthetic usage attempt.
    """
    assert reason is not None

    return ModuleUsageAttempt(
        module_name=module_name,
        filename=filename,
        module_kind=module_kind,
        finding=finding,
        level=0,
        source_ref=None,
        reason=reason,
    )


def makePluginModuleUsageAttempt(module_name, filename, module_kind, finding, reason):
    """Create a module usage attempt for a plugin provided implicit import.

    Args:
        module_name: Module name of the implicitly imported module.
        filename: Filename of the implicitly imported module.
        module_kind: Kind of the implicitly imported module.
        finding: Finding of the implicitly imported module.
        reason: Reason provided by the plugin or None.

    Returns:
        ModuleUsageAttempt: The plugin provided usage attempt.
    """
    return makeSyntheticModuleUsageAttempt(
        module_name=module_name,
        filename=filename,
        module_kind=module_kind,
        finding=finding,
        reason=_makeModuleUsageReason(reason),
    )


def makeModuleUsageAttempt(
    module_name, filename, module_kind, finding, level, source_ref, reason
):
    assert source_ref is not None
    assert reason is not None

    # The looked for module usage attempt, cannot be a relative module name
    assert module_name.getTopLevelPackageName() != "", source_ref

    return ModuleUsageAttempt(
        module_name=module_name,
        filename=filename,
        module_kind=module_kind,
        finding=finding,
        level=level,
        source_ref=source_ref,
        reason=reason,
    )


def makeParentModuleUsagesAttempts(module_usage_attempt):
    result = []

    for parent_package_name in module_usage_attempt.module_name.getParentPackageNames():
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

        result.append(
            makeModuleUsageAttempt(
                module_name=parent_package_name,
                filename=parent_module_filename,
                finding=parent_module_finding,
                module_kind=parent_module_kind,
                level=0,
                source_ref=module_usage_attempt.source_ref,
                reason="import path parent",
            )
        )

    result.append(module_usage_attempt)

    return tuple(result)


def addMainScriptDirectory(main_dir):
    """Initialize the main script directory.

    We use this as part of the search path for modules.
    """
    global _setup_complete  # singleton, pylint: disable=global-statement
    _setup_complete = True

    _main_paths.add(main_dir)


def addExtraSysPaths(directories):
    extra_paths_added = False

    for directory in directories:
        assert os.path.isdir(directory), directory

        if directory not in _extra_paths:
            _extra_paths.add(directory)
            extra_paths_added = True

    if extra_paths_added:
        # Extra paths have the lowest priority, so only the cached negative
        # results can change and must not be reused.
        for module_name, result in tuple(module_search_cache.items()):
            if result is ImportError:
                del module_search_cache[module_name]


def getExtraSysPaths():
    return _extra_paths


def hasMainScriptDirectory():
    return bool(_main_paths)


def getMainScriptDirectories():
    """Get directories of the main scripts, for search path considerations.

    Returns:
        OrderedSet of directories.
    """

    return _main_paths


def isPackageDir(dirname):
    """Decide if a directory is a package.

    Before Python3 it's required to have a "__init__.py" file, but then
    it became impossible to decide, and for extra fun, there is also the
    extra packages provided via "*.pth" file tricks by "site.py" loading.
    """

    return (
        "." not in os.path.basename(dirname)
        and os.path.isdir(dirname)
        and (
            python_version >= 0x300
            or isPreloadedPackagePath(dirname)
            or hasPackageDirFilename(dirname)
        )
    )


_package_module_name_cache = {}


def isPackageModuleName(module_name):
    """Decide if the give n module name is a package or not.

    module, Cached as it involves disk access."""

    if module_name not in _package_module_name_cache:
        _module_name, module_filename, _module_kind, _finding = locateModule(
            module_name=module_name,
            parent_package=None,
            level=0,
        )

        (
            _main_added,
            is_package,
            _is_namespace,
            _source_ref,
            _source_filename,
        ) = decideModuleSourceRef(
            filename=module_filename,
            module_name=module_name,
            is_main=False,
            is_fake=False,
            logger=None,
        )

        _package_module_name_cache[module_name] = is_package

    return _package_module_name_cache[module_name]


def getModuleNameAndKindFromFilename(module_filename):
    """Given a filename, decide the module name and kind.

    Args:
        module_name - file path of the module
    Returns:
        Tuple with the name of the module basename, and the kind of the
        module derived from the file suffix. Can be None, None if is is not a
        known file suffix.
    Notes:
        This doesn't concern itself with packages, that needs to be tracked
        by the using code. It cannot be decided from the filename at all.
    """

    if module_filename.endswith(".py"):
        return ModuleName(os.path.basename(module_filename)[:-3]), "py"

    if module_filename.endswith(".pyc"):
        return ModuleName(os.path.basename(module_filename)[:-4]), "pyc"

    # TODO: This sorting is necessary for at least Python2, but probably
    # elsewhere too, need to be sure we follow the scan order of core Python
    # here.
    for suffix in sorted(getExtensionModuleSuffixes(), key=lambda suffix: -len(suffix)):
        if module_filename.endswith(suffix):
            return (
                ModuleName(os.path.basename(module_filename)[: -len(suffix)]),
                "extension",
            )

    if os.path.isdir(module_filename):
        package_filename = getPackageDirFilename(
            path=module_filename, package_name=None
        )

        if package_filename is not None:
            _module_name, module_kind = getModuleNameAndKindFromFilenameSuffix(
                package_filename
            )

            if module_kind is not None:
                return ModuleName(os.path.basename(module_filename)), module_kind

        return ModuleName(os.path.basename(module_filename)), "py"

    return None, None


def isIgnoreListedImportMaker(source_ref):
    if isMonolithPy():
        return True

    return isStandardLibraryPath(source_ref.getFilename())


def warnAboutNotFoundImport(importing, module_name, level, source_ref):
    # This probably should not be dealt with here
    if module_name == "":
        return

    if not isIgnoreListedNotExistingModule(
        module_name
    ) and not isIgnoreListedImportMaker(source_ref):
        key = module_name, level

        if key not in warned_about:
            warned_about.add(key)

            if suppressUnknownImportWarning(
                importing=importing, source_ref=source_ref, module_name=module_name
            ):
                return

            if level == 0:
                level_desc = "as absolute import"
            elif level == -1:
                level_desc = "as relative or absolute import"
            elif level == 1:
                level_desc = "%d package level up" % level
            else:
                level_desc = "%d package levels up" % level

            if _debug_module_finding:
                if importing.getFullName().getPackageName() is not None:
                    recursion_logger.warning(
                        "%s: Cannot find '%s' in package '%s' %s."
                        % (
                            source_ref.getAsString(),
                            module_name,
                            importing.getFullName().getPackageName().asString(),
                            level_desc,
                        )
                    )
                else:
                    recursion_logger.warning(
                        "%s: Cannot find '%s' %s."
                        % (
                            source_ref.getAsString(),
                            module_name,
                            level_desc,
                        )
                    )


def normalizePackageName(module_name):
    # The "os.path" is strangely hacked into the "os" module, dispatching per
    # platform, we either cannot look into it, or we require that we resolve it
    # here correctly.
    if module_name == "os.path":
        module_name = ModuleName(os.path.basename(os.path.__name__))

    return module_name


# Avoid creating this over and over
_find_module_not_found = makeFindModuleResult(
    found_module_name=None,
    module_package=None,
    module_filename=None,
    module_kind=None,
    finding="not-found",
)


def _makePluginProvidedModuleLogMessage(
    module_name, relative_name, module_kind_name, plugin
):
    """Create the log message for a located plugin provided module.

    Args:
        module_name: the full module name that was searched.
        relative_name: the relative module name used for logging or None.
        module_kind_name: either "fake" or "virtual".
        plugin: plugin that provided the module.

    Returns:
        str
    """
    if relative_name is not None:
        log_message = "findModule: Relative imported %s module '%s' as '%s'" % (
            module_kind_name,
            relative_name,
            module_name,
        )
    else:
        log_message = "findModule: Found %s module '%s'" % (
            module_kind_name,
            module_name,
        )

    return "%s (provided by plugin '%s')." % (log_message, plugin.plugin_name)


def _locatePluginProvidedModule(module_name, relative_name, logger):
    """Locate a fake or plugin provided virtual module.

    Notes:
        Fake modules, virtual modules and real modules must be mutually
        exclusive, collisions are an error. Preloaded packages are checked by
        the callers before this is called.

    Args:
        module_name: the full module name that was searched.
        relative_name: the relative module name used for logging or None.
        logger: logger to use or None.

    Returns:
        FindModuleResult or None
    """
    fake_result = locateFakeModule(module_name)

    virtual_module = createVirtualModule(module_name)

    if virtual_module is not None:
        virtual_module_description, virtual_module_plugin = virtual_module

        addVirtualModuleDescription(
            module_name=module_name,
            description=virtual_module_description,
            plugin=virtual_module_plugin,
        )

        virtual_result = locateVirtualModule(module_name)
    else:
        virtual_module_plugin = None
        virtual_result = None

    try:
        _found_module_name, module_filename, _module_kind = _findModule(
            module_name=module_name,
            logger=None,
        )
    except ImportError:
        module_filename = None

    if module_filename is not None:
        if fake_result is not None:
            module_kind_name = "fake"
        elif virtual_result is not None:
            module_kind_name = "virtual"
        else:
            return None

        return recursion_logger.sysexit(
            "Error, %s module name '%s' collides with real module in '%s'."
            % (module_kind_name, module_name, module_filename)
        )

    if fake_result is not None and virtual_result is not None:
        return recursion_logger.sysexit(
            "Error, module name '%s' is provided as both fake and virtual module."
            % module_name
        )

    if fake_result is not None:
        if logger is not None:
            logger.info(
                _makePluginProvidedModuleLogMessage(
                    module_name=module_name,
                    relative_name=relative_name,
                    module_kind_name="fake",
                    plugin=getFakeModulePlugin(module_name),
                )
            )

        return fake_result

    if virtual_result is not None:
        if logger is not None:
            logger.info(
                _makePluginProvidedModuleLogMessage(
                    module_name=module_name,
                    relative_name=relative_name,
                    module_kind_name="virtual",
                    plugin=virtual_module_plugin,
                )
            )

        return virtual_result

    return None


def findModule(module_name, parent_package, level, logger):
    """Find a module with given package name as parent.

    The package name can be None of course. Level is the same
    as with "__import__" built-in. Warnings are optional.

    Returns:
        FindModuleResult namedtuple describing the located module.
    """
    # We have many branches here, because there are a lot of cases to try.
    # pylint: disable=too-many-branches,too-many-return-statements

    assert type(module_name) is ModuleName, module_name

    if logger is not None:
        logger.info(
            "findModule: Enter to search %r in package %r level %s."
            % (module_name, parent_package, level)
        )

    # Do not allow star imports to get here. We just won't find modules with
    # that name, but it would be wasteful.
    assert module_name != "*"

    if level > 1:
        if parent_package is None:
            return _find_module_not_found

        parent_package = parent_package.getRelativePackageName(level - 1)

        # When the level exceeds the package name, this is a relative import
        # beyond the top-level package. At run time that is an error, and we
        # must not try to locate such a module. This can however legitimately
        # occur when compiling a package as module, where the run time parent
        # package is not known at compile time, and the import needs to be
        # resolved at run time, so this is not reported as an error.
        if parent_package is None or not parent_package:
            return _find_module_not_found

    if level == 1 and not module_name:
        # Not actually allowed, but we only catch that at run-time.
        if parent_package is None:
            return _find_module_not_found

        module_name = parent_package
        parent_package = None
        level = 0

    # Try relative imports first if we have a parent package.
    if level != 0 and parent_package is not None:
        if module_name:
            full_name = ModuleName(parent_package + "." + module_name)
        else:
            full_name = ModuleName(parent_package)

        full_name = normalizePackageName(full_name)

        preloaded_path = getPreloadedPackagePath(module_name)

        if preloaded_path is not None:
            module_filename = preloaded_path[0]

            return makeFindModuleResult(
                found_module_name=full_name,
                module_package=full_name.getPackageName(),
                module_filename=module_filename,
                module_kind="py",
                finding="pth",
            )

        plugin_result = _locatePluginProvidedModule(
            module_name=full_name,
            relative_name=module_name,
            logger=logger,
        )

        if plugin_result is not None:
            return plugin_result

        try:
            found_module_name, module_filename, module_kind = _findModule(
                module_name=full_name,
                logger=logger,
            )
        except ImportError:
            # For relative import, that is OK, we will still try absolute.
            pass
        else:
            if logger is not None:
                logger.info(
                    "findModule: Relative imported module '%s' as '%s' in filename '%s':"
                    % (module_name, full_name, module_filename)
                )

            return makeFindModuleResult(
                found_module_name=found_module_name,
                module_package=full_name.getPackageName(),
                module_filename=module_filename,
                module_kind=module_kind,
                finding="relative",
            )

    if level < 1 and module_name:
        module_name = normalizePackageName(module_name)

        package_name = module_name.getPackageName()

        preloaded_path = getPreloadedPackagePath(module_name)

        if preloaded_path is not None:
            module_filename = preloaded_path[0]

            return makeFindModuleResult(
                found_module_name=module_name,
                module_package=package_name,
                module_filename=module_filename,
                module_kind="py",
                finding="pth",
            )

        plugin_result = _locatePluginProvidedModule(
            module_name=module_name,
            relative_name=None,
            logger=logger,
        )

        if plugin_result is not None:
            return plugin_result

        try:
            found_module_name, module_filename, module_kind = _findModule(
                module_name=module_name,
                logger=logger,
            )
        except ImportError:
            pass
        else:
            if logger is not None:
                logger.info(
                    "findModule: Found absolute imported module '%s' in filename '%s':"
                    % (found_module_name, module_filename)
                )

            return makeFindModuleResult(
                found_module_name=found_module_name,
                module_package=package_name,
                module_filename=module_filename,
                module_kind=module_kind,
                finding="absolute",
            )

    return _find_module_not_found


# Some platforms are case insensitive.
_case_sensitive = not isCaseInsensitiveOS()

ImportScanFinding = collections.namedtuple(
    "ImportScanFinding",
    ("found_as", "found_in", "module_type", "priority", "full_path", "search_order"),
)

_list_dir_cache = {}


def listDirCached(path):
    """Cached listing of a directory."""

    if path not in _list_dir_cache:
        _list_dir_cache[path] = tuple(listDir(path))

    return _list_dir_cache[path]


def flushImportCache():
    """Clear import related caches.

    In some situations, e.g. during package rebuild, we scan and then decide to remove
    files and scan again. This allows that. Nothing in standard Nuitka should do it,
    as it throws away so much.
    """
    _list_dir_cache.clear()
    module_search_cache.clear()


def _findModuleInPath3(
    module_name,
    package_name,
    search_path,
    search_index,
    search_path_entry,
    package_directory,
):
    # First, check for a package with an init file, that would be the
    # first choice.

    # Higher values are lower priority.
    priority_map = {
        "PY_COMPILED": 3,
        "PY_SOURCE": 2,
        "C_EXTENSION": 1,
    }

    if os.path.isdir(package_directory):
        found = False

        for suffix, module_type in getModuleFilenameSuffixes():
            package_file_name = "__init__" + suffix

            file_path = getNormalizedPathJoin(package_directory, package_file_name)

            if os.path.isfile(file_path):
                yield (
                    ImportScanFinding(
                        found_as=ModuleName.makeModuleNameInPackage(
                            module_name, package_name
                        ),
                        found_in=search_path_entry,
                        module_type=module_type,
                        priority=priority_map[module_type],
                        full_path=package_directory,
                        search_order=search_index,
                    )
                )
                found = True

        if not found and python_version >= 0x300:
            yield (
                ImportScanFinding(
                    found_as=ModuleName.makeModuleNameInPackage(
                        module_name, package_name
                    ),
                    found_in=search_path_entry,
                    module_type=10,
                    priority=10,
                    full_path=package_directory,
                    search_order=search_index + len(search_path),
                )
            )

    # Then, check out suffixes of all kinds, but only for one directory.
    if search_path_entry is not None:
        last_module_type = 0
        for suffix, module_type in getModuleFilenameSuffixes():
            # Use first match per kind only.
            if module_type == last_module_type:
                continue

            full_path = getNormalizedPathJoin(search_path_entry, module_name + suffix)

            if os.path.isfile(full_path):
                yield (
                    ImportScanFinding(
                        found_as=ModuleName.makeModuleNameInPackage(
                            module_name, package_name
                        ),
                        found_in=search_path_entry,
                        module_type=module_type,
                        priority=4 + priority_map[module_type],
                        full_path=full_path,
                        search_order=search_index,
                    )
                )
                last_module_type = module_type


def _getSetuptoolsDistutilsPackageDir():
    setuptools_package_dir = locateModule(
        ModuleName("setuptools"), parent_package=None, level=0
    )[1]

    if setuptools_package_dir is not None:
        setuptools_package_dir = getNormalizedPathJoin(
            setuptools_package_dir, "_distutils"
        )

    return setuptools_package_dir


_recompile_extension_modules = {}


def getRecompileDecisionReason(module_name):
    return _recompile_extension_modules.get(module_name, (None, None))


def _findModuleInPathCandidates(package_name, module_name, search_path):
    candidates = OrderedSet()

    considered = set()

    for search_index, search_path_entry in enumerate(search_path):
        normalized_search_path_entry = os.path.normcase(search_path_entry)

        # Don't try again, just with an entry of different casing or complete
        # duplicate.
        if normalized_search_path_entry in considered:
            continue

        considered.add(normalized_search_path_entry)

        package_directory = getNormalizedPathJoin(
            search_path_entry, module_name.asPath()
        )

        for candidate in _findModuleInPath3(
            module_name=module_name,
            package_name=package_name,
            search_path=search_path,
            search_index=search_index,
            search_path_entry=search_path_entry,
            package_directory=package_directory,
        ):
            candidates.add(candidate)

    return candidates


def _addSetuptoolsDistutilsCandidates(candidates, module_name):
    setuptools_package_dir = _getSetuptoolsDistutilsPackageDir()

    if setuptools_package_dir is None:
        return

    for candidate in _findModuleInPath3(
        module_name=module_name,
        package_name=None,
        search_path=[],
        search_path_entry=None,
        package_directory=setuptools_package_dir,
        search_index=-1,
    ):
        candidates.add(candidate)


def _sortModuleScanCandidates(candidates):
    # Sort by priority, with entries from same path element coming first, then
    # desired type.
    if any(candidate.module_type == "C_EXTENSION" for candidate in candidates):

        def prioritize(candidate):
            if candidate.module_type == "PY_SOURCE":
                decision, reason = decideRecompileExtensionModules(candidate.found_as)
                _recompile_extension_modules[candidate.found_as] = decision, reason
            else:
                decision = False

            return (
                candidate.search_order,
                ((candidate.priority - 2) if decision else candidate.priority),
            )

    else:

        def prioritize(candidate):
            return (candidate.search_order, candidate.priority)

    return tuple(sorted(candidates, key=prioritize))


def _pickBestModuleScanCandidate(candidates):
    candidates = _sortModuleScanCandidates(candidates)

    # On case sensitive systems, no resolution needed.
    if _case_sensitive:
        return candidates[0]

    for candidate in candidates:
        if candidate.found_in is None:
            return candidate

        for fullname, _filename in listDirCached(candidate.found_in):
            if fullname == candidate.full_path:
                return candidate

    return None


def _getModuleKind(found_candidate):
    if found_candidate.module_type == "C_EXTENSION":
        return "extension"
    elif found_candidate.module_type == "PY_COMPILED":
        return "pyc"
    else:
        return "py"


def _findModuleInPath2(package_name, module_name, search_path, logger):
    """This is out own module finding low level implementation.

    Just the full module name and search path are given. This is then
    tasked to raise "ImportError" or return a path if it finds it, or
    None, if it is a built-in.
    """
    # We may have to decide between package and module, therefore build
    # a list of candidates.
    candidates = _findModuleInPathCandidates(
        package_name=package_name, module_name=module_name, search_path=search_path
    )

    # TODO: Make this a plugin decision instead.
    if not candidates and package_name is None and module_name == "distutils":
        _addSetuptoolsDistutilsCandidates(
            candidates=candidates, module_name=module_name
        )

    if logger is not None:
        logger.info("Candidates: %r" % candidates)

    found_candidate = _pickBestModuleScanCandidate(candidates) if candidates else None

    if found_candidate is None:
        # Nothing found.
        raise ImportError
    if (
        found_candidate.module_type == "C_EXTENSION"
        and isMacOS()
        and not hasUniversalOrMatchingMacOSArchitecture(
            getPackageDirFilename(
                path=found_candidate.full_path, package_name=module_name
            )
            if os.path.isdir(found_candidate.full_path)
            else found_candidate.full_path
        )
    ):
        # Not usable for target architecture.
        raise ImportError

    return (
        found_candidate.found_as,
        found_candidate.full_path,
        _getModuleKind(found_candidate),
    )


_egg_files = {}


def _unpackPathElement(path_entry):
    if not path_entry:
        return "."  # empty means current directory

    if os.path.isfile(path_entry):
        if path_entry.lower().endswith((".egg", ".zip")):
            if path_entry not in _egg_files:
                checksum = getFileContentsHash(path_entry)

                target_dir = getNormalizedPathJoin(getCacheDir("egg-content"), checksum)

                if not os.path.exists(target_dir):
                    try:
                        with getZipFile(
                            zip_path=path_entry,
                            error_exit=False,
                            logger=recursion_logger,
                        ) as zip_ref:
                            zip_ref.extractall(target_dir)
                    except BaseException:
                        removeDirectory(
                            target_dir,
                            logger=recursion_logger,
                            ignore_errors=True,
                            extra_recommendation=None,
                        )
                        raise

                _egg_files[path_entry] = target_dir

            return _egg_files[path_entry]

    return path_entry


def getPythonUnpackedSearchPath():
    """Python search path with with eggs unpacked."""

    # TODO: Maybe cache this for a given "sys.path" as we do IO checks each time.
    return [_unpackPathElement(path_element) for path_element in sys.path]


def getPackageSearchPath(package_name):
    # TODO: Some branches here are hard coded things that ought to be plugin
    # decisions, pylint: disable=too-many-branches

    if not _setup_complete:
        return None

    # A forced namespace gives the compilation root its actual runtime identity.
    # It may be relocated on disk, so resolve its descendants relative to its
    # supplied source directory, not an unrelated same-named external package.
    if getModuleForceNamespace() and package_name is not None:
        if package_name == getMainModuleName():
            root_path = getMainEntryPointFilenames()[0]

            if not os.path.isdir(root_path):
                return OrderedSet()

            return OrderedSet(
                (root_path,)
                + getPackageExtraScanPaths(
                    package_name=package_name, package_dir=root_path
                )
            )

    if package_name is None:
        if hasPythonFlagPackageMode():
            # For "python -m" mode, the current directory is what CPython
            # searches first, and it takes precedence over the main script
            # directory.
            result = []

            if not _safe_path:
                result.append(os.getcwd())

            result += list(_main_paths)
        else:
            # The main script directory comes first, as for CPython running a
            # script, where the current directory is not searched by default.
            # A package's enclosing namespace directory is not a top-level
            # import search path in a build with a known runtime namespace.
            result = [] if getModuleForceNamespace() else list(_main_paths)

            if not _safe_path:
                result.append(os.getcwd())

        result += getPythonUnpackedSearchPath() + list(_extra_paths)
    else:
        preloaded_path = getPreloadedPackagePath(package_name)

        if preloaded_path is not None:
            return preloaded_path

        parent_package_name, child_package_name = package_name.splitModuleBasename()

        def getPackageDirCandidates(element):
            package_dir = getNormalizedPathJoin(element, child_package_name.asPath())

            # Hack for "uniconvertor". TODO: Move this to plug-in decision. This
            # fails the package directory test, but at run time should be a package.
            # spell-checker: ignore uniconvertor
            yield package_dir, package_name == "uniconvertor.app.modules"

            for extra_path in getPackageExtraScanPaths(package_name, package_dir):
                yield extra_path, True

        result = []

        # TODO: Make this a plugin decision instead.
        if package_name == "distutils":
            setuptools_package_dir = _getSetuptoolsDistutilsPackageDir()

            if setuptools_package_dir is not None:
                result.append(setuptools_package_dir)

        for element in getPackageSearchPath(parent_package_name):
            for package_dir, force_package in getPackageDirCandidates(element):
                if force_package or isPackageDir(package_dir):
                    result.append(package_dir)

    return OrderedSet(
        element for element in OrderedSet(result) if os.path.exists(element)
    )


def _findModuleInPath(module_name, logger):
    package_name, module_name = module_name.splitModuleBasename()

    if logger is not None:
        logger.info(
            "_findModuleInPath: Enter for %s in %s" % (module_name, package_name)
        )

    # The "site" module must be located based on PYTHONPATH before it was
    # executed, while we normally search in PYTHONPATH after it was executed,
    # and on some systems, that fails.
    if package_name is None and module_name == "site":
        candidate = getLaunchingNuitkaProcessEnvironmentValue("NUITKA_SITE_FILENAME")

        if candidate:
            return module_name, candidate, "py"

    # Free pass for built-in modules, they need not exist.
    if package_name is None and isBuiltinModuleName(module_name):
        return module_name, None, "built-in"

    if package_name is not None:
        candidate = package_name.getChildNamed(module_name)

        if isBuiltinModuleName(candidate):
            return candidate, None, "built-in"

    # These are existing in the standard library but are effectively inline
    # already and should be avoided to look at.
    if package_name == "importlib" and module_name in (
        "_bootstrap",
        "_bootstrap_external",
    ):
        candidate = package_name.getChildNamed(module_name)
        if candidate.asString() in sys.modules:
            return candidate, None, "built-in"

    search_path = getPackageSearchPath(package_name)

    if logger is not None:
        logger.info(
            "_findModuleInPath: Using search path %s for %s"
            % (search_path, package_name)
        )

    try:
        found_module_name, module_filename, module_kind = _findModuleInPath2(
            package_name=package_name,
            module_name=module_name,
            search_path=search_path,
            logger=logger,
        )
    except SyntaxError:
        # Warn user, as this is kind of unusual.
        recursion_logger.warning(
            "%s: Module cannot be imported due to syntax errors.",
            module_name if package_name is None else package_name + "." + module_name,
        )

        return None, None, None

    if logger is not None:
        logger.info(
            "_findModuleInPath: _findModuleInPath2 gave %s %s"
            % (module_filename, module_kind)
        )

    return found_module_name, module_filename, module_kind


module_search_cache = {}


def _findModule(module_name, logger):
    # Not a good module name. TODO: Push this to ModuleName() creation maybe.
    assert module_name != ""

    if logger is not None:
        logger.info("_findModule: Enter to search '%s'." % module_name)

    assert module_name.getBasename(), module_name

    if getModuleForceNamespace() and module_name == getMainModuleName():
        filename = getMainEntryPointFilenames()[0]

        return module_name, filename, getModuleNameAndKindFromFilename(filename)[1]

    key = module_name

    if key in module_search_cache:
        result = module_search_cache[key]

        if logger is not None:
            logger.info("_findModule: Cached result (see previous call).")

        if result is ImportError:
            raise ImportError

        return result

    try:
        module_search_cache[key] = _findModuleInPath(
            module_name=module_name,
            logger=logger,
        )
    except ImportError:
        module_search_cache[key] = ImportError
        raise

    # assert len(module_search_cache[key]) == 2, (module_name, module_search_cache[key])

    return module_search_cache[key]


def locateModule(module_name, parent_package, level, logger=None):
    """Locate a module with given package name as parent.

    The package name can be None of course. Level is the same
    as with "__import__" built-in.

    Returns:
        Returns a tuple of module name the module has considering
        package containing it, and filename of it which can be a
        directory for packages, the module kind, and the finding
        kind.
    """

    if not _setup_complete:
        raise NuitkaCodeDeficit(
            "Error, cannot locate modules before import mechanism is setup."
        )

    if module_name.isMultidistModuleName():
        return locateMultidistModule(module_name)

    if _debug_module_finding and logger is None:
        logger = recursion_logger

    found_module_name, module_package, module_filename, module_kind, finding = (
        findModule(
            module_name=module_name,
            parent_package=parent_package,
            level=level,
            logger=logger,
        )
    )

    # Allowing ourselves to be lazy.
    assert module_kind is not None or module_filename is None, module_name

    assert module_package is None or (
        type(module_package) is ModuleName and module_package != ""
    ), ("Must not attempt to locate %r" % module_name)

    if module_kind == "built-in":
        module_name = found_module_name
    elif module_filename is not None:
        module_filename = getNormalizedPath(module_filename)
        module_name = found_module_name
    elif finding == "virtual":
        module_name = found_module_name
    elif finding == "not-found":
        if parent_package is not None:
            if not module_name:
                module_name = parent_package
            elif level != 0:
                module_name = ModuleName.makeModuleNameInPackage(
                    package_name=parent_package, module_name=module_name
                )
        elif level > 0:
            module_name = ModuleName("")

    return module_name, module_filename, module_kind, finding


def hasModule(module_name):
    """Tell if a module exists in the installation."""

    _module_name, _module_filename, _module_kind, finding = locateModule(
        module_name=ModuleName(module_name), parent_package=None, level=0
    )

    return finding != "not-found"


_compile_time_modules = {}


def _getCompileTimeModuleSearchPath(module_name):
    """Get the search path entry where Nuitka found a module.

    Notes:
        This is used to import modules for build time computations from the
        same locations that Nuitka's own module finding uses, which can
        include directories that are not on the "sys.path" of the compiling
        process, e.g. added by "global-sys-path" for vendored packages.
    """
    _found_name, module_filename, _module_kind, _finding = locateModule(
        module_name=ModuleName(module_name), parent_package=None, level=0
    )

    if module_filename is None:
        return None

    # For packages the found filename is the directory itself, and for modules
    # it is the file, in both cases the containing directory is the search path
    # entry to use.
    return os.path.dirname(module_filename)


def importFromCompileTime(module_name, must_exist):
    """Import a module from the compiled time stage.

    This is not for using the inline copy, but the one from the actual
    installation of the user. It suppresses warnings and caches the value
    avoid making more __import__ calls that necessary.
    """

    if module_name not in _compile_time_modules:
        search_path = _getCompileTimeModuleSearchPath(module_name)

        with withNoDeprecationWarning():
            try:
                if search_path is None:
                    __import__(module_name)
                else:
                    with withTemporarySysPathExtension(
                        extra_paths=(search_path,),
                        prepend=True,
                    ):
                        __import__(module_name)
            except (ImportError, RuntimeError):
                # Preventing a retry, converted to None for return
                _compile_time_modules[module_name] = False
            else:
                _compile_time_modules[module_name] = sys.modules[module_name]

    # Some code should only use this, after knowing it will be found. Complain if
    # that is not the case.
    assert _compile_time_modules[module_name] or not must_exist

    return _compile_time_modules[module_name] or None


def decideModuleSourceRef(filename, module_name, is_main, is_fake, logger):
    # Many branches due to the many cases

    assert type(module_name) is ModuleName, module_name
    assert filename is not None

    is_namespace = False
    is_package = False

    if is_main and os.path.isdir(filename):
        source_filename = getNormalizedPathJoin(filename, "__main__.py")

        if not os.path.isfile(source_filename):
            sys.stderr.write(
                "%s: can't find '__main__' module in '%s'\n"
                % (os.path.basename(sys.argv[0]), filename)
            )
            sys.exit(2)

        filename = source_filename

        main_added = True
    else:
        main_added = False

    if is_fake:
        source_filename = filename

        source_ref = makeSourceReferenceFromFilename(filename=filename)

        module_name = is_fake

    elif os.path.isfile(filename):
        source_filename = filename

        source_ref = makeSourceReferenceFromFilename(filename=filename)

    elif isPackageDir(filename):
        is_package = True

        source_filename = getPackageDirFilename(
            path=filename,
            package_name=module_name,
        )

        if source_filename is None:
            source_ref = makeSourceReferenceFromFilename(filename=filename).atInternal()
            is_namespace = True
        else:
            source_ref = makeSourceReferenceFromFilename(
                filename=getNormalizedAbsolutePath(source_filename)
            )

    else:
        return logger.sysexit(
            "%s: can't open file '%s'." % (os.path.basename(sys.argv[0]), filename),
            exit_code=2,
        )

    return (
        main_added,
        is_package,
        is_namespace,
        source_ref,
        source_filename,
    )


# spell-checker: ignore _bytesio,_interpchannels,_interpqueues,_lsprof,_multibytecodec
# spell-checker: ignore _posixshmem,_posixsubprocess,_scproxy,_testbuffer
# spell-checker: ignore _testexternalinspection,_testimportmultiple,_testinternalcapi
# spell-checker: ignore _testmultiphase,_testsinglephase,_winapi,_xxinterpchannels
# spell-checker: ignore _xxsubinterpreters,_xxtestfuzz,imageop,pyexpat,xxsubtype
_stdlib_module_raises = {
    "_abc": False,
    "__builtin__": False,
    "_ast": False,
    "_asyncio": False,
    "_bisect": False,
    "_blake2": False,
    "_bytesio": False,
    "_bz2": False,
    "_codecs_cn": False,
    "_codecs_hk": False,
    "_codecs_iso2022": False,
    "_codecs_jp": False,
    "_codecs_kr": False,
    "_codecs_tw": False,
    "_codecs": False,
    "_collections": False,
    "_contextvars": False,
    "_crypt": False,
    "_csv": False,
    "_ctypes": False,
    "_ctypes_test": False,
    "_curses": False,
    "_curses_panel": False,
    "_datetime": False,
    "_dbm": False,
    "_decimal": False,
    "_elementtree": False,
    "_fileio": False,
    "_functools": False,
    "_hashlib": False,
    "_heapq": False,
    "_hmac": False,
    "_hotshot": False,
    "_imp": False,
    "_interpchannels": False,
    "_interpqueues": False,
    "_interpreters": False,
    "_io": False,
    "_json": False,
    "_locale": False,
    "_lsprof": False,
    "_lzma": False,
    "_math_integer": False,
    "_md5": False,
    "_multiprocessing": False,
    "_multibytecodec": False,
    "_opcode": False,
    "_operator": False,
    "_peg_parser": False,
    "_pickle": False,
    "_posixshmem": False,
    "_posixsubprocess": False,
    "_queue": False,
    "_random": False,
    "_remote_debugging": False,
    "_scproxy": False,
    "_sha": False,  # TODO: Not entirely clear if that's true
    "_sha1": False,
    "_sha2": False,
    "_sha256": False,
    "_sha3": False,
    "_sha512": False,
    "_signal": False,
    "_socket": False,
    "_sqlite3": False,
    "_sre": False,
    "_stat": False,
    "_statistics": False,
    "_ssl": True,
    "_string": False,
    "_struct": False,
    "_subprocess": False,
    "_suggestions": False,
    "_symtable": False,
    "_sysconfig": False,
    "_testbuffer": False,
    "_testexternalinspection": False,
    "_testimportmultiple": False,
    "_testinternalcapi": False,
    "_testmultiphase": False,
    "_testsinglephase": False,
    "_thread": False,
    "_tkinter": True,
    "_tokenize": False,
    "_tracemalloc": False,
    "_types": False,
    "_typing": False,
    "_uuid": False,
    "_warnings": False,
    "_weakref": False,
    "_winapi": False,
    "_winreg": False,
    "_xxtestfuzz": False,
    "_xxsubinterpreters": False,
    "_xxinterpchannels": False,
    "_zoneinfo": False,
    "_zstd": False,
    "array": False,
    "atexit": False,
    "audioop": False,
    "binascii": False,
    "builtins": False,
    "cPickle": False,
    "cStringIO": False,
    "cmath": False,
    "datetime": False,
    "errno": False,
    "exceptions": False,
    "faulthandler": False,
    "fcntl": False,
    "future_builtins": False,
    "gc": False,
    "grp": False,
    "imageop": False,
    "imp": False,
    "itertools": False,
    "marshal": False,
    "math": False,
    "mmap": False,
    "msvcrt": False,
    "nis": False,
    "nt": False,
    "operator": False,
    "ossaudiodev": False,
    "parser": False,
    "posix": False,
    "pwd": False,
    "pyexpat": False,
    "readline": True,
    "resource": False,
    "select": False,
    "signal": False,
    "spwd": False,
    "strop": False,
    "sys": False,
    "syslog": False,
    "termios": False,
    "thread": False,
    "time": False,
    "unicodedata": False,
    "winreg": False,
    "xxsubtype": False,
    "zipimport": False,
    "zlib": False,
}


def isRaisingBuiltinModule(module_name):
    assert isBuiltinModuleName(module_name), module_name

    # Return None, if we don't know.
    return _stdlib_module_raises.get(module_name)


def _getChildPackageNames(module_name):
    module_name = ModuleName(module_name)

    _module_name, module_filename, _module_kind, _finding = locateModule(
        parent_package=None, module_name=module_name, level=0
    )

    package_dir = module_filename

    for module_info in iter_modules([package_dir]):
        child_name = module_name.getChildNamed(module_info.name)
        yield child_name

        if module_info.ispkg:  # spell-checker: ignore ispkg
            for sub_module_name in getChildPackageNames(child_name):
                yield sub_module_name


def getChildPackageNames(module_name):
    return tuple(_getChildPackageNames(module_name))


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
