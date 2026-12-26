#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Interface to depends.exe on Windows.

We use "depends.exe" to investigate needed DLLs of Python DLLs.

"""

import os
import re

# pylint: disable=I0021,import-error,redefined-builtin
from nuitka.__past__ import WindowsError
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.Errors import UnsupportedDependencyWalkerCall
from nuitka.options.Experimental import isExperimental
from nuitka.options.Options import (
    assumeYesForDownloads,
    getCompilationMode,
    shallAllowDownloadChecksumMismatch,
)
from nuitka.Tracing import inclusion_logger
from nuitka.utils.Download import getCachedDownload, getDownloadMode
from nuitka.utils.Execution import executeProcess, withEnvironmentVarOverridden
from nuitka.utils.FileOperations import (
    deleteFile,
    getExternalUsePath,
    getFileContentByLine,
    getNormalizedPath,
    getNormalizedPathJoin,
    getWindowsLongPathName,
    isFilenameBelowPath,
    isFilesystemEncodable,
    putTextFileContents,
    withFileLock,
)
from nuitka.utils.Utils import getArchitecture

from .DllDependenciesCommon import (
    addMissingMsvcRedistDLL,
    attemptToFindNotFoundDLL,
    isMsvcRedistDllName,
    reportMissingMsvcRedistDLLs,
    shallIgnoreMissingDLL,
)


def _getDependsExePath(message):
    if getArchitecture() == "x86":
        depends_url = "https://dependencywalker.com/depends22_x86.zip"
    else:
        depends_url = "https://dependencywalker.com/depends22_x64.zip"

    return getCachedDownload(
        name="dependency walker",
        url=depends_url,
        is_arch_specific=getArchitecture(),
        binary="depends.exe",
        unzip=True,
        flatten=True,
        specificity="",  # Note: If there ever was an update, put version here.
        message=message,
        reject="""\
Dependency Walker (https://dependencywalker.com) is not available. \
For unattended builds, use '--assume-yes-for-downloads' to allow the download.""",
        download_mode=getDownloadMode(assumeYesForDownloads()),
        allow_download_checksum_mismatch=shallAllowDownloadChecksumMismatch(),
    )


def getDependsExePath():
    """Return the path of depends.exe (for Windows).

    Will prompt the user to download if not already cached in AppData
    directory for Nuitka.
    """
    return _getDependsExePath(
        message="""\
Nuitka will make use of Dependency Walker (https://dependencywalker.com) in
'--mode=%s' on Windows to analyze the dependencies of Python extension modules."""
        % getCompilationMode()
    )


def getDependsExePathForRuntimeTracing():
    """Return the path of depends.exe for runtime tracing without parsed options."""
    return _getDependsExePath(message="""\
Nuitka will make use of Dependency Walker (https://dependencywalker.com) on
Windows to analyze the dependencies of Python extension modules.""")


def _parseDependsExeOutput2(lines):
    # Many cases to deal with, pylint: disable=too-many-branches

    result = OrderedSet()

    inside = False
    first = False

    for line in lines:
        if "| Module Dependency Tree |" in line:
            inside = True
            first = True
            continue

        if not inside:
            continue

        if "| Module List |" in line:
            break

        if "]" not in line:
            continue

        dll_filename = line[line.find("]") + 2 :].rstrip()
        dll_filename = os.path.normcase(dll_filename)

        # spell-checker: ignore SYSTEMROOT
        if isFilenameBelowPath(
            path=getNormalizedPathJoin(os.environ["SYSTEMROOT"], "WinSxS"),
            filename=dll_filename,
        ):
            continue

        # Skip DLLs that failed to load, apparently not needed anyway.
        if "E" in line[: line.find("]")]:
            continue

        # Try to find missing DLLs for PythonXY.dll and keep track of missing
        # MSVC Redist DLLs.
        if "?" in line[: line.find("]")]:
            if isMsvcRedistDllName(dll_filename):
                addMissingMsvcRedistDLL(dll_filename)

            # One exception are "PythonXY.DLL", we try to find them from
            # Windows folder.
            if dll_filename.startswith("python") and dll_filename.endswith(".dll"):
                dll_filename = attemptToFindNotFoundDLL(dll_filename)

                if dll_filename is None:
                    continue
            else:
                continue

        # The executable itself is of course exempted. We cannot check its path
        # because depends.exe mistreats unicode paths.
        if first:
            first = False
            continue

        dll_filename = os.path.abspath(dll_filename)

        # Ignore errors trying to resolve the filename. Sometimes Chinese
        # directory paths do not resolve to long filenames.
        try:
            dll_filename = getWindowsLongPathName(dll_filename)
        except WindowsError:
            pass

        dll_name = os.path.basename(dll_filename)

        if shallIgnoreMissingDLL(dll_name):
            continue

        assert os.path.isfile(dll_filename), (dll_filename, line)

        result.add(getNormalizedPath(os.path.normcase(dll_filename)))

    return result


def parseDependsExeOutput(filename):
    return _parseDependsExeOutput2(getFileContentByLine(filename, encoding="latin1"))


_re_loaded_file_line = re.compile(
    r'^(?:\d\d:\d\d:\d\d\.\d\d\d: )?Loaded "(?P<filename>[^"]+)" at address 0x[0-9A-Fa-f]+'
)


def parseDependsExeLoadedFiles(filename):
    """Parse the profiling log of a "depends.exe" output for loaded files.

    Notes:
        Only files that were actually loaded while profiling are in the log,
        e.g. delay loaded DLLs appear only if they are really used. The
        module tree however resolves names of dependencies using its search
        order, and is not used here for that reason.

    Args:
        filename: The name of the "depends.exe" text output file.

    Returns:
        Tuple of filenames loaded at runtime.
    """

    result = OrderedSet()

    for line in getFileContentByLine(filename, encoding="latin1"):
        # Lines have a format like this:
        # 00:00:00.531: Loaded "c:\...\ICUUC77.DLL" at address 0x... by
        # thread 1.  Successfully hooked module.
        match = _re_loaded_file_line.match(line)

        if match is not None:
            result.add(match.group("filename"))

    return result


def isDependsExePathSupported(path, encoding):
    """Check if a path can be handled by 'depends.exe'.

    Args:
        path: Path to be checked.
        encoding: The ANSI encoding used by the tool, e.g. 'mbcs'.

    Returns:
        bool: True if the path can be handled, False otherwise.

    Notes:
        The tool is an ANSI program of the Visual C++ 6 era, using the
        byte-wise case conversion functions '_strlwr' and '_strupr' of
        'msvcrt.dll' on paths, which are not DBCS aware. A DBCS
        character with a trail byte in the ASCII letter ranges is
        converted to a different character, e.g. the CP932 bytes
        "83 66 83 58 83 4E 7E 31" are changed to
        "83 66 83 78 83 6E 7E 31", and then no longer resolve.
    """
    try:
        path.encode("ascii")
    except UnicodeError:
        pass
    else:
        return True

    for character in path:
        try:
            character_encoded = character.encode(encoding)
        except UnicodeError:
            # Cannot be received by the ANSI tool at all.
            return False

        for byte_value in bytearray(character_encoded)[1:]:
            if 0x41 <= byte_value <= 0x5A or 0x61 <= byte_value <= 0x7A:
                return False

    return True


def getDependsExeSourceDirectory(source_dir):
    """Return an external build directory usable by the legacy scanner."""

    source_dir = getExternalUsePath(source_dir)

    if not isDependsExePathSupported(path=source_dir, encoding="mbcs"):
        raise UnsupportedDependencyWalkerCall(source_dir)

    return source_dir


def detectDLLsWithDependsExe(binary_filename, source_dir, scan_dirs):
    source_dir = getDependsExeSourceDirectory(source_dir)
    temp_base_name = os.path.basename(binary_filename)

    if not isFilesystemEncodable(temp_base_name):
        temp_base_name = "dependency_walker"

    dwp_filename = getNormalizedPathJoin(source_dir, temp_base_name + ".dwp")
    output_filename = getNormalizedPathJoin(source_dir, temp_base_name + ".depends")

    # "depends.exe" cannot handle some non-ASCII paths, and worse, would
    # then just not find the dependencies in them, so the caller must use
    # a different dependency tool for those paths.
    scan_dirs = [getExternalUsePath(scan_dir) for scan_dir in scan_dirs]

    for path in [
        getExternalUsePath(binary_filename),
        dwp_filename,
        output_filename,
    ] + scan_dirs:
        if not isDependsExePathSupported(path=path, encoding="mbcs"):
            raise UnsupportedDependencyWalkerCall(path)

    # User query should only happen once if at all.
    with withFileLock(
        "Finding out dependency walker path and creating DWP file for %s"
        % binary_filename
    ):
        depends_exe = getDependsExePath()

        # Note: Do this under lock to avoid forked processes to hold
        # a copy of the file handle on Windows.
        putTextFileContents(
            dwp_filename,
            contents="""\
SxS
%(scan_dirs)s
""" % {"scan_dirs": "\n".join("UserDir %s" % dirname for dirname in scan_dirs)},
        )

    with withEnvironmentVarOverridden("PATH", ""):
        # TODO: At least exit code should be checked, output goes to a filename,
        # but errors might be interesting potentially.
        _process_result = executeProcess(
            command=(
                depends_exe,
                "-c",
                "-ot%s" % output_filename,
                "-d:%s" % dwp_filename,
                "-f1",
                "-pa1",
                "-ps1",
                getExternalUsePath(binary_filename),
            ),
            external_cwd=True,
        )

    if not os.path.exists(output_filename):
        return inclusion_logger.sysexit(
            "Error, 'depends.exe' failed to produce expected output for binary '%s'."
            % binary_filename
        )

    result = parseDependsExeOutput(output_filename)

    if isExperimental("keep-dependency-walker-files"):
        inclusion_logger.info(
            "Keeping dependency walker output '%s' and configuration '%s'."
            % (output_filename, dwp_filename)
        )
    else:
        deleteFile(output_filename, must_exist=True)
        deleteFile(dwp_filename, must_exist=True)

    reportMissingMsvcRedistDLLs()

    return result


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
