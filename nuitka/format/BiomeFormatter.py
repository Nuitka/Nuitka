#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Automatic formatting of JSON files."""

import os

from nuitka.utils.Download import getCachedDownload, getDownloadMode
from nuitka.utils.Execution import check_call, getNullOutput
from nuitka.utils.FileOperations import (
    addFileExecutablePermission,
    getFilenameNextTo,
)
from nuitka.utils.Utils import getArchitecture, getOS

_biome_path = None


def _getBiomeBinaryPath(assume_yes_for_downloads):
    """Downloads and returns the path to the biome executable.

    Args:
        assume_yes_for_downloads: bool - if tools should be downloaded automatically

    Returns:
        str or None: path to the biome executable or None if not supported
    """
    # Many branches used to map OS and arch and we got to give up more often
    # pylint: disable=too-many-branches,too-many-return-statements

    # singleton, pylint: disable=global-statement
    global _biome_path

    if _biome_path is not None:
        return _biome_path

    os_name = getOS()
    architecture = getArchitecture()

    if os_name == "Linux":
        if architecture == "x86_64":
            arch_name = "x64"
        elif architecture == "arm64":
            arch_name = "arm64"
        else:
            return None
        binary_name = "biome-linux-%s" % arch_name
    elif os_name == "Windows":
        if architecture == "x86_64":
            arch_name = "x64"
        elif architecture == "x86":
            # 32-bit Python might run on 64-bit OS. Biome does not provide ia32 builds,
            # so we explicitly check if the host allows x64 execution.
            #
            # Strange variable name, but it's what Windows uses. spell-checker: ignore ARCHITEW
            if (
                os.getenv("PROCESSOR_ARCHITEW6432") == "AMD64"
                or os.getenv("PROCESSOR_ARCHITECTURE") == "AMD64"
            ):
                arch_name = "x64"
            else:
                return None
        elif architecture == "arm64":
            arch_name = "arm64"
        else:
            return None
        binary_name = "biome-win32-%s.exe" % arch_name
    elif os_name == "Darwin":
        if architecture == "x86_64":
            arch_name = "x64"
        elif architecture == "arm64":
            arch_name = "arm64"
        else:
            return None
        binary_name = "biome-darwin-%s" % arch_name
    else:
        return None

    version = "2.2.4"
    url = (
        "https://github.com/biomejs/biome/releases/download/%%40biomejs%%2Fbiome%%40%s/%s"
        % (
            version,
            binary_name,
        )
    )

    _biome_path = getCachedDownload(
        name="biome",
        url=url,
        is_arch_specific=getArchitecture(),
        specificity=version,
        binary=os.path.basename(url),
        unzip=False,
        flatten=False,
        message="Nuitka will make use of 'biome' to format JSON files.",
        reject=None,
        download_mode=getDownloadMode(assume_yes_for_downloads),
        allow_download_checksum_mismatch=False,
    )

    if _biome_path is not None:
        addFileExecutablePermission(_biome_path)

    return _biome_path


def formatJsonFile(filename, assume_yes_for_downloads):
    """Format a JSON file using the biome formatter.

    Args:
        filename: str - path to the JSON file
        assume_yes_for_downloads: bool - if tools should be downloaded automatically
    """
    # Many tools work on files, and when they do, they need to be told to
    # treat it as a JSON file.
    biome_path = _getBiomeBinaryPath(assume_yes_for_downloads=assume_yes_for_downloads)

    if biome_path:
        command = (
            biome_path,
            "format",
            "--write",
            "--json-formatter-expand=always",
            "--json-formatter-indent-style=space",
            "--log-level=warn",
            "--config-path=%s"
            % getFilenameNextTo(path=__file__, filename="biome.json"),
            "--",
            filename,
        )

        with getNullOutput() as null_output:
            check_call(command, stdout=null_output)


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
