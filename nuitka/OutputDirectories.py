#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Directories and paths to for output of Nuitka.

There are two major outputs, the build directory *.build and for
standalone mode, the *.dist folder.

A bunch of functions here are supposed to get path resolution from
this.
"""

import os

from nuitka.options.Options import (
    getOutputFilename,
    getOutputFolderName,
    getOutputPath,
    getPgoExecutable,
    getProjectName,
    isDllMode,
    isMakeOnefileDllMode,
    isOnefileMode,
    isStandaloneMode,
    shallCreateAppBundle,
    shallCreateScriptFileForExecution,
    shallMakeModule,
)
from nuitka.targets.Targets import isWasiTarget, isWin32OrPosixWindowsTarget
from nuitka.utils.FileOperations import (
    addFilenameExtension,
    changeFilenameExtension,
    getExternalUsePath,
    getNormalizedPath,
    getNormalizedPathJoin,
    hasFilenameExtension,
    isFilesystemEncodable,
    makePath,
    putTextFileContents,
    removeDirectory,
    resetDirectory,
)
from nuitka.utils.Importing import getExtensionModuleSuffix
from nuitka.utils.SharedLibraries import getDllSuffix
from nuitka.utils.Utils import isWin32Windows

_main_module = None


def _getResultBaseName(suffix):
    # If the user specified a build basename, we use that.
    build_basename = getOutputFolderName()
    if build_basename:
        return build_basename + suffix

    if _main_module is not None:
        return os.path.basename(
            getTreeFilenameWithSuffix(module=_main_module, suffix=suffix)
        )

    # Using --main-entry-point option is the only way to get here.
    return getProjectName() + suffix


def setMainModule(main_module):
    """Call this before using other methods of this module."""
    # Technically required.
    assert main_module.isCompiledPythonModule()

    # Singleton and to avoid passing this one all the time, pylint: disable=global-statement
    global _main_module
    _main_module = main_module


def hasMainModule():
    """For reporting to check if there is anything to talk about."""
    return _main_module is not None


def getMainModule():
    return _main_module


def getSourceDirectoryPath(onefile, create):
    """Return path of the build directory."""

    # Distinct build folders for onefile mode.
    if onefile:
        suffix = ".onefile-build"
    else:
        suffix = ".build"

    filename = _getResultBaseName(suffix=suffix)

    if isWin32Windows() and not isFilesystemEncodable(filename=filename):
        filename = "_nuitka_temp" + suffix

    result = getOutputPath(path=filename)

    if create:
        makePath(path=result)

        git_ignore_filename = getNormalizedPathJoin(result, ".gitignore")

        if not os.path.exists(git_ignore_filename):
            putTextFileContents(filename=git_ignore_filename, contents="*")

    return result


def getSourceDirectoryExternalUsePath(onefile, create):
    """Return externally usable path of the build directory."""

    return getExternalUsePath(getSourceDirectoryPath(onefile=onefile, create=create))


def _getStandaloneDistSuffix(bundle):
    """Suffix to use for standalone distribution folder."""

    if bundle and shallCreateAppBundle() and not isOnefileMode():
        return ".app"
    else:
        return ".dist"


def _getActualOutputFolderName(bundle):
    dist_folder_name = getOutputFolderName()

    if dist_folder_name is None:
        dist_folder_name = _getResultBaseName(
            suffix=_getStandaloneDistSuffix(bundle=bundle)
        )
    else:
        # Add the suffix if not provided by the user
        standalone_dist_suffix = _getStandaloneDistSuffix(bundle=bundle)

        if not hasFilenameExtension(
            path=dist_folder_name, extensions=standalone_dist_suffix
        ):
            dist_folder_name = changeFilenameExtension(
                path=dist_folder_name, extension=standalone_dist_suffix
            )

    return dist_folder_name


def needsStandaloneDirectoryWorkaround():
    return isWin32Windows() and not isFilesystemEncodable(
        filename=_getActualOutputFolderName(bundle=False)
    )


def getStandaloneDirectoryFolderName(bundle):
    assert isStandaloneMode()

    return _getActualOutputFolderName(bundle=bundle)


def getStandaloneDirectoryPath(bundle, real):
    assert isStandaloneMode()

    if needsStandaloneDirectoryWorkaround() and not real:
        dist_folder_name = "_nuitka_temp"
    else:
        dist_folder_name = _getActualOutputFolderName(bundle=bundle)

    result = getOutputPath(path=dist_folder_name)

    if bundle and shallCreateAppBundle() and not isOnefileMode():
        result = getNormalizedPathJoin(result, "Contents", "MacOS")

    return result


def initStandaloneDirectory(logger):
    """Reset the standalone directory, if it exists from a previous run."""
    standalone_dir = getStandaloneDirectoryPath(bundle=False, real=False)
    standalone_dir_real = getStandaloneDirectoryPath(bundle=False, real=True)

    if shallCreateAppBundle():
        resetDirectory(
            path=changeFilenameExtension(standalone_dir_real, ".app"),
            logger=logger,
            ignore_errors=True,
            extra_recommendation="Stop previous binary.",
        )

    resetDirectory(
        path=standalone_dir,
        logger=logger,
        ignore_errors=True,
        extra_recommendation="Stop previous binary.",
    )

    if standalone_dir != standalone_dir_real:
        removeDirectory(
            path=standalone_dir_real,
            logger=logger,
            ignore_errors=True,
            extra_recommendation="Stop previous binary.",
        )


def renameStandaloneDirectory(dist_dir):
    if needsStandaloneDirectoryWorkaround():
        dist_dir_real = getStandaloneDirectoryPath(bundle=True, real=True)

        os.rename(dist_dir, dist_dir_real)
        dist_dir = dist_dir_real

    return dist_dir


def getOutputBasePath(suffix):
    """Return top-level output path for an artifact with the given suffix."""
    return getOutputPath(path=_getResultBaseName(suffix=suffix))


def getResultBasePath(onefile=False, real=False):
    file_path = _getResultBaseName(suffix="")

    if isOnefileMode() and onefile:
        if shallCreateAppBundle():
            file_path = getNormalizedPathJoin(
                file_path + ".app", "Contents", "MacOS", file_path
            )

        return getOutputPath(path=file_path)
    elif isStandaloneMode() and not onefile:
        return getNormalizedPathJoin(
            getStandaloneDirectoryPath(bundle=True, real=real),
            file_path,
        )
    else:
        return getOutputPath(path=file_path)


def _getExecutableResultFullpath(result, onefile, real):
    output_filename = getOutputFilename()

    if isOnefileMode() and output_filename is not None:
        if onefile:
            result = getOutputPath(path=output_filename)
        else:
            result = getNormalizedPathJoin(
                getStandaloneDirectoryPath(bundle=True, real=real),
                os.path.basename(output_filename),
            )
    elif isStandaloneMode() and output_filename is not None:
        result = getNormalizedPathJoin(
            getStandaloneDirectoryPath(bundle=True, real=real),
            os.path.basename(output_filename),
        )
    elif output_filename is not None:
        result = getOutputPath(path=output_filename)
    elif isWasiTarget():
        result = addFilenameExtension(path=result, extension=".wasm")
    elif not isWin32OrPosixWindowsTarget() and not shallCreateAppBundle():
        result = addFilenameExtension(path=result, extension=".bin")

    if isWin32OrPosixWindowsTarget():
        result = addFilenameExtension(path=result, extension=".exe")

    if (
        not isWin32OrPosixWindowsTarget()
        and isOnefileMode()
        and not onefile
        and not isWasiTarget()
    ):
        result = addFilenameExtension(path=result, extension=".bin")

    return result


def _getDllStem():
    assert isDllMode()

    output_filename = getOutputFilename()
    if output_filename is not None:
        dll_name = os.path.basename(output_filename)
        dll_suffix = getDllSuffix()
        if hasFilenameExtension(path=dll_name, extensions=dll_suffix):
            dll_name = dll_name[: -len(dll_suffix)]

        return dll_name

    return _getResultBaseName(suffix="")


def getDllBasename():
    return _getDllStem() + getDllSuffix()


def getDllHeaderBasePath():
    return getOutputPath(path=_getDllStem())


def getResultFullpath(onefile, real):
    """Get the final output binary result full path."""

    result = getResultBasePath(onefile=onefile, real=real)

    if shallMakeModule():
        result += getExtensionModuleSuffix(preferred=True)
    elif isDllMode():
        result = getNormalizedPathJoin(
            getStandaloneDirectoryPath(bundle=False, real=real),
            getDllBasename(),
        )
    elif isMakeOnefileDllMode() and not onefile:
        result += getDllSuffix()
    else:
        result = _getExecutableResultFullpath(result=result, onefile=onefile, real=real)

    return getNormalizedPath(path=result)


def getResultRunFilename(onefile):
    result = getResultFullpath(onefile=onefile, real=True)

    if shallCreateScriptFileForExecution():
        result = changeFilenameExtension(
            path=result,
            extension=".cmd" if isWin32Windows() else ".sh",
        )

    return result


def getTreeFilenameWithSuffix(module, suffix):
    return module.getOutputFilename() + suffix


def getPgoRunExecutable():
    return getPgoExecutable() or getResultRunFilename(onefile=False)


def getPgoRunInputFilename():
    return getPgoRunExecutable() + ".nuitka-pgo"


def getMsvcPgoPgdFilename():
    """Get the MSVC PGO profile database filename.

    Returns:
        str: Filename of the PGD file in the build directory.
    """
    return getExternalUsePath(
        getNormalizedPathJoin(
            getSourceDirectoryPath(onefile=False, create=False),
            os.path.basename(getResultBasePath(onefile=False)) + ".pgd",
        ),
        only_dirname=True,
    )


def getMsvcPgoPgcFilename():
    """Get the MSVC PGO profile data filename.

    Returns:
        str: Filename of the PGC file in the build directory.
    """
    return getExternalUsePath(
        getNormalizedPathJoin(
            getSourceDirectoryPath(onefile=False, create=False),
            os.path.basename(getResultBasePath(onefile=False)) + "!1.pgc",
        ),
        only_dirname=True,
    )


def getClangPgoProfileFilename():
    """Get the absolute filename for Clang's merged PGO profile."""
    # With --debugger, the compiler runs outside the build directory.
    return getExternalUsePath(
        getNormalizedPathJoin(
            getSourceDirectoryPath(onefile=False, create=False), "__profile.profdata"
        ),
        only_dirname=True,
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
