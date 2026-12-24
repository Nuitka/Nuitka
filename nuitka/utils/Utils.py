#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Utility module.

Here the small things that fit nowhere else and don't deserve their own module.

"""

import ctypes
import errno
import functools
import os
import sys
import time
from contextlib import contextmanager

from nuitka.__past__ import (  # pylint: disable=I0021,redefined-builtin
    WindowsError,
    long,
)


def getOS():
    if os.name == "nt":
        return "Windows"
    elif os.name == "posix":
        result = os.uname()[0]

        # Handle MSYS2 and Cygwin POSIX variants still meaning Windows.
        if result.startswith(("MSYS_NT-", "MINGW64_NT-", "CYGWIN_NT-")):
            result = "Windows"

        # OS400 (IBM i) is effectively AIX when using the native
        # QOpenSys Python port running in PASE.
        if result == "OS400" and getattr(sys, "base_prefix", sys.prefix).startswith(
            "/QOpenSys/pkgs"
        ):
            result = "AIX"

        return result
    else:
        assert False, os.name


_linux_distribution_info = None


def _parseOsReleaseFileContents(filename):
    result = None
    base = None
    version = None

    from .FileOperations import getFileContentByLine

    for line in getFileContentByLine(filename):
        if line.startswith("PRETTY_NAME=") and "/sid" in line:
            version = "sid"

        if line.startswith("ID="):
            result = line[3:].strip('"')

        if line.startswith("ID_LIKE="):
            base = line[8:].strip('"').lower()

            if "ubuntu" in base:
                base = "Ubuntu"
            elif "debian" in base:
                base = "Debian"
            elif "fedora" in base:
                base = "Fedora"
            elif "suse" in base:
                base = "SUSE"

                if result is None:
                    result = base

        if line.startswith("VERSION="):
            version = line[8:].strip('"')

        if "SUSE Linux Enterprise Server" in line:
            result = "SLES"  # spell-checker: ignore SLES

    return result, base, version


def getLinuxDistribution():
    """Name of the Linux distribution.

    We should usually avoid this, and rather test for the feature,
    but in some cases it's hard to manage that.
    """
    if getOS() != "Linux":
        return None, None, None

    # singleton, pylint: disable=global-statement
    global _linux_distribution_info

    if _linux_distribution_info is None:
        result = None
        base = None
        version = None

        if os.path.exists("/etc/os-release"):
            result, base, version = _parseOsReleaseFileContents("/etc/os-release")
        elif os.path.exists("/usr/lib/os-release"):
            result, base, version = _parseOsReleaseFileContents("/usr/lib/os-release")
        elif os.path.exists("/etc/SuSE-release"):
            result, base, version = _parseOsReleaseFileContents("/etc/SuSE-release")
        elif os.path.exists("/etc/issue"):
            result, base, version = _parseOsReleaseFileContents("/etc/issue")
        elif isAndroidBasedLinux():
            result = "Android"

        if result is None:
            from .Execution import check_output

            try:
                result = check_output(["lsb_release", "-i", "-s"], shell=False)

                if str is not bytes:
                    result = result.decode("utf8")
            except OSError:
                pass

        if result is None:
            from nuitka.Tracing import general

            general.warning(
                "Cannot detect Linux distribution, this may prevent optimization."
            )
            result = "Unknown"

        # Change e.g. "11 (Bullseye)" to "11".
        if version is not None and version.strip():
            version = version.strip().split()[0]

        _linux_distribution_info = result.title(), base, version

    return _linux_distribution_info


def _getPosixWindowsVersionInfo():
    from .FileOperations import getFileContents

    # Cygwin and MSYS2 format '/proc/version' as e.g. 'MSYS_NT-10.0-26300' and
    # may append non-numeric suffixes such as '-WOW64' or '-ARM64' after the
    # build number.
    version_parts = getFileContents("/proc/version").split(" ")[0].split("-")
    major_str, minor_str = version_parts[1].split(".")

    build_number = 0
    for part in version_parts[2:]:
        if part.isdigit():
            build_number = int(part)
            break

    return int(major_str), int(minor_str), build_number


def _getWin32WindowsVersionInfo():
    class OsVersionInfoEx(ctypes.Structure):
        _fields_ = [
            ("dwOSVersionInfoSize", ctypes.c_ulong),
            ("dwMajorVersion", ctypes.c_ulong),
            ("dwMinorVersion", ctypes.c_ulong),
            ("dwBuildNumber", ctypes.c_ulong),
            ("dwPlatformId", ctypes.c_ulong),
            ("szCSDVersion", ctypes.c_wchar * 128),
            ("wServicePackMajor", ctypes.c_ushort),
            ("wServicePackMinor", ctypes.c_ushort),
            ("wSuiteMask", ctypes.c_ushort),
            ("wProductType", ctypes.c_byte),
            ("wReserved", ctypes.c_byte),
        ]

        def __init__(self):
            self.dwOSVersionInfoSize = ctypes.sizeof(  # pylint: disable=invalid-name
                self
            )

    os_version_value = OsVersionInfoEx()

    result = ctypes.windll.ntdll.RtlGetVersion(ctypes.byref(os_version_value))
    if result != 0:
        raiseWindowsError("Failed to get OS version")

    return (
        os_version_value.dwMajorVersion,
        os_version_value.dwMinorVersion,
        os_version_value.dwBuildNumber,
    )


def getWindowsRelease():
    if isWin32Windows():
        major, minor, build_number = _getWin32WindowsVersionInfo()
    elif isPosixWindows():
        major, minor, build_number = _getPosixWindowsVersionInfo()
    else:
        return None

    if major == 10 and build_number >= 21996:
        return 11
    elif major == 6:
        if minor >= 2:
            return 8
        elif minor == 1:
            return 7

    return major


def getMacOSRelease():
    if not isMacOS():
        return None

    import platform

    return platform.mac_ver()[0]


def isDebianBasedLinux():
    dist_name, base, _dist_version = getLinuxDistribution()

    return (base or dist_name) in ("Debian", "Ubuntu")


def isFedoraBasedLinux():
    dist_name, base, _dist_version = getLinuxDistribution()

    return (base or dist_name) == "Fedora"


def isSuseBasedLinux():
    dist_name, base, _dist_version = getLinuxDistribution()

    if base == "SUSE":
        return True

    if dist_name is None:
        return False

    dist_name = dist_name.lower()

    return dist_name.startswith(
        ("suse", "opensuse", "sles", "sled", "sle-", "sle_", "sl-", "sl_")
    )


def isArchBasedLinux():
    dist_name, base, _dist_version = getLinuxDistribution()

    return (base or dist_name) == "Arch"


def isAndroidBasedLinux():
    # spell-checker: ignore googlesource
    if not isLinux():
        return False

    return "ANDROID_ROOT" in os.environ or "android.googlesource.com" in sys.version


def isWin32Windows():
    """The Win32 variants of Python does have win32 only, not posix."""
    return os.name == "nt"


def isPosix():
    return os.name == "posix"


def isPosixWindows():
    """Python uses a POSIX ABI on Windows (e.g. MSYS2 POSIX or Cygwin), not Win32."""
    return os.name == "posix" and getOS() == "Windows"


def isWin32OrPosixWindows():
    return isWin32Windows() or isPosixWindows()


def isLinux():
    """The Linux OS."""
    return getOS() == "Linux"


_is_linux_wsl = None


def isLinuxWSL():
    """Is it WSL (Windows Subsystem for Linux)."""
    if not isLinux():
        return False

    # Avoid repeated file system lookup, pylint: disable=global-statement
    global _is_linux_wsl

    if _is_linux_wsl is None:
        from .FileOperations import getFileContents

        version_info = getFileContents("/proc/version").lower()
        _is_linux_wsl = "microsoft" in version_info or "wsl" in version_info

    return _is_linux_wsl


def isMacOS():
    """The macOS platform."""
    # TODO: On iOS (PEP 730, Python 3.13+), os.uname()[0] is also "Darwin", so
    # this will need to exclude isIOS() once iOS support is added.
    return getOS() == "Darwin"


def isIOS():
    """The iOS platform."""
    return sys.platform == "ios"


def isCaseInsensitiveOS():
    """Check if the OS uses case insensitive file names by default."""
    return isMacOS() or isWin32OrPosixWindows()


def isAIX():
    """The AIX platform."""
    return getOS() == "AIX"


def isSunOS():
    return getOS() == "SunOS"


def isOS400():
    """The OS400 (IBM i) platform."""
    return os.name == "posix" and os.uname()[0] == "OS400"


def hasMacOSIntelSupport():
    """macOS with either Intel hardware or Rosetta being installed."""
    return isMacOS() and (
        getArchitecture() == "x86_64"
        or os.path.exists("/Library/Apple/usr/lib/libRosettaAot.dylib")
    )


_is_macos_rosetta = None


def isMacOSRosetta():
    """Is this a macOS x86_64 process running translated by Rosetta.

    Notes:
        This is detected from the 'sysctl.proc_translated' kernel value,
        which only exists on ARM64 hardware.
    """
    # Singleton, pylint: disable=global-statement
    global _is_macos_rosetta

    if _is_macos_rosetta is None:
        if isMacOS() and getArchitecture() == "x86_64":
            sysctlbyname = ctypes.CDLL(None).sysctlbyname
            sysctlbyname.argtypes = (
                ctypes.c_char_p,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.c_void_p,
                ctypes.c_size_t,
            )
            sysctlbyname.restype = ctypes.c_int

            value = ctypes.c_int32(0)
            size = ctypes.c_size_t(ctypes.sizeof(value))

            res = sysctlbyname(
                b"sysctl.proc_translated",
                ctypes.byref(value),
                ctypes.byref(size),
                None,
                0,
            )

            _is_macos_rosetta = res == 0 and value.value == 1
        else:
            _is_macos_rosetta = False

    return _is_macos_rosetta


def getArchCommandPrefix():
    """Get command prefix to run a tool in the required architecture.

    Returns:
        Tuple of values to prepend to a tool invocation, empty tuple in
        case no prefix is needed.

    Notes:
        On ARM64 macOS, an x86_64 process may not be able to run the
        tools of newer Xcode "CommandLineTools", which only exist as
        ARM64 binaries, so they need to be started with 'arch -arm64'.
        More cases can be added here, e.g. for Linux cross compilation.
    """
    if isMacOSRosetta():
        return "/usr/bin/arch", "-arm64"
    else:
        return ()


def isNetBSD():
    """The NetBSD OS."""
    return getOS() == "NetBSD"


def isFreeBSD():
    """The FreeBSD OS."""
    return getOS() == "FreeBSD"


def isOpenBSD():
    """The OpenBSD OS."""
    return getOS() == "OpenBSD"


def isBSD():
    return "BSD" in getOS()


_is_alpine = None


def isAlpineLinux():
    if os.name == "posix":
        # Avoid repeated file system lookup, pylint: disable=global-statement
        global _is_alpine
        if _is_alpine is None:
            _is_alpine = os.path.isfile("/etc/alpine-release")

        return _is_alpine
    else:
        return False


def getArchitecture():
    if isWin32Windows():
        if "AMD64" in sys.version:
            return "x86_64"
        elif "ARM64" in sys.version:
            return "arm64"
        else:
            return "x86"
    else:
        result = os.uname()[4]

        if isAIX():
            return "powerpc"

        return result


def getCPUCoreCount():
    cpu_count = 0

    if getOS() != "Windows":
        # Try to sum up the CPU cores, if the kernel shows them, getting the number
        # of logical processors
        try:
            # Encoding is not needed, pylint: disable=unspecified-encoding
            with open("/proc/cpuinfo") as cpuinfo_file:
                cpu_count = cpuinfo_file.read().count("processor\t:")
        except IOError:
            pass

    # Multiprocessing knows the way.
    if not cpu_count:
        import multiprocessing

        cpu_count = multiprocessing.cpu_count()

    return cpu_count


def hasOnefileSupportedOS():
    """Is onefile supported on this OS. Please help to add more."""
    return hasStandaloneSupportedOS() and not isPosixWindows()


def hasStandaloneSupportedOS():
    """Is standalone supported on this OS. Please help to add more."""
    return getOS() in (
        "Linux",
        "Windows",
        "Darwin",
        "FreeBSD",
        "OpenBSD",
        "AIX",
    )


def getUserName():
    """Return the user name."""
    # spell-checker: ignore getlogin,getpwuid,getuid
    if isWin32Windows():
        return os.getlogin()
    else:
        import pwd  # pylint: disable=I0021,import-error

        return pwd.getpwuid(os.getuid())[0]


@contextmanager
def withWarningRemoved(category):
    import warnings

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=category)

        # These do not inherit from DeprecationWarning by some decision we
        # are not to care about.
        if "pkg_resources" in sys.modules and category is DeprecationWarning:
            try:
                from pkg_resources import (  # type: ignore
                    PkgResourcesDeprecationWarning,
                )
            except ImportError:
                pass
            else:
                warnings.filterwarnings(
                    "ignore", category=PkgResourcesDeprecationWarning
                )

        yield


@contextmanager
def withNoDeprecationWarning():
    with withWarningRemoved(DeprecationWarning):
        yield


@contextmanager
def withNoWarning():
    with withWarningRemoved(Warning):
        yield


@contextmanager
def withNoExceptions():
    """Suppress 'Exception' subclasses, letting only 'BaseException' exits escape."""
    try:
        yield
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def decoratorRetries(
    logger,
    purpose,
    consequence,
    extra_recommendation=None,
    attempts=5,
    sleep_time=1,
    exception_type=OSError,
):
    """Make retries for errors.

    This executes a decorated function multiple times, and imposes a delay and
    a virus checker warning.
    """

    recommendation = (
        "Disable Anti-Virus, e.g. Windows Defender for build folders."
        if os.name == "nt"
        else "Check for other processes locking the file or directory."
    )
    if extra_recommendation is not None:
        recommendation = "%(extra_recommendation)s. %(recommendation)s" % {
            "extra_recommendation": extra_recommendation,
            "recommendation": recommendation,
        }

    def inner(func):
        @functools.wraps(func)
        def retryingFunction(*args, **kwargs):
            for attempt in range(1, attempts + 1):
                try:
                    result = func(*args, **kwargs)
                except exception_type as e:
                    if attempt < attempts:
                        retry_info = (
                            "\nRetrying after a delay of %(sleep_time)d seconds."
                            % {"sleep_time": sleep_time}
                        )
                    else:
                        retry_info = ""

                    if not isinstance(e, OSError) or not isinstance(
                        e.errno, (int, long)
                    ):
                        logger.warning(
                            """\
Failed to %(purpose)s in attempt %(attempt)d due to %(error)s.
%(recommendation)s%(retry_info)s"""
                            % {
                                "purpose": purpose,
                                "attempt": attempt,
                                "error": e,
                                "recommendation": recommendation,
                                "retry_info": retry_info,
                            }
                        )
                    elif e.errno in (errno.ETIMEDOUT, errno.EACCES):
                        logger.warning(
                            """\
Failed to %(purpose)s in attempt %(attempt)d.
%(recommendation)s%(retry_info)s"""
                            % {
                                "purpose": purpose,
                                "attempt": attempt,
                                "recommendation": recommendation,
                                "retry_info": retry_info,
                            }
                        )
                    else:
                        logger.warning(
                            """\
Failed to %(purpose)s in attempt %(attempt)d with error code %(errno)d.
%(recommendation)s%(retry_info)s"""
                            % {
                                "purpose": purpose,
                                "attempt": attempt,
                                "errno": e.errno,
                                "recommendation": recommendation,
                                "retry_info": retry_info,
                            }
                        )

                    if attempt < attempts:
                        time.sleep(sleep_time)

                else:
                    if attempt != 1:
                        logger.warning(
                            "Succeeded with %(purpose)s in attempt %(attempt)d."
                            % {"purpose": purpose, "attempt": attempt}
                        )

                    return result

            return logger.sysexit(
                "Failed to %(purpose)s, %(consequence)s."
                % {"purpose": purpose, "consequence": consequence}
            )

        return retryingFunction

    return inner


def raiseWindowsError(message):
    raise WindowsError(
        ctypes.GetLastError(),
        "%s (%s)" % (message, ctypes.FormatError(ctypes.GetLastError())),
    )


def _disableWindowsCrtDialogs(kernel32):
    # MSVC debug CRTs default _CRT_ERROR and _CRT_ASSERT to modal dialogs, and
    # CRT abort() shows its own dialog unless _WRITE_ABORT_MSG (0x1) and
    # _CALL_REPORTFAULT (0x2) are cleared. Configure every loaded CRT DLL.
    GetModuleHandle = kernel32.GetModuleHandleA
    GetModuleHandle.argtypes = (ctypes.c_char_p,)
    GetModuleHandle.restype = ctypes.c_void_p

    for crt_name in (
        "ucrtbased.dll",
        "ucrtbase.dll",
        "msvcr120d.dll",
        "msvcr120.dll",
        "msvcr110d.dll",
        "msvcr110.dll",
        "msvcr100d.dll",
        "msvcr100.dll",
        "msvcr90d.dll",
        "msvcr90.dll",
    ):
        crt_handle = GetModuleHandle(crt_name.encode("ascii"))
        if not crt_handle:
            continue

        crt_dll = ctypes.CDLL(crt_name, handle=crt_handle)

        # _CRT_ERROR = 1, _CRT_ASSERT = 2, _CRTDBG_MODE_FILE = 1,
        # _CRTDBG_FILE_STDERR = (_HFILE)(-5).
        _CrtSetReportFile = getattr(crt_dll, "_CrtSetReportFile", None)
        if _CrtSetReportFile is not None:
            _CrtSetReportFile.argtypes = (ctypes.c_int, ctypes.c_void_p)
            _CrtSetReportFile.restype = ctypes.c_void_p
            file_stderr = ctypes.c_void_p(-5)
            _CrtSetReportFile(1, file_stderr)
            _CrtSetReportFile(2, file_stderr)

        _CrtSetReportMode = getattr(crt_dll, "_CrtSetReportMode", None)
        if _CrtSetReportMode is not None:
            _CrtSetReportMode.argtypes = (ctypes.c_int, ctypes.c_int)
            _CrtSetReportMode.restype = ctypes.c_int
            _CrtSetReportMode(1, 1)
            _CrtSetReportMode(2, 1)

        _set_abort_behavior = getattr(crt_dll, "_set_abort_behavior", None)
        if _set_abort_behavior is not None:
            _set_abort_behavior.argtypes = (ctypes.c_uint, ctypes.c_uint)
            _set_abort_behavior.restype = ctypes.c_uint
            _set_abort_behavior(0, 0x1 | 0x2)

        # _OUT_TO_STDERR = 1 routes CRT assertion/abort messages to stderr in GUI apps.
        _set_error_mode = getattr(crt_dll, "_set_error_mode", None)
        if _set_error_mode is not None:
            _set_error_mode.argtypes = (ctypes.c_int,)
            _set_error_mode.restype = ctypes.c_int
            _set_error_mode(1)


def disableWindowsCrashDialogs(force):
    """Suppress Windows crash and debug CRT modal dialogs in unattended runs.

    Notes:
        Leaves dialogs enabled when a native debugger is attached or when
        'NUITKA_NO_CRASH_DIALOGS' is set to '0'. Otherwise activates when
        'force' is True, 'NUITKA_NO_CRASH_DIALOGS' is set to a non-empty value,
        or stderr is not a TTY. Empty 'NUITKA_NO_CRASH_DIALOGS' is treated the
        same as unset because Windows environment blocks do not preserve empty
        values across child processes.

    Args:
        force: Suppress even when stderr is a TTY (unless opted out or a
            debugger is attached).

    Returns:
        True if suppression was activated, False otherwise.
    """
    if not isWin32Windows():
        return False

    env_value = os.getenv("NUITKA_NO_CRASH_DIALOGS")
    if env_value == "0":
        return False

    if (
        not force
        and not env_value
        and sys.stderr is not None
        and not getattr(sys.stderr, "closed", False)
        and hasattr(sys.stderr, "isatty")
        and sys.stderr.isatty()
    ):
        return False

    kernel32 = ctypes.WinDLL("kernel32")

    IsDebuggerPresent = kernel32.IsDebuggerPresent
    IsDebuggerPresent.argtypes = ()
    IsDebuggerPresent.restype = ctypes.c_int
    if IsDebuggerPresent():
        return False

    # SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX.
    # Windows child processes inherit the process error mode.
    error_mode = 0x0001 | 0x0002 | 0x8000
    SetErrorMode = kernel32.SetErrorMode
    SetErrorMode.argtypes = (ctypes.c_uint,)
    SetErrorMode.restype = ctypes.c_uint

    GetErrorMode = getattr(kernel32, "GetErrorMode", None)
    if GetErrorMode is not None:
        GetErrorMode.argtypes = ()
        GetErrorMode.restype = ctypes.c_uint
        SetErrorMode(GetErrorMode() | error_mode)
    else:
        # Windows XP lacks GetErrorMode, so preserve existing flags via two calls.
        previous_mode = SetErrorMode(error_mode)
        SetErrorMode(previous_mode | error_mode)

    _disableWindowsCrtDialogs(kernel32)

    return True


def getLaunchingNuitkaProcessEnvironmentValue(environment_variable_name):
    # Hack, we need this to bootstrap and it's actually living in __main__
    # module of nuitka package and renamed to where we can get at easily for
    # other uses. pylint: disable=I0021,no-name-in-module,redefined-outer-name
    from nuitka import getLaunchingNuitkaProcessEnvironmentValue

    return getLaunchingNuitkaProcessEnvironmentValue(environment_variable_name)


def isRPathUsingPlatform():
    """Does the OS have an rpath or equivalent."""
    return isElfUsingPlatform() or isMacOS()


def isElfUsingPlatform():
    """Does the OS use the ELF file format."""
    return not isWin32OrPosixWindows() and not isMacOS() and not isAIX()


def isCoffUsingPlatform():
    """Does the OS use the COFF file format."""
    return isAIX()


_counted = {}


@contextmanager
def counted(key):
    """Context manager that yields an incrementing count, starting from 1.

    Each time the same key is used, the count increments.
    """
    count = _counted.get(key, 0) + 1
    _counted[key] = count
    yield count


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
