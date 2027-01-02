#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Helper functions for the scons file."""

from __future__ import print_function

import os
import pickle
import re
import shlex
import sys

from nuitka.__past__ import (  # pylint: disable=redefined-builtin
    FileNotFoundError,
    basestring,
    unicode,
)
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.Progress import enableThreading
from nuitka.PythonFlavors import isTermuxPython
from nuitka.Tracing import scons_details_logger, scons_logger
from nuitka.utils.Execution import executeProcess, quoteForShell
from nuitka.utils.FileOperations import (
    changeFilenameExtension,
    deleteFile,
    getExternalUsePath,
    getFileContentByLine,
    getFilenameExtension,
    getFilenameNextTo,
    getFileSize,
    getNormalizedPath,
    getNormalizedPathJoin,
    getUserInputNormalizedPath,
    listDir,
    openPickleFile,
    openTextFile,
    searchPrefixPath,
    withFileLock,
)
from nuitka.utils.Json import loadJsonFromFilename, writeJsonToFilename
from nuitka.utils.Utils import isLinux, isMacOS, isWin32Windows


def initScons(arguments):
    _setArguments(arguments)

    # Avoid localized outputs, spell-checker: ignore VSLANG
    os.environ["LC_ALL"] = "C"
    os.environ["VSLANG"] = "1033"

    def no_sync(self):
        # pylint: disable=unused-argument
        pass

    # Avoid scons writing the scons database at all, we don't care for it,
    # spell-checker: ignore dblite
    import SCons.dblite  # pylint: disable=I0021,import-error

    try:
        SCons.dblite.dblite.sync = no_sync
    except AttributeError:
        SCons.dblite._Dblite.sync = no_sync  # pylint: disable=protected-access

    # We use threads during build, so keep locks if necessary for progress bar
    # updates.
    enableThreading()


scons_arguments = {}


def _setArguments(arguments):
    arg_encoding = arguments.get("argument_encoding")

    for key, value in arguments.items():
        if arg_encoding is not None and str is bytes:
            try:
                value = value.decode(arg_encoding)
            except UnicodeDecodeError:
                value = decodeData(value)
        scons_arguments[key] = value


def getArgumentRequired(name):
    return scons_arguments[name]


def getArgumentDefaulted(name, default):
    return scons_arguments.get(name, default)


def getArgumentInt(option_name, default=None):
    if default is None:
        value = scons_arguments[option_name]
    else:
        value = int(scons_arguments.get(option_name, default))

    return value


def getArgumentBool(option_name, default=None):
    if default is None:
        value = scons_arguments[option_name]
    else:
        value = scons_arguments.get(option_name, "True" if default else "False")

    return value.lower() in ("yes", "true", "1")


def getArgumentList(option_name, default=None):
    """Parse a comma-separated Scons argument into a list of strings."""
    if default is None:
        value = scons_arguments[option_name]
    else:
        value = scons_arguments.get(option_name, default)

    if value:
        return value.split(",")
    else:
        return []


def enableFlagSettings(env, name, experimental_flags):
    for flag_name in experimental_flags:
        if not flag_name:
            continue

        flag_name = "%s-%s" % (name, flag_name)

        if "=" in flag_name:
            flag_name, value = flag_name.split("=", 1)
        else:
            value = None

        flag_name = flag_name.upper().replace("-", "_").replace(".", "_")

        # spell-checker: ignore cppdefines
        if value:
            env.Append(CPPDEFINES=[("_NUITKA_%s" % flag_name, value)])
        else:
            env.Append(CPPDEFINES=["_NUITKA_%s" % flag_name])


def splitCompilerCommand(command_line):
    """Split a compiler command line into the compiler path and its options.

    Notes:
        Native Windows paths routinely contain spaces without any quoting, e.g.
        'CC=C:\\Program Files\\LLVM\\bin\\clang.exe' set from 'cmd.exe', which
        'shlex' would split at the space, hence the compiler executable is
        searched for by growing the leading part of the command line.

    Args:
        command_line: Value of 'CC' or 'CXX', may contain extra compiler options.

    Returns:
        List of command parts, the first one being the compiler path without quotes.
    """
    if not isWin32Windows():
        return shlex.split(command_line)

    command_parts = command_line.split()

    for count in range(1, len(command_parts) + 1):
        candidate = " ".join(command_parts[:count]).strip("\"'")

        if os.path.exists(getUserInputNormalizedPath(candidate)):
            return [candidate] + command_parts[count:]

    if command_parts:
        command_parts[0] = command_parts[0].strip("\"'")

    return command_parts


def getQuotedCompilerPath(compiler_path):
    """Quote a compiler path for use in an SCons command line value, if needed.

    Notes:
        SCons splits values such as 'CC' into a command line, so native Windows
        paths containing spaces have to be quoted to survive as one argument.
    """
    if isWin32Windows() and " " in compiler_path:
        return '"%s"' % compiler_path

    return compiler_path


def _prepareFromEnvironmentVar(var_name):
    """Prepare environment for the later compiler detection.

    Returns:
        Tuple of MinGW mode and the detected Zig executable path, the latter
        is None for other compilers.
    """
    mingw_mode = False
    zig_exe_path = None

    if var_name in os.environ:
        scons_details_logger.info("%s='%s'" % (var_name, os.environ[var_name]))

        command_parts = splitCompilerCommand(os.environ[var_name])

        if not command_parts:
            return mingw_mode, zig_exe_path

        command_parts[0] = getUserInputNormalizedPath(command_parts[0])
        compiler_path = command_parts[0]

        if isWin32Windows():
            command_parts[0] = getQuotedCompilerPath(command_parts[0])

            os.environ[var_name] = " ".join(command_parts)
        else:
            os.environ[var_name] = " ".join(
                quoteForShell(part) for part in command_parts
            )

        if os.path.isdir(compiler_path):
            return scons_logger.sysexit(
                "Error, the '%s' variable must point to file, not directory." % var_name
            )

        if os.path.sep in compiler_path:
            cc_dirname = os.path.dirname(compiler_path)
            if os.path.isdir(cc_dirname):
                addToPATH(None, cc_dirname, prefix=True)

        if os.name == "nt" and isGccName(os.path.basename(compiler_path)):
            scons_details_logger.info(
                "Environment %s seems to be a gcc, enabling mingw_mode." % var_name
            )
            mingw_mode = True

        if isZigName(os.path.basename(compiler_path)):
            scons_details_logger.info(
                "Environment %s seems to be a zig, enabling zig_mode." % var_name
            )
            zig_exe_path = compiler_path

    return mingw_mode, zig_exe_path


def _prepareEnvironment(mingw_mode):
    mingw_mode_from_env, zig_exe_path = _prepareFromEnvironmentVar("CC")

    if mingw_mode_from_env:
        mingw_mode = True

    return mingw_mode, zig_exe_path


def createEnvironment(
    mingw_mode,
    msvc_version,
    clang_mode,
    clangcl_mode,
    zig_exe_path,
    target_arch,
    consider_environ_variables,
    download_mode,
    experimental_flags,
    source_dir,
):
    # pylint: disable=too-many-branches,too-many-locals,too-many-statements

    if zig_exe_path is None:
        zig_exe_path = getArgumentDefaulted("zig_exe_path", None)

    if consider_environ_variables:
        mingw_mode, zig_exe_path_env = _prepareEnvironment(mingw_mode=mingw_mode)
    else:
        zig_exe_path_env = None

    if zig_exe_path is None:
        zig_exe_path = zig_exe_path_env

    zig_mode = bool(zig_exe_path)

    wasi_sdk_path = getArgumentDefaulted("wasi_sdk_path", None)
    if wasi_sdk_path is not None:
        addToPATH(
            None,
            getNormalizedPathJoin(wasi_sdk_path, "bin"),
            prefix=True,
        )

    if isMacOS() and "auto-homebrew-clang" in experimental_flags:
        if target_arch == "arm64":
            _candidate = "/opt/homebrew/opt/llvm/bin"
        else:
            _candidate = "/usr/local/opt/llvm/bin"

        if os.path.isdir(_candidate):
            addToPATH(None, _candidate, prefix=True)

    from SCons.Script import Environment  # pylint: disable=I0021,import-error

    args = {}

    if msvc_version == "list":
        import SCons.Tool.MSCommon.vc  # pylint: disable=I0021,import-error

        return scons_logger.sysexit(
            "Installed MSVC versions are %s."
            % ",".join(repr(v) for v in SCons.Tool.MSCommon.vc.get_installed_vcs()),
        )

    # Skip SCons's registry/vcvarsall scan when cl.exe is already in PATH
    # (e.g. an active Visual Studio developer prompt).
    if (
        os.name == "nt"
        and not mingw_mode
        and not zig_mode
        and msvc_version is None
        and msvc_version != "latest"
        and (getExecutablePath("cl", env=None) is not None)
    ):
        args["MSVC_USE_SCRIPT"] = False

    if mingw_mode or zig_mode:
        tools = ["mingw"]

        # SCons still probes MSVC during Environment() setup unless disabled here.
        import SCons.Tool.MSCommon.vc  # pylint: disable=I0021,import-error
        import SCons.Tool.msvc  # pylint: disable=I0021,import-error

        SCons.Tool.MSCommon.vc.msvc_setup_env = lambda *args: None
        SCons.Tool.msvc.msvc_exists = SCons.Tool.MSCommon.msvc_exists = (
            SCons.Tool.MSCommon.vc.msvc_exists
        ) = lambda *args: False
    else:
        # Everything else should use the default tools, including MSVC and
        # the Cygwin tools used by MSYS2 POSIX Python.
        tools = ["default"]

    env = Environment(
        ENV=os.environ,
        tools=tools,
        # The shared libraries should not be named "lib...", because CPython
        # requires the filename "module_name.so/pyd" to load it, with no
        # prefix at all, spell-checker: ignore SHLIBPREFIX
        SHLIBPREFIX="",
        # Under windows, specify the target architecture is needed for Scons
        # to pick up MSVC.
        TARGET_ARCH=target_arch,
        MSVC_VERSION=msvc_version if msvc_version != "latest" else None,
        **args
    )

    env.source_dir = source_dir
    env.download_mode = download_mode
    env.allow_download_checksum_mismatch = getArgumentBool(
        "allow_download_checksum_mismatch", False
    )
    env.no_usable_compiler = False

    if zig_exe_path:
        env["CC"] = zig_exe_path
        env["CXX"] = zig_exe_path
        env["LINK"] = zig_exe_path
        env["CCVERSION"] = None

        # Escape backslashes for SCons string interpolation.
        safe_zig_path = zig_exe_path.replace("\\", "\\\\")

        # spell-checker: ignore CCCOM,CCCOMCOM,CCFLAGS,CFLAGS,CXXCOM,CXXFLAGS,LIBDIRFLAGS
        # spell-checker: ignore LIBFLAGS,LINKCOM,LINKFLAGS,SHCCCOM,SHCCFLAGS,SHCFLAGS
        # spell-checker: ignore SHCXXCOM,SHCXXFLAGS,SHLINKCOM,SHLINKFLAGS

        env["CCCOM"] = (
            '"%s" cc -o $TARGET -c $CFLAGS $CCFLAGS $_CCCOMCOM $SOURCES' % safe_zig_path
        )
        env["CXXCOM"] = (
            '"%s" c++ -o $TARGET -c $CXXFLAGS $CCFLAGS $_CCCOMCOM $SOURCES'
            % safe_zig_path
        )
        env["LINKCOM"] = (
            '"%s" cc -o $TARGET $LINKFLAGS $__RPATH $SOURCES $_LIBDIRFLAGS $_LIBFLAGS'
            % safe_zig_path
        )
        env["SHCCCOM"] = (
            '"%s" cc -o $TARGET -c $SHCFLAGS $SHCCFLAGS $_CCCOMCOM $SOURCES'
            % safe_zig_path
        )
        env["SHCXXCOM"] = (
            '"%s" c++ -o $TARGET -c $SHCXXFLAGS $SHCCFLAGS $_CCCOMCOM $SOURCES'
            % safe_zig_path
        )
        env["SHLINKCOM"] = (
            '"%s" cc -o $TARGET $SHLINKFLAGS $__RPATH $SOURCES $_LIBDIRFLAGS $_LIBFLAGS'
            % safe_zig_path
        )

        scons_details_logger.info("Overridden with Zig compiler: %r" % zig_exe_path)

    env.clangcl_x64_for_x86 = False
    env.clangcl_32bit_host = False

    if consider_environ_variables:
        scons_details_logger.info("Initial CC: %r" % env.get("CC"))
        scons_details_logger.info(
            "Initial CCVERSION: %r" % (env.get("CCVERSION"),),
        )

        if "CC" in os.environ:
            env["CC"] = os.environ["CC"]
            env["CCVERSION"] = None

            scons_details_logger.info("Overridden with environment CC: %r" % env["CC"])
        elif clangcl_mode:
            addClangClPathFromMSVC(env=env)
        elif clang_mode:
            env["CC"] = "clang"
            env["CCVERSION"] = None

    env.monolithpy = getArgumentBool("monolithpy", False)
    env.debian_python = getArgumentBool("debian_python", False)
    env.fedora_python = getArgumentBool("fedora_python", False)
    env.arch_python = getArgumentBool("arch_python", False)
    env.msys2_mingw_python = getArgumentBool("msys2_mingw_python", False)
    env.anaconda_python = getArgumentBool("anaconda_python", False)
    env.pyenv_python = getArgumentBool("pyenv_python", False)
    env.apple_python = getArgumentBool("apple_python", False)
    env.python_build_standalone = getArgumentBool("python_build_standalone", False)
    env.self_compiled_python_uninstalled = getArgumentBool(
        "self_compiled_python_uninstalled", False
    )

    # No need to pass it from the outside, this cannot use other
    # Pythons for scons.
    env.android_termux_python = isTermuxPython()

    env.binary_format = getArgumentRequired("binary_format")
    env.target_os = getArgumentRequired("target_os")
    env.rpath_using_platform = getArgumentBool("rpath_using_platform", False)

    env.static_libpython = getArgumentDefaulted("static_libpython", "")
    if env.static_libpython:
        assert os.path.exists(env.static_libpython), env.static_libpython

    env.python_version_str = getArgumentDefaulted("python_version", None)
    if env.python_version_str is not None:
        env.python_version = tuple(int(d) for d in env.python_version_str.split("."))
        env.python_version_full_str = getArgumentRequired("python_version_full_str")

        env.gil_mode = getArgumentBool("gil_mode")
        env.python_debug = getArgumentBool("python_debug", False)

        abiflags = getArgumentDefaulted("abiflags", "")

        if not env.gil_mode and "t" not in abiflags:
            abiflags = "t" + abiflags

        env.python_abi_version = env.python_version_str + abiflags
        env.python_prefix = getArgumentRequired("python_prefix")
        env.python_prefix_external = getExternalUsePath(env.python_prefix)
        env.python_include_path = getArgumentRequired("python_include_path")
        env.adapted_python_header_files_dir = getArgumentDefaulted(
            "adapted_python_header_files_dir", ""
        )
    else:
        env.python_version = None
        env.gil_mode = None
        env.python_debug = None
        env.python_abi_version = None
        env.python_prefix = None
        env.python_prefix_external = None
        env.python_include_path = None
        env.adapted_python_header_files_dir = ""

    env.compiled_module_count = getArgumentInt("compiled_module_count", 0)
    env.wasi_sdk_path = getArgumentDefaulted("wasi_sdk_path", None)
    env.target_arch = target_arch

    env.standalone_mode = getArgumentBool("standalone_mode", False)
    if env.standalone_mode:
        env.Append(CPPDEFINES=["_NUITKA_STANDALONE_MODE"])

    env.collect_resources = getArgumentBool("collect_resources", False)

    env.onefile_mode = getArgumentBool("onefile_mode", False)
    if env.onefile_mode:
        env.Append(CPPDEFINES=["_NUITKA_ONEFILE_MODE"])

    env.onefile_temp_mode = getArgumentBool("onefile_temp_mode", False)
    if env.onefile_temp_mode:
        env.Append(CPPDEFINES=["_NUITKA_ONEFILE_TEMP_BOOL"])

    env.requested_resource_mode = getArgumentDefaulted("resource_mode", None)

    env.module_mode = getArgumentBool("module_mode", False)
    if env.module_mode:
        env.Append(CPPDEFINES=["_NUITKA_MODULE_MODE"])

    env.dll_mode = getArgumentBool("dll_mode", False)
    if env.dll_mode:
        env.Append(CPPDEFINES=["_NUITKA_DLL_MODE"])

    env.python_flag_isolated = getArgumentBool("python_sysflag_isolated", False)
    if env.python_flag_isolated:
        env.Append(CPPDEFINES=["_NUITKA_FLAG_ISOLATED"])

    env.exe_mode = getArgumentBool("exe_mode", False)
    if env.exe_mode:
        env.Append(CPPDEFINES=["_NUITKA_EXE_MODE"])

    env.frame_locals_proxy = getArgumentBool("frame_locals_proxy", False)
    if env.frame_locals_proxy:
        env.Append(CPPDEFINES=["_NUITKA_FRAME_LOCALS_PROXY"])

    env.macos_bundle_mode = getArgumentBool("macos_bundle_mode", False)
    if env.macos_bundle_mode:
        env.Append(CPPDEFINES=["_NUITKA_MACOS_BUNDLE_MODE"])
        env.Append(LINKFLAGS=["-framework", "CoreFoundation"])

    env.onefile_dll_mode = env.onefile_mode and env.dll_mode
    if env.onefile_dll_mode:
        env.Append(CPPDEFINES=["_NUITKA_ONEFILE_DLL_MODE"])

    env.forced_stdout_path = getArgumentDefaulted("forced_stdout_path", None)
    env.forced_stderr_path = getArgumentDefaulted("forced_stderr_path", None)
    env.link_libraries = getArgumentList("link_libraries", "")
    env.link_module_libs = getArgumentList("link_module_libs", "")
    env.full_names = getArgumentBool("full_names", False)

    env.build_definitions = {}
    env.experimental_flags = experimental_flags

    return env


def decodeData(data):
    """Our own decode tries to workaround MSVC misbehavior."""
    if sys.__stdout__ is not None and sys.__stdout__.encoding:
        try:
            return data.decode(sys.__stdout__.encoding)
        except UnicodeDecodeError:
            pass

    import locale

    try:
        return data.decode(locale.getpreferredencoding())
    except UnicodeDecodeError:
        return data.decode("utf8", "backslashreplace")


def getExecutablePath(filename, env):
    """Find an executable in either normal 'PATH' or Scons-detected 'PATH'."""

    if os.path.exists(filename):
        return filename

    # Variable substitution from environment is needed, because this can contain
    # "$CC" which should be looked up too.
    while filename.startswith("$"):
        variable_name = filename[1:]

        filename = env[variable_name]

        if filename is None:
            return scons_logger.sysexit(
                """\
Error, scons environment variable '%s' is not set, this ought to never happen. Please report the bug."""
                % variable_name
            )

    if os.name == "nt" and not filename.lower().endswith(".exe"):
        filename += ".exe"

    if env is None:
        search_path = os.environ["PATH"]
    else:
        search_path = env._dict["ENV"]["PATH"]  # pylint: disable=protected-access

    path_elements = search_path.split(os.pathsep)

    for path_element in path_elements:
        path_element = path_element.strip('"')

        full = getNormalizedPathJoin(path_element, filename)

        if os.path.isfile(full):
            return full

    return None


def setEnvironmentVariable(env, key, value):
    # Otherwise subprocess will complain in Python2
    if str is bytes and type(value) is unicode:
        value = value.encode("utf8")

    if value is None:
        if key in os.environ:
            del os.environ[key]
    else:
        os.environ[key] = value

    if env is not None:
        # pylint: disable=protected-access
        if value is None:
            if key in env._dict["ENV"]:
                del env._dict["ENV"][key]
        else:
            env._dict["ENV"][key] = value


def addToPATH(env, dirname, prefix):
    # Otherwise subprocess will complain in Python2
    if str is bytes and type(dirname) is unicode:
        dirname = dirname.encode("utf8")

    path_value = os.environ["PATH"].split(os.pathsep)

    if prefix:
        path_value.insert(0, dirname)
    else:
        path_value.append(dirname)

    setEnvironmentVariable(env, "PATH", os.pathsep.join(path_value))


def linkSystemLibrary(env, library_name):
    """Prefer static archives for executables to keep onefile bootstraps self-contained.

    System archives may contain code that is not position-independent and
    cannot be linked into a shared object.
    """
    if env.exe_target and env.get("LIBLITERALPREFIX") == ":":
        env.Append(LIBS=[":lib%s.a" % library_name])
    else:
        env.Append(LIBS=[library_name])


def writeSconsReport(env, target):
    with openTextFile(
        _getSconsReportFilename(env.source_dir), "w", encoding="utf8"
    ) as report_file:
        # pylint: disable=protected-access
        for key, value in sorted(env._dict.items()):
            if type(value) is list and all(isinstance(v, basestring) for v in value):
                value = repr(value)

            if not isinstance(value, basestring):
                continue

            if key.startswith(("_", "CONFIGURE")):
                continue

            # Ignore problematic and useless values
            # spell-checker: ignore DSUFFIXES,IDLSUFFIXES,MSVSSCONS
            if key in ("MSVSSCONS", "BUILD_DIR", "IDLSUFFIXES", "DSUFFIXES"):
                continue

            # TODO: For these kinds of prints, maybe have our own method of doing them
            # rather than print, or maybe just json or something similar.
            print(key + "=" + value, file=report_file)

        print("gcc_mode=%s" % env.gcc_mode, file=report_file)
        print("clang_mode=%s" % env.clang_mode, file=report_file)
        print("msvc_mode=%s" % env.msvc_mode, file=report_file)
        print("mingw_mode=%s" % env.mingw_mode, file=report_file)
        print("zig_mode=%s" % env.zig_mode, file=report_file)
        print("clangcl_mode=%s" % env.clangcl_mode, file=report_file)
        print("the_cc_name=%s" % env.the_cc_name, file=report_file)
        print("the_compiler=%s" % env.the_compiler, file=report_file)

        print("cpp_flags=%s" % (env.cpp_flags or ""), file=report_file)
        print("c_flags=%s" % (env.c_flags or ""), file=report_file)
        print("cc_flags=%s" % (env.cc_flags or ""), file=report_file)
        print("cxx_flags=%s" % (env.cxx_flags or ""), file=report_file)
        print("ld_flags=%s" % (env.ld_flags or ""), file=report_file)

        print("PATH=%s" % os.environ["PATH"], file=report_file)
        print("TARGET=%s" % getNormalizedPath(target[0].abspath), file=report_file)

        print("resource_mode=%s" % env.resource_mode, file=report_file)
        print("blob_count=%s" % env.blob_count, file=report_file)
        print("total_blob_size=%s" % env.total_blob_size, file=report_file)
        print("reproducible=%s" % env.reproducible_mode, file=report_file)


_checked_msvc_language_pack = False


def reportSconsUnexpectedOutput(env, cmdline, stdout, stderr):
    # pylint: disable=global-statement
    global _checked_msvc_language_pack

    if not _checked_msvc_language_pack and env.msvc_mode and (stderr or stdout):
        _checked_msvc_language_pack = True

        cl_path = getExecutablePath(env.the_compiler, env=env)
        eng_dir = getFilenameNextTo(path=cl_path, filename="1033")

        if not os.path.exists(eng_dir):
            scons_logger.warning("""\
Support language of Nuitka is English. Please install the English \
language pack for Visual Studio in the installer. There is a \
section for that.""")

    if (
        env.warn_error_mode
        and stderr is not None
        and (
            # gcc does this: "all warnings being treated as errors"
            "all warnings being treated as errors" in stderr
            or
            # clang does this, spell-checker: ignore Werror
            "[-Werror," in stderr
            or
            # macOS clang does this: "warnings generated"
            "warnings generated" in stderr
        )
    ):
        return scons_logger.sysexit(
            "Error, C warnings occurred with '--debug' or '--debug-c-warnings', use '--no-debug-c-warnings' or fix them."
        )

    if (
        env.target_os == "Linux"
        and stderr is not None
        and ("cannot find -lz:" in stderr or "cannot find -l:libz.a:" in stderr)
    ):
        return scons_logger.sysexit("""\
The linker could not find zlib. Install the zlib development package \
for the target system (e.g. 'zlib1g-dev' on Debian or Ubuntu).""")

    with withFileLock("writing scons error report"):
        file_handle, pickler = openPickleFile(
            _getSconsErrorReportFilename(env.source_dir), "ab", protocol=2
        )
        pickler.dump((cmdline, stdout, stderr))
        file_handle.close()


_scons_reports = {}
_scons_error_reports = {}
_scons_resource_usage_reports = {}


def flushSconsReports():
    _scons_reports.clear()
    _scons_error_reports.clear()
    _scons_resource_usage_reports.clear()


def _getSconsReportFilename(source_dir):
    return getNormalizedPathJoin(source_dir, "scons-report.txt")


def _getSconsErrorReportFilename(source_dir):
    return getNormalizedPathJoin(source_dir, "scons-error-report.pickle")


def readSconsReport(source_dir):
    if source_dir not in _scons_reports:
        scons_report = OrderedDict()

        for line in getFileContentByLine(
            _getSconsReportFilename(source_dir), encoding="utf8"
        ):
            if "=" not in line:
                continue

            key, value = line.strip().split("=", 1)

            scons_report[key] = value

        _scons_reports[source_dir] = scons_report

    return _scons_reports[source_dir]


def getSconsReportValue(source_dir, key, default=Ellipsis):
    """Get a value from the SCons report.

    Notes:
        'default' is only used if the report file does not exist, e.g. due to
        an error in compilation. If the report exists without 'key', 'None' is
        returned.
    """
    try:
        return readSconsReport(source_dir).get(key)
    except FileNotFoundError:
        if default is not Ellipsis:
            return default

        raise


def getSconsReportValueBool(source_dir, key, default=Ellipsis):
    value = getSconsReportValue(source_dir, key, default=default)

    if value is None:
        return None

    if value in ("True", "False"):
        return value == "True"

    assert False, (key, value)


def getSconsCompilerUsed(source_dir):
    for key, compiler_used in (
        ("zig_mode", "zig"),
        ("clangcl_mode", "ClangCL"),
        ("mingw_mode", "MinGW64"),
        ("msvc_mode", "MSVC"),
        ("clang_mode", "Clang"),
        ("gcc_mode", "gcc"),
    ):
        if getSconsReportValueBool(source_dir, key, default=None):
            return compiler_used

    return "Unknown"


def readSconsErrorReport(source_dir):
    if source_dir not in _scons_error_reports:
        scons_error_report = OrderedDict()

        scons_error_report_filename = _getSconsErrorReportFilename(source_dir)
        if os.path.exists(scons_error_report_filename):
            file_handle = openTextFile(scons_error_report_filename, "rb")
            try:
                while True:
                    try:
                        cmd, stdout, stderr = pickle.load(file_handle)
                    except EOFError:
                        break

                    if type(cmd) in (tuple, list):
                        cmd = " ".join(cmd)

                    if cmd not in scons_error_report:
                        scons_error_report[cmd] = ["", ""]

                    if type(stdout) in (tuple, list):
                        stdout = "\n".join(stdout)

                    if type(stderr) in (tuple, list):
                        stderr = "\n".join(stderr)

                    if stdout:
                        stdout = stdout.replace("\n\r", "\n")
                        scons_error_report[cmd][0] += stdout
                    if stderr:
                        stderr = stderr.replace("\n\r", "\n")
                        scons_error_report[cmd][1] += stderr

            finally:
                file_handle.close()

        _scons_error_reports[source_dir] = scons_error_report

    return _scons_error_reports[source_dir]


def writeSconsResourceUsageReport(source_dir, source_filename, rusage):
    json_filename = getNormalizedPathJoin(
        source_dir, os.path.splitext(source_filename)[0] + ".resource-usage.json"
    )

    rusage_dict = rusage.asDict()
    normalized_rusage = {"cpu": {}, "memory": {}, "system-events": {}}

    # spell-checker: ignore inblock,majflt,maxrss,minflt,nivcsw,nvcsw,oublock
    mapping = {
        "ru_utime": ("cpu", "user-cpu-time"),
        "ru_stime": ("cpu", "system-cpu-time"),
        "ru_maxrss": ("memory", "memory-max-rss-kb"),
        "ru_majflt": ("system-events", "page-faults-major"),
        "ru_minflt": ("system-events", "page-faults-minor"),
        "ru_nvcsw": ("system-events", "context-switches-voluntary"),
        "ru_nivcsw": ("system-events", "context-switches-involuntary"),
        "ru_oublock": ("system-events", "disk-output-blocks"),
        "ru_inblock": ("system-events", "disk-input-blocks"),
    }

    for old_key, (group, new_key) in mapping.items():
        if old_key in rusage_dict:
            val = rusage_dict[old_key]

            if old_key == "ru_maxrss" and sys.platform == "darwin":
                val = val // 1024

            normalized_rusage[group][new_key] = val

    writeJsonToFilename(
        filename=json_filename,
        contents={
            "source_filename": source_filename,
            "rusage": normalized_rusage,
        },
    )


def readSconsResourceUsageReports(source_dir):
    if source_dir not in _scons_resource_usage_reports:
        results = {}

        if os.path.isdir(source_dir):
            for filename, _filename_only in listDir(source_dir):
                if filename.endswith(".resource-usage.json"):
                    data = loadJsonFromFilename(filename)
                    source_filename = data["source_filename"]
                    if source_filename.startswith(
                        "module."
                    ) and source_filename.endswith(".c"):
                        # TODO: Could resolve this more reliable by checking mapping to
                        # actually picked source file names in "pickSourceFilenames"
                        module_name = source_filename[7:-2]

                        results[module_name] = data["rusage"]
                    elif source_filename == "@linker":
                        results["@linker"] = data["rusage"]

        _scons_resource_usage_reports[source_dir] = results

    return _scons_resource_usage_reports[source_dir]


_scons_object_sizes = {}


def readSconsObjectSizes(source_dir, module_filenames, module_mode):
    if source_dir not in _scons_object_sizes:
        results = {}

        # spell-checker: ignore OBJSUFFIX,SHOBJSUFFIX
        if module_mode:
            target_suffix = getSconsReportValue(source_dir, "SHOBJSUFFIX")
        else:
            target_suffix = getSconsReportValue(source_dir, "OBJSUFFIX")

        if not target_suffix:
            _scons_object_sizes[source_dir] = {}
            return _scons_object_sizes[source_dir]

        for module, c_filename in module_filenames.items():
            assert c_filename.endswith(".c"), c_filename

            obj_filename = changeFilenameExtension(c_filename, target_suffix)
            try:
                results[module.getFullName()] = getFileSize(obj_filename)
            except FileNotFoundError:
                pass

        _scons_object_sizes[source_dir] = results

    return _scons_object_sizes[source_dir]


def getSconsObjectSizes(source_dir):
    return _scons_object_sizes.get(source_dir, {})


def _isX64WindowsHost():
    return (
        os.getenv("PROCESSOR_ARCHITECTURE") == "AMD64"
        or os.getenv("PROCESSOR_ARCHITEW6432") == "AMD64"
    )


def _getVisualStudioClangDirectory(clang_root_dir, compiler_arch):
    if compiler_arch == "pei-x86-64":
        return getNormalizedPathJoin(clang_root_dir, "x64", "bin")
    elif compiler_arch == "pei-arm64":
        return getNormalizedPathJoin(clang_root_dir, "ARM64", "bin")
    else:
        return getNormalizedPathJoin(clang_root_dir, "bin")


_visual_studio_installer_data = None


def _getVisualStudioInstallerComponentTitles():
    global _visual_studio_installer_data  # Singleton, pylint: disable=global-statement

    if _visual_studio_installer_data is None:
        vs_instances_dir = r"C:\ProgramData\Microsoft\VisualStudio\Packages\_Instances"
        component_titles = {}

        if os.path.isdir(vs_instances_dir):
            for instance_dir, _instance_name in listDir(vs_instances_dir):
                components_filename = getNormalizedPathJoin(
                    instance_dir, "components.json"
                )

                if not os.path.exists(components_filename):
                    continue

                try:
                    components_data = loadJsonFromFilename(components_filename)
                except OSError:  # Broken installer state is not fatal here.
                    continue

                if components_data is None:
                    continue

                for package_data in components_data.get("packages", ()):
                    package_id = package_data.get("id")

                    if package_id in component_titles:
                        continue

                    package_title = None

                    for localized_resource in package_data.get(
                        "localizedResources", ()
                    ):
                        if package_title is None:
                            package_title = localized_resource.get("title")

                        if localized_resource.get("language", "").lower() == "en-us":
                            package_title = localized_resource.get("title")
                            break

                    if package_title is not None:
                        component_titles[package_id] = package_title

        _visual_studio_installer_data = component_titles

    return _visual_studio_installer_data


def _getVisualStudioInstallerComponentTitle(package_id):
    return _getVisualStudioInstallerComponentTitles().get(package_id)


def _getVisualStudioClangMissingComponentName(compiler_arch):
    if compiler_arch == "pei-arm64":
        return "C++ Clang-cl for v143 build tools (ARM64)"

    component_name = _getVisualStudioInstallerComponentTitle(
        "Microsoft.VisualStudio.Component.VC.Llvm.Clang"
    )

    if component_name is None:
        component_name = _getVisualStudioInstallerComponentTitle(
            "Microsoft.VisualStudio.ComponentGroup.NativeDesktop.Llvm.Clang"
        )

    if component_name is None:
        component_name = "C++ Clang Compiler for Windows"

    return component_name


def _getVisualStudioClangMissingComponentId(compiler_arch):
    if compiler_arch == "pei-arm64":
        return "Microsoft.VisualStudio.Component.VC.Llvm.Clang"

    return "Microsoft.VisualStudio.Component.VC.Llvm.Clang"


def _getVisualStudioInstallationPathFromCLExe(cl_exe):
    vc_path = searchPrefixPath(cl_exe, "VC")

    if vc_path is None:
        return None

    return os.path.dirname(vc_path)


def _getVisualStudioClangInstallCommand(cl_exe, compiler_arch):
    installation_path = _getVisualStudioInstallationPathFromCLExe(cl_exe)
    component_id = _getVisualStudioClangMissingComponentId(compiler_arch)
    setup_exe = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\setup.exe"

    if installation_path is None or not os.path.exists(setup_exe):
        return None

    # spell-checker: ignore norestart
    return '"%s" modify --installPath "%s" --add "%s" --passive --norestart' % (
        setup_exe,
        installation_path,
        component_id,
    )


def _getVisualStudioClangMissingError(clang_dir, compiler_arch, cl_exe):
    component_name = _getVisualStudioClangMissingComponentName(compiler_arch)
    install_command = _getVisualStudioClangInstallCommand(
        cl_exe=cl_exe, compiler_arch=compiler_arch
    )

    if install_command is None:
        return """\
Visual Studio has no Clang component found at '%s'. \
Install '%s' in the Visual Studio Installer.""" % (
            clang_dir,
            component_name,
        )

    return """\
Visual Studio has no Clang component found at '%s'. \
Install '%s' in the Visual Studio Installer.

From an elevated shell (administrator), run:
%s""" % (
        clang_dir,
        component_name,
        install_command,
    )


def addClangClPathFromMSVC(env):
    cl_exe = getExecutablePath("cl", env=env)

    if cl_exe is None:
        return scons_logger.sysexit(
            "Error, Visual Studio required for using ClangCL on Windows.", env=env
        )

    compiler_arch = getCompilerArch(
        mingw_mode=False, msvc_mode=True, the_cc_name="cl.exe", compiler_path=cl_exe
    )

    clang_root_dir = getNormalizedPathJoin(
        cl_exe[: cl_exe.lower().rfind("msvc")], "Llvm"
    )
    clang_dir = _getVisualStudioClangDirectory(
        clang_root_dir=clang_root_dir, compiler_arch=compiler_arch
    )

    if compiler_arch == "pei-i386":
        # Visual Studio's 32-bit Llvm\bin\lld-link.exe is non-LAA (2 GB VA limit)
        # and runs out of memory during parallel ThinLTO; prefer the 64-bit host
        # toolchain with '-m32' on 64-bit Windows, mirroring MSVC's Hostx64\x86.
        x64_clang_dir = _getVisualStudioClangDirectory(
            clang_root_dir=clang_root_dir, compiler_arch="pei-x86-64"
        )
        if (
            _isX64WindowsHost()
            and os.path.exists(getNormalizedPathJoin(x64_clang_dir, "clang-cl.exe"))
            and os.path.exists(getNormalizedPathJoin(x64_clang_dir, "lld-link.exe"))
        ):
            clang_dir = x64_clang_dir
            env.clangcl_x64_for_x86 = True
            env.Append(CCFLAGS=["-m32"])
        else:
            env.clangcl_32bit_host = True

    if not os.path.exists(clang_dir):
        return scons_logger.sysexit(
            _getVisualStudioClangMissingError(
                clang_dir=clang_dir, compiler_arch=compiler_arch, cl_exe=cl_exe
            ),
            env=env,
        )

    scons_details_logger.info(
        "Adding Visual Studio directory '%s' for Clang to PATH." % clang_dir
    )

    addToPATH(env, clang_dir, prefix=True)

    clangcl_path = getExecutablePath("clang-cl", env=env)

    if clangcl_path is None:
        return scons_logger.sysexit(
            _getVisualStudioClangMissingError(
                clang_dir=clang_dir, compiler_arch=compiler_arch, cl_exe=cl_exe
            ),
            env=env,
        )

    env["CC"] = "clang-cl"
    env["LINK"] = "lld-link"

    # Version information is outdated now, spell-checker: ignore ccversion
    env["CCVERSION"] = None


def isGccName(cc_name):
    cc_name = os.path.normcase(os.path.basename(cc_name))

    return (
        "gcc" in cc_name
        or "g++" in cc_name
        or "gnu-cc" in cc_name
        or "gnu-gcc" in cc_name
    )


def isClangName(cc_name):
    cc_name = os.path.normcase(os.path.basename(cc_name))

    return ("clang" in cc_name and "-cl" not in cc_name) or isZigName(cc_name)


def isZigName(cc_name):
    cc_name = os.path.normcase(os.path.basename(cc_name))

    return "zig" in cc_name


def makeCLiteral(value):
    value = value.replace("\\", r"\\")
    value = value.replace('"', r"\"")

    return '"' + value + '"'


def createDefinitionsFile(source_dir, filename, definitions):
    for env_name in os.getenv("_NUITKA_BUILD_DEFINITIONS_CATALOG", "").split(","):
        if env_name:
            definitions[env_name] = os.environ[env_name]

    build_definitions_filename = getNormalizedPathJoin(source_dir, filename)

    with openTextFile(build_definitions_filename, "w", encoding="utf8") as f:
        for key, value in sorted(definitions.items()):
            if type(value) is int or key.endswith(("_BOOL", "_INT")):
                if type(value) is bool:
                    value = int(value)
                f.write("#define %s %s\n" % (key, value))
            elif key.endswith("_WIDE_STRING") or (
                key.endswith("_FILENAME") and isWin32Windows()
            ):
                assert type(value) in (str, unicode), value
                f.write("#define %s L%s\n" % (key, makeCLiteral(value)))
            else:
                assert type(value) in (str, unicode), value
                f.write("#define %s %s\n" % (key, makeCLiteral(value)))


def getMsvcVersionString(env):
    import SCons.Tool.MSCommon.vc  # pylint: disable=I0021,import-error

    return SCons.Tool.MSCommon.vc.get_default_version(env)


def getMsvcVersion(env):
    value = getMsvcVersionString(env)

    # TODO: Workaround for prompt being used.
    if value is None:
        value = os.getenv("VCToolsVersion", "14.3").rsplit(".", 1)[0]

    value = value.replace("exp", "")
    return tuple(int(d) for d in value.split("."))


def _getBinaryArch(binary, mingw_mode):
    if isLinux() or mingw_mode:
        assert os.path.exists(binary), binary

        # Binutils binary name, spell-checker: ignore binutils,objdump
        command = ["objdump", "-f", binary]

        try:
            process_result = executeProcess(command)
        except OSError:
            command[0] = "llvm-objdump"

            try:
                process_result = executeProcess(command)
            except OSError:
                return None

        if process_result.exit_code != 0:
            return None

        data = process_result.stdout
        if str is not bytes:
            data = decodeData(data)

        found = None

        for line in data.splitlines():
            if " file format " in line:
                found = line.split(" file format ")[-1]
            if "\tfile format " in line:
                found = line.split("\tfile format ")[-1]

        if os.name == "nt" and found == "coff-x86-64":
            found = "pei-x86-64"

        return found
    else:
        # TODO: Missing for FreeBSD, other Linux
        return None


_linker_arch_determined = False
_linker_arch = None


def getLinkerArch(target_arch, mingw_mode):
    # Singleton, pylint: disable=global-statement
    global _linker_arch_determined, _linker_arch

    if not _linker_arch_determined:
        if os.name == "nt":
            if target_arch == "x86_64":
                _linker_arch = "pei-x86-64"
            elif target_arch == "arm64":
                _linker_arch = "pei-arm64"
            else:
                _linker_arch = "pei-i386"
        else:
            _linker_arch = _getBinaryArch(
                binary=os.environ["NUITKA_PYTHON_EXE_PATH"], mingw_mode=mingw_mode
            )

        _linker_arch_determined = True

    return _linker_arch


_compiler_arch = {}


def getCompilerArch(mingw_mode, msvc_mode, the_cc_name, compiler_path):
    assert not mingw_mode or not msvc_mode

    if compiler_path not in _compiler_arch:
        if mingw_mode:
            _compiler_arch[compiler_path] = _getBinaryArch(
                binary=compiler_path, mingw_mode=mingw_mode
            )
        elif msvc_mode:
            cmdline = [compiler_path]

            if "-cl" in the_cc_name:
                cmdline.append("--version")

            # The cl.exe without further args will give error
            process_result = executeProcess(
                command=cmdline,
            )

            # The MSVC will output on error, while clang outputs in stdout and they
            # use different names for arches.
            if b"x64" in process_result.stderr or b"x86_64" in process_result.stdout:
                _compiler_arch[compiler_path] = "pei-x86-64"
            elif b"x86" in process_result.stderr or b"i686" in process_result.stdout:
                _compiler_arch[compiler_path] = "pei-i386"
            elif b"ARM64" in process_result.stderr:
                # TODO: The ARM64 output for Clang is not known yet.
                _compiler_arch[compiler_path] = "pei-arm64"
            else:
                assert False, (process_result.stdout, process_result.stderr)
        else:
            assert False, compiler_path

    return _compiler_arch[compiler_path]


def decideArchMismatch(target_arch, the_cc_name, compiler_path):
    mingw_mode = isGccName(the_cc_name) or isClangName(the_cc_name)
    msvc_mode = not mingw_mode

    linker_arch = getLinkerArch(target_arch=target_arch, mingw_mode=mingw_mode)
    compiler_arch = getCompilerArch(
        mingw_mode=mingw_mode,
        msvc_mode=msvc_mode,
        the_cc_name=the_cc_name,
        compiler_path=compiler_path,
    )

    return linker_arch != compiler_arch, linker_arch, compiler_arch


def raiseNoCompilerFoundErrorExit():
    if os.name == "nt":
        return scons_logger.sysexit("""\
Error, cannot locate suitable C compiler. You have the following options:

a) If a suitable Visual Studio version is installed (check above trace
   outputs for rejection messages), it will be located automatically via
   registry. But not if you activate the wrong prompt, so don't do that
   unless you know what you are doing.

b) Using "--mingw64" forces Nuitka download MinGW64 for you, but only for
   Python version 3.12 and below, newer versions cannot use it. Note: MinGW64
   is the project name, it does *not* mean 64 bits, just a gcc with better
   Windows compatibility, it is available for 32 and 64 bits. Cygwin based
   gcc e.g. do not work.

c) Using "--zig" forces Nuitka download and use Zig for C compilation, but
   this only works with 64 bit Python versions.
""")
    else:
        return scons_logger.sysexit("Error, cannot locate suitable C compiler.")


_windows_reserved_stems = (
    "con",
    "prn",
    "aux",
    "nul",
    "com1",
    "com2",
    "com3",
    "com4",
    "com5",
    "com6",
    "com7",
    "com8",
    "com9",
    "lpt1",
    "lpt2",
    "lpt3",
    "lpt4",
    "lpt5",
    "lpt6",
    "lpt7",
    "lpt8",
    "lpt9",
    "import",
)


def _getSafeTempTargetFilename(result_exe):
    result_extension = getFilenameExtension(result_exe)

    if result_extension:
        result_stem = os.path.basename(result_exe).split(".", 1)[0]

        if (
            result_stem
            and not result_stem.startswith("__")
            and len(result_stem) + len(result_extension) <= 28
            and result_stem.lower() not in _windows_reserved_stems
            and re.match(r"^[A-Za-z0-9_][A-Za-z0-9_-]*$", result_stem) is not None
        ):
            return result_stem + result_extension

    return "_nuitka_temp" + result_extension


def makeResultPathFileSystemEncodable(env, result_exe):
    """Create a target path usable for the C compiler.

    Notes:
        The target is placed inside the build directory, because SCons turns
        target paths outside of its top level directory into absolute paths,
        and those can contain characters that the C compiler cannot handle,
        e.g. for Unicode output directories, at least once the command line
        spills into a response file. Using the ASCII target stem when safe
        keeps PE export-directory DLL names and PDB references aligned with
        the final binary name instead of embedding '_nuitka_temp'. The actual
        result is renamed into its proper place after the build by 'runScons',
        see there.

    Args:
        env: SCons environment, must have 'source_dir' set.
        result_exe: Intended result path, used for the filename stem and suffix.

    Returns:
        Path of the target inside the build directory.
    """

    result_exe = getNormalizedPathJoin(
        env.source_dir, _getSafeTempTargetFilename(result_exe)
    )

    deleteFile(result_exe, must_exist=False)

    return result_exe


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
