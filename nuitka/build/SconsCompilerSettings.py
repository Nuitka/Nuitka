#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""This contains the tuning of the compilers towards defined goals."""

import os
import re

from SCons.Script import (  # type: ignore # pylint: disable=I0021,import-error
    ARGUMENTS,
    Environment,
    GetOption,
)

from nuitka.PythonVersions import python_version
from nuitka.Tracing import scons_details_logger, scons_logger
from nuitka.utils.Download import (
    DOWNLOAD_MODE_ASK,
    DOWNLOAD_MODE_NO,
    getCachedDownloadedMinGW64,
)
from nuitka.utils.Execution import check_call, executeProcess
from nuitka.utils.FileOperations import (
    appendFileToFile,
    copyFile,
    doesFileStartWithBytes,
    getFileContentsHash,
    getFilenameNextTo,
    getFilenameRealPath,
    getFileSize,
    getNormalizedAbsolutePath,
    getNormalizedPath,
    getNormalizedPathJoin,
    getPathWithForwardSlashes,
    getReportPath,
    getWindowsLongPathName,
    listDir,
    makePath,
    openTextFile,
    putBinaryFileContents,
    putTextFileContents,
    relpath,
)
from nuitka.utils.InlineCopies import getInlineCopyFolderIfExists
from nuitka.utils.PrivatePipSpace import getZigBinaryPath
from nuitka.utils.Utils import (
    getArchCommandPrefix,
    isAIX,
    isAlpineLinux,
    isFedoraBasedLinux,
    isLinux,
    isMacOS,
    isWin32Windows,
)

from .AIXObjGenerator import generateAIXXcoffObject
from .DataComposerInterface import getConstantBlobSymbolName
from .SconsCaching import enableCcache, enableClcache, enableZigCache
from .SconsControl import setupScons
from .SconsHacks import getEnhancedToolDetect, myDetectVersion
from .SconsProgress import enableSconsProgressBar
from .SconsUtils import (
    addToPATH,
    createEnvironment,
    decideArchMismatch,
    decodeData,
    enableFlagSettings,
    getArgumentBool,
    getArgumentDefaulted,
    getArgumentInt,
    getArgumentList,
    getArgumentRequired,
    getExecutablePath,
    getLinkerArch,
    getMsvcVersion,
    getMsvcVersionString,
    getQuotedCompilerPath,
    initScons,
    isClangName,
    isGccName,
    isZigName,
    linkSystemLibrary,
    raiseNoCompilerFoundErrorExit,
    setEnvironmentVariable,
    splitCompilerCommand,
)
from .WindowsObjGenerator import generateWindowsCoffObject

# spell-checker: ignore -Wunused,-defsym,-feliminate,-flto,-fpartial-inlining,-fprofile
# spell-checker: ignore -freorder-functions,-ftrack,-fvisibility,-fwrapv,-municode,CCFLAGS
# spell-checker: ignore CCVERSION,CETCOMPAT,CGTHREADS,CPPDEFINES,CPPPATH,CXXFLAGS
# spell-checker: ignore CXXVERSION,DEPENDENTLOADFLAG,EMITTOOLVERSIONINFO,GENPROFILE
# spell-checker: ignore LIBPATH,LINKFLAGS,LLDLTO,LTCG,NOCOFFGRPINFO,NOICF,NOVCFEATURE
# spell-checker: ignore PDBALTPATH,USEPROFILE,bexpall,blibpath,dynamicbase,implib
# spell-checker: ignore noexecstack,nxcompat,tsaware


def _detectWindowsSDK(env):
    if hasattr(env, "windows_sdk_version"):
        return env.windows_sdk_version

    if "WindowsSDKVersion" not in env:
        if "WindowsSDKVersion" in os.environ:
            windows_sdk_version = os.environ["WindowsSDKVersion"].rstrip("\\")
        else:
            windows_sdk_version = None
    else:
        windows_sdk_version = env["WindowsSDKVersion"]

    if windows_sdk_version:
        scons_details_logger.info("Using Windows SDK '%s'." % windows_sdk_version)

        env.windows_sdk_version = tuple(int(x) for x in windows_sdk_version.split("."))
    else:
        scons_logger.warning("""\
Windows SDK must be installed in Visual Studio for it to \
be usable with Nuitka. Use the Visual Studio installer for \
adding it.""")

        env.windows_sdk_version = None

    return env.windows_sdk_version


_windows_sdk_c11_mode_min_version = (10, 0, 19041, 0)


def _enableC11Settings(env):
    """Configure C11 compiler flags and set 'env.c11_mode'."""

    # ruff: disable[SIM114]
    if "force-c11-mode" in env.experimental_flags:
        c11_mode = True
    elif "force-cpp-mode" in env.experimental_flags:
        c11_mode = False
    elif env.clangcl_mode:
        c11_mode = True
    elif (
        env.msvc_mode
        and env.windows_sdk_version >= _windows_sdk_c11_mode_min_version
        and getMsvcVersion(env) >= (14, 3)
    ):
        c11_mode = True
    elif env.clang_mode or env.zig_mode:
        c11_mode = True
    elif env.gcc_mode and env.gcc_version >= (5,):
        c11_mode = True
    else:
        c11_mode = False
    # ruff: enable[SIM114]

    if c11_mode:
        if env.gcc_mode or env.zig_mode:
            env.Append(CFLAGS=["-std=c11"])
        elif env.msvc_mode:
            env.Append(CFLAGS=["/std:c11"])

    if env.msvc_mode and c11_mode:
        # Windows SDK headers emit C5105 and C4391 under '/std:c11'.
        env.Append(CCFLAGS=["/wd5105", "/wd4391"])

    if not c11_mode:
        env.Append(CPPDEFINES=["_NUITKA_NON_C11_MODE"])

    scons_details_logger.info("Using C11 mode: %s" % c11_mode)

    env.c11_mode = c11_mode


def _detectLinuxClangDefaultLtoLinker(env):
    """Detect whether Clang's default linker has 'LLVMgold.so' or a compatible 'ld.lld'."""
    command = splitCompilerCommand(env.subst(env["CC"]))
    if not command:
        return None

    compiler_path = getExecutablePath(command[0], env=env)
    if compiler_path is None:
        return None

    # Clang's '-###' dry-run prints the exact linker and '-plugin .../LLVMgold.so'
    # path it will invoke without running compilation or linking.
    process_result = executeProcess(
        (compiler_path,)
        + tuple(command[1:])
        + (
            "-###",
            "-flto=thin",
            "-x",
            "c",
            os.devnull,
            "-o",
            os.devnull,
        )
    )
    if process_result.exit_code != 0:
        return None

    stderr = process_result.stderr
    if str is not bytes and type(stderr) is bytes:
        stderr = decodeData(stderr)

    # spell-checker: ignore LLVMgold
    plugin_match = re.search(r'"-plugin"\s+"([^"]+)"', stderr)
    if plugin_match is not None and os.path.isfile(plugin_match.group(1)):
        return "LLVMgold"

    lld_match = re.search(r'^\s*"([^"]*[/\\]ld\.lld[^"]*)"', stderr, re.MULTILINE)
    if lld_match is not None and os.path.isfile(lld_match.group(1)):
        lld_version = myDetectVersion(env, lld_match.group(1))
        if lld_version is not None and lld_version[0] >= env.clang_version[0]:
            return "lld"

    return None


def _detectLinuxClangLtoLinker(env):
    """Return '(linker_kind, ld_path)' for Linux Clang ThinLTO, or '(None, None)'."""
    clang_major = env.clang_version[0]

    versioned_lld_name = "lld-%d" % clang_major
    versioned_lld_path = getExecutablePath("ld.%s" % versioned_lld_name, env=env)
    if versioned_lld_path is not None:
        return versioned_lld_name, versioned_lld_path

    # LLVM bitcode is backward-compatible across versions but not forward-compatible,
    # so only accept an unversioned 'ld.lld' at least as new as the Clang major version.
    lld_path = getExecutablePath("ld.lld", env=env)
    if lld_path is not None:
        lld_version = myDetectVersion(env, lld_path)
        if lld_version is not None and lld_version[0] >= clang_major:
            return "lld", lld_path

    default_linker = _detectLinuxClangDefaultLtoLinker(env)
    return default_linker, None


def _enableLtoSettings(
    env,
    lto_mode,
    pgo_mode,
):
    # pylint: disable=too-many-branches,too-many-statements

    orig_lto_mode = lto_mode
    is_linux_clang = env.target_os == "Linux" and env.clang_mode and not env.zig_mode
    if is_linux_clang and lto_mode != "no" and env.clang_version >= (12,):
        linux_clang_lto_linker, linux_clang_ld_path = _detectLinuxClangLtoLinker(env)
    else:
        linux_clang_lto_linker = None
        linux_clang_ld_path = None

    if lto_mode == "no":
        lto_mode = False
        reason = "disabled"
    elif lto_mode == "yes":
        lto_mode = True
        reason = "enabled"
    elif env.target_os == "WASI" and env.clang_mode:
        lto_mode = True
        reason = "known to be supported (WASI clang)"
    elif is_linux_clang:
        if env.clang_version < (12,):
            lto_mode = False
            reason = "clang version too old for auto ThinLTO"
        elif linux_clang_lto_linker is None:
            lto_mode = False
            reason = "no lld or LLVMgold plugin found for Linux clang"
        else:
            lto_mode = True
            reason = "known to be supported (Linux clang ThinLTO via %s)" % (
                linux_clang_lto_linker
            )
    elif env.msvc_mode and getMsvcVersion(env) >= (14,):
        if env.clangcl_32bit_host:
            lto_mode = False
            reason = "32-bit lld-link has a 2 GB address space limit"
        else:
            lto_mode = True
            reason = "known to be supported"
    elif env.monolithpy:
        lto_mode = True
        reason = "known to be supported (MonolithPy)"
    elif env.python_build_standalone:
        lto_mode = True
        reason = "known to be supported (Python Build Standalone)"
    elif env.fedora_python:
        lto_mode = True
        reason = "known to be supported (Fedora Python)"
    elif env.arch_python:
        lto_mode = True
        reason = "known to be supported (Arch Python)"
    elif (
        env.debian_python
        and (env.gcc_mode or env.zig_mode)
        and not env.clang_mode
        and env.gcc_version >= (6,)
    ):
        lto_mode = True
        reason = "known to be supported (Debian)"
    elif env.gcc_mode and "gnu-cc" in env.the_cc_name and env.anaconda_python:
        lto_mode = False
        reason = "known to be not supported (CondaCC)"
    elif (
        env.target_os == "Darwin" and (env.gcc_mode or env.zig_mode) and env.clang_mode
    ):
        if env.zig_mode:
            lto_mode = False
            reason = "known to be not supported (zig on macOS)"
        elif env.debugger_mode:
            lto_mode = False
            reason = "must be disabled to see line numbers (macOS clang)"
        else:
            lto_mode = True
            reason = "known to be supported (macOS clang)"
    elif env.gcc_mode and env.mingw_mode and env.gcc_version >= (11, 2):
        lto_mode = True
        reason = "known to be supported (new MinGW64)"
    else:
        lto_mode = False
        reason = "not known to be supported"

    # Do not default to LTO for large compilations, unless asked for it.
    # MSVC PGO (/GENPROFILE, /USEPROFILE) requires LTO (/GL, /LTCG).
    compiled_module_count_threshold = 250
    if (
        orig_lto_mode == "auto"
        and lto_mode
        and env.compiled_module_count > compiled_module_count_threshold
        and not env.monolithpy
        and not (env.msvc_mode and pgo_mode in ("generate", "use"))
    ):
        lto_mode = False
        reason = (
            "might to be too slow %s (>= %d threshold), force it with '--lto=yes'"
            % (
                env.compiled_module_count,
                compiled_module_count_threshold,
            )
        )

    if lto_mode and env.gcc_mode and not env.clang_mode and env.gcc_version < (4, 6):
        scons_logger.warning("""\
The gcc compiler %s (version %s) doesn't have the sufficient \
version for lto mode (>= 4.6). Disabled.""" % (env["CXX"], env["CXXVERSION"]))

        lto_mode = False
        reason = "gcc 4.6 is doesn't have good enough LTO support"

    if (env.gcc_mode or env.zig_mode) and lto_mode:
        if env.clang_mode:
            if is_linux_clang or "thin-lto" in env.experimental_flags:
                env.Append(CCFLAGS=["-flto=thin"])
                env.Append(LINKFLAGS=["-flto=thin"])

                if is_linux_clang:
                    if linux_clang_ld_path is not None:
                        env.Append(LINKFLAGS=["--ld-path=%s" % linux_clang_ld_path])

                    if env.clang_version >= (12,):
                        lto_threads = 1 if env.low_memory else env.job_count
                        env.Append(LINKFLAGS=["-flto-jobs=%d" % lto_threads])
            else:
                env.Append(CCFLAGS=["-flto"])
                env.Append(LINKFLAGS=["-flto"])
        else:
            env.Append(CCFLAGS=["-flto"])

            if (
                env.job_count > 1
                and not isWin32Windows()
                and not isMacOS()
                and getExecutablePath(os.getenv("MAKE") or "make", env=env) is None
            ):
                scons_logger.warning("""\
The gcc compiler for LTO mode requires 'make' to be installed \
for parallel linking to be used, compilation might be a lot \
slower without it.""")

                # GCC lto-wrapper invokes 'make' for '-flto=N' (N > 1) and
                # aborts on older GCC (e.g. GCC 8) when 'make' is absent.
                use_parallel_lto = False
            else:
                use_parallel_lto = env.job_count > 1

            if use_parallel_lto:
                env.Append(LINKFLAGS=["-flto=%d" % env.job_count])
            else:
                env.Append(LINKFLAGS=["-flto"])

            env.Append(CCFLAGS=["-fuse-linker-plugin", "-fno-fat-lto-objects"])
            env.Append(LINKFLAGS=["-fuse-linker-plugin"])

            # Need to tell the linker these things are OK.
            env.Append(LINKFLAGS=["-fpartial-inlining", "-freorder-functions"])

            if env.mingw_mode and "MAKE" not in os.environ:
                setEnvironmentVariable(env, "MAKE", "mingw32-make.exe")

    if env.msvc_mode and lto_mode:
        if env.clangcl_mode:
            lto_threads = (
                1 if (env.low_memory or env.clangcl_32bit_host) else env.job_count
            )
            env.Append(CCFLAGS=["-flto=thin"])
            env.Append(LINKFLAGS=["/OPT:LLDLTO=3", "/THREADS:%d" % lto_threads])
        else:
            env.Append(CCFLAGS=["/GL"])

            if getMsvcVersion(env) >= (14, 3):
                env.Append(LINKFLAGS=["/CGTHREADS:%d" % env.job_count])

            env.Append(LINKFLAGS=["/LTCG"])

    if orig_lto_mode == "auto":
        scons_details_logger.info(
            "LTO mode auto was resolved to mode: '%s' (%s)."
            % ("yes" if lto_mode else "no", reason)
        )

    env.lto_mode = lto_mode
    env.orig_lto_mode = orig_lto_mode
    env.pgo_mode = pgo_mode
    env.linux_clang_ld_path = linux_clang_ld_path if lto_mode else None

    _enablePgoSettings(env)


_python311_min_msvc_version = (14, 3)


def checkWindowsCompilerFound(
    env,
    target_arch,
    mingw_mode,
    msvc_version,
    download_mode,
):
    """Reject unusable Windows compilers and fall back to downloaded winlibs gcc or Zig."""
    # pylint: disable=too-many-branches,too-many-statements

    if os.name != "nt" or isZigName(env["CC"]):
        return env

    compiler_command_parts = splitCompilerCommand(env["CC"])

    compiler_path = (
        getExecutablePath(compiler_command_parts[0], env=env)
        if compiler_command_parts
        else None
    )

    scons_details_logger.info(
        "Checking usability of binary '%s' from environment '%s'."
        % (compiler_path, env["CC"])
    )

    # On MSYS2, cannot use the POSIX compiler, drop that even before we check arches, since that
    # will of course still match.
    if (
        env.msys2_mingw_python
        and compiler_path is not None
        and compiler_path.endswith("/usr/bin/gcc.exe")
    ):
        scons_details_logger.info(
            "MSYS2 gcc found, but not used as it'S considered unusable."
        )
        compiler_path = None

    if compiler_path is not None:
        the_cc_name = os.path.basename(compiler_path)

        # MSVC requires a Windows SDK, and Python 3.11+ requires a C11-capable SDK version.
        if (
            not isGccName(the_cc_name)
            and not isClangName(the_cc_name)
            and (
                _detectWindowsSDK(env) is None
                or (
                    env.python_version is not None
                    and env.python_version >= (3, 11)
                    and _detectWindowsSDK(env) < _windows_sdk_c11_mode_min_version
                )
            )
        ):
            compiler_path = None
            env["CC"] = None

    # Drop wrong arch compiler, most often found by scans. There might be wrong gcc or cl on the PATH.
    if compiler_path is not None and not env.clangcl_x64_for_x86:
        the_cc_name = os.path.basename(compiler_path)

        decision, linker_arch, compiler_arch = decideArchMismatch(
            target_arch=target_arch,
            the_cc_name=the_cc_name,
            compiler_path=compiler_path,
        )

        if decision:
            scons_logger.info(
                """\
Mismatch between Python binary ('%s' -> '%s') and \
C compiler ('%s' -> '%s') arches, that compiler is ignored!"""
                % (
                    os.environ["NUITKA_PYTHON_EXE_PATH"],
                    linker_arch,
                    compiler_path,
                    compiler_arch,
                )
            )

            compiler_path = None
            env["CC"] = None

    if compiler_path is not None and msvc_version is not None:
        if msvc_version == "latest":
            scons_logger.info(
                "MSVC version resolved to %s." % getMsvcVersionString(env)
            )
        elif msvc_version != getMsvcVersionString(env):
            scons_logger.info(
                "Failed to find requested MSVC version ('%s' != '%s')."
                % (msvc_version, getMsvcVersionString(env))
            )

            compiler_path = None
            env["CC"] = None

    if compiler_path is not None:
        the_cc_name = os.path.basename(compiler_path)

        if (
            # pylint: disable=bad-chained-comparison
            not isGccName(the_cc_name)
            and None is not env.python_version >= (3, 11)
            and getMsvcVersion(env) < _python311_min_msvc_version
        ):
            scons_logger.info(
                """\
For Python version %s MSVC %s or later is required, not %s which is too old."""
                % (
                    ".".join(str(d) for d in env.python_version),
                    ".".join(str(d) for d in _python311_min_msvc_version),
                    getMsvcVersionString(env),
                )
            )

            compiler_path = None
            env["CC"] = None

    if compiler_path is not None:
        the_cc_name = os.path.basename(compiler_path)

        if (
            isGccName(the_cc_name)
            and "force-accept-windows-gcc" not in env.experimental_flags
        ):
            scons_logger.info(
                "Non downloaded winlibs-gcc '%s' is being ignored, Nuitka is very dependent on the precise one."
                % (compiler_path,)
            )

            compiler_path = None
            env["CC"] = None

    if compiler_path is None and msvc_version is None:
        if env.python_version < (3, 13) or "force-mingw64" in env.experimental_flags:
            scons_details_logger.info(
                "No usable C compiler, attempt fallback to winlibs gcc."
            )

            compiler_path = getCachedDownloadedMinGW64(
                target_arch=target_arch,
                download_mode=download_mode,
                allow_download_checksum_mismatch=env.allow_download_checksum_mismatch,
                experimental="winlibs-new" in env.experimental_flags,
            )
        elif target_arch != "x86" and not mingw_mode:
            scons_details_logger.info("No usable C compiler, attempt fallback to zig.")

            compiler_path = getZigBinaryPath(
                logger=scons_logger,
                download_mode=download_mode,
                reject_message=None,
            )

        if compiler_path is not None:
            addToPATH(env=env, dirname=os.path.dirname(compiler_path), prefix=True)

            env = createEnvironment(
                mingw_mode=env.python_version < (3, 13)
                or "force-mingw64" in env.experimental_flags,
                msvc_version=None,
                clang_mode=False,
                clangcl_mode=False,
                zig_exe_path=(
                    None
                    if (
                        env.python_version < (3, 13)
                        or "force-mingw64" in env.experimental_flags
                    )
                    else compiler_path
                ),
                target_arch=target_arch,
                consider_environ_variables=False,
                download_mode=download_mode,
                experimental_flags=env.experimental_flags,
                source_dir=env.source_dir,
            )
        elif download_mode != DOWNLOAD_MODE_NO:
            raiseNoCompilerFoundErrorExit()
        else:
            # For the version output, downloads are not attempted, and a
            # missing compiler is reported instead of being an error.
            env.no_usable_compiler = True

    elif compiler_path is None:
        # A requested MSVC version was not found, and no fallback is attempted.
        if download_mode != DOWNLOAD_MODE_NO:
            raiseNoCompilerFoundErrorExit()

        env.no_usable_compiler = True

    return env


def _disableCcacheInEnvironment(env):
    """Disable ccache in the Scons environment.

    Setting 'CCACHE_DISABLE=1' causes ccache to transparently forward
    to the real compiler, even when the compiler binary is a ccache
    symlink (e.g. Debian's ccache package).
    """
    setEnvironmentVariable(env, "CCACHE_DISABLE", "1")


def createEnvironmentAndCheckCompiler(
    mingw_mode,
    msvc_version,
    clang_mode,
    clangcl_mode,
    target_arch,
    consider_environ_variables,
    download_mode,
    compiler_version_mode,
    experimental_flags,
    source_dir,
):
    # pylint: disable=too-many-branches,too-many-return-statements,too-many-statements

    anaconda_python = getArgumentBool("anaconda_python", False)

    if isLinux() and anaconda_python:
        python_prefix = getArgumentRequired("python_prefix")
        addToPATH(None, getNormalizedPathJoin(python_prefix, "bin"), prefix=True)

    env = createEnvironment(
        mingw_mode=mingw_mode,
        msvc_version=msvc_version,
        clang_mode=clang_mode,
        clangcl_mode=clangcl_mode,
        zig_exe_path=None,
        target_arch=target_arch,
        consider_environ_variables=consider_environ_variables,
        download_mode=download_mode,
        experimental_flags=experimental_flags,
        source_dir=source_dir,
    )

    env = checkWindowsCompilerFound(
        env=env,
        target_arch=target_arch,
        mingw_mode=mingw_mode,
        msvc_version=msvc_version,
        download_mode=download_mode,
    )

    if env.no_usable_compiler:
        if not compiler_version_mode:
            raiseNoCompilerFoundErrorExit()

        return env

    if env.get("CC") is None and env.get("CXX") is None:
        if compiler_version_mode:
            env.no_usable_compiler = True
            return env

        raiseNoCompilerFoundErrorExit()

    compiler_command_parts = splitCompilerCommand(env["CC"] or env["CXX"])

    env.the_compiler = compiler_command_parts[0] if compiler_command_parts else ""
    env.the_cc_name = os.path.normcase(os.path.basename(env.the_compiler))

    if isClangName(env.the_cc_name):
        clang_mode = True
        env["CCVERSION"] = None

    # We consider clang to be a form of gcc for the most things, they strive to
    # be compatible.
    env.zig_mode = isZigName(env.the_cc_name)
    env.gcc_mode = (
        isGccName(env.the_cc_name) or clang_mode or (env.zig_mode and os.name != "nt")
    )

    env.clang_mode = clang_mode

    env.msvc_mode = os.name == "nt" and not env.gcc_mode and not env.zig_mode
    env.mingw_mode = os.name == "nt" and env.gcc_mode and not env.zig_mode
    env.clangcl_mode = clangcl_mode

    if (
        os.name == "nt"
        and not env.msvc_mode
        and not env.zig_mode
        and env.python_version >= (3, 13)
        and "force-mingw64" not in env.experimental_flags
    ):
        return scons_logger.sysexit(
            """\
Sorry, MinGW64 is not currently supported with Python 3.13,
due to differences in layout internal structures of Python.

Newer Nuitka will work eventually to solve this. Either use
Python 3.12 or option "--zig" (another Free Software compiler)
as a workaround for now and wait for updates of Nuitka to add
MinGW64 support back. Alternatively you can also install MSVC
as described in the documentation.""",
            env=env,
        )

    if env.zig_mode:
        env.zig_version = myDetectVersion(env, env.the_compiler)

        if env.zig_version is None:
            if compiler_version_mode:
                env.no_usable_compiler = True
                return env

            scons_logger.sysexit(
                "Error, failed to detect Zig version of backend compiler '%s'."
                % env.the_compiler
            )

        env.clang_version = None
        env.gcc_version = None
    elif env.clang_mode:
        env.clang_version = myDetectVersion(env, env.the_compiler)

        if env.clang_version is None:
            if compiler_version_mode:
                env.no_usable_compiler = True
                return env

            scons_logger.sysexit(
                "Error, failed to detect Clang version of backend compiler '%s'."
                % env.the_compiler
            )

        env.zig_version = None
        env.gcc_version = None
    elif env.gcc_mode:
        env.gcc_version = myDetectVersion(env, env.the_compiler)

        if env.gcc_version is None:
            if compiler_version_mode:
                env.no_usable_compiler = True
                return env

            scons_logger.sysexit(
                "Error, failed to detect GCC version of backend compiler '%s'."
                % env.the_compiler
            )

        env.clang_version = None
        env.zig_version = None
    else:
        env.clang_version = None
        env.zig_version = None
        env.gcc_version = None

    return env


_supported_resource_modes = (
    "c23_embed",
    "linker",
    "incbin",
    "coff_obj",
    "xcoff_obj",
    "mac_section",
    "code",
    "overlay",
)

# The Windows PE file format limits the image size to 2 GB, and attaching
# the onefile payload to the executable file instead of embedding it as a
# constant blob must happen safely below that.
_windows_image_size_limit = 1900 * 1024 * 1024


def _checkBlobResourceMode(env, resource_mode):
    if resource_mode not in _supported_resource_modes:
        return scons_logger.sysexit(
            "Unknown resource mode '%s', supported modes are: %s"
            % (resource_mode, _supported_resource_modes),
            env=env,
        )

    if resource_mode in ("linker", "incbin") and env.msvc_mode:
        return scons_logger.sysexit(
            "Resource mode '%s' is not supported with MSVC or ClangCL." % resource_mode,
            env=env,
        )

    if env.binary_format == "wasm" and resource_mode in ("linker", "incbin"):
        return scons_logger.sysexit(
            "Resource mode '%s' is not supported for WASI." % resource_mode,
            env=env,
        )

    mode_platform_names = {
        "mac_section": (env.target_os == "Darwin", "macOS"),
        "coff_obj": (env.binary_format == "coff", "COFF"),
        "xcoff_obj": (isAIX(), "AIX"),
        "overlay": (env.target_os == "Win32", "Win32"),
    }

    if resource_mode in mode_platform_names:
        mode_supported, platform_name = mode_platform_names[resource_mode]

        if not mode_supported:
            return scons_logger.sysexit(
                "Resource mode '%s' is not supported on non-%s platforms."
                % (resource_mode, platform_name),
                env=env,
            )


def _decideBlobResourceMode(env):
    # pylint: disable=too-many-branches,too-many-statements

    resource_mode = env.requested_resource_mode

    if resource_mode is not None:
        reason = "user provided"
    elif (
        env.onefile_compile
        and isWin32Windows()
        and env.total_blob_size >= _windows_image_size_limit
    ):
        resource_mode = "overlay"
        reason = "onefile payload attached to the executable"
    elif env.binary_format == "wasm":
        resource_mode = "code"
        reason = "default for WASI"
    elif env.zig_mode:
        resource_mode = "c23_embed"
        reason = "default for zig"
    elif isWin32Windows():
        if env.clangcl_mode and getMsvcVersion(env) >= (14, 3):
            resource_mode = "c23_embed"
            reason = "default for ClangCL"
        else:
            resource_mode = "coff_obj"
            reason = "default for Windows for non-ClangCL"
    elif env.target_os == "PosixWindows":
        resource_mode = "linker"
        reason = "default for POSIX Windows"
    elif env.target_os == "Darwin":
        if env.clang_mode and env.clang_version >= (19,):
            resource_mode = "c23_embed"
            reason = "default for macOS with clang 19 or later"
        else:
            if env.blob_count > 1:
                resource_mode = "code"
                reason = "default for macOS with multiple blobs"
            else:
                resource_mode = "mac_section"
                reason = "default for macOS"
    elif env.gcc_mode and env.clang_mode and env.clang_version >= (19,):
        resource_mode = "c23_embed"
        reason = "default for newer clang"
    elif env.gcc_mode and not env.clang_mode and env.gcc_version >= (15,):
        resource_mode = "c23_embed"
        reason = "default for newer gcc"
    elif isAIX():
        # The 'xcoff_obj' can be selected with NUITKA_RESOURCE_MODE= for now.
        resource_mode = "code"
        reason = "AIX is not compatible with incbin"
    elif env.lto_mode and env.gcc_mode and not env.clang_mode:
        if env.module_mode:
            resource_mode = "code"
        else:
            resource_mode = "linker"

        reason = "default for lto gcc with '--lto' and bugs for incbin"
    else:
        resource_mode = "incbin"
        reason = "default"

    _checkBlobResourceMode(env, resource_mode)

    env.resource_mode = resource_mode
    return resource_mode, reason


def _getSymbolName(blob_filename):
    return getConstantBlobSymbolName(blob_filename)


def _isWriteableConstantsBlob(blob_filename):
    if os.path.basename(blob_filename) != "__constant.bin":
        return False

    for cpp_define in getArgumentList("cpp_defines", ""):
        if cpp_define.split("=", 1)[0] == "_NUITKA_EXPERIMENTAL_WRITEABLE_CONSTANTS":
            return True

    return False


def _addConstantBlobFileCoffObj(env, blob_filename):

    obj_filename = blob_filename + ".obj"

    generateWindowsCoffObject(
        in_filename=blob_filename,
        out_filename=obj_filename,
        symbol_name=_getSymbolName(blob_filename) + "_data",
        architecture=env.target_arch,
        writeable=_isWriteableConstantsBlob(blob_filename),
    )

    env.Append(LINKFLAGS=[obj_filename])

    return "_NUITKA_CONSTANTS_FROM_COFF_OBJ"


def _addConstantBlobFileXcoffObj(env, blob_filename):

    obj_filename = blob_filename + ".o"

    generateAIXXcoffObject(
        in_filename=blob_filename,
        out_filename=obj_filename,
        symbol_name=_getSymbolName(blob_filename) + "_data",
        writeable=_isWriteableConstantsBlob(blob_filename),
    )

    env.Append(LINKFLAGS=[obj_filename])

    return "_NUITKA_CONSTANTS_FROM_XCOFF_OBJ"


def _addConstantBlobFileIncbin(env, blob_filename):

    symbol_name = _getSymbolName(blob_filename)
    blob_checksum = getFileContentsHash(blob_filename)
    blob_basename = os.path.basename(blob_filename)
    assert blob_basename.endswith(".bin"), blob_basename
    constants_generated_filename = os.path.join(
        env.source_dir,
        "__constants_data_%s.c" % blob_basename[:-4],
    )

    if env.large_data_model:
        # Data section used by linker scripts for large data, placed after
        # all other data, so the small code model relocation ranges of the
        # other data are not exceeded.
        writeable_data_section = ".ldata"
        read_only_data_section_define = '#define INCBIN_OUTPUT_SECTION ".lrodata"\n'
    else:
        writeable_data_section = ".data"
        read_only_data_section_define = ""

    putTextFileContents(
        constants_generated_filename,
        contents=r"""
#define INCBIN_PREFIX
#define INCBIN_STYLE INCBIN_STYLE_SNAKE
#define INCBIN_LOCAL
#ifdef _NUITKA_EXPERIMENTAL_WRITEABLE_CONSTANTS
#define INCBIN_OUTPUT_SECTION "%(writeable_data_section)s"
#define CONST_CONSTANT
#else
%(read_only_data_section_define)s#define CONST_CONSTANT const
#endif

#include "nuitka/incbin.h"

INCBIN(%(symbol_name)s, "%(blob_filename)s");

// Checksum of the embedded blob, so external C caching tools notice changes
// on the embedded blob data. It is not part of the created binary.
typedef char %(symbol_name)s_blob_checksum_check[
    sizeof("%(blob_checksum)s") > 0 ? 1 : -1
];

#ifdef __cplusplus
extern "C" {
#endif
unsigned CONST_CONSTANT char *get%(symbol_name)sData(void) {
    return (unsigned CONST_CONSTANT char *)%(symbol_name)s_data;
}
#ifdef __cplusplus
}
#endif
"""
        % {
            "blob_filename": getPathWithForwardSlashes(blob_filename),
            "blob_checksum": blob_checksum,
            "symbol_name": symbol_name,
            "writeable_data_section": writeable_data_section,
            "read_only_data_section_define": read_only_data_section_define,
        },
    )

    env.generated_source_filenames.append(
        os.path.basename(constants_generated_filename)
    )

    return "_NUITKA_CONSTANTS_FROM_INCBIN"


def _makeLargeDataBlobObject(env, blob_filename, obj_filename):
    objcopy_path = getExecutablePath("objcopy", env=env)

    if objcopy_path is None:
        objcopy_path = getExecutablePath("llvm-objcopy", env=env)

    if objcopy_path is None:
        return scons_logger.sysexit(
            "Error, cannot locate 'objcopy' required to handle large data blob '%s'."
            % blob_filename
        )

    output_format = getLinkerArch(
        target_arch=env.target_arch,
        mingw_mode=env.mingw_mode or env.target_os == "PosixWindows",
    )

    if output_format is None:
        return scons_logger.sysexit(
            "Error, cannot determine binary format for large data blob '%s'."
            % blob_filename
        )

    scons_details_logger.info(
        "Creating large data blob object for '%s'." % blob_filename
    )

    check_call(
        [
            objcopy_path,
            "-I",
            "binary",
            "-O",
            output_format,
            "--rename-section",
            ".data=.ldata",
            blob_filename,
            obj_filename,
        ],
        shell=False,
        logger=scons_details_logger,
    )


def _addConstantBlobFileLinker(env, blob_filename):

    # For 32-bit MinGW the symbol name has a leading underscore.
    constant_bin_link_name = _getSymbolName(blob_filename) + "_data"
    if env.mingw_mode and env.target_arch == "x86":
        constant_bin_link_name = "_" + constant_bin_link_name

    # At least some gcc versions need this path to contain a path element,
    # but it's normalized when it gets to here.
    if env.source_dir == ".":
        blob_filename = "./%s" % blob_filename

    # The blob stem itself is safe now, but the linker derives its symbols
    # from the whole path including path separators and the file extension.
    blob_symbol_name = re.sub("[^a-zA-Z0-9_]", "_", blob_filename)

    if env.large_data_model:
        # Directly linking the blob would put it into the '.data' section
        # before all other data, which for a large blob exceeds the
        # PC-relative code model ranges. Create an object file with the data
        # in the large data section instead, which linker scripts place after
        # all other data.
        obj_filename = blob_filename + ".o"

        _makeLargeDataBlobObject(
            env=env,
            blob_filename=blob_filename,
            obj_filename=obj_filename,
        )

        env.Append(LINKFLAGS=[obj_filename])
    else:
        env.Append(
            LINKFLAGS=[
                "-Wl,-b",
                "-Wl,binary",
                "-Wl,%s" % blob_filename,
                "-Wl,-b",
                "-Wl,%s"
                % getLinkerArch(
                    target_arch=env.target_arch,
                    mingw_mode=env.mingw_mode or env.target_os == "PosixWindows",
                ),
            ]
        )

    env.Append(
        LINKFLAGS=[
            "-Wl,-defsym",
            "-Wl,%s=_binary_%s_start"
            % (constant_bin_link_name.replace("$", "$$"), blob_symbol_name),
        ]
    )

    return "_NUITKA_CONSTANTS_FROM_LINKER"


def _addConstantBlobFileCode(env, blob_filename):

    symbol_name = _getSymbolName(blob_filename)
    if env.resource_mode == "c23_embed":
        if (
            env.clang_mode or env.clangcl_mode or env.zig_mode
        ) and doesFileStartWithBytes(
            filename=blob_filename,
            search=(
                b"\xfe\xff",  # UTF-16 BE
                b"\xff\xfe",  # UTF-16/32 LE
                b"\x00\x00\xfe\xff",  # UTF-32 BE
                b"\x2b\x2f\x76",  # UTF-7
                b"\xf7\x64\x4c",  # UTF-1
                b"\xdd\x73\x66\x73",  # UTF-EBCDIC
                b"\x0e\xfe\xff",  # SCSU
                b"\xfb\xee\x28",  # BOCU-1
                b"\x84\x31\x95\x33",  # GB-18030
            ),
        ):
            # Clang rejects binary #embed resources starting with certain BOMs.
            # Put a harmless byte before the data and skip it at compile time.
            # Keep the original blob (and its checksum) unchanged.
            embed_filename = blob_filename + ".embed"
            putBinaryFileContents(filename=embed_filename, contents=b"N")
            appendFileToFile(source_path=blob_filename, dest_path=embed_filename)
            embed_offset = " clang::offset(1)"
        else:
            embed_filename = blob_filename
            embed_offset = ""

        blob_checksum = getFileContentsHash(blob_filename)
    else:
        blob_checksum = None

    blob_basename = os.path.basename(blob_filename)
    assert blob_basename.endswith(".bin"), blob_basename
    constants_generated_filename = getNormalizedPathJoin(
        env.source_dir,
        "__constants_data_%s.c" % blob_basename[:-4],
    )

    def writeConstantsDataSource():
        with openTextFile(constants_generated_filename, "w") as output:
            if not env.c11_mode:
                output.write('extern "C" {')

            output.write("""\
// Constant data for the program.
""")

            output.write("""
#ifdef __cplusplus
extern "C"
#endif
#if !defined(_NUITKA_EXPERIMENTAL_WRITEABLE_CONSTANTS)
const
#endif
unsigned char %s_data[] =
{
""" % symbol_name)

            if env.resource_mode == "c23_embed":
                # The '#embed' directive is a C23 extension, and only Clang 19
                # and later support it, older versions do not know the warning
                # group either.
                if env.clang_mode or env.clangcl_mode:
                    output.write("""
#if defined(__clang__) && __clang_major__ >= 19
#pragma clang diagnostic ignored "-Wc23-extensions"
#endif
""")

                # The '#embed' directive is resolved relative to the file
                # containing it, and not the current working directory, so
                # the blob must be referenced relative to the generated file.
                output.write(
                    '#embed "%s"%s\n'
                    % (
                        getPathWithForwardSlashes(
                            relpath(embed_filename, env.source_dir)
                        ),
                        embed_offset,
                    )
                )
            else:
                with open(blob_filename, "rb") as f:
                    content = f.read()
                for count, stream_byte in enumerate(content):
                    if count % 16 == 0:
                        if count > 0:
                            output.write("\n")

                        output.write("   ")

                    if str is bytes:
                        stream_byte = ord(stream_byte)

                    output.write(" 0x%02x," % stream_byte)

            output.write("""\
\n};

""")

            if blob_checksum is not None:
                output.write("""\
// Checksum of the embedded blob, so external caches notice changes.
typedef char %s_blob_checksum_check[
    sizeof("%s") > 0 ? 1 : -1
];

""" % (symbol_name, blob_checksum))

            if not env.c11_mode:
                output.write("}")

    writeConstantsDataSource()

    env.generated_source_filenames.append(
        os.path.basename(constants_generated_filename)
    )

    return "_NUITKA_CONSTANTS_FROM_CODE"


def _addConstantBlobFileMacSection(env, blob_filename):
    assert env.target_os == "Darwin"

    section_name = _getSymbolName(blob_filename)

    # spell-checker: ignore linkflags,sectcreate
    env.Append(
        LINKFLAGS=[
            "-Wl,-sectcreate,%(section_name)s,%(section_name)s,%(blob_filename)s"
            % {
                "section_name": section_name,
                "blob_filename": blob_filename,
            }
        ]
    )

    return "_NUITKA_CONSTANTS_FROM_MACOS_SECTION"


def _addConstantBlobFileOverlay(env, blob_filename):
    # The payload is attached to the executable file instead of being
    # embedded as a constant blob, which the bootstrap binary reads from
    # its own executing file.
    # pylint: disable=unused-argument
    return "_NUITKA_ONEFILE_PAYLOAD_OVERLAY_BOOL"


_constant_blob_mode_functions = {
    "coff_obj": _addConstantBlobFileCoffObj,
    "xcoff_obj": _addConstantBlobFileXcoffObj,
    "mac_section": _addConstantBlobFileMacSection,
    "incbin": _addConstantBlobFileIncbin,
    "linker": _addConstantBlobFileLinker,
    "code": _addConstantBlobFileCode,
    "c23_embed": _addConstantBlobFileCode,
    "overlay": _addConstantBlobFileOverlay,
}


def _addConstantBlobFile(env, blob_filename):
    assert blob_filename.endswith(".bin"), blob_filename

    if env.resource_mode in _constant_blob_mode_functions:
        return _constant_blob_mode_functions[env.resource_mode](env, blob_filename)

    return scons_logger.sysexit(
        "Error, illegal resource mode '%s' specified" % env.resource_mode,
        env=env,
    )


def _addConstantBlobFiles(env, source_dir):
    """Add constant blob files to the build environment.

    Notes:
        On x86_64 Linux, blobs may exceed the 2GB range of the small code
        model, causing 'relocation truncated to fit: R_X86_64_PC32' linker
        errors. Use the medium code model and large data sections then, as
        linker scripts place them after all other data.
    """
    env.resource_mode = "absent"
    env.large_data_model = False
    env.total_blob_size = 0
    env.blob_count = 0

    blobs_dir = os.path.join(source_dir, "blobs")
    if os.path.exists(blobs_dir):
        blob_filenames = []

        for filename_full, filename in listDir(blobs_dir):
            if filename.endswith(".bin"):
                blob_filenames.append(filename_full)
                env.total_blob_size += getFileSize(filename_full)

        blob_filenames = sorted(blob_filenames)
        env.blob_count = len(blob_filenames)

        if (
            env.total_blob_size >= 1600 * 1024 * 1024
            and env.target_arch == "x86_64"
            and isLinux()
            and (env.gcc_mode or env.clang_mode or env.zig_mode)
        ):
            env.large_data_model = True

        if env.resource_mode == "absent" and blob_filenames:
            env.resource_mode, reason = _decideBlobResourceMode(env)

            if env.resource_mode == "overlay":
                # TODO: Support attaching multiple payloads in the future,
                # then this restriction can be lifted.
                assert env.blob_count == 1, blob_filenames

            scons_details_logger.info(
                "Using resource mode: '%s' (%s)." % (env.resource_mode, reason)
            )

        if env.large_data_model:
            scons_details_logger.info("""\
Total data blob size is %.2f GB, using medium code model and large data \
sections.""" % (env.total_blob_size / (1024.0 * 1024.0 * 1024.0)))
            env.Append(CCFLAGS=["-mcmodel=medium"])

        blob_define = None

        for blob_filename in blob_filenames:
            define = _addConstantBlobFile(
                env=env,
                blob_filename=blob_filename,
            )

            if define is not None:
                if blob_define is None:
                    blob_define = define
                else:
                    assert blob_define == define, (blob_define, define)

        if blob_define is not None:
            env.Append(CPPDEFINES=[blob_define])


def _runMacOSSDKCommand(command, env):
    """Run a macOS SDK detection command.

    Returns:
        str or None: Stripped command output, or None on failure.
    """

    try:
        process_result = executeProcess(command, env=env["ENV"])
    except OSError:
        return None

    if process_result.exit_code != 0:
        return None

    output = process_result.stdout

    if str is not bytes and type(output) is bytes:
        output = decodeData(output)

    output = output.strip()

    return output or None


def _isMacOSSDKPath(sdk_path):
    return os.path.isdir(
        getNormalizedPathJoin(sdk_path, "System", "Library", "Frameworks")
    ) and os.path.isdir(getNormalizedPathJoin(sdk_path, "usr", "lib"))


def _findMacOSSDKPath(env):
    """Find the macOS SDK path for Zig target settings.

    Returns:
        str or None: SDK path, or None if no SDK can be located.
    """

    if not isMacOS():
        return None

    sdk_path = env["ENV"].get("SDKROOT") or os.getenv("SDKROOT")

    if sdk_path is not None and not _isMacOSSDKPath(sdk_path):
        sdk_path = None

    developer_dir = None

    if sdk_path is None:
        xcode_select_path = getExecutablePath("xcode-select", env=env)

        if xcode_select_path is not None:
            developer_dir = _runMacOSSDKCommand(
                (xcode_select_path, "--print-path"), env=env
            )

            if developer_dir is not None and os.path.isdir(developer_dir):
                for candidate in (
                    getNormalizedPathJoin(developer_dir, "SDKs", "MacOSX.sdk"),
                    getNormalizedPathJoin(
                        developer_dir,
                        "Platforms",
                        "MacOSX.platform",
                        "Developer",
                        "SDKs",
                        "MacOSX.sdk",
                    ),
                ):
                    if _isMacOSSDKPath(candidate):
                        sdk_path = candidate
                        break
            else:
                developer_dir = None

    if sdk_path is None and developer_dir is not None:
        xcrun_path = getExecutablePath("xcrun", env=env)

        if xcrun_path is not None:
            candidate = _runMacOSSDKCommand(
                (xcrun_path, "--sdk", "macosx", "--show-sdk-path"), env=env
            )

            if candidate is not None and _isMacOSSDKPath(candidate):
                sdk_path = candidate

    return sdk_path


def _enableMacOSTargetSettings(env):
    assert env.target_os == "Darwin"
    assert env.macos_min_version
    assert env.macos_target_arch

    macos_min_version = env.macos_min_version

    # Zig rejects single-component versions in target triples.
    if "." not in macos_min_version:
        macos_min_version += ".0"

    setEnvironmentVariable(env, "MACOSX_DEPLOYMENT_TARGET", macos_min_version)

    if env.zig_mode:
        # Zig ignores MACOSX_DEPLOYMENT_TARGET and defaults to the host macOS
        # version and architecture, so the target must be passed explicitly.
        zig_target_arch = {
            "arm64": "aarch64",
            "x86_64": "x86_64",
        }[env.macos_target_arch]

        cc_flags = [
            "-target",
            "%s-macos.%s-none" % (zig_target_arch, macos_min_version),
        ]
        link_flags = list(cc_flags)

        macos_sdk_path = _findMacOSSDKPath(env=env)

        if macos_sdk_path is not None:
            frameworks_path = getNormalizedPathJoin(
                macos_sdk_path, "System", "Library", "Frameworks"
            )

            cc_flags.extend(["-iframework", frameworks_path])
            link_flags.extend(
                [
                    "-F",
                    frameworks_path,
                    "-L",
                    getNormalizedPathJoin(macos_sdk_path, "usr", "lib"),
                ]
            )
        elif env.macos_bundle_mode:
            return scons_logger.sysexit(
                "Error, compiling a macOS app bundle with Zig requires an installed macOS SDK.",
                env=env,
            )
    else:
        cc_flags = [
            "--target=%s-apple-macos%s" % (env.macos_target_arch, macos_min_version)
        ]
        link_flags = list(cc_flags)

    env.Append(CCFLAGS=cc_flags)
    env.Append(LINKFLAGS=link_flags + ["-Wl,-dead_strip"])


def _enableAIXTargetSettings(env):
    assert isAIX()

    if env.target_arch in ("64", "32"):
        env.Append(CCFLAGS=["-m%s" % env.target_arch])
        env.Append(LINKFLAGS=["-m%s" % env.target_arch])


def _enableWasiTargetSettings(env):
    assert env.target_os == "WASI"

    if env.zig_mode:
        env.Append(CCFLAGS=["-target", "wasm32-wasi"])
        env.Append(LINKFLAGS=["-target", "wasm32-wasi", "-mexec-model=command"])
    elif env.clang_mode:
        assert env.wasi_sdk_path is not None

        wasi_sysroot = getNormalizedPathJoin(env.wasi_sdk_path, "share", "wasi-sysroot")
        env.Append(CCFLAGS=["--target=wasm32-wasi", "--sysroot=%s" % wasi_sysroot])
        env.Append(
            LINKFLAGS=[
                "--target=wasm32-wasi",
                "--sysroot=%s" % wasi_sysroot,
                "-mexec-model=command",
            ]
        )
    else:
        assert False

    # HACL's lowstar endianness header redefines macros provided by endian.h.
    env.Append(CCFLAGS=["-Wno-macro-redefined"])

    env.Append(
        CPPDEFINES=[
            "_WASI_EMULATED_MMAN",
            "_WASI_EMULATED_GETPID",
            "_WASI_EMULATED_SIGNAL",
            "_WASI_EMULATED_PROCESS_CLOCKS",
            "_NUITKA_NO_DEPLOYMENT_SEGFAULT",
        ]
    )
    env.Append(
        LIBS=[
            "wasi-emulated-mman",
            "wasi-emulated-getpid",
            "wasi-emulated-signal",
            "wasi-emulated-process-clocks",
            "dl",
        ]
    )


def _enableWin32TargetSettings(env):
    assert env.target_os == "Win32"

    if env.zig_mode:
        target_triple = {
            "x86": "x86-windows-gnu",
            "x86_64": "x86_64-windows-gnu",
            "arm64": "aarch64-windows-gnu",
        }[env.target_arch]

        env.Append(CCFLAGS=["-target", target_triple])
        env.Append(LINKFLAGS=["-target", target_triple])

    # The MinGW64 and ClangCL do not default for API level properly, so
    # help it. For zig, it is hard coded.
    if not env.zig_mode:
        env.Append(CPPDEFINES=["_WIN32_WINNT=0x0601"])


def _enableWindowsStackSize(env, target_arch):
    # Stack size 4MB or 8MB, we might need more than the default 1MB.
    if target_arch == "x86_64":
        stack_size = 1024 * 1024 * 8
    else:
        stack_size = 1024 * 1024 * 4

    if env.msvc_mode:
        env.Append(LINKFLAGS=["/STACK:%d" % stack_size])

    if (
        env.mingw_mode
        or env.target_os == "PosixWindows"
        or (env.zig_mode and env.target_os == "Win32")
    ):
        env.Append(LINKFLAGS=["-Wl,--stack,%d" % stack_size])


def _enableOutputSettings(env):
    if env.msvc_mode:
        # For onefile bootstrap, we have to force static runtime as we don't
        # want to bring a second file and MonolithPy requires it.
        force_static = (
            env.onefile_compile and env.onefile_windows_static_runtime
        ) or env.monolithpy

        if force_static:
            env.Append(CCFLAGS=["/MT"])  # Multithreaded, static version of C run time.
        else:
            env.Append(CCFLAGS=["/MD"])  # Multithreaded, dynamic version of C run time.

    if env.mingw_mode:
        # Use static compiler runtime libraries, so that e.g. the
        # 'libwinpthread-1.dll' of the compiler is not needed at runtime.
        env.Append(LINKFLAGS=["-static"])


def _addArchCompilerPrefixes(env):
    """Add architecture prefix to compiler commands.

    Notes:
        On ARM64 macOS, an x86_64 process may not be able to run the C
        compiler of newer Xcode 'CommandLineTools', which only exists as
        ARM64 binary, so the 'arch -arm64' prefix is added to 'CC' and
        'CXX'.
    """
    if env.zig_mode:
        return

    arch_prefix = getArchCommandPrefix()

    if not arch_prefix:
        return

    prefix = " ".join('"%s"' % part for part in arch_prefix)

    scons_details_logger.info("Adding architecture prefix '%s' to compiler." % prefix)

    for variable_name in ("CC", "CXX"):
        env[variable_name] = prefix + " " + env[variable_name]


def createNuitkaSconsEnvironment(needs_source_dir=True):
    # pylint: disable=too-many-branches,too-many-locals,too-many-statements

    initScons(ARGUMENTS)

    job_count = GetOption("num_jobs")

    if needs_source_dir:
        source_dir = getArgumentRequired("source_dir")
    else:
        source_dir = os.devnull

    nuitka_src = getArgumentRequired("nuitka_src")
    debug_mode = getArgumentBool("debug_mode", False)
    debugger_mode = getArgumentBool("debugger_mode", False)
    experimental_flags = getArgumentList("experimental", "")
    deployment_mode = getArgumentBool("deployment", False)
    no_deployment = getArgumentList("no_deployment", "")
    debug_modes = getArgumentList("debug_modes", "")
    devel_modes = getArgumentList("devel_modes", "")
    trace_mode = getArgumentBool("trace_mode", False)
    lto_mode = getArgumentDefaulted("lto_mode", "auto")
    reproducible_mode = getArgumentBool("reproducible_mode", False)
    pgo_mode = getArgumentDefaulted("pgo_mode", "no")
    pgo_pgd_filename = getArgumentDefaulted("pgo_pgd_filename", None)
    console_mode = getArgumentDefaulted("console_mode", "attach")
    uninstalled_python = getArgumentBool("uninstalled_python", False)
    unstripped_mode = getArgumentBool("unstripped_mode", False)
    target_arch = getArgumentRequired("target_arch")
    mingw_mode = getArgumentBool("mingw_mode", False)
    clang_mode = getArgumentBool("clang_mode", False)

    # Clang on Windows is always ClangCL from Visual Studio.
    clangcl_mode = False
    if os.name == "nt" and clang_mode:
        clang_mode = False
        clangcl_mode = True

    show_scons_mode = getArgumentBool("show_scons", False)
    scons_details_logger.is_quiet = not show_scons_mode

    if int(os.getenv("NUITKA_QUIET", "0")):
        from nuitka.Tracing import setQuiet

        setQuiet()

    msvc_version = getArgumentDefaulted("msvc_version", None)
    compiler_version_mode = getArgumentBool("compiler_version_mode", False)
    download_mode = getArgumentDefaulted("download_mode", DOWNLOAD_MODE_ASK)

    if compiler_version_mode:
        download_mode = DOWNLOAD_MODE_NO

    # The version output was requested with "--zig", but no zig binary was
    # found. Do not fall back to another compiler in that case.
    zig_unavailable = getArgumentBool("zig_unavailable", False)

    low_memory = getArgumentBool("low_memory", False)
    macos_min_version = getArgumentDefaulted("macos_min_version", "")
    macos_target_arch = getArgumentDefaulted("macos_target_arch", "")

    # Target arch for C compiler (ISA baseline, not cross-compilation).
    c_target_arch = getArgumentDefaulted("c_target_arch", None)

    cf_protection = getArgumentDefaulted("cf_protection", "auto")
    frozen_modules = getArgumentInt("frozen_modules", 0)
    onefile_windows_static_runtime = getArgumentBool(
        "onefile_windows_static_runtime", False
    )

    progress_bar = getArgumentDefaulted("progress_bar", "auto")
    enableSconsProgressBar(progress_bar)

    disable_ccache = getArgumentBool("disable_ccache", False)

    Environment.Detect = getEnhancedToolDetect()

    env = createEnvironmentAndCheckCompiler(
        mingw_mode=mingw_mode,
        msvc_version=msvc_version,
        clang_mode=clang_mode,
        clangcl_mode=clangcl_mode,
        target_arch=target_arch,
        consider_environ_variables=True,
        download_mode=download_mode,
        compiler_version_mode=compiler_version_mode,
        experimental_flags=experimental_flags,
        source_dir=source_dir,
    )

    if zig_unavailable:
        env.no_usable_compiler = True

    if env.no_usable_compiler:
        # The version output reports the absence of a compiler rather than
        # failing, and there is nothing further to configure.
        return env

    if disable_ccache:
        _disableCcacheInEnvironment(env=env)

    # Consider switching from gcc to its g++ compiler as a workaround that makes
    # us work without C11.
    switchFromGccToGpp(
        env=env,
    )

    _addArchCompilerPrefixes(env=env)

    enableFlagSettings(env, "no_deployment", no_deployment)
    env.no_deployment_flags = no_deployment

    enableFlagSettings(env, "experimental", experimental_flags)
    env.experimental_flags = experimental_flags

    enableFlagSettings(env, "debug", debug_modes)
    env.debug_modes_flags = debug_modes

    enableFlagSettings(env, "devel", devel_modes)
    env.devel_modes_flags = devel_modes

    env.debug_mode = debug_mode
    env.debugger_mode = debugger_mode
    env.unstripped_mode = unstripped_mode
    env.console_mode = console_mode
    env.source_dir = source_dir
    # Sources generated only during Scons setup, e.g. constants blob data.
    env.generated_source_filenames = []
    env.deployment_mode = deployment_mode
    env.nuitka_src = nuitka_src
    env.low_memory = low_memory
    env.macos_min_version = macos_min_version
    env.macos_target_arch = macos_target_arch
    env.target_arch = target_arch
    env.c_target_arch = c_target_arch
    env.no_deployment = no_deployment
    env.debug_modes = debug_modes
    env.trace_mode = trace_mode
    env.lto_mode = lto_mode
    env.reproducible_mode = reproducible_mode
    env.pgo_mode = pgo_mode
    env.pgo_pgd_filename = pgo_pgd_filename
    env.job_count = job_count
    env.frozen_modules = frozen_modules
    env.uninstalled_python = uninstalled_python
    env.onefile_windows_static_runtime = onefile_windows_static_runtime
    env.cf_protection = cf_protection
    env.disable_ccache = disable_ccache

    if env.the_compiler is None or getExecutablePath(env.the_compiler, env=env) is None:
        if compiler_version_mode:
            env.no_usable_compiler = True
            return env

        raiseNoCompilerFoundErrorExit()

    scons_details_logger.info("Told to run compilation on %d CPUs." % env.job_count)

    if show_scons_mode:
        compiler_path = getExecutablePath(env.the_compiler, env=env)

        if env.msvc_mode:
            scons_logger.info(
                "Scons: Compiler used '%s' (MSVC %s)."
                % (compiler_path, getMsvcVersionString(env))
            )
        else:
            scons_logger.info("Scons: Compiler used '%s'." % compiler_path)

    if needs_source_dir:
        setupScons(env, source_dir)

        if env.zig_mode:
            enableZigCache(env=env)
        elif env.gcc_mode:
            enableCcache(
                env=env,
                source_dir=source_dir,
                python_prefix=env.python_prefix_external,
            )

        if env.msvc_mode and not env.disable_ccache:
            enableClcache(
                env=env,
                source_dir=source_dir,
            )

    return env


def _normalizeZigTargetArch(c_target_arch):
    """Normalize GCC/Clang-style '-march' names to Zig CPU naming."""
    # Zig parses '-' in '-march=' as feature subtraction and uses underscores
    # in CPU model and feature names (e.g. 'x86_64_v3', 'apple_m1', 'sse4_2').
    if "+" in c_target_arch:
        cpu_part, feature_suffix = c_target_arch.split("+", 1)
        feature_suffix = "+" + feature_suffix.replace(".", "_")
    else:
        cpu_part = c_target_arch
        feature_suffix = ""

    arm_match = re.match(r"^armv([89])(?:\.(\d+))?-a$", cpu_part)
    if arm_match is not None:
        major, minor = arm_match.groups()
        if minor is not None:
            cpu_part = "generic+v%s_%sa" % (major, minor)
        elif major == "8":
            cpu_part = "generic"
        else:
            cpu_part = "generic+v%sa" % major
    elif (
        "-" in cpu_part
        and "_" not in cpu_part
        and not cpu_part.startswith(("baseline-", "native-"))
    ):
        cpu_part = cpu_part.replace("-", "_").replace(".", "_")

    return cpu_part + feature_suffix


def setupCCompiler(env, pgo_mode, exe_target, onefile_compile):
    # pylint: disable=too-many-branches,too-many-statements

    env.exe_target = exe_target
    env.onefile_compile = onefile_compile

    if exe_target:
        _enableWindowsStackSize(env=env, target_arch=env.target_arch)

    _enableLtoSettings(
        env=env,
        lto_mode=env.lto_mode,
        pgo_mode=pgo_mode,
    )

    _enableC11Settings(env)
    _enableOutputSettings(env)

    if env.zig_mode:
        env.Append(CPPDEFINES=["__ZIG__"])

        # Zig defaults to native CPU features (SSE4.1, AVX2, etc.) which
        # may not be available on older or more generic machines.
        if env.c_target_arch is None:
            env.c_target_arch = "baseline"
        else:
            env.c_target_arch = _normalizeZigTargetArch(env.c_target_arch)

    if env.c_target_arch is not None:
        if env.msvc_mode or env.clangcl_mode:
            env.Append(CCFLAGS=["/arch:%s" % env.c_target_arch])
        else:
            env.Append(CCFLAGS=["-march=%s" % env.c_target_arch])

            # Zig compiles its bundled libc and compiler-rt at link time and
            # defaults to native host CPU features unless '-march' is also
            # passed to the link step.
            if env.zig_mode:
                env.Append(LINKFLAGS=["-march=%s" % env.c_target_arch])

    if env.reproducible_mode:
        # Make sure we use a fixed date for macros like "__DATE__" to ensure
        # reproducibility.
        if env.gcc_mode:
            setEnvironmentVariable(env, "SOURCE_DATE_EPOCH", "0")

        if env.mingw_mode:
            env.Append(LINKFLAGS=["-Wl,--no-insert-timestamp"])

        if env.clangcl_mode or env.msvc_mode:
            env.Append(LINKFLAGS=["/Brepro"])  # spell-checker: ignore Brepro

            if env.clangcl_mode or getMsvcVersion(env) >= (14, 1):
                env.Append(CCFLAGS=["/Brepro"])

    if env.gcc_mode or env.zig_mode:
        # Support for gcc and clang, restricting visibility as much as possible.
        env.Append(CCFLAGS=["-fvisibility=hidden", "-fno-ident"])

        if not env.c11_mode:
            env.Append(CXXFLAGS=["-fvisibility-inlines-hidden"])

        if isWin32Windows() and hasattr(env, "source_dir"):
            # On Windows, exporting to DLL need to be controlled.
            if not env.zig_mode:
                env.Append(LINKFLAGS=["-Wl,--exclude-all-symbols"])

            # Make sure we handle import library on our own and put it into the
            # build directory.
            if env.module_mode or env.dll_mode:
                env.Append(
                    LINKFLAGS=[
                        "-Wl,--out-implib,%s"
                        % os.path.join(env.source_dir, "import.lib")
                    ]
                )

        # Make it clear how to handle integer overflows, namely by wrapping around
        # to negative values.
        env.Append(CCFLAGS=["-fwrapv"])

        if not env.low_memory:
            # Avoid IO for compilation as much as possible, this should make the
            # compilation more memory hungry, but also faster.
            env.Append(CCFLAGS="-pipe")
    elif env.clangcl_mode:
        # Match GCC/Clang/Zig signed integer overflow wrapping semantics;
        # ClangCL requires '/clang:' forwarding for '-fwrapv'.
        env.Append(CCFLAGS=["/clang:-fwrapv", "-fno-ident"])

    _enableCfProtectionSettings(env)

    if env.clang_mode or env.clangcl_mode:
        env.Append(CCFLAGS=["-Wno-deprecated-declarations"])

    if env.clang_mode:
        env.Append(CCFLAGS=["-Wno-missing-field-initializers"])
    elif env.clangcl_mode:
        # spell-checker: ignore Xclang
        env.Append(CCFLAGS=["-Xclang", "-Wno-missing-field-initializers"])

    if isClangName(env.the_cc_name):
        env.Append(CCFLAGS=["-Wno-constant-logical-operand"])

    env.warn_error_mode = (
        env.debug_mode
        and "debug_c_warnings" in env.debug_modes_flags
        and not env.debugger_mode
    )

    if env.warn_error_mode:
        if env.gcc_mode or env.zig_mode:
            env.Append(
                CCFLAGS=[
                    "-Wall",
                    "-Werror",  # spell-checker: ignore Werror
                    "-Wshadow",
                ]
            )

            if (
                isZigName(env.the_cc_name)
                or (isClangName(env.the_cc_name) and env.clang_version >= (16,))
                or (isGccName(env.the_cc_name) and env.gcc_version >= (8,))
            ):
                env.Append(CCFLAGS=["-Wcast-function-type"])

            if (
                isZigName(env.the_cc_name)
                or (isClangName(env.the_cc_name) and env.clang_version >= (13,))
                or (isGccName(env.the_cc_name) and env.gcc_version >= (4, 6))
            ):
                env.Append(CCFLAGS=["-Wunused-but-set-variable"])

        if env.msvc_mode:
            if not env.clangcl_mode and getMsvcVersion(env) >= (11,):
                # '/sdl' must precede '/wd4996' or it re-enables C4996 deprecation errors.
                env.Append(CCFLAGS=["/sdl"])

            # Disable warnings about constant conditions and deprecated
            # declarations, these are often intentional.
            env.Append(CCFLAGS=["/W4", "/wd4127", "/wd4996", "/WX"])
    elif (
        env.zig_mode
        or (env.clang_mode and env.clang_version >= (13,))
        or (env.gcc_mode and isGccName(env.the_cc_name) and env.gcc_version >= (4, 6))
    ):
        env.Append(CCFLAGS=["-Wno-unused-but-set-variable"])

    if env.target_os == "Darwin":
        _enableMacOSTargetSettings(env)

    if isAIX():
        _enableAIXTargetSettings(env)

        # Otherwise no symbol is exported.
        if env.module_mode or env.dll_mode:
            env.Append(LINKFLAGS=["-Wl,-bexpall"])

        if env.standalone_mode:
            env.Append(LINKFLAGS=["-Wl,-blibpath:/usr/lib:/lib"])

    if env.target_os == "Win32":
        _enableWin32TargetSettings(env)

    if env.target_os == "WASI":
        _enableWasiTargetSettings(env)

    if env.target_os == "Win32" and (env.mingw_mode or env.zig_mode):
        env.Append(LINKFLAGS=["-municode"])

    # Older g++ complains about aliasing with Py_True and Py_False, but we don't
    # care.
    if (
        (env.gcc_mode or env.zig_mode)
        and not env.clang_mode
        and (env.gcc_version and env.gcc_version < (4, 5))
    ):
        env.Append(CCFLAGS=["-fno-strict-aliasing"])

    # Allow GCC to inline hot fast-path prefixes while keeping cold error branches outlined.
    if (
        (env.gcc_mode or env.zig_mode)
        and not env.clang_mode
        and (env.gcc_version and env.gcc_version >= (4, 6))
    ):
        env.Append(CCFLAGS=["-fpartial-inlining"])

    # Save some memory for gcc by not tracing macro code locations at all.
    if (
        not env.debug_mode
        and (env.gcc_mode or env.zig_mode)
        and not env.clang_mode
        and env.gcc_version >= (5,)
    ):
        env.Append(CCFLAGS=["-ftrack-macro-expansion=0"])

    if (env.gcc_mode or env.zig_mode) and not env.clang_mode:
        env.Append(CCFLAGS=["-Wno-deprecated-declarations"])

    # The var-tracking only improves GDB debugging information, but it does
    # not scale for Nuitka generated C code in terms of memory and compile
    # time. Since it has zero impact on runtime performance, we disable it.
    if (env.gcc_mode or env.zig_mode) and not env.clang_mode:
        env.Append(CCFLAGS=["-fno-var-tracking"])

        if env.gcc_mode and env.gcc_version >= (4, 4):
            env.Append(CCFLAGS=["-fno-var-tracking-assignments"])

    # On large generated C files, GCC drops column tracking and emits notes
    # about '-Wmisleading-indentation' disabling itself.
    if (
        (env.gcc_mode or env.zig_mode)
        and not env.clang_mode
        and (env.gcc_version and env.gcc_version >= (6,))
    ):
        env.Append(CCFLAGS=["-Wno-misleading-indentation"])

    # Disable output of notes, e.g. on struct alignment layout changes for
    # some arches, we don't care.
    if (env.gcc_mode or env.zig_mode) and not env.clang_mode:
        env.Append(CCFLAGS=["-Wno-psabi"])  # spell-checker: ignore psabi

    # GCC bug 105585 makes "-Wstringop-overflow" warn about the NULL branch it
    # creates for atomic operations, which free-threaded CPython uses for
    # reference counts.
    if (
        not env.gil_mode
        and not env.warn_error_mode
        and env.gcc_mode
        and not env.clang_mode
        and isGccName(env.the_cc_name)
        and env.gcc_version >= (7,)
    ):
        env.Append(CCFLAGS=["-Wno-stringop-overflow"])

    # Prevent using LTO when told not to use it, causes errors with some
    # static link libraries.
    if (
        (env.gcc_mode or env.zig_mode)
        and not env.clang_mode
        and env.static_libpython
        and not env.lto_mode
    ):
        env.Append(CCFLAGS=["-fno-lto"])
        env.Append(LINKFLAGS=["-fno-lto"])

    if (env.gcc_mode or env.zig_mode) and env.lto_mode:
        if env.debug_mode:
            env.Append(LINKFLAGS=["-Og"])
        else:
            # For LTO with static libpython combined, there are crashes with Python core
            # being inlined, so we must refrain from that. On Windows there is no such
            # thing, and MonolithPy is not affected.
            env.Append(
                LINKFLAGS=[
                    (
                        "-O3"
                        if env.monolithpy or os.name == "nt" or not env.static_libpython
                        else "-O2"
                    )
                ]
            )

    if env.debug_mode:
        if env.clang_mode or (
            (env.gcc_mode or env.zig_mode)
            and (env.gcc_version and env.gcc_version >= (4, 8))
        ):
            env.Append(CCFLAGS=["-Og"])
        elif env.gcc_mode or env.zig_mode:
            env.Append(CCFLAGS=["-O1"])
        elif env.msvc_mode:
            env.Append(CCFLAGS=["-O2"])
    else:
        if env.gcc_mode or env.zig_mode:
            env.Append(
                CCFLAGS=[
                    (
                        "-O3"
                        if env.monolithpy or os.name == "nt" or not env.static_libpython
                        else "-O2"
                    )
                ]
            )
        elif env.msvc_mode:
            env.Append(
                CCFLAGS=[
                    "/Ox",
                    "/GF",
                    "/Gy",
                    "/Gw",
                ]
            )

        env.Append(CPPDEFINES=["__NUITKA_NO_ASSERT__"])

    _enableDebugSystemSettings(env)

    if (
        (env.gcc_mode or env.zig_mode)
        and env.binary_format == "elf"
        and env.target_os != "SunOS"
    ):
        _enableElfTargetSettings(env)

    _enableFortifySourceSettings(env)
    _enableUnwindTableSettings(env)

    # MinGW64 requires auto-import for data symbols imported from DLLs without
    # '__declspec(dllimport)'.
    if env.mingw_mode:
        env.Append(LINKFLAGS=["-Wl,--enable-auto-import"])

    if env.target_os == "Win32":
        # Both "attach" and "disable" use the GUI subsystem so Windows does not
        # allocate a new console upfront; "attach" attaches to a parent console at
        # startup.
        if env.console_mode in ("attach", "disable"):
            if env.mingw_mode or env.zig_mode:
                env.Append(LINKFLAGS=["-Wl,--subsystem,windows"])
                env.Append(CPPDEFINES=["_NUITKA_WINMAIN_ENTRY_POINT"])
            elif env.msvc_mode:
                env.Append(LINKFLAGS=["/SUBSYSTEM:windows"])
                env.Append(CPPDEFINES=["_NUITKA_WINMAIN_ENTRY_POINT"])

        if env.console_mode == "attach":
            env.Append(CPPDEFINES=["_NUITKA_ATTACH_CONSOLE_WINDOW"])
            env.Append(LIBS=["User32"])
        elif env.console_mode == "disable":
            env.Append(CPPDEFINES=["_NUITKA_DISABLE_CONSOLE_WINDOW"])
            env.Append(LIBS=["User32"])
        elif env.console_mode == "hide":
            env.Append(CPPDEFINES=["_NUITKA_HIDE_CONSOLE_WINDOW"])
            env.Append(LIBS=["User32"])

    # Avoid dependency on MinGW libraries, spell-checker: ignore libgcc
    if env.mingw_mode:
        env.Append(LINKFLAGS=["-static-libgcc"])

    # MinGW64 and Zig for 64 bits need MSVC ABI compatibility for older
    # CPython versions.
    if (
        (env.mingw_mode or env.zig_mode)
        and isWin32Windows()
        and env.target_arch == "x86_64"
    ):
        if env.python_version < (3, 8):
            # Match the 64-bit 'long double' used by MSVC in the GC header.
            env.Append(CCFLAGS=["-mlong-double-64"])

        if env.python_version < (3, 12):
            env.Append(CPPDEFINES=["MS_WIN64"])

    if env.msvc_mode:
        # MSVC only links kernel32 by default, unlike MinGW64 and Zig.
        # spell-checker: ignore Advapi32
        env.Append(LIBS=["Shell32", "Advapi32"])

        # Make sure to find MSVC "link" in the right spot and to not use the
        # "link" of e.g. Git.
        addToPATH(
            env=env,
            dirname=os.path.dirname(getExecutablePath(env.the_compiler, env=env)),
            prefix=True,
        )

    # Since Fedora 36, the system Python will not link otherwise.
    if isFedoraBasedLinux():
        env.Append(CCFLAGS=["-fPIC"])

    # Downstream packages (e.g. Debian) may omit the bundled zlib sources.
    zlib_inline_copy_dir = getInlineCopyFolderIfExists("zlib")
    if zlib_inline_copy_dir is not None:
        env.Append(
            CPPPATH=[
                zlib_inline_copy_dir,
            ],
        )
    else:
        env.Append(CPPDEFINES=["_NUITKA_USE_SYSTEM_CRC32"])

        linkSystemLibrary(env=env, library_name="z")

    if isAIX():
        aix_dll_addr_inline_copy_dir = os.path.join(
            env.nuitka_src, "inline_copy", "aix_dll_addr"
        )
        env.Append(
            CPPPATH=[
                aix_dll_addr_inline_copy_dir,
            ],
        )

    # Strip build-directory prefixes from debug info and '__FILE__' so outputs
    # and ccache stay build-path independent. Use '-ffile-prefix-map=' (not
    # '--file-prefix-map=') because Clang rejects the double-dash form and
    # ccache only recognizes '-ffile-prefix-map=' for cross-directory cache hits.
    if env.gcc_mode and not env.full_names:
        if env.zig_mode:
            file_prefix_map_supported = True
        elif env.clang_mode:
            # Apple Clang added '-ffile-prefix-map=' in Xcode 12; LLVM Clang in 10.
            file_prefix_map_supported = env.clang_version >= (
                (12,) if env.target_os == "Darwin" else (10,)
            )
        else:
            file_prefix_map_supported = env.gcc_version >= (8,)

        if file_prefix_map_supported:
            env.Append(
                CCFLAGS=[
                    "-ffile-prefix-map=%s=." % getNormalizedAbsolutePath(env.source_dir)
                ]
            )
    elif env.msvc_mode and not env.full_names:
        source_dir_abs = getNormalizedAbsolutePath(env.source_dir)
        source_dir_long = getNormalizedPath(getWindowsLongPathName(source_dir_abs))

        # MSVC and clang-cl resolve 8.3 short paths to long paths before
        # matching prefix maps; keep ASCII-only paths for response files.
        if all(ord(c) < 128 for c in source_dir_long):
            mapped_source_dir = source_dir_long
        else:
            mapped_source_dir = source_dir_abs

        if env.clangcl_mode:
            env.Append(
                CCFLAGS=[
                    "/clang:-ffile-prefix-map=%s=." % mapped_source_dir,
                ]
            )
            if mapped_source_dir != source_dir_abs:
                env.Append(
                    CCFLAGS=[
                        "/clang:-ffile-prefix-map=%s=." % source_dir_abs,
                    ]
                )
        elif getMsvcVersion(env) >= (14, 3):
            # '/pathmap:' emits D9007 unless paired with '/experimental:deterministic'.
            # MSVC splits '/pathmap:' mappings on ',', so fall back to the short
            # path if the long path contains a comma.
            if "," in mapped_source_dir:
                mapped_source_dir = source_dir_abs

            if "," not in mapped_source_dir:
                env.Append(
                    CCFLAGS=[
                        "/experimental:deterministic",
                        "/pathmap:%s=." % mapped_source_dir,
                    ]
                )

    if env.msvc_mode:
        env.Append(
            CCFLAGS=[
                "/EHsc",  # Synchronous C++ exception model (assumes extern "C" does not throw).
                "/J",  # default char type is unsigned.
                "/Gd",  # Use C calling convention by default.
                "/bigobj",  # Produce object files with larger internal limits, spell-checker: ignore bigobj
            ]
        )

        env.Append(LINKFLAGS=["/INCREMENTAL:NO"])

        # Remember MSVC installation directory to find redist DLLs, spell-checker: ignore VCINSTALLDIR
        if "VCINSTALLDIR" in env["ENV"]:
            env["MSVC_InstallDirectory"] = getNormalizedPathJoin(
                env["ENV"]["VCINSTALLDIR"], ".."
            )

    _enableWindowsLinkerSettings(env)

    # Use compiler/linker flags provided via environment variables, these
    # are always added and consider_environment_variables does not apply
    # since that's about selecting the compiler, not configuring it.
    importEnvironmentVariableSettings(env)

    _enableAddressSanitizerSettings(env)
    _enableThreadSanitizerSettings(env)

    # Add constant blob files. Must be after all compiler settings are
    # established so the resource mode decision is correct.
    _addConstantBlobFiles(
        env=env,
        source_dir=env.source_dir,
    )


def _checkMsvcPgoLtoSettings(env):
    # MSVC PGO (/GENPROFILE, /USEPROFILE) requires VS 2015 (MSVC 14.0) or later
    # and is implemented inside /GL + /LTCG.
    if not env.clangcl_mode and getMsvcVersion(env) < (14,):
        return scons_logger.sysexit(
            "Error, '--pgo-c' requires MSVC 14.0 or later.",
            env=env,
        )

    if env.lto_mode:
        return

    if env.orig_lto_mode == "no":
        return scons_logger.sysexit(
            "Error, '--pgo-c' requires LTO with MSVC and cannot be used with LTO disabled.",
            env=env,
        )
    elif env.clangcl_32bit_host:
        return scons_logger.sysexit(
            "Error, '--pgo-c' requires LTO, which is disabled on 32-bit ClangCL host due to its 2 GB address space limit.",
            env=env,
        )
    else:
        return scons_logger.sysexit(
            "Error, '--pgo-c' requires LTO with MSVC, pass '--lto=yes' to enable it.",
            env=env,
        )


def _enableMsvcPgoGenerateSettings(env):
    _checkMsvcPgoLtoSettings(env)

    env.Append(CCFLAGS=["/GL"])

    if env.pgo_pgd_filename is not None:
        env.Append(LINKFLAGS=["/GENPROFILE:EXACT,PGD=%s" % env.pgo_pgd_filename])
    else:
        env.Append(LINKFLAGS=["/GENPROFILE:EXACT"])

    if not env.clangcl_mode:
        env.Append(LINKFLAGS=["/LTCG"])


def _enableMsvcPgoUseSettings(env):
    _checkMsvcPgoLtoSettings(env)

    env.Append(CCFLAGS=["/GL"])

    if env.pgo_pgd_filename is not None:
        env.Append(LINKFLAGS=["/USEPROFILE:PGD=%s" % env.pgo_pgd_filename])
    else:
        env.Append(LINKFLAGS=["/USEPROFILE"])


def _getClangPgoTool(env):
    compiler_path = getExecutablePath(env.the_compiler, env=env)
    assert compiler_path is not None, env.the_compiler

    # Apple installs shims in /usr/bin that follow the selected Xcode toolchain.
    if env.target_os == "Darwin" and os.path.dirname(compiler_path) == "/usr/bin":
        return "/usr/bin/xcrun"

    # LLVM raw profile versions are not stable across toolchains.
    tool_path = getNormalizedPathJoin(
        os.path.dirname(getFilenameRealPath(compiler_path)),
        "llvm-profdata.exe" if env.clangcl_mode else "llvm-profdata",
    )

    if os.path.isfile(tool_path) and os.access(tool_path, os.X_OK):
        return tool_path

    return scons_logger.sysexit(
        "Error, C PGO requires the llvm-profdata tool matching compiler '%s'."
        % compiler_path,
        env=env,
    )


def _enableClangClPgoRuntime(env):
    compiler_path = getExecutablePath(env.the_compiler, env=env)
    assert compiler_path is not None, env.the_compiler

    result = executeProcess([compiler_path, "/clang:-print-resource-dir"])

    if result.exit_code != 0:
        return scons_logger.sysexit(
            "Error, failed to resolve the ClangCL C PGO runtime: %s"
            % decodeData(result.stderr).strip(),
            env=env,
        )

    # Clang emits this pathname as UTF-8 even when stdout is redirected.
    try:
        resource_dir = result.stdout.decode("utf8").rstrip("\r\n")
    except UnicodeDecodeError as e:
        return scons_logger.sysexit(
            "Error, ClangCL returned an invalid UTF-8 resource directory: %s" % e,
            env=env,
        )

    if not resource_dir:
        return scons_logger.sysexit(
            "Error, ClangCL did not report a C PGO resource directory.", env=env
        )

    # ClangCL's instrumented objects already request the correct compiler-rt
    # library. The separate lld-link invocation needs its search directory.
    runtime_dir = getNormalizedPathJoin(resource_dir, "lib", "windows")
    if not os.path.isdir(runtime_dir):
        return scons_logger.sysexit(
            "Error, ClangCL C PGO runtime directory '%s' was not found." % runtime_dir,
            env=env,
        )

    env.Append(LIBPATH=[runtime_dir])


def _enableClangPgoSettings(env, pgo_mode):
    if pgo_mode == "generate":
        env["clang_pgo_tool"] = _getClangPgoTool(env)
        profile_option = "-fprofile-instr-generate"
    else:
        assert pgo_mode == "use", pgo_mode
        profile_option = "-fprofile-instr-use=%s" % getArgumentRequired(
            "pgo_clang_profile_filename"
        )

    if env.clangcl_mode:
        if pgo_mode == "generate":
            _enableClangClPgoRuntime(env)

        env.Append(CCFLAGS=["/clang:" + profile_option])
    else:
        env.Append(CCFLAGS=[profile_option], LINKFLAGS=[profile_option])


def _enableGccCompatiblePgoSettings(env, pgo_mode):
    profile_option = "-fprofile-%s" % pgo_mode
    env.Append(CCFLAGS=[profile_option], LINKFLAGS=[profile_option])


def _enablePgoCompilerSettings(env, pgo_mode):
    if (env.clang_mode or env.clangcl_mode) and not env.zig_mode:
        _enableClangPgoSettings(env, pgo_mode=pgo_mode)
    elif env.gcc_mode or env.zig_mode:
        _enableGccCompatiblePgoSettings(env, pgo_mode=pgo_mode)
    elif env.msvc_mode:
        if pgo_mode == "generate":
            _enableMsvcPgoGenerateSettings(env)
        else:
            assert pgo_mode == "use", pgo_mode
            _enableMsvcPgoUseSettings(env)
    else:
        return scons_logger.sysexit(
            "Error, PGO not supported for '%s' compiler." % env.the_cc_name
        )


def _enablePgoSettings(env):
    if env.pgo_mode == "no":
        env.progressbar_name = "Backend"
    elif env.pgo_mode == "python":
        env.progressbar_name = "Python Profile"
        env.Append(CPPDEFINES=["_NUITKA_PGO_PYTHON"])
    elif env.pgo_mode == "generate":
        env.progressbar_name = "Profile"
        env.Append(CPPDEFINES=["_NUITKA_PGO_GENERATE"])
        return _enablePgoCompilerSettings(env, pgo_mode=env.pgo_mode)
    elif env.pgo_mode == "use":
        env.progressbar_name = "Backend"
        env.Append(CPPDEFINES=["_NUITKA_PGO_USE"])
        return _enablePgoCompilerSettings(env, pgo_mode=env.pgo_mode)
    else:
        assert False, env.pgo_mode


_x86_target_archs = ("x86", "x86_64", "amd64", "i386", "i486", "i586", "i686")


def _enableElfTargetSettings(env):
    env.Append(
        CCFLAGS=[
            "-ffunction-sections",
            "-fdata-sections",
        ]
    )
    env.Append(
        LINKFLAGS=[
            "-z",
            "noexecstack",
            "-z",
            "relro",
            "-z",
            "now",
            "-Wl,--gc-sections",
        ]
    )

    if not env.clang_mode and not env.zig_mode and env.gcc_version >= (5, 3):
        env.Append(CCFLAGS=["-fno-semantic-interposition"])

    if env.target_arch in _x86_target_archs and (
        env.zig_mode
        or (env.clang_mode and env.clang_version >= (10,))
        or (not env.clang_mode and env.gcc_version >= (6,))
    ):
        env.Append(CCFLAGS=["-fno-plt"])


def _classifyElfLinkerExecutable(ld_path):
    """Return 'bfd' for GNU ld.bfd, 'lld' for LLVM lld >= 15, or None."""
    try:
        process_result = executeProcess((ld_path, "--version"))
    except OSError:
        return None

    if process_result.exit_code != 0:
        return None

    stdout = process_result.stdout
    if str is not bytes and type(stdout) is bytes:
        stdout = decodeData(stdout)

    lines = stdout.splitlines()
    if not lines:
        return None

    first_line = lines[0]
    if first_line.startswith("GNU ld") and "gold" not in first_line:
        return "bfd"

    lld_match = re.search(r"\bLLD\s+([0-9]+)\.[0-9]+", first_line)
    if lld_match is not None and int(lld_match.group(1)) >= 15:
        return "lld"

    return None


def _findClangDefaultElfLinkerPath(compiler_command):
    process_result = executeProcess(
        compiler_command
        + (
            "-###",
            "-x",
            "c",
            os.devnull,
            "-o",
            os.devnull,
        )
    )
    if process_result.exit_code != 0:
        return None

    stderr = process_result.stderr
    if str is not bytes and type(stderr) is bytes:
        stderr = decodeData(stderr)

    matches = re.findall(r'^\s*"([^"]+)"', stderr, re.MULTILINE)
    if matches and os.path.isfile(matches[-1]):
        return matches[-1]

    return None


def _findGccDefaultElfLinkerPath(compiler_command, env):
    process_result = executeProcess(compiler_command + ("-print-prog-name=ld",))
    if process_result.exit_code != 0:
        return None

    stdout = process_result.stdout
    if str is not bytes and type(stdout) is bytes:
        stdout = decodeData(stdout)

    ld_name = stdout.strip()
    if not ld_name:
        return None

    return getExecutablePath(ld_name, env=env)


def _findDefaultElfLinkerPath(env):
    command = splitCompilerCommand(env.subst(env["CC"]))
    if not command:
        return None

    compiler_path = getExecutablePath(command[0], env=env)
    if compiler_path is None:
        return None

    compiler_command = (compiler_path,) + tuple(command[1:])
    if env.clang_mode:
        return _findClangDefaultElfLinkerPath(compiler_command)

    return _findGccDefaultElfLinkerPath(compiler_command, env=env)


def _isLinkerScriptOrOverrideFlag(flag):
    # spell-checker: ignore omagic
    return flag in (
        "-B",
        "-T",
        "--script",
        "-dT",
        "--default-script",
        "--omagic",
        "-N",
    ) or flag.startswith(
        (
            "-fuse-ld=",
            "--ld-path=",
            "-B",
            "-specs=",
            "-T",
            "--script=",
            "-dT",
            "--default-script=",
        )
    )


def _hasCustomLinkerOrScriptLdFlags(ld_flags):
    if not ld_flags:
        return False

    for token in splitCompilerCommand(ld_flags):
        if _isLinkerScriptOrOverrideFlag(token):
            return True

        if token.startswith("-Wl,"):
            for sub_flag in token[4:].split(","):
                if _isLinkerScriptOrOverrideFlag(sub_flag):
                    return True

    return False


def _detectElfLinkerKind(env):
    if env.zig_mode:
        return "lld"

    if _hasCustomLinkerOrScriptLdFlags(os.getenv("LDFLAGS") or ""):
        return None

    if env.linux_clang_ld_path is not None:
        return _classifyElfLinkerExecutable(env.linux_clang_ld_path)

    ld_path = _findDefaultElfLinkerPath(env)
    if ld_path is not None:
        return _classifyElfLinkerExecutable(ld_path)

    return None


def _enableUnwindTableSettings(env):
    if (
        not env.unstripped_mode
        and env.c11_mode
        and (env.gcc_mode or env.zig_mode)
        and env.binary_format in ("elf", "macho")
        and env.target_os != "SunOS"
    ):
        env.Append(
            CCFLAGS=[
                "-fno-asynchronous-unwind-tables",
                "-fno-unwind-tables",
            ]
        )

        # TODO: Re-evaluate MonolithPy once its static package closure's C++
        # unwind requirements are known.
        # On Alpine/musl, GCC crtbeginS.o references '.eh_frame' directly from
        # '.text', so GNU ld rejects discarding '.eh_frame'.
        if env.binary_format == "elf" and not env.monolithpy and not isAlpineLinux():
            elf_linker_kind = _detectElfLinkerKind(env)

            # GNU ld.bfd needs 'INSERT AFTER' to augment its default script, whereas
            # LLD >= 15 rejects 'INSERT AFTER' for '/DISCARD/' and uses 'OVERWRITE_SECTIONS'.
            if elf_linker_kind == "bfd":
                linker_script_contents = """\
SECTIONS {
    /DISCARD/ : { *(.eh_frame) *(.eh_frame_hdr) *(.comment) }
} INSERT AFTER .rodata;
"""
            elif elf_linker_kind == "lld":
                linker_script_contents = """\
OVERWRITE_SECTIONS {
    /DISCARD/ : { *(.eh_frame) *(.eh_frame_hdr) *(.comment) }
}
"""
            else:
                linker_script_contents = None

            if linker_script_contents is not None:
                linker_script_filename = getNormalizedPathJoin(
                    env.source_dir,
                    "discard_sections.ld",
                )
                putTextFileContents(
                    filename=linker_script_filename,
                    contents=linker_script_contents,
                )
                env.Append(
                    LINKFLAGS=["-Xlinker", "-T", "-Xlinker", linker_script_filename]
                )


def _enableFortifySourceSettings(env):
    if (
        env.debug_mode
        and "debug_address_sanitizer" not in env.debug_modes_flags
        and (
            env.mingw_mode
            or (env.zig_mode and env.target_os == "Win32")
            or (
                env.target_os == "Linux"
                and not env.android_termux_python
                and (env.gcc_mode or env.zig_mode)
            )
        )
    ):
        supports_level_3 = (
            env.zig_mode
            or (env.clang_mode and env.clang_version >= (9,))
            or (not env.clang_mode and env.gcc_version >= (12,))
        )

        fortify_level = 3 if supports_level_3 else 2
        env.Append(
            CCFLAGS=[
                "-U_FORTIFY_SOURCE",
                "-D_FORTIFY_SOURCE=%d" % fortify_level,
            ]
        )


def _enableMsvcCfProtectionSettings(env):
    if env.cf_protection == "check":
        return scons_logger.sysexit(
            "Error, '--cf-protection=check' is not supported for MSVC/ClangCL."
        )

    if env.cf_protection in ("branch", "full"):
        if not env.clangcl_mode and getMsvcVersion(env) < (14,):
            return scons_logger.sysexit(
                "Error, '--cf-protection=%s' requires MSVC 14.0 (VS 2015) or newer."
                % env.cf_protection
            )

        env.Append(CCFLAGS=["/guard:cf"])
        env.Append(LINKFLAGS=["/GUARD:CF"])

    if env.cf_protection in ("return", "full"):
        if env.target_arch in ("x86", "x86_64"):
            if env.clangcl_mode or getMsvcVersion(env) >= (14, 2):
                env.Append(LINKFLAGS=["/CETCOMPAT"])
            elif env.cf_protection == "return":
                return scons_logger.sysexit(
                    "Error, '--cf-protection=return' requires MSVC 14.2 (VS 2019) or newer."
                )
        elif env.cf_protection == "return":
            return scons_logger.sysexit(
                "Error, '--cf-protection=return' is not supported for MSVC on '%s' architecture."
                % env.target_arch
            )

    if (
        env.cf_protection == "full"
        and env.target_arch in ("x86_64", "arm64")
        and (env.clangcl_mode or getMsvcVersion(env) >= (14, 3))
    ):
        env.Append(CCFLAGS=["/guard:ehcont"])
        env.Append(LINKFLAGS=["/GUARD:EHCONT"])


def _enableCfProtectionSettings(env):
    if env.cf_protection == "auto":
        return

    if env.msvc_mode:
        _enableMsvcCfProtectionSettings(env)
    elif env.gcc_mode:
        target_arch = env.macos_target_arch or env.target_arch

        if target_arch in _x86_target_archs:
            env.Append(CCFLAGS=["-fcf-protection=%s" % env.cf_protection])
        else:
            return scons_logger.sysexit(
                "Error, '--cf-protection=%s' is not supported with '%s' on '%s' architecture."
                % (env.cf_protection, env.the_cc_name, target_arch)
            )


def _enableMsvcWindowsLinkerSettings(env):
    env.Append(
        LINKFLAGS=[
            "/MANIFEST:NO",
            # '/DEBUG' implicitly disables COMDAT elimination on MSVC and lld-link;
            # keep dead-code removal active while avoiding ICF when debugging symbols
            # are kept so distinct functions retain unique addresses.
            "/OPT:REF",
            "/OPT:NOICF" if env.unstripped_mode else "/OPT:ICF",
        ]
    )

    if not env.clangcl_mode:
        msvc_version = getMsvcVersion(env)

        # Suppress MSVC PE toolset fingerprints (POGO/coffgrp, VC_FEATURE, Rich header).
        if msvc_version >= (14,):
            env.Append(LINKFLAGS=["/NOCOFFGRPINFO"])

        if msvc_version >= (14, 2):
            env.Append(LINKFLAGS=["/NOVCFEATURE"])

        if msvc_version >= (14, 3):
            env.Append(LINKFLAGS=["/EMITTOOLVERSIONINFO:NO"])

    # Restrict Windows loader static-import search paths on executables to block
    # pre-main DLL planting; never set on DLLs where it overrides the host's
    # LoadLibraryExW search flags.
    if (env.clangcl_mode or getMsvcVersion(env) >= (14, 1)) and not env.link_libraries:
        if env.onefile_compile and env.onefile_windows_static_runtime:
            env.Append(LINKFLAGS=["/DEPENDENTLOADFLAG:0x800"])
        elif (
            env.standalone_mode
            and env.exe_target
            and not env.onefile_compile
            and not env.onefile_mode
        ):
            env.Append(LINKFLAGS=["/DEPENDENTLOADFLAG:0xA00"])


def _workaroundMingwDefaultManifest(env):
    # WinLibs GCC 15.3.0's endfile spec expands the default manifest path
    # without escaping spaces, in the if-exists spec function.
    # TODO: When switching the default to GCC 16, re-test paths with spaces
    # and remove this workaround if the upstream bug is fixed.
    # See Nuitka issue #4245 and brechtsanders/winlibs_mingw#298.
    compiler_path = getExecutablePath(env.the_compiler, env=env)

    # On Windows, os.path.realpath resolves junctions and short names only
    # with Python 3.8 or later. GCC may also search an overridden prefix.
    if (
        python_version >= 0x380
        and " " not in getFilenameRealPath(compiler_path)
        and not env["ENV"].get("GCC_EXEC_PREFIX")
        and not env["ENV"].get("LIBRARY_PATH")
    ):
        return

    result = executeProcess(
        (compiler_path, "-print-file-name=default-manifest.o"),
        env=env["ENV"],
    )

    if result.exit_code != 0:
        return scons_logger.sysexit(
            "Error, failed to locate GCC default manifest: %s"
            % decodeData(result.stderr),
            env=env,
        )

    manifest_path = decodeData(result.stdout).strip()
    if manifest_path == "default-manifest.o":
        return

    if " " not in manifest_path:
        return

    # GCC's if-exists function requires an absolute pathname, so a relative
    # search prefix suppresses its broken implicit manifest path expansion.
    manifest_dir = getNormalizedPathJoin(env.source_dir, "mingw-default-manifest")
    manifest_dir_relative = relpath(manifest_dir)
    if os.path.isabs(manifest_dir_relative):
        return scons_logger.sysexit(
            "Error, the GCC default manifest workaround requires the build and working directories on the same drive.",
            env=env,
        )

    makePath(manifest_dir)
    manifest_filename = getNormalizedPathJoin(manifest_dir, "default-manifest.o")
    copyFile(source_path=manifest_path, dest_path=manifest_filename)
    env.Append(
        LINKFLAGS=[
            "-B%s" % getPathWithForwardSlashes(manifest_dir_relative + os.path.sep),
            getPathWithForwardSlashes(relpath(manifest_filename)),
        ]
    )


def _enableMingwWindowsLinkerSettings(env):
    if env.exe_target:
        _workaroundMingwDefaultManifest(env)

    # GNU ld's PE linker script KEEP()s '.pdata*', so '-ffunction-sections' cannot
    # GC functions on x86_64 and bloats no-LTO binaries; '--gc-sections' alone still
    # removes compiler ident banners ('.rdata$zzz') and unused CRT sections. LLVM lld
    # (used by Clang MinGW such as MSYS2 CLANG64/CLANGARM64) lacks that restriction
    # and rejects GNU-only '--gc-keep-exported' and '--sort-section=alignment'.
    if env.clang_mode:
        env.Append(CCFLAGS=["-ffunction-sections", "-fdata-sections"])
    else:
        env.Append(LINKFLAGS=["-Wl,--sort-section=alignment"])

        if env.module_mode or env.dll_mode:
            env.Append(LINKFLAGS=["-Wl,--gc-keep-exported"])

    env.Append(
        LINKFLAGS=[
            "-Wl,--gc-sections",
            "-Wl,--nxcompat",
            "-Wl,--dynamicbase",
            "-Wl,--major-os-version,6",
            "-Wl,--minor-os-version,0",
            "-Wl,--major-subsystem-version,6",
            "-Wl,--minor-subsystem-version,0",
            "-Wl,--sort-common",
            "-Wl,--build-id=none",
        ]
    )

    if env.target_arch in ("x86_64", "arm64"):
        env.Append(LINKFLAGS=["-Wl,--high-entropy-va"])

    if env.exe_target:
        env.Append(LINKFLAGS=["-Wl,--tsaware"])


def _enableWindowsLinkerSettings(env):
    if env.msvc_mode:
        _enableMsvcWindowsLinkerSettings(env)
    elif env.mingw_mode:
        _enableMingwWindowsLinkerSettings(env)
    elif env.zig_mode and env.target_os == "Win32":
        env.Append(CCFLAGS=["-ffunction-sections", "-fdata-sections"])
        env.Append(LINKFLAGS=["-Wl,--gc-sections", "-Wl,--build-id=none"])

        if env.exe_target:
            env.Append(LINKFLAGS=["-Wl,--tsaware"])


def _enableDebugSystemSettings(env):
    if env.unstripped_mode:
        # Use debug format, so we get good tracebacks from it.
        if env.gcc_mode or env.zig_mode:
            env.Append(LINKFLAGS=["-g"])
            env.Append(CCFLAGS=["-g"])

            if not env.clang_mode:
                env.Append(CCFLAGS=["-feliminate-unused-debug-types"])
        elif env.msvc_mode:
            env.Append(CCFLAGS=["/Z7"])

            # Serialize concurrent PDB writes across parallel 'cl.exe' processes.
            if env.job_count > 1 and getMsvcVersion(env) >= (11,):
                env.Append(CCFLAGS=["/FS"])

            env.Append(LINKFLAGS=["/DEBUG", "/PDBALTPATH:%_PDB%"])
    else:
        if env.gcc_mode or env.zig_mode:
            if env.binary_format == "macho":
                env.Append(LINKFLAGS=["-Wno-deprecated-declarations"])

                # The deprecated '-s' removes the entire Mach-O symbol table,
                # so debug and non-global symbols are stripped separately,
                # while globals remain available to the dynamic loader.
                if env.zig_mode:
                    # Zig's Mach-O linker mishandles '-x' for thunks and leaves
                    # a symbol table that Apple 'strip' rejects, so local
                    # symbols are removed after linking instead.
                    env.Append(LINKFLAGS=["-Wl,-S"])
                else:
                    env.Append(LINKFLAGS=["-Wl,-S", "-Wl,-x"])
            elif not env.clangcl_mode:
                env.Append(LINKFLAGS=["-s"])

                if env.binary_format == "elf" and env.target_os != "SunOS":
                    env.Append(LINKFLAGS=["-Wl,--build-id=none"])
        elif env.msvc_mode:
            env.Append(LINKFLAGS=["/DEBUG:NONE"])


def _enableAddressSanitizerSettings(env):
    if "debug_address_sanitizer" in env.debug_modes_flags:
        if env.zig_mode:
            return scons_logger.sysexit("""\
Error, AddressSanitizer with the Zig compiler is not supported, as its \
"compiler-rt" does not include the sanitizer runtime library, use gcc or \
clang instead.""")

        if env.module_mode or env.dll_mode:
            scons_logger.warning("""\
AddressSanitizer in a compiled extension module requires the host program to \
preload the AddressSanitizer runtime, e.g. using the "LD_PRELOAD" environment \
variable on Linux, or "DYLD_INSERT_LIBRARIES" on macOS.""")

        if env.msvc_mode or env.clangcl_mode:
            env.Append(CCFLAGS=["/fsanitize=address"])
            # MSVC's linker does not infer AddressSanitizer import libraries
            # automatically from '/fsanitize=address'.
            env.Append(LINKFLAGS=["/INFERASANLIBS"])
        else:
            env.Append(CCFLAGS=["-fsanitize=address"])
            env.Append(LINKFLAGS=["-fsanitize=address"])


def _enableThreadSanitizerSettings(env):
    if "debug_thread_sanitizer" in env.debug_modes_flags:
        if env.zig_mode:
            return scons_logger.sysexit("""\
Error, ThreadSanitizer with the Zig compiler is not supported, as its \
"compiler-rt" does not include the sanitizer runtime library, use gcc or \
clang instead.""")

        env.Append(CCFLAGS=["-fsanitize=thread"])
        env.Append(LINKFLAGS=["-fsanitize=thread"])


def switchFromGccToGpp(env):
    if not env.gcc_mode or env.clang_mode:
        env.gcc_version = None
        return

    the_compiler = getExecutablePath(env.the_compiler, env)

    if the_compiler is None:
        return

    env.gcc_version = myDetectVersion(env, the_compiler)

    if env.gcc_version is None:
        scons_logger.sysexit("""\
Error, failed to detect gcc version of backend compiler '%s'.
""" % env.the_compiler)

    if "++" in env.the_cc_name:
        scons_logger.sysexit("""\
Error, compiler %s is apparently a C++ compiler, specify a C compiler instead.
""" % env.the_cc_name)

    if env.gcc_version < (4, 4):
        scons_logger.sysexit("""\
The gcc compiler %s (version %s) doesn't have the sufficient \
version (>= 4.4).""" % (env.the_compiler, env.gcc_version))

    # CondaCC or newer.
    if env.mingw_mode and env.gcc_version < (5, 3):
        scons_logger.sysexit("""\
The MinGW64 compiler %s (version %s) doesn't have the sufficient \
version (>= 5.3).""" % (env.the_compiler, env.gcc_version))

    if env.gcc_version < (5,):
        if env.python_version < (3, 11):
            scons_logger.info(
                "The provided gcc is too old, switching to its g++ instead.",
                mnemonic="too-old-gcc",
            )

            the_gpp_compiler_name = os.path.basename(env.the_compiler).replace(
                "gcc", "g++"
            )

            the_gpp_compiler = getFilenameNextTo(
                path=env.the_compiler, filename=the_gpp_compiler_name
            )

            the_gpp_compiler_path = getExecutablePath(the_gpp_compiler, env=env)

            if the_gpp_compiler_path is None:
                the_gpp_compiler_path = getExecutablePath(
                    the_gpp_compiler_name, env=env
                )

            if the_gpp_compiler_path:
                env.the_compiler = the_gpp_compiler_path
                env.the_cc_name = env.the_cc_name.replace("gcc", "g++")

                env["CC"] = env["CXX"] = getQuotedCompilerPath(env.the_compiler)
            else:
                scons_logger.sysexit("""\
Error, your gcc is too old for C11 support, and no g++ ('%s') to
workaround that was found.""" % the_gpp_compiler_name)
        else:
            scons_logger.sysexit(
                "Error, your gcc is too old for C11 support, install a newer one.",
                mnemonic="too-old-gcc",
            )


def reportCCompiler(env, context, output_func):
    cc_output = env.the_cc_name

    if env.the_cc_name == "cl":
        cc_output = "%s %s" % (env.the_cc_name, getMsvcVersionString(env))
    elif isGccName(env.the_cc_name):
        cc_output = "%s %s" % (
            env.the_cc_name,
            (
                ".".join(str(d) for d in env.gcc_version)
                if env.gcc_version is not None
                else "not found"
            ),
        )
    elif isZigName(env.the_cc_name):
        cc_output = "%s %s" % (
            env.the_cc_name,
            (
                ".".join(str(d) for d in env.zig_version)
                if env.zig_version is not None
                else "not found"
            ),
        )
    elif isClangName(env.the_cc_name):
        cc_output = "%s %s" % (
            env.the_cc_name,
            (
                ".".join(str(d) for d in env.clang_version)
                if env.clang_version is not None
                else "not found"
            ),
        )
    else:
        cc_output = env.the_cc_name

    output_func(
        "%s C compiler: %s (%s)."
        % (context, getReportPath(env.the_compiler), cc_output)
    )


def importEnvironmentVariableSettings(env):
    """Import typical environment variables that compilation should use."""
    # spell-checker: ignore ccflags,cflags,cppflags,cxxflags,ldflags

    env.cpp_flags = os.getenv("CPPFLAGS")
    if env.cpp_flags:
        scons_logger.info("Scons: Inherited CPPFLAGS='%s' variable." % env.cpp_flags)
        env.Append(CPPFLAGS=env.cpp_flags.split())
    env.c_flags = os.getenv("CFLAGS")
    if env.c_flags:
        scons_logger.info("Inherited CFLAGS='%s' variable." % env.c_flags)
        env.Append(CCFLAGS=env.c_flags.split())
    env.cc_flags = os.getenv("CCFLAGS")
    if env.cc_flags:
        scons_logger.info("Inherited CCFLAGS='%s' variable." % env.cc_flags)
        env.Append(CCFLAGS=env.cc_flags.split())
    env.cxx_flags = os.getenv("CXXFLAGS")
    if env.cxx_flags:
        scons_logger.info("Scons: Inherited CXXFLAGS='%s' variable." % env.cxx_flags)
        env.Append(CXXFLAGS=env.cxx_flags.split())

    env.ld_flags = os.getenv("LDFLAGS")
    if env.ld_flags:
        scons_logger.info("Scons: Inherited LDFLAGS='%s' variable." % env.ld_flags)
        env.Append(LINKFLAGS=env.ld_flags.split())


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
