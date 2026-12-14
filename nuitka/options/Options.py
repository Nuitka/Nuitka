#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Options module

This exposes the choices made by the user. Defaults will be applied here, and
some handling of defaults.

"""

# These are for use in option values.
# spell-checker: ignore etherium,noannotations,noasserts,nodocstrings,norandomization
# spell-checker: ignore nowarnings,uiaccess

import fnmatch
import os
import re
import shlex
import sys

from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.importing.StandardLibrary import isStandardLibraryPath
from nuitka.plugins.Hooks import redactCommandLineArg
from nuitka.Progress import enableProgressBar
from nuitka.PythonFlavors import (
    getPythonFlavorName,
    hasAcceleratedSupportedFlavor,
    isApplePython,
    isCPythonOfficialPackage,
    isMonolithPy,
    isMSYS2MingwPython,
    isTermuxPython,
    isUninstalledPython,
)
from nuitka.PythonPrefixes import getLaunchingSystemPrefixPath
from nuitka.PythonVersions import (
    getNotYetSupportedPythonVersions,
    getSupportedPythonVersions,
    isDebugPython,
    isFreeThreadedPython,
    isPythonWithGil,
    python_release_level,
    python_version,
    python_version_full_str,
    python_version_str,
)
from nuitka.States import states
from nuitka.targets.Targets import (
    checkTargetPreconditions,
    getTargetCouldUseStaticLibPython,
    getTargetSpecification,
    getTargetSystemStaticLibPythonPath,
    isOnefileSupportedTarget,
    isRPathUsingTarget,
    isStandaloneSupportedTarget,
    isWasiTarget,
    isWin32Target,
    setTargetSpecification,
)
from nuitka.Tracing import (
    doNotBreakSpaces,
    general,
    inclusion_logger,
    optimization_logger,
    options_logger,
    progress_logger,
    setQuiet,
)
from nuitka.utils.Download import getPythonBuildStandaloneFullBuildHint
from nuitka.utils.Execution import getExecutablePath
from nuitka.utils.FileOperations import (
    getNormalizedPathJoin,
    getReportPath,
    getUserInputNormalizedPath,
    isLegalPath,
    isNonLocalPath,
    isPathExecutable,
    openTextFile,
    resolveShellPatternToFilenames,
)
from nuitka.utils.Images import checkIconUsage
from nuitka.utils.ModuleNames import ModuleName, checkModuleName
from nuitka.utils.Requirements import (
    filterInstallRequires,
    getUnmetRequirements,
)
from nuitka.utils.Utils import (
    getArchitecture,
    getCPUCoreCount,
    getLaunchingNuitkaProcessEnvironmentValue,
    getLinuxDistribution,
    getMacOSRelease,
    getOS,
    getWindowsRelease,
    isAIX,
    isFreeBSD,
    isLinux,
    isMacOS,
    isOpenBSD,
    isPosixWindows,
    isWin32OrPosixWindows,
    isWin32Windows,
)
from nuitka.Version import getCommercialVersion, getNuitkaVersion
from nuitka.VersionCheck import getNuitkaUpdateStatusValue

from .Experimental import isExperimental
from .OptionParsing import parseOptions, runSpecialCommandsFromOptions
from .PathSpecs import checkPathSpec

options = None
positional_args = None
extra_args = []


def getProjectName():
    """*str* or *None*, value of ``--project-name``, or set by build backend."""
    return options.project_name if options is not None else None


is_nuitka_run = None


def getUserOptions():
    """Accessor the options, only for use in managing plugin options."""
    return options


def _checkOnefileTargetSpec():
    options.onefile_tempdir_spec = checkPathSpec(
        getOnefileTempDirSpec(),
        arg_name="--onefile-tempdir-spec",
        allow_disable=False,
    )

    if options.onefile_tempdir_spec.startswith("{PROGRAM_DIR}"):
        options.onefile_tempdir_spec = options.onefile_tempdir_spec[
            len("{PROGRAM_DIR}") :
        ].lstrip("/\\")

    if os.path.normpath(options.onefile_tempdir_spec) == ".":
        return options_logger.sysexit("""\
Error, using '.' as a value for '--onefile-tempdir-spec' is not supported, \
you cannot unpack the onefile payload into the same directory as the binary, \
as that would overwrite it and cause locking issues as well.""")

    if options.onefile_tempdir_spec.count("{") == 0:
        options_logger.warning(
            """Not using any variables for '--onefile-tempdir-spec' should only be \
done if your program absolutely needs to be in the same path always: '%s'"""
            % options.onefile_tempdir_spec
        )

    if os.path.isabs(options.onefile_tempdir_spec):
        options_logger.warning(
            """\
Using an absolute path should be avoided unless you are targeting a \
very well known environment: anchoring it with e.g. '{TEMP}', \
'{CACHE_DIR}' is recommended: You seemingly gave the value '%s'."""
            % options.onefile_tempdir_spec
        )
    elif not options.onefile_tempdir_spec.startswith(
        ("{TEMP}", "{HOME}", "{CACHE_DIR}")
    ):
        options_logger.warning("""\
Using a path relative to the onefile executable should be avoided \
unless you are targeting a very well known environment, anchoring \
it with e.g. '{TEMP}', '{CACHE_DIR}' is recommended: You seemingly \
gave the value '%s'.""" % options.onefile_tempdir_spec)

    # Trigger checks done in that function as well.
    isOnefileTempDirMode()


def _getVersionInformationValues():
    yield getNuitkaVersion()
    if not os.getenv("NUITKA_MANPAGE_GEN"):
        yield getNuitkaUpdateStatusValue(getUpdateCheckMode())
    yield "Commercial: %s" % getCommercialVersion()
    yield "Python: %s" % sys.version.split("\n", 1)[0]
    yield "Flavor: %s" % getPythonFlavorName()
    if python_version >= 0x3D0:
        if isFreeThreadedPython() and isPythonWithGil():
            yield "GIL: yes (free-threaded build)"
        else:
            yield "GIL: %s" % ("yes" if isPythonWithGil() else "no")
    yield "Executable: %s" % getReportPath(sys.executable)
    yield "OS: %s" % getOS()
    yield "Arch: %s" % getArchitecture()

    if isLinux():
        dist_name, dist_base, dist_version = getLinuxDistribution()

        if dist_base is not None:
            yield "Distribution: %s (based on %s) %s" % (
                dist_name,
                dist_base,
                dist_version,
            )
        else:
            yield "Distribution: %s %s" % (dist_name, dist_version)

    if isWin32OrPosixWindows():
        yield "WindowsRelease: %s" % getWindowsRelease()

    if isMacOS():
        yield "macOSRelease: %s" % getMacOSRelease()


def printVersionInformation():
    print("\n".join(tuple(_getVersionInformationValues())))

    from nuitka.build.SconsInterface import (
        asBoolStr,
        getCommonSconsOptions,
        runScons,
    )

    scons_options, env_values = getCommonSconsOptions()
    scons_options["compiler_version_mode"] = asBoolStr("true")

    runScons(
        scons_options=scons_options,
        env_values=env_values,
        scons_filename="CCompilerVersion.scons",
        source_dir=None,
        source_dir_external=None,
    )


def _warnAppBundleOnlyOption(option_name):
    if isMacOS() and not shallCreateAppBundle() and not options.github_workflow_options:
        options_logger.warning("""\
Note: Using app bundle specific option '%s' unless building macOS app bundle \
need to use --mode=app if you want that.""" % option_name)


def _warnOnefileOnlyOption(option_name):
    if not options.is_onefile:
        if isMacOS() and shallCreateAppBundle():
            options_logger.info("""\
Note: Using onefile mode specific option '%s' has no effect \
with macOS app bundles.""" % option_name)
        else:
            message = """\
Using onefile mode specific option '%s' has no effect \
when '--mode=onefile' is not specified.""" % option_name

            if options.github_workflow_options:
                options_logger.info(message)
            else:
                options_logger.warning(message)


def _warnWasiOnlyOption(option_name):
    if not isWasiTarget():
        message = """\
Using WASI specific option '%s' has no effect \
when '--target=wasm32-wasi' is not specified.""" % option_name

        if options.github_workflow_options:
            options_logger.info(message)
        else:
            options_logger.warning(message)


def _warnWin32OnlyOption(option_name):
    if not isWin32Target():
        message = """\
Using Win32 specific option '%s' has no effect \
when '--target=i686-w64-mingw32' is not specified.""" % option_name

        if options.github_workflow_options:
            options_logger.info(message)
        else:
            options_logger.warning(message)


DLL_HEADER_LANGUAGES = ("c", "rust")


def _warnDllModeOnlyOption(option_name):
    if not isDllMode():
        message = """\
Using DLL mode specific option '%s' has no effect \
when '--mode=dll' is not specified.""" % option_name

        if options.github_workflow_options:
            options_logger.info(message)
        else:
            options_logger.warning(message)


def _normalizeDllHeaderLanguages(raw_values):
    result = OrderedSet()

    for raw_entry in raw_values:
        for item in raw_entry.split(","):
            normalized = item.strip().lower()
            if not normalized:
                continue

            if normalized == "none":
                result.clear()
            elif normalized in DLL_HEADER_LANGUAGES:
                result.add(normalized)
            else:
                options_logger.sysexit(
                    "Error, unsupported '--dll-header-language' value '%s', choose from %s, or 'none'."
                    % (
                        item.strip(),
                        ", ".join("'%s'" % lang for lang in DLL_HEADER_LANGUAGES),
                    )
                )

    return tuple(result)


def _warningModuleModeOnlyOption(option_name):
    if options.compilation_mode not in ("module", "package"):
        if options.github_workflow_options:
            options_logger.info("""\
Using module mode specific option '%s' has no effect \
when neither '--mode=module' or --mode='package' is \
specified.""" % option_name)
        else:
            options_logger.warning("""\
Using module mode specific option '%s' has no effect \
when neither '--mode=module' or --mode='package' is \
specified.""" % option_name)


def _warnExecutableOnlyOption(option_name):
    if shallMakeModule() or isDllMode():
        message = """\
Using executable specific option '%s' has no effect \
in '%s' mode.""" % (
            option_name,
            getCompilationMode(),
        )

        if options.github_workflow_options:
            options_logger.info(message)
        else:
            options_logger.warning(message)


def _warnProjectOnlyOption(option_name):
    message = """\
Using project specific option '%s' has no effect without '--project'.""" % option_name

    if options.github_workflow_options:
        options_logger.info(message)
    else:
        options_logger.warning(message)


def _warnOSSpecificOption(option_name, *supported_os):
    if getOS() not in supported_os:
        if options.github_workflow_options:
            options_logger.info("""\
Note: Using OS specific option '%s' has no effect on %s.""" % (option_name, getOS()))
        else:
            options_logger.warning("""\
Using OS specific option '%s' has no effect on %s.""" % (option_name, getOS()))


def _warnMacOSSpecificOption(option_name):
    _warnOSSpecificOption(option_name, "Darwin")


def _warnWindowsSpecificOption(option_name):
    _warnOSSpecificOption(option_name, "Windows")


def _warnMacOSBundleSpecificOption(option_name):
    _warnAppBundleOnlyOption(option_name)
    _warnMacOSSpecificOption(option_name)


def _warnLinuxSpecificOption(option_name):
    _warnOSSpecificOption(option_name, "Linux")


def _warnLinuxAppOnlyOption(option_name):
    if isLinux() and not isLinuxAppMode() and not options.github_workflow_options:
        options_logger.warning("""\
Note: Using Linux app specific option '%s' has no effect unless \
building with '--mode=app' or '--mode=app-dist' on Linux.""" % option_name)


def _warnLinuxAppSpecificOption(option_name):
    _warnLinuxAppOnlyOption(option_name)
    _warnLinuxSpecificOption(option_name)


def _getDataDirDescription(data_dir_desc):
    src, dst = data_dir_desc.split("=", 1)

    return getUserInputNormalizedPath(src), dst


def _checkDataDirOptionValue(data_dir, option_name):
    if "=" not in data_dir:
        return options_logger.sysexit(
            "Error, malformed '%s' value '%s' description, must specify a relative target path with '=' separating it."
            % (option_name, data_dir)
        )

    src, dst = _getDataDirDescription(data_dir)

    if os.path.isabs(dst):
        return options_logger.sysexit(
            "Error, malformed '%s' value, must specify relative target path for data dir, not '%s' as in '%s'."
            % (option_name, dst, data_dir)
        )

    if not os.path.isdir(src):
        return options_logger.sysexit(
            "Error, malformed '%s' value, must specify existing source data directory, not '%s' as in '%s'."
            % (option_name, src, data_dir)
        )


def _checkFilenameOnlyArgument(option_name, filename, extra_message):
    if os.path.basename(filename) != filename:
        return options_logger.sysexit("""\
Error, '%s' value cannot contain a directory part%s.""" % (option_name, extra_message))

    isLegalPath(filename).sysexitUnlessPositive(
        logger=options_logger,
        message="Error, '%(option_name)s' value '%(filename)s' is not a legal filename: %(reason)s%(extra_message)s.",
        template_args={
            "option_name": option_name,
            "filename": filename,
            "extra_message": extra_message,
        },
    )


def _applyTargetSpecification(target_desc):
    """Normalize the given '--target' value and install the target specification."""
    target_aliases = (
        ("native", "native"),
        ("wasi", "wasm32-wasi"),
        ("wasm32-wasi", "wasm32-wasi"),
        ("wasm32-wasip1", "wasm32-wasi"),
        ("win32", "i686-w64-mingw32"),
        ("windows-x86", "i686-w64-mingw32"),
        ("i686-w64-mingw32", "i686-w64-mingw32"),
    )

    target_spec = dict(target_aliases).get(target_desc)

    if target_spec is None:
        supported_targets = OrderedSet(
            canonical_target for _alias, canonical_target in target_aliases
        )

        return options_logger.sysexit(
            "Error, unsupported cross compilation target '%s'. Supported targets are: %s."
            % (target_desc, ", ".join(supported_targets))
        )

    setTargetSpecification(target_spec)


def parseArgs():
    """Parse the command line arguments

    :meta private:
    """
    # Singleton with many cases checking the options right away, and sysexit is returned
    # pylint: disable=global-statement,too-many-branches,too-many-locals,too-many-return-statements,too-many-statements
    global is_nuitka_run, options, positional_args, extra_args

    is_nuitka_run, options, positional_args, extra_args = parseOptions(
        logger=options_logger
    )

    _applyTargetSpecification(options.target_desc)

    checkTargetPreconditions()

    if options.wasi_python_prefix is not None:
        _warnWasiOnlyOption("--wasi-python-prefix")

    if options.wasi_sdk_path is not None:
        _warnWasiOnlyOption("--wasi-sdk-path")

    if options.win32_python_exe is not None:
        _warnWin32OnlyOption("--win32-python-exe")

    states.is_debug = _isDebug()
    states.is_non_debug = not states.is_debug
    states.is_full_compat = _isFullCompat()

    # Dedicated option for caches, ccache and bytecode
    if options.disable_ccache:
        options.disabled_caches.append("ccache")
    if options.disable_bytecode_cache:
        options.disabled_caches.append("bytecode")
    if getattr(options, "disable_dll_dependency_cache", False):
        options.disabled_caches.append("dll-dependencies")

    states.report_missing_code_helpers = options.report_missing_code_helpers

    output_folder_name = getOutputFolderName()
    if output_folder_name is not None:
        _checkFilenameOnlyArgument("--output-folder-name", output_folder_name, "")

    states.report_missing_trust = options.report_missing_trust

    if not options.is_project_mode:
        if options.project_requires:
            _warnProjectOnlyOption("--project-requires")

        if options.project_name is not None:
            _warnProjectOnlyOption("--project-name")

    if options.container is None:
        for option_name, _dest in options.given_options:
            if option_name.startswith("--container-"):
                return options_logger.sysexit(
                    "Error, using '%s' requires '--container' too." % option_name
                )

    if options.zig:
        if options.clang:
            return options_logger.sysexit(
                "Error, conflicting options '--zig' and '--clang'."
            )

        if isWin32Windows() and getArchitecture() == "x86":
            return options_logger.sysexit(
                "Error, cannot use '--zig' on Windows and x86, only x86_64 is supported."
            )

        if isWin32Windows() and options.mingw64:
            return options_logger.sysexit(
                "Error, conflicting options '--zig' and '--mingw64'."
            )

        if isWin32Windows() and options.msvc_version:
            return options_logger.sysexit(
                "Error, conflicting options '--zig' and '--msvc'."
            )

    if isWin32Windows() and options.mingw64 and options.clang:
        return options_logger.sysexit("""\
Error, conflicting options '--mingw64' and '--clang'. Note that Clang is no \
longer part of Winlibs and therefore no more available this way. Use only \
--clang to use it from a MSVC installation.""")

    if isMSYS2MingwPython() and options.clang:
        return options_logger.sysexit(
            "Error, cannot use '--clang' with MSYS2 MinGW64 Python."
        )

    if (
        isWin32Windows()
        and options.mingw64
        and python_version >= 0x3D0
        and not isExperimental("force-mingw64")
    ):
        return options_logger.sysexit(
            "Error, cannot use '--mingw64' on Python version 3.13 or higher."
        )

    if options.quiet or int(os.getenv("NUITKA_QUIET", "0")):
        setQuiet()

    def _quoteArg(arg):
        if arg.startswith("--"):
            # Handle values too, TODO: Maybe know what arguments use paths at
            # all and not rely on file existence checks.
            if "=" in arg:
                arg_name, value = arg.split("=", 1)

                if value:
                    normalized_value = getUserInputNormalizedPath(value)

                    if os.path.exists(normalized_value) and isNonLocalPath(
                        normalized_value
                    ):
                        value = getReportPath(normalized_value)

                if " " in value or value == "":
                    value = '"%s"' % value

                return "%s=%s" % (arg_name, value)
            else:
                return arg
        elif arg:
            normalized_arg = getUserInputNormalizedPath(arg)

            if os.path.exists(normalized_arg) and isNonLocalPath(normalized_arg):
                arg = getReportPath(normalized_arg)
                if " " in arg:
                    arg = '"%s"' % arg

                return arg
            else:
                return arg
        else:
            return arg

    if options.version:
        printVersionInformation()
        sys.exit(0)

    # This will not return if a non-compiling command is given.
    runSpecialCommandsFromOptions(options)

    options_logger.info(
        leader="Used command line options:",
        message=" ".join(
            doNotBreakSpaces(
                _quoteArg(redactCommandLineArg(arg)) for arg in sys.argv[1:]
            )
        ),
    )

    if (
        getLaunchingNuitkaProcessEnvironmentValue("NUITKA_RE_EXECUTION")
        and not isAllowedToReexecute()
    ):
        return general.sysexit(
            "Error, not allowed to re-execute, but that has happened."
        )

    # Force to persist this one early.
    getLaunchingSystemPrefixPath()

    if getProgressBar() != "none":
        enableProgressBar(getProgressBar())

    if options.verbose_output:
        optimization_logger.setFileHandle(
            # Can only have unbuffered binary IO in Python3, therefore not disabling buffering here.
            openTextFile(
                getUserInputNormalizedPath(options.verbose_output),
                "w",
                encoding="utf8",
            )
        )

        options.verbose = True

    states.is_verbose = options.verbose
    states.data_composer_verbose = options.data_composer_verbose
    states.show_plugin_usage = options.show_plugin_usage

    optimization_logger.is_quiet = not options.verbose

    if options.clean_caches:
        from nuitka.CacheCleanup import cleanCaches

        cleanCaches()

        if not positional_args:
            sys.exit(0)

    if options.is_project_mode:
        _checkProjectRequirements()

    if options.show_inclusion_output:
        inclusion_logger.setFileHandle(
            # Can only have unbuffered binary IO in Python3, therefore not disabling buffering here.
            openTextFile(
                getUserInputNormalizedPath(options.show_inclusion_output),
                "w",
                encoding="utf8",
            )
        )

        options.show_inclusion = True

    progress_logger.is_quiet = not options.show_progress

    if options.compilation_mode is not None:
        if (
            options.is_onefile
            or options.is_standalone
            or options.module_mode
            or options.macos_create_bundle
        ):
            return options_logger.sysexit(
                "Cannot use both '--mode=' and deprecated options that specify mode."
            )

        if options.compilation_mode == "onefile":
            options.is_onefile = True
        elif options.compilation_mode == "standalone":
            options.is_standalone = True
        elif options.compilation_mode in ("module", "package"):
            options.module_mode = True
        elif options.compilation_mode == "app":
            if getTargetSpecification().getTargetOS() == "Darwin":
                options.macos_create_bundle = True
            else:
                options.is_onefile = True
        elif options.compilation_mode == "app-dist":
            if getTargetSpecification().getTargetOS() == "Darwin":
                options.macos_create_bundle = True
            else:
                options.is_standalone = True
        elif options.compilation_mode == "dll":
            options.is_standalone = True
        elif options.compilation_mode == "accelerated":
            pass
        else:
            assert False, options.compilation_mode

    states.has_guaranteed_runtime_gil = hasGuaranteedRuntimeGil()

    # Onefile implies standalone build.
    if options.is_onefile:
        options.is_standalone = True

    # macOS bundle implies standalone build.
    if shallCreateAppBundle():
        options.is_standalone = True

    if options.debug_address_sanitizer and options.debug_thread_sanitizer:
        return options_logger.sysexit("""\
Error, conflicting options '--debug-address-sanitizer' and \
'--debug-thread-sanitizer', they cannot be combined.""")

    if options.debug_thread_sanitizer:
        if isWin32OrPosixWindows():
            return options_logger.sysexit("""\
Error, ThreadSanitizer is not supported on Windows, use Linux or macOS \
instead.""")

        if shallMakeModule() or shallMakeDll():
            options_logger.info("""\
ThreadSanitizer in a compiled extension module requires the host program to \
preload the ThreadSanitizer runtime, e.g. using the "LD_PRELOAD" environment \
variable on Linux, or "DYLD_INSERT_LIBRARIES" on macOS.""")

    if options.is_project_mode and not isStandaloneMode():
        return options_logger.sysexit(
            "Error, with '--project' you must also select a mode, e.g. '--mode=standalone' or '--mode=onefile'."
        )

    # The '--main-entry-point' is intended for project-based builds and
    # does not allow to derive build output names from the entry point,
    # if specified as the sole entry point form. TODO: Proper handling
    # of mixed entry point forms, and relax the project name requirement
    # by deriving build output names from the entry points.
    if getMainEntryPointSpecs() and not getProjectName():
        return options_logger.sysexit("""\
Error, '--main-entry-point' requires a project name, use \
'--project-name=NAME' to specify it.""")

    if isMacOS():
        if (options.macos_target_arch or "native") != "native":
            from nuitka.utils.SharedLibraries import (
                hasUniversalOrMatchingMacOSArchitecture,
            )

            if not hasUniversalOrMatchingMacOSArchitecture(
                os.path.realpath(sys.executable)
            ):
                return options_logger.sysexit("""\
Cannot cross compile to other arch, using non-universal Python binaries \
for macOS. Please install the "universal" Python package as offered on \
the Python download page.""")

        if options.macos_target_arch == "arm64" and getArchitecture() == "x86_64":
            return options_logger.sysexit("""
Cannot cross compile from 'x86_64' architecture Python to arm64 target. \
Please use an 'arm64' Python to create it.""")

    # Standalone implies no_site build unless overridden, therefore put it
    # at start of flags, so "site" can override it.
    if options.is_standalone:
        options.python_flags.insert(0, "no_site")

    # Check onefile tempdir spec.
    if options.onefile_tempdir_spec:
        _warnOnefileOnlyOption("--onefile-tempdir-spec")

    if options.is_onefile:
        _checkOnefileTargetSpec()

    # Check onefile splash image
    splash_screen_filename = getWindowsSplashScreen()
    if splash_screen_filename:
        if not os.path.exists(splash_screen_filename):
            return options_logger.sysexit(
                "Error, splash screen image path '%s' does not exist."
                % splash_screen_filename
            )

        _warnOnefileOnlyOption("--onefile-windows-splash-screen-image")

    if options.onefile_child_grace_time is not None:
        if (
            not options.onefile_child_grace_time.isdigit()
            and options.onefile_child_grace_time != "infinity"
        ):
            return options_logger.sysexit(
                """\
Error, the value given for '--onefile-child-grace-time' must be integer or 'infinity'."""
            )

        _warnOnefileOnlyOption("--onefile-child-grace-time")

    if getShallIncludeExternallyDataFilePatterns():
        _warnOnefileOnlyOption("--include-onefile-external-data")

    if not shallCreatePyiFile():
        _warningModuleModeOnlyOption("--no-pyi-file")
    if not shallCreatePyiFileContainStubs():
        _warningModuleModeOnlyOption("--no-pyi-stubs")

    if options.dll_header_languages:
        _warnDllModeOnlyOption("--dll-header-language")
        options.dll_header_languages = _normalizeDllHeaderLanguages(
            options.dll_header_languages
        )
    else:
        options.dll_header_languages = None

    if options.force_stdout_spec:
        options.force_stdout_spec = checkPathSpec(
            options.force_stdout_spec, "--force-stdout-spec", allow_disable=True
        )

    if options.force_stderr_spec:
        options.force_stderr_spec = checkPathSpec(
            options.force_stderr_spec, "--force-stderr-spec", allow_disable=True
        )

    # Standalone mode implies an executable, not importing "site" module, which is
    # only for this machine, recursing to all modules, and even including the
    # standard library.
    if options.is_standalone and options.module_mode:
        return options_logger.sysexit("""\
Error, conflicting options, cannot make standalone module, only executable.

Modules are supposed to be imported to an existing Python installation, therefore it
makes no sense to include a Python runtime.""")

    for any_case_module in getShallFollowModules():
        if any_case_module.startswith("."):
            bad = True
        else:
            for char in "/\\:":
                if char in any_case_module:
                    bad = True
                    break
            else:
                bad = False

        if bad:
            return options_logger.sysexit(
                """\
Error, '--follow-import-to' takes only module names or patterns, not directory path '%s'."""
                % any_case_module
            )

    for no_case_module in getShallFollowInNoCase():
        if no_case_module.startswith("."):
            bad = True
        else:
            for char in "/\\:":
                if char in no_case_module:
                    bad = True
                    break
            else:
                bad = False

        if bad:
            return options_logger.sysexit(
                """\
Error, '--nofollow-import-to' takes only module names or patterns, not directory path '%s'."""
                % no_case_module
            )

    scons_python = getPythonPathForScons()

    if scons_python is not None and not os.path.isfile(scons_python):
        return options_logger.sysexit(
            "Error, no such Python binary '%s', should be full path." % scons_python
        )

    output_filename = getOutputFilename()

    if output_filename is not None:
        if shallMakeModule():
            return options_logger.sysexit("""\
Error, may not use '%s' mode where output filename and module name matching are
mandatory.""" % getCompilationMode())
        elif isStandaloneMode() and not isOnefileMode():
            _checkFilenameOnlyArgument(
                "--output-filename",
                output_filename,
                " for '%s' mode" % getCompilationMode(),
            )

        output_filename_dir = os.path.dirname(output_filename) or "."

        output_dir = getOutputPath(output_filename_dir)

        if output_filename_dir != "." and not os.path.isdir(output_dir):
            return options_logger.sysexit(
                """\
Error, specified output directory does not exist, you have to create \
it before using it: '%s' (from --output-filename='%s')."""
                % (
                    output_dir,
                    output_filename,
                )
            )

    if isLinuxAppMode() and len(getLinuxIconPaths()) > 1:
        return options_logger.sysexit("Error, can only use one icon file on Linux.")

    if isMacOS() and len(getMacOSIconPaths()) > 1:
        return options_logger.sysexit("Error, can only use one icon file on macOS.")

    if getWindowsIconPaths() and getWindowsIconExecutablePath():
        return options_logger.sysexit(
            "Error, can only use icons from template executable or from icon files, but not both."
        )

    icon_exe_path = getWindowsIconExecutablePath()
    if icon_exe_path is not None and not os.path.exists(icon_exe_path):
        return options_logger.sysexit(
            "Error, icon path executable '%s' does not exist." % icon_exe_path
        )

    # Catch all the things, don't want any interface.
    # pylint: disable=broad-exception-caught
    try:
        file_version = getFileVersionTuple()
    except Exception:
        return options_logger.sysexit(
            "Error, file version must be a tuple of up to 4 integer values."
        )

    # Catch all the things, don't want any interface.
    # pylint: disable=broad-exception-caught
    try:
        product_version = getProductVersionTuple()
    except Exception:
        return options_logger.sysexit(
            "Error, product version must be a tuple of up to 4 integer values."
        )

    if getCompanyName() == "":
        return options_logger.sysexit(
            """Error, empty string is not an acceptable company name."""
        )

    if getProductName() == "":
        return options_logger.sysexit(
            """Error, empty string is not an acceptable product name."""
        )

    if splash_screen_filename is not None and not os.path.isfile(
        splash_screen_filename
    ):
        return options_logger.sysexit(
            "Error, specified splash screen image '%s' does not exist."
            % splash_screen_filename
        )

    if (
        (
            file_version
            or product_version
            or getWindowsVersionInfoStrings()
            and isWin32Windows()
        )
        and not (file_version or product_version)
        and getCompanyName()
    ):
        return options_logger.sysexit(
            "Error, company name and file or product version need to be given when any version information is given."
        )

    if isMonolithPy():
        unsupported_monolithpy_mode = getCompilationMode()

        if unsupported_monolithpy_mode in ("accelerated", "dll", "module", "package"):
            return options_logger.sysexit(
                "Error, unsupported mode '%s' for Python flavor '%s', use standalone or onefile instead."
                % (unsupported_monolithpy_mode, getPythonFlavorName())
            )

    if isAcceleratedMode() and not hasAcceleratedSupportedFlavor():
        return options_logger.sysexit(
            "Error, unsupported OS or Python flavor '%s' for accelerated mode."
            % getPythonFlavorName()
        )

    if isAcceleratedMode() and hasPythonFlagIsolated():
        return options_logger.sysexit("""\
Error, the Python flag 'isolated' cannot be used in accelerated mode, since \
Nuitka empties 'sys.path' for it, and accelerated mode loads the standard \
library from there.""")

    if isOnefileMode() and not isOnefileSupportedTarget():
        return options_logger.sysexit(
            "Error, unsupported OS for onefile '%s'."
            % getTargetSpecification().getTargetOS()
        )

    for module_pattern in getShallFollowModules():
        if (
            module_pattern.startswith("-")
            or "/" in module_pattern
            or "\\" in module_pattern
        ):
            return options_logger.sysexit(
                "Error, '--follow-import-to' options needs module name or pattern as an argument, not '%s'."
                % module_pattern
            )
    for module_pattern in getShallFollowInNoCase():
        if (
            module_pattern.startswith("-")
            or "/" in module_pattern
            or "\\" in module_pattern
        ):
            return options_logger.sysexit(
                "Error, '--nofollow-import-to' options needs module name or pattern as an argument, not '%s'."
                % module_pattern
            )

    for data_file_desc in options.data_files:
        if "=" not in data_file_desc:
            return options_logger.sysexit(
                "Error, malformed data file description, must specify relative target path separated with '='."
            )

        src, dst, src_patterns = _getDataFileSrcPatterns(data_file_desc)

        filenames = []
        for src_pattern in src_patterns:
            filenames.extend(resolveShellPatternToFilenames(src_pattern))

        if len(filenames) > 1 and not dst.endswith(("/", os.path.sep)):
            return options_logger.sysexit(
                "Error, pattern '%s' matches more than one file, but target has no trailing slash, not a directory."
                % src
            )

        if not filenames:
            return options_logger.sysexit("Error, '%s' does not match any files." % src)

        if os.path.isabs(dst):
            return options_logger.sysexit(
                "Error, must specify relative target path for data file, not absolute path '%s'."
                % data_file_desc
            )

    for data_dir in options.data_dirs:
        _checkDataDirOptionValue(data_dir=data_dir, option_name="--include-data-dir")

    for data_dir in options.raw_dirs:
        _checkDataDirOptionValue(data_dir=data_dir, option_name="--include-raw-dir")

    for pattern in getShallFollowExtraFilePatterns():
        if os.path.isdir(pattern):
            return options_logger.sysexit(
                "Error, pattern '%s' given to '--include-plugin-files' cannot be a directory name."
                % pattern
            )

    for directory_name in getShallFollowExtra():
        if not os.path.isdir(directory_name):
            return options_logger.sysexit(
                "Error, value '%s' given to '--include-plugin-directory' must be a directory name."
                % directory_name
            )

        if isStandardLibraryPath(directory_name):
            return options_logger.sysexit("""\
Error, directory '%s' given to '--include-plugin-directory' must not be a \
standard library path. Use '--include-module' or '--include-package' \
options instead.""" % directory_name)

    _checkLtoOptions()

    _checkStaticLibPython()

    if isApplePython():
        if isStandaloneMode():
            return options_logger.sysexit(
                """\
Error, on macOS, for '%s' mode, Apple Python is not supported \
due to being tied to specific OS releases, use e.g. CPython instead \
which is available from https://www.python.org/downloads/macos/ for \
download. With that, your program will work on macOS 10.9 or higher."""
                % getCompilationMode()
            )

        if str is bytes:
            return options_logger.sysexit(
                "Error, Apple Python 2.7 from macOS is not usable as per Apple decision, use e.g. CPython 2.7 instead."
            )

    if isStandaloneMode() and isRPathUsingTarget() and not isMacOS():
        # Cyclic dependency
        from nuitka.utils.SharedLibraries import (
            checkPatchElfPresenceAndUsability,
        )

        checkPatchElfPresenceAndUsability(options_logger)

    pgo_executable = getPgoExecutable()
    if pgo_executable and not isPathExecutable(pgo_executable):
        return options_logger.sysexit(
            "Error, path '%s' to binary to use for PGO is not executable."
            % pgo_executable
        )

    if (
        isOnefileMode()
        and isTermuxPython()
        and getExecutablePath("termux-elf-cleaner") is None
    ):
        return options_logger.sysexit("""\
Error, onefile mode on Termux requires 'termux-elf-cleaner' to be installed, \
use 'pkg install termux-elf-cleaner' to use it.""")

    for user_yaml_filename in getUserProvidedYamlFiles():
        if not os.path.exists(user_yaml_filename):
            return options_logger.sysexit("""\
Error, cannot find user provided yaml file '%s'.""" % user_yaml_filename)

    # This triggers checks inside that code
    getCompilationReportUserData()


def commentArgs():
    """Comment on options, where we know something is not having the intended effect.

    :meta private:

    """
    # A ton of cases to consider.
    # pylint: disable=too-many-branches,too-many-return-statements,too-many-statements

    # Check files to exist or be suitable first before giving other warnings.
    for filename in getMainEntryPointFilenames():
        if not os.path.exists(filename):
            return general.sysexit("Error, file '%s' is not found." % filename)

        if isStandardLibraryPath(filename):
            return general.sysexit("""\
Error, '%s' is in the standard library, compiling files from there \
as main files is not supported.""" % filename)

        if (shallMakeModule() or isStandaloneMode()) and os.path.normcase(
            os.path.basename(filename)
        ) == "__init__.py":
            return general.sysexit("""\
Error, to compile a package, specify its directory but, not the '__init__.py'.""")

        if os.path.normcase(os.path.basename(filename)) == "__main__.py":
            general.warning("""\
To compile a package with a '__main__' module, specify its containing
directory but, not the '__main__.py' itself, also consider if
'--python-flag=-m' should be used.""")

    # Inform the user about potential issues with the running version. e.g. unsupported
    # version. Do not disturb run of automatic tests with, detected from the presence of
    # that "PYTHON" environment variable.
    if (
        python_version_str not in getSupportedPythonVersions()
        and "PYTHON" not in os.environ
    ):
        general.warning(
            """\
The Python version '%s' is only experimentally supported by Nuitka '%s', \
but an upcoming release will change that. In the mean time use Python \
version '%s' instead or newer Nuitka."""
            % (
                python_version_str,
                getNuitkaVersion(),
                getSupportedPythonVersions()[-1],
            )
        )

    if (
        python_release_level not in ("final", "candidate")
        and python_version_str not in getNotYetSupportedPythonVersions()
        and not isExperimental("python" + python_version_str)
    ):
        return general.sysexit("""\
Non-final versions '%s' '%s' are not supported by Nuitka, use the \
final version instead.""" % (python_version_str, python_release_level))

    if python_version_str in getNotYetSupportedPythonVersions():
        if python_release_level != "final" and not isExperimental(
            "python" + python_version_str
        ):
            general.warning("""\
The Python version '%s' level '%s' is only experimentally supported \
by Nuitka and recommended only for use in Nuitka development and \
testing.""" % (python_version_str, python_release_level))

        elif not isExperimental("python" + python_version_str):
            return general.sysexit(
                """\
The Python version '%s' is not supported by Nuitka '%s', but an upcoming \
release will add it. In the mean time use '%s' instead."""
                % (
                    python_version_str,
                    getNuitkaVersion(),
                    getSupportedPythonVersions()[-1],
                )
            )

    if isFreeThreadedPython():
        general.warning("""\
The Python without GIL (free-threaded) is only experimentally supported \
by Nuitka.""")

    if python_version == 0x3D4 and isWin32Windows() and isCPythonOfficialPackage():
        return general.sysexit("""\
Due to a CPython bug of 3.13.4 precisely (<=3.13.4 is OK and >=3.13.5
as well) it's not possible to use Nuitka with this Python version, as \
it broke the separation between GIL and no-GIL for the link \
library. Please upgrade/downgrade to a supported micro version.""")

    default_reference_mode = (
        "runtime" if shallMakeModule() or isStandaloneMode() else "original"
    )

    if getFileReferenceMode() is None:
        options.file_reference_mode = default_reference_mode
    else:
        if options.file_reference_mode != default_reference_mode:
            options_logger.warning(
                "Using non-default file reference mode '%s' rather than '%s' may cause run time issues."
                % (getFileReferenceMode(), default_reference_mode)
            )
        else:
            options_logger.info(
                "Using default file reference mode '%s' need not be specified."
                % default_reference_mode
            )

    if options.module_force_namespace is not None:
        _warningModuleModeOnlyOption("--module-force-namespace")

    default_mode_name_mode = "runtime" if shallMakeModule() else "original"

    if getModuleNameMode() is None:
        options.module_name_mode = default_mode_name_mode
    elif getModuleNameMode() == default_mode_name_mode:
        options_logger.info(
            "Using module name mode '%s' need not be specified."
            % default_mode_name_mode
        )

    if options.icon_exe_path is not None:
        _warnWindowsSpecificOption("--windows-icon-from-exe")
        _warnExecutableOnlyOption("--windows-icon-from-exe")
    if options.windows_icon_path:
        _warnWindowsSpecificOption("--windows-icon-from-ico")
        _warnExecutableOnlyOption("--windows-icon-from-ico")
    if options.windows_uac_admin:
        _warnWindowsSpecificOption("--windows-uac-admin")
        _warnExecutableOnlyOption("--windows-uac-admin")
    if options.windows_uac_uiaccess:
        _warnWindowsSpecificOption("--windows-uac-uiaccess")
        _warnExecutableOnlyOption("--windows-uac-uiaccess")
    if getWindowsSplashScreen():
        _warnWindowsSpecificOption("--onefile-windows-splash-screen-image")
    if options.mingw64 is not None:
        _warnWindowsSpecificOption("--mingw64")
    if options.msvc_version is not None:
        _warnWindowsSpecificOption("--msvc")
    if options.macos_target_arch is not None:
        _warnMacOSSpecificOption("--macos-target-arch")
    if options.macos_create_bundle is not None:
        _warnMacOSSpecificOption("--macos-create-app-bundle")
    if options.macos_sign_identity is not None:
        _warnMacOSSpecificOption("--macos-sign-identity")
    if options.macos_sign_notarization is not None:
        _warnMacOSSpecificOption("--macos-sign-notarization")
    if getMacOSAppName():
        _warnMacOSBundleSpecificOption("--macos-app-name")
    if getMacOSSignedAppName():
        _warnMacOSBundleSpecificOption("--macos-signed-app-name")
    if getMacOSAppVersion():
        _warnMacOSBundleSpecificOption("--macos-app-version")
    if options.macos_app_macos_min_version is not None:
        _warnMacOSBundleSpecificOption("--macos-app-macos-min-version")
    if options.macos_app_category_type is not None:
        _warnMacOSBundleSpecificOption("--macos-app-category-type")
    if options.macos_protected_resources:
        _warnMacOSBundleSpecificOption("--macos-app-protected-resource")
    if options.macos_app_mode is not None:
        _warnMacOSBundleSpecificOption("--macos-app-mode")
    if options.macos_create_dmg:
        _warnMacOSBundleSpecificOption("--macos-installer")

        if isMacOS():
            # Local import to avoid macOS dependencies on other platforms.
            from nuitka.installer.MacOSDmg import getCreateDmgPath

            if getCreateDmgPath() is None:
                return options_logger.sysexit(
                    "Error, cannot find 'create-dmg' tool. It is required for '--macos-installer'."
                )

    if options.macos_installer_output_filename is not None:
        _warnMacOSSpecificOption("--macos-installer-output")

    if options.windows_create_installer:
        _warnWindowsSpecificOption("--windows-create-installer")

        if not isStandaloneMode() or isDllMode():
            return options_logger.sysexit(
                "Error, Windows installer creation requires standalone or onefile mode, not '%s' mode."
                % getCompilationMode()
            )

        if not getProductName():
            return options_logger.sysexit(
                "Error, '--product-name' is required for Windows installer creation."
            )
        if not getProductVersion():
            return options_logger.sysexit(
                "Error, '--product-version' is required for Windows installer creation."
            )
        if not getCompanyName():
            return options_logger.sysexit(
                "Error, '--company-name' is required for Windows installer creation."
            )
    if options.windows_installer_nsis_path is not None:
        _warnWindowsSpecificOption("--windows-nsis-path")
    if options.windows_installer_output_filename is not None:
        _warnWindowsSpecificOption("--windows-installer-output")
    if options.windows_installer_install_dir is not None:
        _warnWindowsSpecificOption("--windows-installer-install-dir")
    if options.windows_installer_shortcuts is not None:
        _warnWindowsSpecificOption("--windows-installer-shortcuts")
    if options.windows_installer_license_filename is not None:
        _warnWindowsSpecificOption("--windows-installer-license-file")
    if options.windows_installer_no_user_change_install_dir:
        _warnWindowsSpecificOption("--windows-installer-no-user-change-install-dir")
    if options.windows_installer_mode != "multiuser":
        _warnWindowsSpecificOption("--windows-installer-mode")
    if options.linux_create_installer:
        _warnLinuxSpecificOption("--linux-create-installer")

        if not isStandaloneMode() or isDllMode():
            return options_logger.sysexit(
                "Error, Linux installer creation requires standalone or onefile mode, not '%s' mode."
                % getCompilationMode()
            )

        if not getProductName():
            return options_logger.sysexit(
                "Error, '--product-name' is required for Linux installer creation."
            )
        if not getProductVersion():
            return options_logger.sysexit(
                "Error, '--product-version' is required for Linux installer creation."
            )
        if not getCompanyName():
            return options_logger.sysexit(
                "Error, '--company-name' is required for Linux installer creation."
            )
    if options.linux_installer_appimagetool_path is not None:
        _warnLinuxSpecificOption("--linux-installer-appimagetool-path")
    if options.linux_installer_output_filename is not None:
        _warnLinuxSpecificOption("--linux-installer-output")
    if options.macos_prohibit_multiple_instances:
        _warnMacOSBundleSpecificOption("--macos-prohibit-multiple-instances")
    if options.macos_app_console_mode is not None:
        _warnMacOSBundleSpecificOption("--macos-app-console-mode")
    if getMacOSSigningCertificatePassword():
        _warnMacOSBundleSpecificOption("--macos-sign-keyring-password")

    cert_filename = getMacOSSigningCertificateFilename()
    if cert_filename is not None:
        _warnMacOSSpecificOption("--macos-sign-keyring-filename")

        if not os.path.exists(cert_filename):
            return options_logger.sysexit(
                "Error, signing certificate file '%s' does not exist." % cert_filename
            )

    if options.linux_icon_path:
        _warnLinuxAppSpecificOption("--linux-app-icon")
    if options.linux_app_console_mode is not None:
        _warnLinuxAppSpecificOption("--linux-app-console-mode")
    if options.linux_app_license is not None:
        _warnLinuxAppSpecificOption("--linux-app-license")

    if isLinuxAppMode() and not shallCreateLinuxApp():
        options_logger.warning(
            """\
Not creating Linux desktop file and AppStream metainfo files, these \
require '--company-name' and '--product-name' to be given.""",
            mnemonic="linux-app-metadata",
        )

    if options.msvc_version:
        if isMSYS2MingwPython() or isPosixWindows():
            return options_logger.sysexit(
                "Requesting MSVC on %s is not allowed." % getPythonFlavorName()
            )

        if isMingw64():
            return options_logger.sysexit(
                "Requesting both Windows specific compilers makes no sense."
            )

    if (
        getMsvcVersion()
        and getMsvcVersion() not in ("list", "latest")
        and (
            getMsvcVersion().count(".") != 1
            or not all(x.isdigit() for x in getMsvcVersion().split("."))
        )
    ):
        return options_logger.sysexit(
            "For '--msvc' only values 'latest', 'info', and 'X.Y' values are allowed, but not '%s'."
            % getMsvcVersion()
        )

    try:
        getJobLimit()
    except ValueError:
        return options_logger.sysexit(
            "For '--jobs' value, use integer values only, not, but not '%s'."
            % options.jobs
        )

    if isOnefileMode():
        standalone_mode = "onefile"
    elif isStandaloneMode():
        standalone_mode = "standalone"
    else:
        standalone_mode = None

    if standalone_mode and not isStandaloneSupportedTarget():
        options_logger.warning(
            "'%s' mode on %s is not known to be supported, might fail to work."
            % (getCompilationMode(), getTargetSpecification().getTargetOS())
        )

    if options.follow_all is True and shallMakeModule():
        return optimization_logger.sysexit("""\
In '%s' mode you must follow modules more selectively, and e.g. should \
not include standard library or all foreign modules or else it will fail \
to work. You need to instead selectively add them with \
'--follow-import-to=name' though.""" % getCompilationMode())

    if options.follow_all is True and standalone_mode:
        options_logger.info(
            "Following all imports is the default for %s mode and need not be specified."
            % standalone_mode
        )

    if options.follow_all is False and standalone_mode:
        options_logger.warning(
            "Following no imports is unlikely to work for %s mode and should not be specified."
            % standalone_mode
        )

    if options.follow_stdlib:
        if standalone_mode:
            options_logger.warning(
                "Following imports to stdlib is the default in %s mode."
                % standalone_mode
            )
        else:
            options_logger.warning(
                "Following imports to stdlib not well tested and should not be specified."
            )

    if (
        not shallCreatePythonPgoInput()
        and not isStandaloneMode()
        and not shallMakePackage()
        and options.follow_all is None
        and not options.follow_modules
        and not options.follow_stdlib
        and not options.include_modules
        and not options.include_packages
        and not options.include_extra
        and not options.follow_not_modules
    ):
        options_logger.warning(
            """You did not specify to follow or include anything but main %s. Check options and \
make sure that is intended."""
            % ("module" if shallMakeModule() else "program")
        )

    if options.dependency_tool:
        options_logger.warning(
            "Using removed option '--windows-dependency-tool' is deprecated and has no impact anymore."
        )

    if options.onefile_as_archive:
        options_logger.warning(
            "Using removed option '--onefile-as-archive' is deprecated and has no effect anymore."
        )

    if shallMakeModule() and options.static_libpython == "yes":
        options_logger.warning(
            "In '%s' mode, providing '--static-libpython' has no effect, it's not used."
            % getCompilationMode()
        )

        options.static_libpython = "no"

    if (
        not isCPgoMode()
        and not isPythonPgoMode()
        and (getPgoArgs() or getPgoExecutable())
    ):
        optimization_logger.warning(
            "Providing PGO arguments without enabling PGO mode has no effect."
        )

    if (isCPgoMode() or isPythonPgoMode()) and (
        isDllMode() or (isCPgoMode() and isMakeOnefileDllMode())
    ):
        return options_logger.sysexit(
            "Error, using PGO with '%s' mode is not supported." % getCompilationMode()
        )

    if (
        isCPgoMode()
        and options.lto == "no"
        and isWin32Windows()
        and isWin32Target()
        and options.container is None
        and "CC" not in os.environ
        and (getMsvcVersion() not in (None, "list") or options.clang)
    ):
        return options_logger.sysexit(
            "Error, '--pgo-c' requires LTO with MSVC and cannot be used with LTO disabled."
        )

    if shallExecuteImmediately() and isDllMode():
        return options_logger.sysexit("""\
Error, cannot use '--run' with '--mode=dll', a host program is required to \
load and execute the created shared library.""")

    if shallExecuteImmediately() and isPosixWindows():
        return options_logger.sysexit("""\
Error, cannot use '--run' on POSIX Windows (%s), execute the compiled binary \
directly instead.""" % getPythonFlavorName())

    if isCPgoMode() and shallMakeModule():
        optimization_logger.warning("""\
Using C level PGO with '%s' mode is not currently \
working. Expect errors.""" % getCompilationMode())

    if (
        options.static_libpython == "auto"
        and not shallMakeModule()
        and not shallUseStaticLibPython()
        and getTargetSystemStaticLibPythonPath(python_debug=shallUsePythonDebug())
        is not None
        and _couldUseStaticLibPython()[0] is not False
        and not shallUsePythonDebug()
    ):
        options_logger.info(
            """Detected static libpython to exist, consider '--static-libpython=yes' for better performance, \
but errors may happen."""
        )

    if not shallExecuteImmediately() and shallRunInDebugger():
        options_logger.warning(
            "The '--debugger' option has no effect outside of '--debug' without '--run' option."
        )

    if shallUsePythonDebug() and not isDebugPython():
        return general.sysexit("""\
Error, for using the debug Python version, you need to run it will that version
and not with the non-debug version.
""")

    if shallCreateAppBundle() and not options.macos_icon_path:
        options_logger.warning("""\
For application bundles, you ought to specify an icon with '--macos-app-icon=...' \
otherwise a dock icon may not be present. Specify the value as 'none' value \
to disable this warning.""")

    if (
        isMacOS()
        and shallUseSigningForNotarization()
        and getMacOSSigningIdentity() == "-"
    ):
        return general.sysexit("""\
Error, need to provide signing identity with '--macos-sign-identity' for \
notarization capable signature, the default identify 'ad-hoc' is not going \
to work.""")

    if (
        isWin32Windows()
        and not shallMakeModule()
        and not isDllMode()
        and 0x340 <= python_version < 0x380
        and getWindowsConsoleMode() != "disable"
    ):
        general.warning(
            """\
On Windows, support for input/output on the console Windows, does \
not work on non-UTF8 systems, unless Python 3.8 or higher is used \
but this is %s, so please consider upgrading, or disabling the \
console window for deployment.
""" % python_version_str,
            mnemonic="old-python-windows-console",
        )

    if (shallMakeModule() or isDllMode()) and (
        options.force_stdout_spec or options.force_stderr_spec
    ):
        general.warning("""\
In '%s' mode, the host process controls process outputs, therefore the \
options '--force-stdout-spec' and '--force-stderr-spec' have no impact \
and should not be specified.""" % getCompilationMode())

    if (shallMakeModule() or isDllMode()) and options.console_mode is not None:
        general.warning(
            """\
In '%s' mode, the host process controls the console, therefore the option \
'--windows-console-mode' has no impact and should not be specified."""
            % getCompilationMode()
        )

    if options.disable_console in (True, False):
        if isWin32Windows():
            general.warning(
                """\
The old console option '%s' should not be given anymore, use '%s' \
instead. It also has the extra mode 'attach' to consider."""
                % (
                    (
                        "--disable-console"
                        if options.disable_console
                        else "--enable-console"
                    ),
                    "--windows-console-mode=%s"
                    % ("disable" if options.disable_console else "force"),
                )
            )
        else:
            general.warning(
                """The old console option '%s' should not be given anymore, and doesn't
have any effect anymore on non-Windows."""
                % (
                    "--disable-console"
                    if options.disable_console
                    else "--enable-console"
                )
            )

    if (
        isWin32Windows()
        and getWindowsVersionInfoStrings()
        and getProductFileVersion() is None
    ):
        return options_logger.sysexit("""\
Error, when providing version information on Windows, you must also
provide either '--product-version' or '--file-version' as these can
not have good defaults, but are forced to be present by the OS.""")

    if (
        options.macos_target_arch not in ("native", None)
        and getArchitecture() != options.macos_target_arch
    ):
        options_logger.warning(
            """\
Do not cross compile using '--macos-target-arch=%s, instead execute with '%s'."""
            % (
                doNotBreakSpaces(
                    options.macos_target_arch,
                    "arch -%s %s" % (options.macos_target_arch, sys.executable),
                )
            )
        )


def isVerbose():
    """:returns: bool derived from ``--verbose``"""
    return states.is_verbose is True


def shallTraceExecution():
    """:returns: bool derived from ``--trace-execution``"""
    return options.trace_execution


def shallExecuteImmediately():
    """:returns: bool derived from ``--run``"""
    return options is not None and options.immediate_execution


def shallRunInDebugger():
    """:returns: bool derived from ``--debugger``"""
    return bool(options.debugger)


def getDebuggerName():
    """:returns: str derived from ``--debugger-choice=...`` or NUITKA_DEBUGGER_CHOICE"""

    # Don't get asked about this, unless it's relevant, all calls to this
    # function should be guarded by that call on the outside.
    assert shallRunInDebugger()

    if options.debugger_choice is None:
        return os.getenv("NUITKA_DEBUGGER_CHOICE")

    return options.debugger_choice


def getXMLDumpOutputFilename():
    """:returns: str derived from ``--xml``"""
    return (
        getUserInputNormalizedPath(options.xml_output)
        if options.xml_output is not None
        else None
    )


def shallOnlyExecCCompilerCall():
    """:returns: bool derived from ``--recompile-c-only``"""
    return options.recompile_c_only


def shallNotDoExecCCompilerCall():
    """:returns: bool derived from ``--generate-c-only``"""
    return options.generate_c_only


def getFileReferenceMode():
    """*str*, one of "runtime", "original", "frozen", coming from ``--file-reference-choice``

    Notes:
        Defaults to runtime for modules and packages, as well as standalone binaries,
        otherwise original is kept.
    """

    return options.file_reference_mode


def getModuleNameMode():
    """*str*, one of "runtime", "original", coming from ``--module-name-choice``

    Notes:
        Defaults to runtime for modules and packages, otherwise original is kept.
    """

    return options.module_name_mode


def getModuleForceNamespace():
    """*str* or None, coming from ``--module-force-namespace``

    Notes:
        Only meaningful in module mode. An empty string forces top level
        loading, a non-empty value forces loading below that package.
    """

    if not shallMakeModule():
        return None

    return options.module_force_namespace


def shallMakeModule():
    """:returns: bool derived from ``--mode=module|package``."""
    return options is not None and options.module_mode


def shallMakePackage():
    """:returns: bool derived from ``--mode=package``."""
    return options is not None and options.compilation_mode == "package"


def isMakeOnefileDllMode():
    if not isOnefileMode():
        return False

    if isExperimental("onefile-dll"):
        return True
    if isExperimental("onefile-no-dll") or isCPgoMode() or options.onefile_no_dll:
        return False

    if isWin32Windows() and isOnefileTempDirMode():
        return True

    # Static libpython is problematic on Linux still and macOS too seems to need
    # work, but there the DLL mode is not as useful yet anyway.
    return False


def isDllMode():
    """*bool* derived from ``--mode=dll`` (DLL execution mode)."""
    return options is not None and options.compilation_mode == "dll"


def shallMakeDll():
    """*bool*, whether Python code is compiled as a shared library (``--mode=dll`` or onefile DLL mode)."""
    return isDllMode() or isMakeOnefileDllMode()


def shallMakeExe():
    """:returns: bool derived from not using ``--mode=dll|module|package`` ."""
    return not shallMakeModule() and not shallMakeDll()


def shallCreatePyiFile():
    """*bool* = **not** ``--no-pyi-file``"""
    return options.pyi_file


def shallCreatePyiFileContainStubs():
    """*bool* = **not** ``--no-pyi-stubs``"""
    return options.pyi_stubs


def getDllHeaderLanguages():
    """*tuple* of host binding languages from ``--dll-header-language``."""
    if options is None or options.dll_header_languages is None:
        return ("c",)

    return options.dll_header_languages


def isAllowedToReexecute():
    """*bool* = **not** ``--must-not-re-execute``"""
    return options.allow_reexecute


def shallFollowStandardLibrary():
    """:returns: bool derived from ``--follow-stdlib``"""
    return options.follow_stdlib


def shallFollowNoImports():
    """:returns: bool derived from ``--nofollow-imports``"""
    return options.follow_all is False


def shallFollowAllImports():
    """:returns: bool derived from ``--follow-imports``"""
    if shallCreatePythonPgoInput() and options.is_standalone:
        return True

    return options.is_standalone or options.follow_all is True


def _splitShellPattern(value):
    return value.split(",") if "{" not in value else [value]


def _getDataFileSrcPatterns(data_file_desc):
    if data_file_desc.count("=") == 1:
        src, dst = data_file_desc.split("=", 1)

        src_patterns = [
            getUserInputNormalizedPath(pattern) for pattern in _splitShellPattern(src)
        ]
    else:
        src, dst, pattern = data_file_desc.split("=", 2)
        src = getUserInputNormalizedPath(src)

        src_patterns = [
            getNormalizedPathJoin(src, getUserInputNormalizedPath(p))
            for p in _splitShellPattern(pattern)
        ]

    return src, dst, src_patterns


def splitShellPatterns(values):
    result = []
    for value in values:
        result += _splitShellPattern(value)
    return tuple(result)


def getShallFollowInNoCase():
    """*list*, items of ``--nofollow-import-to=``"""
    return sum([_splitShellPattern(x) for x in options.follow_not_modules], [])


def getShallFollowModules():
    """*list*, items of ``--follow-import-to=`` amended with what ``--include-module`` and ``--include-package`` got"""
    return sum(
        [
            _splitShellPattern(x)
            for x in options.follow_modules
            + options.include_modules
            + options.include_packages
        ],
        [],
    )


def getShallFollowExtra():
    """*list*, items of ``--include-plugin-directory=``"""
    return [
        getUserInputNormalizedPath(p)
        for x in options.include_extra
        for p in _splitShellPattern(x)
    ]


def getShallFollowExtraFilePatterns():
    """*list*, items of ``--include-plugin-files=``"""
    return [
        getUserInputNormalizedPath(p)
        for x in options.include_extra_files
        for p in _splitShellPattern(x)
    ]


def getMustIncludeModules():
    """*OrderedSet*, items of ``--include-module=``"""
    return OrderedSet(sum([_splitShellPattern(x) for x in options.include_modules], []))


def getMustIncludePackages():
    """*OrderedSet*, items of ``--include-package=``"""
    return OrderedSet(
        sum([_splitShellPattern(x) for x in options.include_packages], [])
    )


def getShallIncludeDistributionMetadata():
    """*list*, items of ``--include-distribution-metadata=``"""
    return sum(
        [_splitShellPattern(x) for x in options.include_distribution_metadata], []
    )


def getShallIncludePackageData():
    """*tuple of (ModuleName, filename pattern)*, derived from ``--include-package-data=``

    The filename pattern can be None if not given. Empty values give None too.
    """
    result = []

    for package_data_pattern in sum(
        [_splitShellPattern(x) for x in options.package_data], []
    ):
        if ":" in package_data_pattern:
            package_name, filename_pattern = package_data_pattern.split(":", 1)
            # Empty equals None.
            filename_pattern = filename_pattern or None
        else:
            package_name = package_data_pattern
            filename_pattern = None

        if not package_name:
            options_logger.sysexit(
                "Error, '--include-package-data' does not accept empty values as in '%s'."
                % package_data_pattern
            )

        if (
            package_name.startswith("-")
            or "/" in package_name
            or "\\" in package_name
            or "=" in package_name
            or not checkModuleName(package_name)
        ):
            return options_logger.sysexit("""\
Error, '--include-package-data' needs package name (optionally with a pattern \
separated by ':') as an argument, not '%s'.""" % package_name)

        result.append((ModuleName(package_name), filename_pattern))

    return tuple(result)


def getShallIncludeDataFiles():
    """*generator*, items derived from ``--include-data-files=``"""
    for data_file_desc in options.data_files:
        src, dest, src_patterns = _getDataFileSrcPatterns(data_file_desc)

        if data_file_desc.count("=") == 1:
            for pattern in src_patterns:
                yield pattern, None, dest, data_file_desc
        else:
            for pattern in src_patterns:
                yield pattern, src, dest, data_file_desc


def getShallIncludeDataDirs():
    """*generator*, ``(src, dest)`` pairs of ``--include-data-dir=``"""
    for data_file in options.data_dirs:
        src, dest = _getDataDirDescription(data_file)

        yield src, dest


def getShallIncludeRawDirs():
    """*generator*, ``(src, dest)`` pairs of ``--include-raw-dir=``"""
    for data_file in options.raw_dirs:
        src, dest = _getDataDirDescription(data_file)

        yield src, dest


def getShallNotIncludeDataFilePatterns():
    """*list*, items of ``--noinclude-data-files=``"""

    return options.data_files_inhibited


def getShallIncludeExternallyDataFilePatterns():
    """*list*, items of ``--include-data-files-external=``"""

    return options.data_files_external


def getShallNotIncludeDllFilePatterns():
    """*list*, items of ``--noinclude-dlls=``"""

    return options.dll_files_inhibited


def getWindowsRuntimeDllsInclusionOption():
    """*str*, value of ``--include-windows-runtime-dlls=``"""

    return options.include_windows_runtime_dlls


def shallWarnImplicitRaises():
    """:returns: bool derived from ``--warn-implicit-exceptions``"""
    return options.warn_implicit_exceptions


def shallWarnUnusualCode():
    """:returns: bool derived from ``--warn-unusual-code``"""
    return options.warn_unusual_code


def assumeYesForDownloads():
    """:returns: bool derived from ``--assume-yes-for-downloads``"""
    return options is not None and options.assume_yes_for_downloads


def getUpdateCheckMode():
    """:returns: str derived from ``--update-check`` or ``NUITKA_UPDATE_CHECK``"""
    return options.update_check


def _isDebug():
    """:returns: bool derived from ``--debug`` or ``--debugger``"""
    return options is not None and (options.debug or options.debugger)


def shallUsePythonDebug():
    """:returns: bool derived from ``--python-debug`` or ``sys.flags.debug``

    Passed to Scons as ``python_debug`` so it can consider it when picking
    link libraries to choose the correct variant. Also enables the define
    ``Py_DEBUG`` for C headers. Reference counting checks and other debug
    asserts of Python will happen in this mode.

    """
    return options.python_debug or sys.flags.debug


def isUnstripped():
    """:returns: bool derived from ``--unstripped`` or ``--profile``

    A binary is called stripped when debug information is not present, an
    unstripped when it is present. For profiling and debugging it will be
    necessary, but it doesn't enable debug checks like ``--debug`` does.

    Passed to Scons as ``unstripped_mode`` to it can ask the linker to
    include symbol information. It also controls whether copied extension
    modules and shared libraries are stripped after copying.
    """
    return (
        options.unstripped
        or isRuntimeProfile()
        or states.is_debug
        or options.debug_address_sanitizer
        or options.debug_thread_sanitizer
    )


def isRuntimeProfile():
    """:returns: bool derived from ``--debug-profile-runtime``"""
    return options.debug_profile_runtime


def isCompileTimeProfile():
    """:returns: bool derived from ``--devel-profile-compilation``"""
    return options.devel_profile_compilation


def isDevelPerformanceCounts():
    """:returns: bool derived from ``--devel-performance-counts``"""
    return options.devel_performance_counts


def isDevelPgoWarnUnknown():
    """:returns: bool derived from ``--devel-pgo-warn-unknown``"""
    return options.devel_pgo_warn_unknown


def shallGenerateReadableCode():
    """:returns: bool derived from ``--devel-generate-readable-code``"""
    return options.devel_generate_readable_code or _isDebug()


def shallCreateGraph():
    """:returns: bool derived from ``--internal-graph``"""
    return options.internal_graph


def getOutputFilename():
    """*str* or *None*, value of ``-o``"""
    return (
        getUserInputNormalizedPath(options.output_filename)
        if options.output_filename is not None
        else None
    )


def getOutputPath(path):
    """Return output pathname of a given path (filename)."""
    return getNormalizedPathJoin(getOutputDir(), path)


def getOutputDir():
    """*str*, value of ``--output-dir`` or "." """
    return getUserInputNormalizedPath(options.output_dir) if options.output_dir else "."


def getPositionalArgs():
    """*tuple*, command line positional arguments"""
    return tuple(positional_args)


def getMainArgs():
    """*tuple*, arguments following the optional arguments"""
    return tuple(extra_args)


def getMainEntryPointSpecs():
    """*tuple*, main entry points, none, one or more"""
    result = []

    for main_entry_point in options.main_entry_points:
        if "=" not in main_entry_point:
            options_logger.sysexit(
                "Error, invalid value for main entry point '%s', must be 'binary=module:function'"
                % main_entry_point
            )

        binary_name, rest = main_entry_point.split("=", 1)
        binary_name = binary_name.strip()

        if ":" not in rest:
            options_logger.sysexit(
                "Error, invalid value for main entry point '%s', must be 'binary=module:function'"
                % main_entry_point
            )

        module_name, function_name = rest.split(":", 1)
        module_name = module_name.strip()
        function_name = function_name.strip()

        result.append((binary_name, module_name, function_name))

    return tuple(result)


def getMainEntryPointFilenames():
    """*tuple*, main programs, none, one or more"""
    if options.mains:
        if len(options.mains) == 1:
            assert not positional_args

        result = tuple(options.mains)
    elif positional_args:
        result = (positional_args[0],)
    else:
        result = ()

    return tuple(getUserInputNormalizedPath(r) for r in result)


def getMainModuleName():
    """*ModuleName* or None, the name of the main module being compiled."""
    if options is None:
        return None

    main_filenames = getMainEntryPointFilenames()

    if not main_filenames:
        return None

    filename = main_filenames[0]

    if shallMakeModule():
        # Local import, as the importing layer itself uses options.
        from nuitka.importing.Importing import getModuleNameAndKindFromFilename

        module_name = getModuleNameAndKindFromFilename(filename)[0]
    elif hasPythonFlagPackageMode():
        # TODO: Doesn't work for deeply nested packages at all.
        module_name = ModuleName(os.path.basename(filename) + ".__main__")
    else:
        module_name = ModuleName("__main__")

    return module_name


def addMainEntryPointFilename(filename):
    if options.mains is None:
        options.mains = []
    options.mains.append(filename)


def isMultidistMode():
    return options is not None and options.mains and len(options.mains) > 1


def shallOptimizeStringExec():
    """Inactive yet"""
    return False


_shall_use_static_lib_python = None


_lto_environment_variable_names = ("CFLAGS", "CCFLAGS", "CXXFLAGS", "LDFLAGS")


def _getLtoFlagsFromEnvironment():
    """Get LTO related flags from C compiler environment variables.

    Returns:
        List of tuples of environment variable name, flag, and LTO mode.
    """
    result = []

    for variable_name in _lto_environment_variable_names:
        variable_value = os.getenv(variable_name)
        if variable_value is None:
            continue

        for flag in variable_value.split():
            if flag == "-flto" or flag.startswith("-flto="):
                result.append((variable_name, flag, "yes"))
            elif flag == "-fno-lto":
                result.append((variable_name, flag, "no"))
            elif isWin32Windows():
                flag_upper = flag.upper()
                if flag_upper in ("/GL", "-GL", "/LTCG", "-LTCG"):
                    result.append((variable_name, flag, "yes"))
                elif flag_upper in ("/GL-", "-GL-", "/LTCG:OFF", "-LTCG:OFF"):
                    result.append((variable_name, flag, "no"))
                elif flag_upper.startswith(("/LTCG:", "-LTCG:")):
                    result.append((variable_name, flag, "yes"))

    return result


def _getLtoModeFromEnvironment():
    """Get LTO mode requested by C compiler environment variables.

    Returns:
        Tuple of the mode ('yes', 'no', 'conflict', or None), and the LTO
        flags found in the environment.
    """
    lto_flags = _getLtoFlagsFromEnvironment()

    modes = set()
    for _variable_name, _flag, mode in lto_flags:
        modes.add(mode)

    if not modes:
        return None, lto_flags
    elif len(modes) > 1:
        return "conflict", lto_flags
    else:
        return modes.pop(), lto_flags


def _checkLtoOptions():
    environment_lto_mode, lto_flags = _getLtoModeFromEnvironment()

    if environment_lto_mode == "conflict":
        return options_logger.sysexit(
            "Error, environment variables contain conflicting LTO flags: %s."
            % ", ".join(
                "%s='%s'" % (variable_name, flag)
                for variable_name, flag, _mode in lto_flags
            )
        )

    if environment_lto_mode is None:
        return

    variable_name, flag, _mode = lto_flags[0]

    if options.lto == "auto":
        options.lto = environment_lto_mode

        options_logger.info(
            "Resolved '--lto=auto' to '%s' due to %s='%s'."
            % (environment_lto_mode, variable_name, flag)
        )
    elif options.lto == "yes" and environment_lto_mode == "no":
        return options_logger.sysexit("""\
Error, '--lto=yes' conflicts with %s='%s' from the environment. Remove \
the LTO flag from the environment or use '--lto=no'.""" % (variable_name, flag))
    elif options.lto == "no" and environment_lto_mode == "yes":
        return options_logger.sysexit("""\
Error, '--lto=no' conflicts with %s='%s' from the environment. Remove \
the LTO flag from the environment or use '--lto=yes'.""" % (variable_name, flag))


def _checkStaticLibPython():
    static_libpython_path = getTargetSystemStaticLibPythonPath(
        python_debug=shallUsePythonDebug()
    )

    if options.static_libpython == "yes":
        usable, reason = _couldUseStaticLibPython()

        if static_libpython_path is None or usable is False:
            message = """\
Error, a static libpython is either not found or not supported for \
this Python (%s) installation: %s""" % (
                getPythonFlavorName(),
                (reason or "unknown reason"),
            )

            full_build_hint = getPythonBuildStandaloneFullBuildHint()

            if full_build_hint is not None:
                message += "\n\n" + full_build_hint

            return options_logger.sysexit(message)

    if shallUseStaticLibPython() and static_libpython_path is None:
        return options_logger.sysexit(
            """Error, usable static libpython is not found for this Python installation. You \
might be missing required packages. Disable with --static-libpython=no" if you don't \
want to install it."""
        )


def _couldUseStaticLibPython():
    return getTargetCouldUseStaticLibPython(
        python_debug=shallUsePythonDebug(),
        dll_mode=shallMakeDll(),
    )


def _shallUseStaticLibPython():
    if shallMakeModule():
        return False, "not used in '%s' mode" % getCompilationMode()

    if options.static_libpython == "auto":
        result = _couldUseStaticLibPython()

        if result[0] is not None:
            return result

    return options.static_libpython == "yes", None


def shallUseStaticLibPython():
    """:returns: bool derived from ``--static-libpython=yes|auto`` and not module mode"""

    global _shall_use_static_lib_python  # singleton, pylint: disable=global-statement

    if _shall_use_static_lib_python is None:
        _shall_use_static_lib_python, reason = _shallUseStaticLibPython()

        if _shall_use_static_lib_python and reason:
            static_libpython = getTargetSystemStaticLibPythonPath(
                python_debug=shallUsePythonDebug()
            )

            if not static_libpython:
                return options_logger.sysexit("""\
Automatic detection of static libpython failed. %s Disable with '--static-libpython=no' if you don't \
want to install it.""" % reason)

    return _shall_use_static_lib_python


def shallTreatUninstalledPython():
    """*bool* = derived from Python installation and modes

    Notes:
        Not done for standalone mode obviously. The Python DLL will
        be a dependency of the executable and treated that way.

        Also not done for extension modules, they are loaded with
        a Python runtime available.

        Most often uninstalled Python versions are self compiled or
        from Anaconda.
    """

    if shallMakeModule() or isStandaloneMode():
        return False

    return isUninstalledPython()


def shallCreateScriptFileForExecution():
    """*bool* = derived from Python installation and modes

    Notes: Mostly for accelerated mode with uninstalled python, to make sure
    they find their Python DLL and Python packages. AIX needs help in standalone
    mode too.
    """

    # WASI binaries and shared libraries/modules are not executed via a wrapper script.
    if isWasiTarget() or shallMakeModule() or isDllMode():
        return False

    # AIX standalone, but not onefile mode.
    if isAIX() and not isOnefileMode() and isStandaloneMode():
        return True

    # Accelerated mode
    if shallTreatUninstalledPython():
        return True

    return False


def isShowScons():
    """:returns: bool derived from ``--show-scons``"""
    return options.show_scons


def isShowVersion():
    """:returns: bool derived from ``--version``"""
    return options.version


def getJobLimit():
    """*int*, value of ``--jobs`` / "-j" or number of CPU kernels"""
    jobs = options.jobs

    # Low memory has a default of 1.
    if jobs is None and isLowMemory():
        return 1

    if jobs is None:
        result = getCPUCoreCount()
    else:
        result = int(jobs)

        if result <= 0:
            result = max(1, getCPUCoreCount() + result)

    return result


def isReproducibleBuild():
    """:returns: bool derived from ``--reproducible`` or defaults to true on non-Windows."""
    if options.reproducible == "auto":
        # The AVs are going to hate you otherwise.
        return not isWin32Windows()

    return options.reproducible == "yes"


def getLtoMode():
    """Return LTO mode.

    Returns:
        str - derived from ``--lto``, with 'auto' resolved from environment
        flags when possible.
    """
    return options.lto


def isClang():
    """:returns: bool derived from ``--clang`` or auto-enabled by target or platform when no other compiler was selected."""

    if options.clang:
        return True

    if options.zig or options.mingw64 or options.msvc_version:
        return False

    return (
        isMacOS()
        or isOpenBSD()
        or (isFreeBSD() and getArchitecture() != "powerpc")
        or isTermuxPython()
        or isWasiTarget()
    )


def isMingw64():
    """:returns: bool derived from ``--mingw64`` on Windows, otherwise None"""
    if isWin32Windows():
        return bool(options.mingw64 or isMSYS2MingwPython())
    else:
        return None


def isZig():
    return options.zig


def getMsvcVersion():
    """:returns: str derived from ``--msvc`` on Windows, otherwise None"""
    if options is None:
        return None

    if isWin32Windows():
        return options.msvc_version
    else:
        return None


def shallCleanCache(cache_name):
    """:returns: bool derived from ``--clean-cache``"""

    if cache_name in ("clcache", "zig"):
        cache_name = "ccache"

    return "all" in options.clean_caches or cache_name in options.clean_caches


def shallDisableCacheUsage(cache_name):
    """:returns: bool derived from ``--disable-cache``"""
    if options is None:
        return False

    return "all" in options.disabled_caches or cache_name in options.disabled_caches


def shallDisableCCacheUsage():
    """:returns: bool derived from ``--disable-ccache`` or ``--disable--cache=ccache``"""
    return shallDisableCacheUsage("ccache")


def shallDisableBytecodeCacheUsage():
    """:returns: bool derived from ``--disable-bytecode-cache``"""
    return shallDisableCacheUsage("bytecode")


def getWindowsConsoleMode():
    """:returns: str from ``--windows-console-mode``"""
    if shallMakeModule() or isDllMode():
        return "force"
    if options.disable_console is True:
        return "disable"
    if options.disable_console is False:
        return "force"
    return options.console_mode or "force"


def getMacOSAppConsoleMode():
    """:returns: str from ``--macos-app-console-mode``"""
    return (isMacOS() and options.macos_app_console_mode) or "disable"


def getLinuxAppConsoleMode():
    """:returns: str from ``--linux-app-console-mode``"""
    return (isLinux() and options.linux_app_console_mode) or "disable"


def getLinuxAppLicense():
    """*str* SPDX license expression derived from ``--linux-app-license``"""
    return options.linux_app_license or "Proprietary"


def getContainer():
    """*str* or *None*, container name selected with ``--container``"""
    return options.container if options is not None else None


def getContainerCommand():
    """*str* or *None*, command to run inside the container instead of compiling"""
    return options.container_command if options is not None else None


def getContainerRequirements():
    """*tuple*, requirements to install inside the container"""
    return tuple(options.container_requirements) if options is not None else ()


def getContainerWheelsDir():
    """*str* or *None*, directory with wheels to install inside the container"""
    return (
        getUserInputNormalizedPath(options.container_wheels_dir)
        if options is not None and options.container_wheels_dir is not None
        else None
    )


def getContainerPythonVersion():
    """*str* or *None*, Python version to build inside the container"""
    if options is None:
        return None

    result = options.container_python_version

    if result is None:
        result = python_version_full_str

    if result.lower() == "container":
        return None

    return result


def getContainerNoBuild():
    """*bool*, shall the container be used as is, from ``--container-no-build``"""
    return options.container_no_build if options is not None else False


def getContainerPodmanPath():
    """*str* or *None*, podman binary path from ``--container-podman-path``"""
    return (
        getUserInputNormalizedPath(options.container_podman_path)
        if options is not None and options.container_podman_path is not None
        else None
    )


def getContainerPodmanVerbose():
    """*bool*, shall podman be verbose, from ``--container-podman-verbose``"""
    return options.container_podman_verbose if options is not None else False


def getContainerSharedPaths():
    """*tuple*, paths to share with the container from ``--container-shared-path``"""
    return tuple(options.container_shared_paths) if options is not None else ()


def getContainerNetwork():
    """*bool*, shall the container run use the network, from ``--container-network``"""
    return options.container_network if options is not None else False


def getContainerIsolated():
    """*bool* or *None*, isolation choice from ``--container-isolated``/``--container-no-isolated``"""
    return options.container_isolated if options is not None else None


def getContainerPrivileged():
    """*bool*, shall the container run be privileged, from ``--container-privileged``"""
    return options.container_privileged if options is not None else False


def isLinuxAppMode():
    """:returns: bool derived from ``--mode=app|app-dist`` being used on Linux"""
    return (
        isLinux()
        and options is not None
        and options.compilation_mode in ("app", "app-dist")
    )


def shallCreateLinuxApp():
    """*bool* shall create desktop file and metainfo files on Linux

    Notes:
        This is derived from using '--mode=app' or '--mode=app-dist' on
        Linux, and checks that company and product names are given, from
        which the application id is derived, otherwise this is 'False'
        and a one time warning is given.
    """
    return (
        isLinuxAppMode()
        and getCompanyName() is not None
        and getProductName() is not None
    )


def _isFullCompat():
    """:returns: bool derived from ``--full-compat``

    Notes:
        Code should should use "Options.is_full_compat" instead, this
        is only used to initialize that value.
    """
    return options is not None and not options.improved


def isShowProgress():
    """:returns: bool derived from ``--show-progress``"""
    return options is not None and options.show_progress


def isShowMemory():
    """:returns: bool derived from ``--show-memory``"""
    return options is not None and options.show_memory


def isShowInclusion():
    """:returns: bool derived from ``--show-modules``"""
    return options.show_inclusion


def isShowPluginUsage():
    """:returns: bool derived from ``--show-plugin-usage``"""
    return options is not None and options.show_plugin_usage


def isRemoveBuildDir():
    """:returns: bool derived from ``--remove-output``"""
    return options.remove_build and not options.generate_c_only


def isDeploymentMode():
    """:returns: bool derived from ``--deployment``"""
    return options.is_deployment


def getNoDeploymentIndications():
    """:returns: tuple derived from ``--no-deployment-flag``"""
    result = set(options.no_deployment_flags)

    if shallRunInDebugger():
        result.add("segfault")

    return tuple(sorted(result))


def hasNonDeploymentIndicator(indicator_name):
    return not isDeploymentMode() and indicator_name not in getNoDeploymentIndications()


def shallUseDirectConstantBlobs():
    """Decide if direct per-blob constants access shall be used."""

    return isExperimental("direct-constant-blobs")


def getResourceMode(onefile):
    """Resource mode requested for the constants blobs.

    Args:
        onefile: Whether the onefile bootstrap build is asking, for which the
            '--onefile-resource-mode' option overrides the general
            '--resource-mode' option.

    Returns:
        str or None - the requested resource mode.
    """
    if onefile:
        result = options.onefile_resource_mode

        if result is not None:
            return result

    return options.resource_mode


def shallNotFallbackBytecodeToCompiled(module_name, function_qualname, source_ref):
    """Decide if falling back from bytecode-backed functions to compiled C code is forbidden.

    Args:
        module_name: Name of the module containing the function.
        function_qualname: Qualified name of the function.
        source_ref: Source reference of the function.
    """
    # pylint: disable=unused-argument

    return options.devel_no_bytecode_to_compiled_fallback


def getDevelModeIndications():
    """*tuple* of active development options that need C level definitions."""

    # List option value names here when one does, they become
    # "_NUITKA_DEVEL_<NAME>" defines via "enableFlagSettings".
    result = []

    if options.devel_remote_debug:
        result.append("remote-debug")

    if options.devel_show_slow_paths:
        result.append("show-slow-paths")

    return tuple(result)


def getDebugModeIndications():
    result = []

    for debug_option_value_name in (
        "debug_immortal",
        "debug_c_warnings",
        "debug_self_forking",
        "debug_address_sanitizer",
        "debug_thread_sanitizer",
    ):
        # Makes no sense prior Python3.12
        if debug_option_value_name == "debug_immortal" and python_version < 0x3C0:
            continue

        if _isDebug():
            if getattr(options, debug_option_value_name) is not False:
                result.append(debug_option_value_name)
        else:
            if getattr(options, debug_option_value_name) is True:
                result.append(debug_option_value_name)

    return tuple(result)


def requireNoDebugImmortalAssumptions(logger, reason):
    if (
        states.is_debug
        and python_version >= 0x3C0
        and options.debug_immortal is not False
    ):
        return logger.sysexit(
            "Error, need to disable debug partially with '--no-debug-immortal-assumptions' due to %s."
            % reason,
            reporting=False,
        )


def shallExplainImports():
    """:returns: bool derived from ``--explain-imports``"""
    return options is not None and options.explain_imports


def isStandaloneMode():
    """:returns: bool derived from ``--standalone``"""
    return bool(options.is_standalone or options.list_package_dlls)


def isOnefileMode():
    """:returns: bool derived from ``--onefile``"""
    if shallCreatePythonPgoInput():
        return False

    return bool(options.is_onefile)


def isAcceleratedMode():
    """:returns: bool derived from ``--mode=accelerated``"""
    return not isStandaloneMode() and not shallMakeModule()


def isDynamicSpec(spec):
    """Check if a spec contains dynamic values that change every run."""
    for candidate in (
        "{PID}",
        "{TIME}",
        "{TIME_US}",
        "{RANDOM}",
        "{PROGRAM}",
        "{PROGRAM_BASE}",
        "{PROGRAM_DIR}",
    ):
        if candidate in spec:
            return True

    return False


def isOnefileTempDirMode():
    """:returns: bool derived from ``--onefile-tempdir-spec`` and ``--onefile-cache-mode``

    Notes:
        Using cached onefile execution when the spec doesn't contain
        volatile things or forced by the user.
    """
    if not isOnefileMode():
        return False

    if shallCreatePythonPgoInput():
        return False

    if options.onefile_cached_mode == "auto":
        spec = getOnefileTempDirSpec()

        if isDynamicSpec(spec):
            return True

    elif options.onefile_cached_mode == "temporary":
        return True
    elif options.onefile_cached_mode == "cached":
        spec = getOnefileTempDirSpec()

        if isDynamicSpec(spec):
            return options_logger.sysexit(
                "Error, run-time dynamic spec '%s' cannot be used with cached mode."
                % spec
            )

        return False
    else:
        assert False, options.onefile_cached_mode


def isCPgoMode():
    """:returns: bool derived from ``--pgo-c``"""
    if shallCreatePythonPgoInput():
        return False

    return options.is_c_pgo


def isPythonPgoMode():
    """:returns: bool derived from ``--pgo-python``"""
    return options.is_python_pgo


def getPythonPgoInput():
    """:returns: str or None derived from ``--pgo-python-input``"""
    return (
        getUserInputNormalizedPath(options.python_pgo_input)
        if options.python_pgo_input is not None
        else None
    )


def getPythonPgoJsonFilename():
    """:returns: str or None derived from ``--pgo-json``"""
    return (
        getUserInputNormalizedPath(options.python_pgo_json)
        if options.python_pgo_json is not None
        else None
    )


def shallCreatePythonPgoInput():
    return isPythonPgoMode() and getPythonPgoInput() is None


def getPgoArgs():
    """*list* = ``--pgo-args``"""
    return shlex.split(options.pgo_args)


def getPgoExecutable():
    """*str* or *None* = ``--pgo-executable``"""
    return (
        getUserInputNormalizedPath(options.pgo_executable)
        if options.pgo_executable
        else None
    )


def getPythonPgoUnseenModulePolicy():
    """*str* = ``--python-pgo-unused-module-policy``"""
    return options.python_pgo_policy_unused_module


def isPythonPgoErrorExitStrict():
    """*bool* = ``--pgo-python-error-exit``"""
    return options.python_pgo_error_exit == "no"


def getOnefileTempDirSpec():
    """*str* = ``--onefile-tempdir-spec``"""
    result = options.onefile_tempdir_spec

    if result is None:
        if options.onefile_cached_mode in ("auto", "temporary"):
            parts = ("{TEMP}", "onefile_{PID}_{TIME_US}_{RANDOM}")
        else:
            parts = ("{CACHE_DIR}", "{COMPANY}", "{PRODUCT}", "{VERSION}")

        return os.path.sep.join(parts)

    return result


def getOnefileChildGraceTime():
    """*int* = ``--onefile-child-grace-time``"""
    if options.onefile_child_grace_time is None:
        return 5000
    elif options.onefile_child_grace_time == "infinity":
        # Using -1 to represent infinity for the C code.
        return -1
    else:
        return int(options.onefile_child_grace_time)


def shallNotCompressOnefile():
    """*bool* = ``--onefile-no-compression``"""
    return options.onefile_no_compression


def _checkedIconPaths(icon_paths, allow_index=False):
    result = []

    for icon_path in icon_paths:
        if allow_index and "#" in icon_path:
            icon_file, icon_index = icon_path.rsplit("#", 1)

            if not icon_index.isdigit() or int(icon_index) < 0:
                return options_logger.sysexit(
                    "Error, icon number in '%s' not valid." % icon_path
                )

            icon_file = getUserInputNormalizedPath(icon_file)
            icon_path = "%s#%s" % (icon_file, icon_index)
        else:
            icon_file = icon_path = getUserInputNormalizedPath(icon_path)

        if not os.path.exists(icon_file):
            return options_logger.sysexit(
                "Error, icon path '%s' does not exist." % icon_file
            )

        checkIconUsage(logger=options_logger, icon_path=icon_file)
        result.append(icon_path)

    return tuple(result)


def getWindowsIconPaths():
    """*tuple of str*, values of ``--windows-icon-from-ico``"""
    if not isWin32Windows() or shallMakeModule() or isDllMode():
        return ()

    return _checkedIconPaths(options.windows_icon_path, allow_index=True)


def getLinuxIconPaths():
    """*tuple of str*, values of ``--linux-app-icon``"""
    return _checkedIconPaths(options.linux_icon_path)


def getMacOSIconPaths():
    """*tuple of str*, values of ``--macos-app-icon``"""
    return _checkedIconPaths(
        icon_path for icon_path in options.macos_icon_path if icon_path != "none"
    )


def getMacOSBundleIconFilename():
    """*str* or *None* filename of the icon inside the created application bundle."""
    icon_paths = getMacOSIconPaths()

    if not icon_paths:
        return None

    if icon_paths[0].endswith(".icns"):
        return os.path.basename(icon_paths[0])

    return "Icons.icns"


def getWindowsIconExecutablePath():
    """*str* or *None* if not given, value of ``--windows-icon-from-exe``"""
    if not isWin32Windows() or shallMakeModule() or isDllMode():
        return None

    return (
        getUserInputNormalizedPath(options.icon_exe_path)
        if options.icon_exe_path is not None
        else None
    )


def shallAskForWindowsAdminRights():
    """*bool*, value of ``--windows-uac-admin`` or ``--windows-uac-uiaccess``"""
    return options.windows_uac_admin and not shallMakeModule() and not isDllMode()


def shallAskForWindowsUIAccessRights():
    """*bool*, value of ``--windows-uac-uiaccess``"""
    return options.windows_uac_uiaccess and not shallMakeModule() and not isDllMode()


def shallCreateWindowsInstaller():
    """*bool*, value of ``--windows-create-installer``"""
    return options.windows_create_installer and isWin32Windows() and not isDllMode()


def getWindowsInstallerNsisPath():
    """*str* or *None*, value of ``--windows-nsis-path``"""
    return (
        getUserInputNormalizedPath(options.windows_installer_nsis_path)
        if options.windows_installer_nsis_path is not None
        else None
    )


def getWindowsInstallerOutputFilename():
    """*str* or *None*, value of ``--windows-installer-output``"""
    return (
        getUserInputNormalizedPath(options.windows_installer_output_filename)
        if options.windows_installer_output_filename is not None
        else None
    )


def getWindowsInstallerInstallDir():
    """*str* or *None*, value of ``--windows-installer-install-dir``"""
    return options.windows_installer_install_dir


def getWindowsInstallerShortcuts():
    """*str* or *None*, value of ``--windows-installer-shortcuts``"""
    return options.windows_installer_shortcuts


def getWindowsInstallerLicenseFile():
    """*str* or *None*, value of ``--windows-installer-license-file``"""
    return (
        getUserInputNormalizedPath(options.windows_installer_license_filename)
        if options.windows_installer_license_filename is not None
        else None
    )


def isWindowsInstallerAllowUserChangeInstallDir():
    """*bool*, inverted value of ``--windows-installer-no-user-change-install-dir``"""
    return not options.windows_installer_no_user_change_install_dir


def getWindowsInstallerMode():
    """*str*, value of ``--windows-installer-mode``, defaults to ``"multiuser"``"""
    return options.windows_installer_mode


def shallCreateLinuxInstaller():
    """*bool*, value of ``--linux-create-installer``"""
    return options.linux_create_installer and isLinux() and not isDllMode()


def getLinuxInstallerAppImagetoolPath():
    """*str* or *None*, value of ``--linux-installer-appimagetool-path``"""
    return (
        getUserInputNormalizedPath(options.linux_installer_appimagetool_path)
        if options.linux_installer_appimagetool_path is not None
        else None
    )


def getLinuxInstallerOutputFilename():
    """*str* or *None*, value of ``--linux-installer-output``"""
    return (
        getUserInputNormalizedPath(options.linux_installer_output_filename)
        if options.linux_installer_output_filename is not None
        else None
    )


def getFileDescription():
    """*str* or *None*, value of ``--file-description``"""
    return options.file_description


def getLegalCopyright():
    """*str* or *None*, copyright string derived from ``--copyright``"""
    return options.legal_copyright


def getLegalTrademarks():
    """*str* or *None*, trademark string derived from ``--trademarks``"""
    return options.legal_trademarks


def getLegalInformation():
    result = options.legal_copyright

    if options.legal_trademarks:
        if result is not None:
            result += "\nTrademark information:" + options.legal_trademarks
        else:
            result = options.legal_trademarks

    return result


def getWindowsVersionInfoStrings():
    """*dict of str*, non-empty Windows version resource strings."""

    result = {}

    company_name = getCompanyName()
    if company_name:
        result["CompanyName"] = company_name

    product_name = getProductName()
    if product_name:
        result["ProductName"] = product_name

    if options.file_description:
        result["FileDescription"] = options.file_description

    if options.legal_copyright:
        result["LegalCopyright"] = options.legal_copyright

    if options.legal_trademarks:
        result["LegalTrademarks"] = options.legal_trademarks

    return result


def _parseVersionNumber(value, option_name):
    if value:
        parts = value.split(".")

        try:
            if len(parts) > 4:
                raise ValueError

            while len(parts) < 4:
                parts.append("0")

            r = tuple(int(d) for d in parts)

            if any(part < 0 or part > 65535 for part in r):
                raise ValueError
        except ValueError:
            return options_logger.sysexit(
                "Invalid version number %s='%s'." % (option_name, value)
            )
        else:
            return r
    else:
        return None


def getProductVersion():
    """:returns: str or None, derived from ``--product-version``"""
    return options.product_version


def getProductVersionTuple():
    """:returns: tuple of 4 ints or None, derived from ``--product-version``"""
    return _parseVersionNumber(options.product_version, "--product-version")


def getFileVersion():
    """:returns: str or None, derived from ``--file-version``"""
    return options.file_version


def getFileVersionTuple():
    """:returns: tuple of 4 ints or None, derived from ``--file-version``"""
    return _parseVersionNumber(options.file_version, "--file-version")


def getProductFileVersion():
    if options.product_version:
        if options.file_version:
            return "%s-%s" % (options.product_version, options.file_version)
        else:
            return options.product_version
    else:
        return options.file_version


def getWindowsSplashScreen():
    """:returns: str or None derived from ``--onefile-windows-splash-screen-image``"""
    return (
        getUserInputNormalizedPath(options.splash_screen_image)
        if options.splash_screen_image
        else None
    )


def getCompanyName():
    """*str* name of the company to use derived from ``--company-name``"""
    return options.company_name


def getProductName():
    """*str* name of the product to use derived from ``--product-name``"""
    return options.product_name


def getMacOSTargetArch():
    """:returns: str enum ("arm64", "x86_64") derived from ``--macos-target-arch`` value"""
    if options is None:
        macos_target_arch = "native"
    else:
        macos_target_arch = options.macos_target_arch or "native"

    if macos_target_arch == "native":
        macos_target_arch = getArchitecture()

    return macos_target_arch


def getTargetArch():
    """:returns: str or None, value of ``--target-arch`` option"""
    return options.c_target_arch


def shallCreateAppBundle():
    """*bool* shall create an application bundle, derived from ``--macos-create-app-bundle`` value"""
    return (
        options.macos_create_bundle
        and getTargetSpecification().getTargetOS() == "Darwin"
    )


def shallCreateDmgFile():
    """*bool* shall create a DMG file, derived from ``--macos-installer`` value"""
    return options.macos_create_dmg and shallCreateAppBundle()


def getMacOSInstallerOutputFilename():
    """*str* or *None*, value of ``--macos-installer-output``"""
    return (
        getUserInputNormalizedPath(options.macos_installer_output_filename)
        if options.macos_installer_output_filename is not None
        else None
    )


def getMacOSSigningIdentity():
    """*str* value to use as identity for codesign, derived from ``--macos-sign-identity`` value"""
    result = options.macos_sign_identity

    if result is None:
        result = "ad-hoc"

    if result == "ad-hoc":
        result = "-"

    return result


def shallUseSigningForNotarization():
    """*bool* flag to use for codesign, derived from ``--macos-sign-notarization`` value"""
    return bool(options.macos_sign_notarization)


def getMacOSAppName():
    """*str* name of the app to use bundle"""
    return options.macos_app_name


def getMacOSSignedAppName():
    """*str* name of the app to use during signing"""
    return options.macos_signed_app_name


def getMacOSAppVersion():
    """*str* version of the app to use for bundle"""
    return options.macos_app_version


def getMacOSAppMacOSMinVersion():
    """*str* minimum macOS version for the app bundle"""
    return options.macos_app_macos_min_version


def getMacOSAppCategoryType():
    """*str* App Store category type for the application"""
    return options.macos_app_category_type


# Mapping of Info.plist keys to the corresponding entitlement keys for hardened
# runtime, spell-checker: ignore addressbook
_macos_protected_resource_entitlements = {
    "NSCameraUsageDescription": "com.apple.security.device.camera",
    "NSMicrophoneUsageDescription": "com.apple.security.device.microphone",
    "NSLocationWhenInUseUsageDescription": "com.apple.security.personal-information.location",
    "NSContactsUsageDescription": "com.apple.security.personal-information.addressbook",
    "NSCalendarsUsageDescription": "com.apple.security.personal-information.calendars",
    "NSRemindersUsageDescription": "com.apple.security.personal-information.reminders",
    # Siri, spell-checker: ignore Siri
    "NSSiriUsageDescription": "com.apple.developer.siri",
    # Bluetooth peripheral access
    "NSBluetoothAlwaysUsageDescription": "com.apple.security.device.bluetooth",
    "NSBluetoothPeripheralUsageDescription": "com.apple.security.device.bluetooth",
    # Apple Events
    "NSAppleEventsUsageDescription": "com.apple.security.automation.apple-events",
    # HomeKit, spell-checker: ignore HomeKit
    "NSHomeKitUsageDescription": "com.apple.developer.homekit",
    # Downloads Folder Usage
    "NSDownloadsFolderUsageDescription": (
        "com.apple.security.files.downloads.read-only",
        "com.apple.security.files.downloads.read-write",
    ),
    # Desktop Folder Usage
    "NSDesktopFolderUsageDescription": (
        "com.apple.security.files.desktop.read-only",
        "com.apple.security.files.desktop.read-write",
    ),
    # User selected files
    "NSUserSelectedFilesUsageDescription": (
        "com.apple.security.files.user-selected.read-only",
        "com.apple.security.files.user-selected.read-write",
    ),
    # Network volumes
    "NSNetworkVolumesUsageDescription": (
        "com.apple.security.files.network-volumes.read-only",
        "com.apple.security.files.network-volumes.read-write",
    ),
    # Removable volumes
    "NSRemovableVolumesUsageDescription": (
        "com.apple.security.files.removable-disks.read-only",
        "com.apple.security.files.removable-disks.read-write",
    ),
    # Local network access
    "NSLocalNetworkUsageDescription": (
        "com.apple.security.network.client",
        "com.apple.security.network.server",
    ),
    # Access to music library
    "NSAppleMusicUsageDescription": (
        "com.apple.security.assets.music.read-only",
        "com.apple.security.assets.music.read-write",
    ),
    # Both full access and add-only map to the same top-level entitlement.
    "NSPhotoLibraryUsageDescription": (
        "com.apple.security.assets.photos.read-only",
        "com.apple.security.assets.photos.read-write",
    ),
    "NSPhotoLibraryAddUsageDescription": (
        "com.apple.security.assets.photos.read-only",
        "com.apple.security.assets.photos.read-write",
    ),
    # Speech recognition
    # TODO: "NSSpeechRecognitionUsageDescription":
}


def getMacOSAppProtectedResourcesAccesses():
    """*tuple* of *(key, description, entitlement)* for protected resources of the app bundle"""
    if not shallCreateAppBundle():
        return ()

    result = []

    for macos_protected_resource in options.macos_protected_resources:
        if ":" not in macos_protected_resource:
            return options_logger.sysexit("""\
Wrong format for '--macos-app-protected-resource' value '%s', it \
needs to contain separator ':' with a description.""" % macos_protected_resource)

        resource_description_name, description = macos_protected_resource.split(":", 1)

        if resource_description_name not in _macos_protected_resource_entitlements:
            return options_logger.sysexit(
                """\
Wrong key for '--macos-app-protected-resource' value '%s', it \
needs to be one of the following: %s."""
                % (
                    macos_protected_resource,
                    ", ".join(_macos_protected_resource_entitlements.keys()),
                )
            )

        entitlement = _macos_protected_resource_entitlements[resource_description_name]

        # If we have a tuple of size 2, checking for "read-only" and "read-write"
        # in description allows to select one.
        if type(entitlement) is tuple and len(entitlement) == 2:
            for entitlement_name in entitlement:
                if entitlement_name.rsplit(".")[-1] in description.lower():
                    entitlement = entitlement_name
                    break

        # We still can put all values, that's fine, we support that now.

        result.append((resource_description_name, description, entitlement))

    return tuple(result)


def isMacOSBackgroundApp():
    """*bool*, derived from ``--macos-app-mode``"""
    return options.macos_app_mode == "background"


def isMacOSUiElementApp():
    """*bool*, derived from ``--macos-app-mode``"""
    return options.macos_app_mode == "ui-element"


def getMacOSSigningCertificateFilename():
    """*str* or *None* if not given, value of ``--macos-sign-keyring-filename``"""
    if not isMacOS():
        return None

    return (
        getUserInputNormalizedPath(options.macos_sign_keyring_filename)
        if options.macos_sign_keyring_filename is not None
        else None
    )


def getMacOSSigningCertificatePassword():
    """*str* or *None* if not given, value of ``--macos-sign-keyring-password``"""
    if not isMacOS():
        return None

    return options.macos_sign_keyring_password


def shallMacOSProhibitMultipleInstances():
    """*bool*, derived from ``--macos-prohibit-multiple-instances``"""
    if not isMacOS():
        return False

    return options.macos_prohibit_multiple_instances


_python_flags = None


def _getPythonFlags():
    """*set*, values of ``--python-flag``"""
    # There is many flags, pylint: disable=too-many-branches

    # singleton, pylint: disable=global-statement
    global _python_flags

    # Without parsed options, no Python flags were given, this is used e.g. by
    # packaging backends querying Nuitka without argument parsing.
    if options is None:
        return set()

    if _python_flags is None:
        _python_flags = set()

        for parts in options.python_flags:
            for part in parts.split(","):
                if part in ("-S", "nosite", "no_site"):
                    _python_flags.add("no_site")
                elif part in ("site",):
                    if "no_site" in _python_flags:
                        _python_flags.remove("no_site")
                elif part in (
                    "-R",
                    "static_hashes",
                    "norandomization",
                    "no_randomization",
                ):
                    _python_flags.add("no_randomization")
                elif part in ("-v", "trace_imports", "trace_import"):
                    _python_flags.add("trace_imports")
                elif part in ("no_warnings", "nowarnings"):
                    _python_flags.add("no_warnings")
                elif part in ("no_unraisable", "nounraisable"):
                    _python_flags.add("no_unraisable")
                elif part in ("-O", "no_asserts", "noasserts"):
                    _python_flags.add("no_asserts")
                elif part in ("no_docstrings", "nodocstrings"):
                    _python_flags.add("no_docstrings")
                elif part in ("-OO",):
                    _python_flags.add("no_docstrings")
                    _python_flags.add("no_asserts")
                elif part in ("no_annotations", "noannotations"):
                    _python_flags.add("no_annotations")
                elif part in ("unbuffered", "-u"):
                    _python_flags.add("unbuffered")
                elif part in ("-m", "package_mode"):
                    _python_flags.add("package_mode")
                elif part in ("-I", "isolated"):
                    _python_flags.add("isolated")
                elif part in ("-B", "dont_write_bytecode", "dontwritebytecode"):
                    _python_flags.add("dontwritebytecode")
                elif part in ("-P", "safe_path"):
                    _python_flags.add("safe_path")
                else:
                    return options_logger.sysexit(
                        "Unsupported python flag '%s'." % part
                    )

    return _python_flags


def hasPythonFlagNoSite():
    """*bool* = "no_site" in python flags given"""

    return "no_site" in _getPythonFlags()


def hasPythonFlagNoAnnotations():
    """*bool* = "no_annotations" in python flags given"""

    return "no_annotations" in _getPythonFlags()


def hasPythonFlagNoAsserts():
    """*bool* = "no_asserts" in python flags given"""

    return "no_asserts" in _getPythonFlags()


def hasPythonFlagNoDocStrings():
    """*bool* = "no_docstrings" in python flags given"""

    return "no_docstrings" in _getPythonFlags()


def hasPythonFlagNoWarnings():
    """*bool* = "no_warnings" in python flags given"""

    return "no_warnings" in _getPythonFlags()


def hasPythonFlagNoUnraisable():
    """*bool* = "no_unraisable" in python flags given"""

    return "no_unraisable" in _getPythonFlags()


def hasPythonFlagIsolated():
    """*bool* = "isolated" in python flags given"""

    return "isolated" in _getPythonFlags()


def hasPythonFlagTraceImports():
    """*bool* = "trace_imports", "-v" in python flags given"""

    return "trace_imports" in _getPythonFlags()


def hasPythonFlagNoRandomization():
    """*bool* = "no_randomization", "-R", "static_hashes" in python flags given"""

    return "no_randomization" in _getPythonFlags()


def hasPythonFlagNoBytecodeRuntimeCache():
    """*bool* = "dontwritebytecode", "-B" in python flags given"""

    return "dontwritebytecode" in _getPythonFlags()


def hasPythonFlagNoCurrentDirectoryInPath():
    """*bool* = "safe_path", "-P" in python flags given"""

    return "safe_path" in _getPythonFlags()


def hasPythonFlagUnbuffered():
    """*bool* = "unbuffered", "-u" in python flags given"""

    return "unbuffered" in _getPythonFlags()


def hasPythonFlagPackageMode():
    """*bool* = "package_mode", "-m" in python flags given"""

    return "package_mode" in _getPythonFlags()


def hasGuaranteedRuntimeGil():
    """Whether compiled code is guaranteed to execute under the GIL at runtime."""

    return not isFreeThreadedPython() or (not shallMakeModule() and isPythonWithGil())


def shallNotUseDependsExeCachedResults():
    """:returns: bool derived from ``--disable-dll-dependency-cache`` or ``--force-dll-dependency-cache-update``"""
    return shallNotStoreDependsExeCachedResults() or getattr(
        options, "update_dependency_cache", False
    )


def shallNotStoreDependsExeCachedResults():
    """:returns: bool derived from ``--disable-dll-dependency-cache``"""
    return shallDisableCacheUsage("dll-dependencies")


def getPluginNameConsideringRenames(plugin_name):
    """Name of the plugin with renames considered."""

    # spell-checker: ignore delvewheel,pyzmq

    if plugin_name == "etherium":
        return "ethereum"
    if plugin_name == "pyzmq":
        return "delvewheel"
    if plugin_name == "signing":
        return "signtool"
    if plugin_name == "data-hiding":
        return "protection"
    if plugin_name == "traceback-encryption":
        return "protection"

    return plugin_name


def getPluginsEnabledUnrenamed():
    """*tuple*, user enabled (standard) plugins without renames applied.

    Note:
        This is for plugins that replaced other plugins, and need to know
        which name was used to enable them.
    """
    result = OrderedSet()

    if options:
        for plugin_enabled in options.plugins_enabled:
            result.update(plugin_enabled.split(","))

    return tuple(result)


def getPluginsEnabled():
    """*tuple*, user enabled (standard) plugins (not including user plugins)

    Note:
        Do not use this outside of main binary, as plugins are allowed
        to activate plugins themselves and that will not be visible here.
    """
    result = OrderedSet()

    for plugin_name in getPluginsEnabledUnrenamed():
        result.add(getPluginNameConsideringRenames(plugin_name))

    return tuple(result)


def getPluginsDisabled():
    """*tuple*, user disabled (standard) plugins.

    Note:
        Do not use this outside of main binary, as other plugins, e.g.
        hinted compilation will activate plugins themselves and this
        will not be visible here.
    """
    result = OrderedSet()

    if options:
        for plugin_disabled in options.plugins_disabled:
            result.update(
                getPluginNameConsideringRenames(plugin_name)
                for plugin_name in plugin_disabled.split(",")
            )

    return tuple(result)


def getUserPlugins():
    """*tuple*, items user provided of ``--user-plugin=``"""
    if not options:
        return ()

    return tuple(
        OrderedSet(getUserInputNormalizedPath(p) for p in options.user_plugins)
    )


def shallDetectMissingPlugins():
    """*bool* = **not** ``--plugin-no-detection``"""
    return options is not None and options.detect_missing_plugins


def getPythonPathForScons():
    """*str* or *None*, value of ``--python-for-scons``"""
    return (
        getUserInputNormalizedPath(options.python_scons)
        if options.python_scons is not None
        else None
    )


def shallCompileWithoutBuildDirectory():
    """*bool* currently hard coded, not when using debugger.

    When this is used, compilation is executed in a fashion that it runs
    inside the build folder, hiding it, attempting to make results more
    reproducible across builds of different programs.

    TODO: Make this not hardcoded, but possible to disable via an
    options.
    """
    return not shallRunInDebugger()


def shallRecompileExtensionModules(module_name):
    """*tuple of (bool or None, str)*, decision and reason whether to prefer source code over extension modules"""
    if options is None:
        return None, "no user options available"

    if options.prefer_source_code in (True, False):
        return (
            options.prefer_source_code,
            "global user option to %s"
            % ("enable" if options.prefer_source_code else "disable"),
        )

    result = module_name.matchesToShellPatterns(options.recompile_extension_modules)

    # TODO: Lets return a named tuple from here too.
    if result.is_match:
        return result

    return None, "no user options given"


def getProgressBar():
    """*str* what progress bar to use if any, derived from ``--progress-bar`` and legacy option ``--no-progressbar``"""
    if options.no_progress_bar:
        return "none"
    else:
        return options.progress_bar


def getForcedStdoutPath():
    """*str*, *None*, or *False*, force program stdout output into that filename"""
    if shallCreatePythonPgoInput() or shallMakeModule() or isDllMode():
        return False

    return options.force_stdout_spec


def getForcedStderrPath():
    """*str*, *None*, or *False*, force program stderr output into that filename"""
    if shallCreatePythonPgoInput() or shallMakeModule() or isDllMode():
        return False

    return options.force_stderr_spec


def shallShowSourceModifications(module_name):
    """*bool* display plugin source changes derived from --show-source-changes"""
    if options is None:
        return False

    result = module_name.matchesToShellPatterns(options.show_source_changes)

    return result.is_match


def isLowMemory():
    """*bool* low memory usage requested"""
    return options.low_memory


def getCompilationReportFilename():
    """*str* filename to write XML report of compilation to"""
    return (
        getUserInputNormalizedPath(options.compilation_report_filename)
        if options.compilation_report_filename is not None
        else None
    )


def getCompilationReportTemplates():
    """*tuple of str,str* template and output filenames to write reports to"""
    result = []
    for value in options.compilation_report_templates:
        template_filename, report_filename = value.split(":", 1)
        result.append(
            (
                getUserInputNormalizedPath(template_filename),
                getUserInputNormalizedPath(report_filename),
            )
        )

    return tuple(result)


def getCompilationReportUserData():
    result = OrderedDict()

    for desc in options.compilation_report_user_data:
        if "=" not in desc:
            return options_logger.sysexit(
                "Error, user report data must be of key=value form not '%s'." % desc
            )

        key, value = desc.split("=", 1)

        if key in result and value != result[key]:
            return options_logger.sysexit(
                "Error, user report data key '%s' has been given conflicting values '%s' and '%s'."
                % (
                    key,
                    result[key],
                    value,
                )
            )

        if not re.match(
            r"^([_a-z][\w]?|[a-w_yz][\w]{2,}|[_a-z][a-l_n-z\d][\w]+|[_a-z][\w][a-k_m-z\d][\w]*)$",
            key,
        ):
            return options_logger.sysexit(
                "Error, user report data key '%s' is not valid as an XML tag, and therefore cannot be used."
                % key
            )

        result[key] = value

    return result


def shallCreateDiffableCompilationReport():
    """*bool*, derived from ``--report-diffable``"""
    return options.compilation_report_diffable


def getOutputFolderName():
    """*str* or *None*, value of ``--output-folder-name``"""
    return (
        getUserInputNormalizedPath(options.output_folder_name)
        if options.output_folder_name
        else None
    )


def getUserProvidedYamlFiles():
    """*list* files with user provided Yaml files"""
    return [getUserInputNormalizedPath(f) for f in options.user_yaml_files]


def _getWarningMnemonicsDisabled():
    return sum([_splitShellPattern(x) for x in options.nowarn_mnemonics], [])


def shallDisplayWarningMnemonic(mnemonic):
    """*bool*, derived from ``--nowarn-mnemonic``"""
    for pattern in _getWarningMnemonicsDisabled():
        if fnmatch.fnmatch(mnemonic, pattern):
            return False

    return True


def shallShowExecutedCommands():
    return isExperimental("show-commands")


def getTargetPythonDescription():
    """:returns: tuple(int, str) or None derived from ``--target``"""
    target_description = getTargetSpecification().getDescription()

    if target_description != "native":
        return python_version, target_description

    return None


def getWasiPythonPrefixPath():
    """*str* or *None*, value of ``--wasi-python-prefix``"""
    if options.wasi_python_prefix is None:
        return None

    return getUserInputNormalizedPath(options.wasi_python_prefix)


def getWin32PythonExePath():
    """*str* or *None*, value of ``--win32-python-exe``"""
    if options.win32_python_exe is None:
        return None

    return getUserInputNormalizedPath(options.win32_python_exe)


def getWasiSDKPath():
    """*str* or *None*, value of ``--wasi-sdk-path``"""
    if options.wasi_sdk_path is None:
        return None

    return getUserInputNormalizedPath(options.wasi_sdk_path)


def getCfProtectionMode():
    """:returns: string derived from ``--cf-protection``"""
    return options.cf_protection


def getModuleParameter(module_name, parameter_name):
    """:returns: str or None derived from ``--module-parameter``"""

    module_name_prefix = module_name.getTopLevelPackageName().asString()

    if parameter_name.startswith(module_name_prefix + "-"):
        option_name = parameter_name
    else:
        option_name = module_name_prefix + "-" + parameter_name

    for module_option in options.module_parameters:
        try:
            module_option_name, module_option_value = module_option.split("=", 1)
        except ValueError:
            return optimization_logger.sysexit("""\
Error, must specify module parameter name and value with a separating \
'=' and not '%s'.""" % module_option)

        if option_name == module_option_name:
            return module_option_value

    return None


def getForcedRuntimeEnvironmentVariableValues():
    """:returns: iterable (string, string) derived from ``--force-runtime-environment-variable``"""

    for forced_runtime_env_variables_spec in options.forced_runtime_env_variables:
        name, value = forced_runtime_env_variables_spec.split("=", 1)

        yield (name, value)


def getCompilationMode():
    """For reporting only, use shorter specific tests."""
    # return driven, pylint: disable=too-many-return-statements

    if isAcceleratedMode():
        return "accelerated"
    elif shallMakePackage():
        return "package"
    elif shallMakeModule():
        return "module"
    elif shallCreateAppBundle():
        return "app"
    elif isOnefileMode():
        return "onefile"
    elif isDllMode():
        return "dll"
    elif isStandaloneMode():
        return "standalone"


def getPyProjectRequiredPackages():
    """Get the requirements that are not Nuitka from project configuration."""
    return filterInstallRequires(options.project_requires)


def _checkProjectRequirements():
    assert options.is_project_mode

    unmet_requirements = getUnmetRequirements(
        filterInstallRequires(options.project_requires)
    )

    if unmet_requirements:
        return options_logger.sysexit("""\
Error, project requirements are not satisfied:
  %s

Install them in the active Python environment, e.g. with 'pip install -e .', \
'uv sync', or 'poetry install'. When compiling with '--container', use \
'--container-requirements' to install them in the container instead.\
""" % "\n  ".join(unmet_requirements))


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
