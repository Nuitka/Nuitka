#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""C level PGO handling in Nuitka."""

import os

from nuitka.build.SconsUtils import getSconsCompilerUsed, getSconsReportValue
from nuitka.options.Options import getPgoArgs
from nuitka.OutputDirectories import (
    getClangPgoProfileFilename,
    getMsvcPgoPgcFilename,
    getMsvcPgoPgdFilename,
    getPgoRunExecutable,
    getSourceDirectoryPath,
)
from nuitka.Tracing import general, pgo_logger
from nuitka.utils.Execution import (
    callProcess,
    executeCompiledBinary,
    withEnvironmentVarOverridden,
    withEnvironmentVarsOverridden,
)
from nuitka.utils.FileOperations import (
    deleteFile,
    getExternalUsePath,
    getNormalizedPathJoin,
    hasFilenameExtension,
    listDir,
    withTemporaryDirectory,
)


def configureCPgoSconsOptions(scons_options):
    if (
        scons_options["target_os"] == "Win32"
        and scons_options.get("clang_mode") != "true"
    ):
        # MSVC normally writes its profile database next to the executable. That
        # directory can be discarded between the two PGO builds.
        scons_options["pgo_pgd_filename"] = getMsvcPgoPgdFilename()
    else:
        scons_options["pgo_clang_profile_filename"] = getClangPgoProfileFilename()


def _runProfiledBinary(pgo_executable):
    if not os.path.isfile(pgo_executable):
        return general.sysexit(
            "Error, failed to produce PGO binary '%s'" % pgo_executable
        )

    return executeCompiledBinary(
        args=[getExternalUsePath(pgo_executable)] + getPgoArgs(),
        shell=False,
        logger=pgo_logger,
    )


def _deleteMsvcPGOFiles(pgo_mode):
    assert (
        getSconsCompilerUsed(getSourceDirectoryPath(onefile=False, create=False))
        == "MSVC"
    )

    msvc_pgc_filename = getMsvcPgoPgcFilename()
    deleteFile(msvc_pgc_filename, must_exist=False)

    if pgo_mode == "use":
        deleteFile(getMsvcPgoPgdFilename(), must_exist=False)

    return msvc_pgc_filename


def _runClangPgoBinary(pgo_executable, profile_filename, profile_tool):
    deleteFile(profile_filename, must_exist=False)

    with withTemporaryDirectory(logger=pgo_logger, prefix="nuitka-pgo-") as temp_dir:
        # A training workload can start several copies of the profiling binary.
        with withEnvironmentVarOverridden(
            "LLVM_PROFILE_FILE", getNormalizedPathJoin(temp_dir, "%p.profraw")
        ):
            exit_code_pgo = _runProfiledBinary(pgo_executable)

        raw_profiles = [
            path
            for path, name in listDir(temp_dir)
            if hasFilenameExtension(name, ".profraw")
        ]

        if not raw_profiles:
            return exit_code_pgo, False

        command = [profile_tool]
        if profile_tool == "/usr/bin/xcrun":
            command.append("llvm-profdata")

        command += ["merge", "-o", profile_filename] + raw_profiles

        if callProcess(command) != 0:
            return pgo_logger.sysexit("Error, failed to merge Clang C PGO profiles.")

    return exit_code_pgo, os.path.isfile(profile_filename)


def runCPgoBinary(scons_options):
    # Note: For exit codes, we do not insist on anything yet, maybe we could point it out
    # or ask people to make scripts that buffer these kinds of errors, and take an error
    # instead as a serious failure.

    general.info(
        "Running created binary to produce C level PGO information:", style="blue"
    )

    pgo_executable = getPgoRunExecutable()
    source_dir = getSourceDirectoryPath(onefile=False, create=False)
    compiler_used = getSconsCompilerUsed(source_dir)
    clang_pgo_tool = getSconsReportValue(source_dir, "clang_pgo_tool")

    if compiler_used == "MSVC":
        msvc_pgc_filename = _deleteMsvcPGOFiles(pgo_mode="generate")

        with withEnvironmentVarsOverridden(
            {
                "PATH": getSconsReportValue(
                    source_dir=source_dir,
                    key="PATH",
                ),
                # MSVC writes the ".pgc" files next to the profiled binary by
                # default, but the build directory is where they belong.
                "VCPROFILE_PATH": getExternalUsePath(source_dir),
            }
        ):
            exit_code_pgo = _runProfiledBinary(pgo_executable)

        pgo_data_collected = os.path.exists(msvc_pgc_filename)
    elif clang_pgo_tool is not None:
        exit_code_pgo, pgo_data_collected = _runClangPgoBinary(
            pgo_executable=pgo_executable,
            profile_filename=scons_options["pgo_clang_profile_filename"],
            profile_tool=clang_pgo_tool,
        )
    else:
        exit_code_pgo = _runProfiledBinary(pgo_executable)

        # gcc file suffix, spell-checker: ignore gcda
        gcc_constants_pgo_filename = getNormalizedPathJoin(
            source_dir,
            "__constants.gcda",
        )

        pgo_data_collected = os.path.exists(gcc_constants_pgo_filename)

    if exit_code_pgo != 0:
        pgo_logger.warning("""\
Error, the C PGO compiled program error exited. Make sure it works \
fully before using '--pgo-c' option.""")

    if not pgo_data_collected:
        return pgo_logger.sysexit("""\
Error, no C PGO compiled program did not produce expected information, \
did the created binary run at all?""")

    pgo_logger.info("Successfully collected C level PGO information.", style="blue")


def cleanCPgoProfiles():
    source_dir = getSourceDirectoryPath(onefile=False, create=False)

    if getSconsCompilerUsed(source_dir) == "MSVC":
        _deleteMsvcPGOFiles(pgo_mode="use")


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
