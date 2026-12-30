#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Pack distribution folders into a single file."""

import os
import subprocess
import sys

from nuitka.build.SconsInterface import (
    applyPreprocessorSymbols,
    asBoolStr,
    cleanSconsDirectory,
    getCommonSconsOptions,
    provideStaticSourceFilesOnefile,
    runScons,
)
from nuitka.build.SconsSourceIndex import createSourceFilesIndex
from nuitka.build.SconsUtils import getSconsReportValue
from nuitka.options.Options import (
    getJobLimit,
    getOnefileTempDirSpec,
    getProgressBar,
    getResourceMode,
    getWindowsSplashScreen,
    isLowMemory,
    isOnefileTempDirMode,
    isRemoveBuildDir,
    shallNotCompressOnefile,
    shallTraceExecution,
)
from nuitka.OutputDirectories import (
    getResultFullpath,
    getSourceDirectoryExternalUsePath,
    getSourceDirectoryPath,
)
from nuitka.plugins.Hooks import (
    getBuildDefinitions,
    onBootstrapBinary,
    onGeneratedSourceCode,
    onOnefileFinished,
    writeExtraCodeFiles,
)
from nuitka.PostProcessing import (
    executePostProcessingResources,
    stripMacOSZigBinarySymbols,
)
from nuitka.PythonVersions import (
    getZstandardSupportingVersions,
    python_version,
)
from nuitka.States import states
from nuitka.Tracing import onefile_logger
from nuitka.utils.Execution import withEnvironmentVarsOverridden
from nuitka.utils.FileOperations import (
    appendFileToFile,
    areSamePaths,
    getExternalUsePath,
    getFileSize,
    makeContainingPath,
    removeDirectory,
)
from nuitka.utils.InstalledPythons import findInstalledPython
from nuitka.utils.Json import writeJsonToFilename
from nuitka.utils.SharedLibraries import (
    cleanupHeaderForAndroid,
    removeMacOSUnwindTableSections,
    shallRemoveMacOSUnwindTableSections,
)
from nuitka.utils.Signing import addMacOSCodeSignature
from nuitka.utils.Utils import (
    isAndroidBasedLinux,
    isMacOS,
    isWin32OrPosixWindows,
    isWin32Windows,
)
from nuitka.utils.WindowsPEFiles import clearWindowsPECheckSum

from .DllDependenciesWin32 import shallIncludeWindowsRuntimeDLLs
from .IncludedDataFiles import getIncludedDataFiles
from .IncludedEntryPoints import (
    getStandaloneEntryPoints,
    getStandaloneMainEntryPoint,
)


def packDistFolderToOnefile(dist_dir):
    """Pack distribution to onefile, i.e. a single file that is directly executable."""

    onefile_output_filename = getResultFullpath(onefile=True, real=True)
    start_binary = getResultFullpath(onefile=False, real=True)

    packDistFolderToOnefileBootstrap(
        onefile_output_filename=onefile_output_filename,
        dist_dir=dist_dir,
        start_binary=start_binary,
    )

    onOnefileFinished(onefile_output_filename)


def _runOnefileScons(onefile_compression, onefile_payload_size):
    scons_options, env_values = getCommonSconsOptions()

    source_dir = getSourceDirectoryPath(onefile=True, create=False)

    # Let plugins do their thing for onefile mode too.
    writeExtraCodeFiles(onefile=True)
    provideStaticSourceFilesOnefile(source_dir=source_dir)
    createSourceFilesIndex(source_dir=source_dir)
    onGeneratedSourceCode(source_dir=source_dir, onefile=True)

    scons_options["result_exe"] = getResultFullpath(onefile=True, real=False)
    scons_options["debug_mode"] = asBoolStr(states.is_debug)
    scons_options["trace_mode"] = asBoolStr(shallTraceExecution())
    scons_options["onefile_splash_screen"] = asBoolStr(
        getWindowsSplashScreen() is not None
    )
    scons_options["onefile_compression"] = asBoolStr(onefile_compression)
    if isWin32Windows() and shallIncludeWindowsRuntimeDLLs():
        scons_options["onefile_windows_static_runtime"] = asBoolStr(True)

    env_values["_NUITKA_ONEFILE_TEMP_SPEC"] = getOnefileTempDirSpec()
    env_values["_NUITKA_ONEFILE_HAS_PAYLOAD_BOOL"] = "1" if hasOnefilePayload() else "0"
    env_values["_NUITKA_ONEFILE_PAYLOAD_SIZE_INT"] = str(onefile_payload_size)

    main_filename_in_payload = hasOnefilePayloadMainEntry()

    if not main_filename_in_payload:
        env_values["_NUITKA_ONEFILE_MAIN_FILENAME"] = (
            getStandaloneMainEntryPoint().dest_path
        )

    resource_mode = getResourceMode(onefile=True)

    if resource_mode is not None:
        scons_options["resource_mode"] = resource_mode

    # Allow plugins to build definitions.
    env_values.update(getBuildDefinitions())

    applyPreprocessorSymbols(scons_options, onefile=True)

    result = runScons(
        scons_options=scons_options,
        env_values=env_values,
        scons_filename="Onefile.scons",
        source_dir=source_dir,
        source_dir_external=getSourceDirectoryExternalUsePath(
            onefile=True,
            create=False,
        ),
    )

    # Exit if compilation failed.
    if not result:
        onefile_logger.sysexit("Error, onefile bootstrap binary build failed.")


_compressor_python = None


def hasOnefilePayload():
    return True


def hasOnefilePayloadMainEntry():
    # Folder mode inherently separates the main entry point from any potential payload
    return "copy" in getStandaloneMainEntryPoint().tags


def getCompressorPython():
    # User may disable it.
    if shallNotCompressOnefile():
        return None

    global _compressor_python  # singleton, pylint: disable=global-statement

    if _compressor_python is None:
        _compressor_python = findInstalledPython(
            python_versions=getZstandardSupportingVersions(),
            module_specs="compression.zstd|zstandard>=0.15",
        )

        if _compressor_python is None:
            if python_version < 0x350:
                onefile_logger.warning("""\
Onefile mode cannot compress without 'zstandard' module installed on \
another discoverable Python >= 3.5 on your system.""")
            else:
                onefile_logger.warning("""\
Onefile mode cannot compress without 'zstandard' package installed You \
probably should depend on 'Nuitka[onefile]' rather than 'Nuitka' which \
among other things depends on it.""")

    return _compressor_python


def runOnefileCompressor(
    compressor_python, dist_dir, onefile_output_filename, start_binary, expected_files
):
    file_checksums = not isOnefileTempDirMode()
    win_path_sep = isWin32OrPosixWindows()

    if compressor_python is None or areSamePaths(
        compressor_python.getPythonExe(), sys.executable
    ):
        from nuitka.tools.onefile_compressor.OnefileCompressor import (
            attachOnefilePayload,
        )

        attachOnefilePayload(
            dist_dir=dist_dir,
            onefile_output_filename=onefile_output_filename,
            start_binary=start_binary,
            include_start_binary=hasOnefilePayloadMainEntry(),
            expect_compression=compressor_python is not None,
            file_checksums=file_checksums,
            debug_mode=states.is_debug,
            win_path_sep=win_path_sep,
            low_memory=isLowMemory(),
            job_limit=getJobLimit(),
            expected_files=expected_files,
        )
    else:
        expected_files_filename = os.path.join(
            getSourceDirectoryPath(onefile=True, create=False), "expected_files.json"
        )
        writeJsonToFilename(expected_files_filename, expected_files)

        onefile_compressor_path = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "tools", "onefile_compressor")
        )

        if not os.path.isfile(os.path.join(onefile_compressor_path, "__main__.py")):
            return onefile_logger.sysexit(
                """\
Error, the onefile compressor is missing from the Nuitka installation at '%s'. \
This can happen when Nuitka is changed while a compilation is running, e.g. by \
an update. Please re-install Nuitka and re-run the compilation."""
                % onefile_compressor_path
            )

        mapping = {
            "NUITKA_PACKAGE_HOME": os.path.dirname(
                os.path.abspath(sys.modules["nuitka"].__path__[0])
            )
        }

        mapping["NUITKA_PROGRESS_BAR"] = getProgressBar()

        onefile_logger.info(
            "Using external Python '%s' to compress the payload."
            % compressor_python.getPythonExe()
        )

        with withEnvironmentVarsOverridden(mapping):
            try:
                subprocess.check_call(
                    [
                        compressor_python.getPythonExe(),
                        onefile_compressor_path,
                        dist_dir,
                        getExternalUsePath(onefile_output_filename, only_dirname=True),
                        start_binary,
                        str(hasOnefilePayloadMainEntry()),
                        str(file_checksums),
                        str(states.is_debug),
                        str(win_path_sep),
                        str(isLowMemory()),
                        str(getJobLimit()),
                        expected_files_filename,
                    ],
                    shell=False,
                )
            except OSError:
                return onefile_logger.sysexit(
                    "Error, failed to execute the onefile compressor with '%s'."
                    % compressor_python.getPythonExe()
                )
            except subprocess.CalledProcessError as e:
                return onefile_logger.sysexit(
                    """\
Error, the onefile compressor failed with exit status %d. This can happen when \
anti-virus software prevents it from running, or when the Nuitka installation \
is changed while a compilation is running, e.g. by an update. Please re-run \
the compilation without modifying Nuitka, and report a bug if this persists."""
                    % e.returncode
                )


def _postProcessBootstrapBinary(onefile_output_filename):
    if shallRemoveMacOSUnwindTableSections():
        removeMacOSUnwindTableSections(onefile_output_filename)

    stripMacOSZigBinarySymbols(
        filename=onefile_output_filename,
        source_dir=getSourceDirectoryPath(onefile=True, create=False),
    )

    if isWin32Windows():
        executePostProcessingResources(
            result_filename=onefile_output_filename, manifest=None, onefile=True
        )

    if isAndroidBasedLinux():
        cleanupHeaderForAndroid(onefile_output_filename)

    onBootstrapBinary(onefile_output_filename)


def packDistFolderToOnefileBootstrap(onefile_output_filename, dist_dir, start_binary):
    onefile_logger.info("Creating single file from dist folder, this may take a while.")

    onefile_logger.info("Running bootstrap binary compilation via Scons.")

    # Cleanup first.
    source_dir = getSourceDirectoryPath(onefile=True, create=True)
    cleanSconsDirectory(source_dir)

    # Used only in some configurations
    onefile_payload_filename = os.path.join(source_dir, "blobs", "__payload.bin")
    makeContainingPath(onefile_payload_filename)

    # Now need to append to payload it, potentially compressing it.
    compressor_python = getCompressorPython()

    # The payload is optional, there might be none at all.
    has_payload = hasOnefilePayload()
    onefile_payload_size = 0

    if has_payload:
        expected_files = []
        for data_file in getIncludedDataFiles():
            if "copy" in data_file.tags and "external" not in data_file.tags:
                expected_files.append(data_file.dest_path)

        for entry_point in getStandaloneEntryPoints():
            if "copy" in entry_point.tags:
                expected_files.append(entry_point.dest_path)

        expected_files = tuple(expected_files)

        runOnefileCompressor(
            compressor_python=compressor_python,
            dist_dir=dist_dir,
            onefile_output_filename=onefile_payload_filename,
            start_binary=start_binary,
            expected_files=expected_files,
        )

        onefile_payload_size = getFileSize(onefile_payload_filename)

    # Create the bootstrap binary for unpacking.
    _runOnefileScons(
        onefile_compression=compressor_python is not None,
        onefile_payload_size=onefile_payload_size,
    )

    _postProcessBootstrapBinary(onefile_output_filename)

    # The payload may have to be attached to the executable instead of being
    # embedded, due to limits of the executable file format, as decided on
    # during the Scons build.
    if getSconsReportValue(source_dir, "resource_mode", default="absent") == "overlay":
        onefile_logger.info("Attaching payload to the onefile executable.")

        appendFileToFile(
            source_path=onefile_payload_filename,
            dest_path=onefile_output_filename,
        )

        # PE OptionalHeader.CheckSum covers the entire file including any
        # appended overlay, so the pre-overlay checksum is now invalid and
        # MapFileAndCheckSum cannot map multi-GB overlays on 32-bit Windows.
        if isWin32Windows():
            clearWindowsPECheckSum(
                filename=onefile_output_filename,
                logger=onefile_logger,
            )

    if isMacOS():
        addMacOSCodeSignature(
            filenames=[onefile_output_filename], entitlements_filename=None
        )

    if isRemoveBuildDir():
        onefile_logger.info("Removing onefile build directory '%s'." % source_dir)

        removeDirectory(
            path=source_dir,
            logger=onefile_logger,
            ignore_errors=False,
            extra_recommendation=None,
        )
        assert not os.path.exists(source_dir)
    else:
        onefile_logger.info("Keeping onefile build directory '%s'." % source_dir)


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
