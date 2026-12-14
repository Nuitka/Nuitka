#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Python version specifics.

This abstracts the Python version decisions. This makes decisions based on
the numbers, and attempts to give them meaningful names. Where possible it
should attempt to make run time detections.

"""

import __future__

import ctypes
import gc
import os
import re
import sys

from nuitka.__past__ import subprocess
from nuitka.States import states


def getSupportedPythonVersions():
    """Officially supported Python versions for Nuitka."""

    return (
        "2.6",
        "2.7",
        "3.4",
        "3.5",
        "3.6",
        "3.7",
        "3.8",
        "3.9",
        "3.10",
        "3.11",
        "3.12",
        "3.13",
        "3.14",
        "3.15",
    )


def getNotYetSupportedPythonVersions():
    """Versions known to not work at all (yet)."""
    return ()


def getPartiallySupportedPythonVersions():
    """Partially supported Python versions for Nuitka."""
    return ("3.16",)


def getZstandardSupportingVersions():
    result = getSupportedPythonVersions() + getPartiallySupportedPythonVersions()

    # Exclude Python versions not supported by zstandard.
    result = tuple(
        version for version in result if version not in ("2.6", "2.7", "3.4")
    )

    return result


def getSconsSupportingVersions():
    result = getSupportedPythonVersions() + getPartiallySupportedPythonVersions()

    result = tuple(version for version in result if version not in ("3.4",))

    if os.name == "nt":
        result = tuple(version for version in result if version not in ("2.7", "2.6"))

    return result


def getTestExecutionPythonVersions():
    return (
        getSupportedPythonVersions()
        + getPartiallySupportedPythonVersions()
        + getNotYetSupportedPythonVersions()
    )


# Make somewhat sure we keep these ones consistent
assert len(
    set(
        getPartiallySupportedPythonVersions()
        + getNotYetSupportedPythonVersions()
        + getSupportedPythonVersions()
    )
) == len(
    getPartiallySupportedPythonVersions()
    + getNotYetSupportedPythonVersions()
    + getSupportedPythonVersions()
)


def getSupportedPythonVersionStr():
    supported_python_versions = getSupportedPythonVersions()

    supported_python_versions_str = repr(supported_python_versions)[1:-1]
    supported_python_versions_str = re.sub(
        r"(.*),(.*)$", r"\1, or\2", supported_python_versions_str
    )

    return supported_python_versions_str


def _getPythonVersion():
    big, major, minor = sys.version_info[0:3]

    return big * 256 + major * 16 + min(15, minor)


python_version = _getPythonVersion()

python_version_short = tuple(sys.version_info[:2])
python_version_full = tuple(sys.version_info[:3])
python_version_full_str = ".".join(str(s) for s in sys.version_info[0:3])
python_version_str = ".".join(str(s) for s in sys.version_info[0:2])

python_release_level = sys.version_info[3]


def isRunningInInterpreter():
    return not hasattr(sys.modules.get("__main__"), "__compiled__")


def is32BitPython():
    return sys.maxsize < 2**32


# TODO: Move error construction helpers to separate node making helpers module.
def getErrorMessageDebugAssignment():
    """Error message of the concrete Python for assignment to '__debug__'."""

    if not hasattr(getErrorMessageDebugAssignment, "result"):
        try:
            # We are doing this on purpose, to get the exception.
            # pylint: disable=exec-used
            exec("__debug__ = 1", {})
        except SyntaxError as e:
            getErrorMessageDebugAssignment.result = e.msg
        else:
            return sys.exit("Error, cannot detect expected error message.")

    return getErrorMessageDebugAssignment.result


def getErrorMessageDebugDeletion():
    """Error message of the concrete Python for deletion of '__debug__'.

    Returns:
        The error message, or None if the deletion is allowed.
    """

    if not hasattr(getErrorMessageDebugDeletion, "result"):
        result = None

        try:
            # We are doing this on purpose, to get the exception.
            # pylint: disable=exec-used
            exec("del __debug__", {"__debug__": None})
        except SyntaxError as e:
            result = e.msg
        getErrorMessageDebugDeletion.result = result

    return getErrorMessageDebugDeletion.result


def getErrorMessageExecWithNestedFunction():
    """Error message of the concrete Python in case an exec occurs in a
    function that takes a closure variable.
    """

    assert python_version < 0x300

    # Need to use "exec" to detect the syntax error, pylint: disable=W0122

    try:
        exec("""
def f():
   exec ""
   def nested():
      return closure""")
    except SyntaxError as e:
        return e.message.replace("'f'", "'%s'")


def getSourceDecodeErrorReason(source_filename, decode_error):
    """Get the source decode error reason for Python 3 source files.

    Args:
        source_filename: The source file that failed to decode.
        decode_error: The UnicodeDecodeError from the failed read attempt.

    Returns:
        The error reason string matching CPython's output for the version.
    """
    if python_version >= 0x3E7:
        # Python 3.14.7+ reports the full UnicodeDecodeError message with
        # the byte position relative to the seek point after encoding
        # detection, not absolute from file start. This was a bugfix
        # backport to Python 3.14.
        import tokenize

        with open(source_filename, "rb") as source_file:
            readline_func = source_file.readline

            encoding, _lines = tokenize.detect_encoding(readline_func)

            pos = source_file.tell()
            if pos > 0:
                pos -= 1

            source_file.seek(pos)
            remaining = source_file.read()

        try:
            remaining.decode(encoding)
        except UnicodeDecodeError as e:
            return str(e)

    return "encoding problem: %s" % decode_error.encoding


def getSourceDecodeErrorReason2(source_filename):
    if not isRunningInInterpreter():
        return "decoding error"

    process = subprocess.Popen(
        args=(sys.executable, source_filename),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    _stdout, stderr = process.communicate()

    for line in reversed(stderr.splitlines()):
        if line.startswith(b"SyntaxError:"):
            return line.split(b": ", 1)[1].decode("ascii")

    sys.exit(
        "Error, failed to detect source decode error reason for '%s', stderr was: %r"
        % (source_filename, stderr)
    )


def getComplexCallSequenceErrorTemplate():
    if not hasattr(getComplexCallSequenceErrorTemplate, "result"):
        try:
            # We are doing this on purpose, to get the exception.
            # pylint: disable=not-an-iterable,not-callable
            f = None
            f(*None)
        except TypeError as e:
            result = (
                e.args[0]
                .replace("NoneType object", "%s")
                .replace("NoneType", "%s")
                .replace("None ", "%s ")
            )
            getComplexCallSequenceErrorTemplate.result = result
        else:
            sys.exit("Error, cannot detect expected error message.")

    return getComplexCallSequenceErrorTemplate.result


def getComplexCallMappingErrorTemplate():
    if not hasattr(getComplexCallMappingErrorTemplate, "result"):
        try:
            # We are doing this on purpose, to get the exception.
            # pylint: disable=not-a-mapping,not-callable
            f = None
            f(**None)
        except TypeError as e:
            result = (
                e.args[0]
                .replace("NoneType object", "%s")
                .replace("NoneType", "%s")
                .replace("None ", "%s ")
            )
            getComplexCallMappingErrorTemplate.result = result
        else:
            sys.exit("Error, cannot detect expected error message.")

    return getComplexCallMappingErrorTemplate.result


def getUnboundLocalErrorErrorTemplate():
    if not hasattr(getUnboundLocalErrorErrorTemplate, "result"):
        try:
            # pylint: disable=exec-used
            exec("""
def f():
    del _f
f()
""")
        except UnboundLocalError as e:
            result = e.args[0].replace("_f", "%s")
            getUnboundLocalErrorErrorTemplate.result = result
        else:
            sys.exit("Error, cannot detect expected error message.")

    return getUnboundLocalErrorErrorTemplate.result


def getUnboundLocalErrorMessage(variable_name):
    """Get the UnboundLocalError message for a variable name.

    Args:
        variable_name: Name of the variable.

    Returns:
        Message text, either CPython compatible or plain.
    """

    if states.is_full_compat:
        return getUnboundLocalErrorErrorTemplate() % variable_name

    return "local variable referenced before assignment"


def getDictFromkeysNoArgErrorMessage():
    try:
        dict.fromkeys()
    except TypeError as e:
        return e.args[0]


_needs_set_literal_reverse_insertion = None


def needsSetLiteralReverseInsertion():
    """For Python3, until Python3.5 ca. the order of set literals was reversed."""
    # Cached result, pylint: disable=global-statement
    global _needs_set_literal_reverse_insertion

    if _needs_set_literal_reverse_insertion is None:
        try:
            value = eval("{1,1.0}.pop()")  # pylint: disable=eval-used
        except SyntaxError:
            _needs_set_literal_reverse_insertion = False
        else:
            _needs_set_literal_reverse_insertion = type(value) is float

    return _needs_set_literal_reverse_insertion


def needsDuplicateArgumentColOffset():
    if python_version < 0x353:
        return False
    else:
        return True


def getRunningPythonDllHandle():
    # We trust ctypes internals here, pylint: disable=protected-access
    # spell-checker: ignore pythonapi
    return ctypes.pythonapi._handle


def getRunningPythonDLLPath():
    from nuitka.utils.SharedLibraries import (
        getWindowsRunningProcessModuleFilename,
    )

    return getWindowsRunningProcessModuleFilename(getRunningPythonDllHandle())


def getTargetPythonDLLPath():
    dll_path = getRunningPythonDLLPath()

    from nuitka.options.Options import shallUsePythonDebug

    if dll_path.endswith("_d.dll"):
        if not shallUsePythonDebug():
            dll_path = dll_path[:-6] + ".dll"

        if not os.path.exists(dll_path):
            sys.exit("Error, cannot switch to non-debug Python, not installed.")

    else:
        if shallUsePythonDebug():
            dll_path = dll_path[:-4] + "_d.dll"

        if not os.path.exists(dll_path):
            sys.exit("Error, cannot switch to debug Python, not installed.")

    return dll_path


def isStaticallyLinkedPython():
    # On Windows, there is no way to detect this from sysconfig.
    if os.name == "nt":
        return ctypes.pythonapi is None

    try:
        import sysconfig
    except ImportError:
        # Cannot detect this properly for Python 2.6, but we don't care much
        # about that anyway.
        return False

    result = sysconfig.get_config_var("Py_ENABLE_SHARED") == 0

    return result


def getPythonABI(python_debug):
    if hasattr(sys, "abiflags"):
        abiflags = sys.abiflags

        # spell-checker: ignore getobjects
        if python_debug or hasattr(sys, "getobjects"):
            # Keep CPython's ABI flag order: "dm" for 3.7, "td" for free-threaded builds.
            if "d" not in abiflags:
                if "t" in abiflags:
                    abiflags = abiflags + "d"
                else:
                    abiflags = "d" + abiflags
    else:
        abiflags = ""

    return abiflags


def getFutureModuleKeys():
    result = [
        "unicode_literals",
        "absolute_import",
        "division",
        "print_function",
        "generator_stop",
        "nested_scopes",
        "generators",
        "with_statement",
    ]

    if hasattr(__future__, "barry_as_FLUFL"):
        result.append("barry_as_FLUFL")
    if hasattr(__future__, "annotations"):
        result.append("annotations")

    return result


def getImportlibSubPackages():
    result = []
    if python_version >= 0x270:
        import importlib
        import pkgutil

        for module_info in pkgutil.walk_packages(importlib.__path__):
            result.append(module_info[1])

    return result


def isDebugPython():
    """Is this a debug build of Python."""
    return hasattr(sys, "gettotalrefcount")


def getInstalledPythonRegistryPaths(version):
    """Yield all Pythons as found in the Windows registry."""
    # Windows only code,
    # pylint: disable=I0021,import-error,redefined-builtin
    from nuitka.__past__ import WindowsError

    if str is bytes:
        import _winreg as winreg  # type: ignore # pylint: disable=I0021,import-error,no-name-in-module
    else:
        import winreg  # type: ignore # pylint: disable=I0021,import-error,no-name-in-module

    for hkey_branch in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for arch_key in (0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            for suffix in "", "-32", "-arm64":
                try:
                    key = winreg.OpenKey(
                        hkey_branch,
                        r"SOFTWARE\Python\PythonCore\%s%s\InstallPath"
                        % (version, suffix),
                        0,
                        winreg.KEY_READ | arch_key,
                    )

                    install_dir = os.path.normpath(winreg.QueryValue(key, ""))
                except WindowsError:
                    pass
                else:
                    candidate = os.path.normpath(
                        os.path.join(install_dir, "python.exe")
                    )

                    if os.path.exists(candidate):
                        yield candidate


def getTkInterVersion():
    """Get the tk-inter version or None if not installed."""
    try:
        if str is bytes:
            return str(__import__("Tkinter").TkVersion)
        else:
            return str(__import__("tkinter").TkVersion)
    except (ImportError, AttributeError):
        # A partially removed tkinter installation imports as an empty
        # namespace package, so the version attribute is missing.
        return None


def getModuleLinkerLibs():
    """Get static link libraries needed."""
    try:
        import sysconfig
    except ImportError:
        return []
    else:
        # static link libraries might be there, spell-checker: ignore modlibs
        result = []

        for entry in (sysconfig.get_config_var("MODLIBS") or "").split():
            if entry.startswith("-l:"):
                entry = entry[2:]

                if entry not in result:
                    result.append(entry)

        # On musl (and some BSDs), gettext is provided by an external libintl
        # rather than libc, so static libpython's _locale module needs '-lintl'.
        if "-lintl" in (sysconfig.get_config_var("LIBS") or "").split():
            result.append("intl")

        return result


def isFreeThreadedPython():
    return python_version >= 0x3D0 and (
        sys.flags.gil != 1 or "free-threading build" in sys.version
    )


def isPythonWithGil():
    if not isFreeThreadedPython():
        return True

    return bool(sys.flags.gil)


def hasWorkingFreeGc():
    if python_version < 0x370:
        return False

    # CPython 3.13.0 free-threaded builds corrupt object state when freezing,
    # see gh-126312, fixed in 3.13.1. The free-threaded GC is used also when
    # the GIL gets enabled at runtime.
    if (3, 13, 0) <= python_version_full < (3, 13, 1):
        return not isFreeThreadedPython()

    return True


def freezeGc():
    if hasWorkingFreeGc():
        gc.freeze()


def unfreezeGc():
    if hasWorkingFreeGc():
        gc.unfreeze()


def getSitePackageCandidateNames():
    """Get the list of site package candidate names."""
    return ("site-packages", "dist-packages", "vendor-packages")


def isPythonIdentifier(name):
    """
    Check if a string is a valid Python identifier.
    """
    # Python 3 has isidentifier, Python 2 does not.
    if str is not bytes:
        return name.isidentifier()

    return bool(re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", name))


def getRecommendedSupportedVersion():
    return "3.15"


def getRecommendedWorkingVersion():
    return "3.13"


def getRecommendedCommercialVersion():
    return "3.13"


def displayRecommendedVersion(kind):
    if kind == "supported":
        print(getRecommendedSupportedVersion())
    elif kind == "working":
        print(getRecommendedWorkingVersion())
    elif kind == "commercial":
        print(getRecommendedCommercialVersion())
    else:
        assert False, kind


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
