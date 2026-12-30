#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nuitka watch main part.

This tool is used to monitor effect of PyPI changes on Nuitka and effect
of Nuitka changes on PyPI packages.
"""

import os
import subprocess
import sys
from contextlib import contextmanager

from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.options.CommandLineOptionsTools import makeOptionsParser
from nuitka.PythonFlavors import isAnacondaPython, isMSYS2MingwPython
from nuitka.PythonVersions import getTestExecutionPythonVersions
from nuitka.reports.CompilationReportReader import (
    getCompilationOutputBinary,
    getCompilationPythonVersion,
    parseCompilationReport,
    wasCompilationSuccessful,
)
from nuitka.tools.testing.Common import extractNuitkaVersionFromFilePath
from nuitka.Tracing import OurLogger
from nuitka.TreeXML import convertFileToXML
from nuitka.utils.Execution import (
    check_call,
    check_output,
    executeProcess,
    withEnvironmentVarsOverridden,
)
from nuitka.utils.FileOperations import (
    deleteFile,
    getFileContents,
    getFileContentsHash,
    getNormalizedAbsolutePath,
    getNormalizedPath,
    getUserInputNormalizedAbsolutePath,
    getUserInputNormalizedPath,
    listDir,
    makePath,
    putTextFileContents,
    relpath,
    removeDirectory,
    withDirectoryChange,
)
from nuitka.utils.Hashing import getStringHash
from nuitka.utils.InstalledPythons import findPythons
from nuitka.utils.Utils import isLinux, isMacOS, isWin32Windows
from nuitka.utils.Yaml import parseYaml
from nuitka.Version import parseNuitkaVersionToTuple

from .Conda import (
    getCondaRunCommand,
    updateCondaEnvironmentFile,
    updateCondaEnvironmentLockFile,
)
from .GitHub import createNuitkaWatchPR
from .Pacman import updatePacmanFile, updatePacmanLockFile
from .Pipenv import (
    updatePipenvFile,
    updatePipenvLockFile,
    withPipenvEnvironment,
)

watch_logger = OurLogger("", base_style="blue")


def _getNuitkaFlavor(binary_filename):
    version_output = check_output(
        [sys.executable, binary_filename, "--update-check=never", "--version"],
        logger=watch_logger,
    )

    for line in version_output.splitlines():
        if line.startswith(b"Commercial: "):
            if line == b"Commercial: None":
                return "standard"

            return "commercial"

    return watch_logger.sysexit(
        "Error, no commercial version information in output of '%s'." % binary_filename
    )


def _compareNuitkaVersions(version_a, version_b, consider_rc):
    if not consider_rc:
        version_a = version_a.split("rc")[0]
        version_b = version_b.split("rc")[0]

    return parseNuitkaVersionToTuple(version_a) < parseNuitkaVersionToTuple(version_b)


def scanCases(path):
    candidate = os.path.join(path, "case.yml")

    if os.path.exists(candidate):
        yield candidate

    for case_dir_full, _case_name in listDir(path):
        if os.path.isdir(case_dir_full):
            for case in scanCases(case_dir_full):
                yield case


def selectPythons(python_version_req, anaconda, msys2_mingw64):
    for installed_python_for_version in installed_pythons.values():
        for installed_python in installed_python_for_version:
            if anaconda and not installed_python.isAnacondaPython():
                continue

            if msys2_mingw64 and not installed_python.isMSYS2MingwPython():
                continue

            # We trust the case yaml files, pylint: disable=eval-used
            if python_version_req is not None and not eval(
                python_version_req,
                None,
                {"python_version": installed_python.getHexVersion()},
            ):
                continue

            yield installed_python
            break


def _findPythons(python_version):
    found_pythons = findPythons(
        python_version,
        module_specs="pipenv",
    )

    if not found_pythons:
        return watch_logger.sysexit("""\
Error, no usable Python %s installation with the 'pipenv' module found. \
Nuitka-Watch requires pipenv; install it for Python %s or adjust PATH so \
the intended interpreter is found.""" % (python_version, python_version))

    return found_pythons


def selectOS(os_values):
    # Need to move the Anaconda/MSYS2 handling into options of installed Pythons
    # return driven, pylint: disable=too-many-branches,too-many-return-statements

    for value in os_values:
        if value not in (
            "Linux",
            "Win32",
            "macOS",
            "Win32-MSYS2",
            "Win32-Anaconda",
            "Linux-Anaconda",
            "macOS-Anaconda",
        ):
            watch_logger.sysexit("Illegal value for OS: %s" % value)

    # TODO: Once installed python detects MSYS2 and Anaconda, we should remove
    # this in favor of passed options that allow flavors or not.
    if isLinux():
        if isAnacondaPython():
            if "Linux-Anaconda" in os_values:
                return "Linux-Anaconda"

            return None
        elif "Linux" in os_values:
            return "Linux"
    if isWin32Windows():
        if isMSYS2MingwPython():
            if "Win32-MSYS2" in os_values:
                return "Win32-MSYS2"

            return None
        elif isAnacondaPython():
            if "Win32-Anaconda" in os_values:
                return "Win32-Anaconda"
        elif "Win32" in os_values:
            return "Win32"
    if isMacOS():
        if isAnacondaPython():
            if "macOS-Anaconda" in os_values:
                return "macOS-Anaconda"
        elif "macOS" in os_values:
            return "macOS"

    return None


def _runCompiledCase(report_filename):
    compilation_report = parseCompilationReport(report_filename)

    binary_filename = getCompilationOutputBinary(
        compilation_report=compilation_report,
        prefixes=(("${cwd}", os.getcwd()),),
    )

    env = {
        "NUITKA_LAUNCH_TOKEN": "1",
        "NUITKA_TEST_INTERACTIVE": "0",
    }

    with withEnvironmentVarsOverridden(env):
        process_result = executeProcess(
            [binary_filename],
            timeout=5 * 60,
        )

    with open("compiled-stdout.txt", "wb") as output:
        output.write(process_result.stdout)
    with open("compiled-stderr.txt", "wb") as output:
        output.write(process_result.stderr)

    if process_result.exit_code == 0:
        deleteFile("compiled-exit.txt", must_exist=False)
    else:
        putTextFileContents(
            filename="compiled-exit.txt",
            contents=str(process_result.exit_code),
        )

        watch_logger.sysexit(
            "Error, failed to execute %s with code %d."
            % (binary_filename, process_result.exit_code)
        )


def _compileCase(
    case_data, case_dir, installed_python, lock_filename, pipenv_environment, jobs
):
    preferred_package_type = installed_python.getPreferredPackageType()

    extra_options = []

    if preferred_package_type == "pip":
        run_command = [
            installed_python.getPythonExe(),
            "-m",
            "pipenv",
            "run",
            "python",
        ]
    elif preferred_package_type == "pacman":
        run_command = ["python"]

        extra_options.append("--disable-ccache")
    elif preferred_package_type == "conda":
        run_command = getCondaRunCommand(
            installed_python=installed_python, case_data=case_data
        )
    else:
        assert False, preferred_package_type

    if jobs is not None:
        extra_options.append("--jobs=%s" % jobs)

    if installed_python.getHexVersion() >= 0x3E0:
        extra_options.append("--devel-no-bytecode-to-compiled-fallback")

    nuitka_extra_options = os.getenv("NUITKA_EXTRA_OPTIONS")

    if nuitka_extra_options:
        extra_options.extend(nuitka_extra_options.split())

    report_filename = "compilation-report.xml"

    report_user_options = [
        "--report-user-provided=pipenv_hash=%s" % getFileContentsHash(lock_filename),
        "--report-user-provided=case_hash=%s"
        % getFileContentsHash(os.path.join(case_dir, case_data["filename"])),
    ]

    if case_data.get("version") is not None:
        report_user_options.append(
            "--report-user-provided=case_version=%s" % case_data["version"]
        )

    if nuitka_extra_options:
        report_user_options.append(
            "--report-user-provided=nuitka_extra_options=%s"
            % _getNuitkaExtraOptionsHash(nuitka_extra_options)
        )

    check_call(
        run_command
        + [
            nuitka_binary,
            relpath(os.path.join(case_dir, case_data["filename"])),
            "--assume-yes-for-downloads",
            "--remove-output",
            "--update-check=never",
            "--report=%s" % report_filename,
            "--report-diffable",
        ]
        + report_user_options
        + extra_options,
        env=pipenv_environment,
        logger=watch_logger,
    )

    if case_data["interactive"] == "no":
        _runCompiledCase(report_filename)


@contextmanager
def _withUpdatedCaseLock(
    installed_python,
    case_data,
    reset_pipenv,
    no_pipenv_update,
    result_path,
):
    preferred_package_type = installed_python.getPreferredPackageType()

    makePath(result_path)

    with withDirectoryChange(result_path):
        if preferred_package_type == "pip":
            pipenv_filename = updatePipenvFile(
                installed_python=installed_python,
                case_data=case_data,
            )

            lock_filename = updatePipenvLockFile(
                logger=watch_logger,
                installed_python=installed_python,
                pipenv_filename_full=os.path.abspath(pipenv_filename),
                no_pipenv_update=no_pipenv_update,
            )

            with withPipenvEnvironment(
                logger=watch_logger,
                installed_python=installed_python,
                lock_filename=lock_filename,
                reset_pipenv=reset_pipenv,
            ) as pipenv_environment:
                yield lock_filename, pipenv_environment
        elif preferred_package_type == "pacman":
            updatePacmanFile(
                installed_python=installed_python,
                case_data=case_data,
            )

            lock_filename = updatePacmanLockFile(logger=watch_logger)
            yield os.path.abspath(lock_filename), None
        elif preferred_package_type == "conda":
            updateCondaEnvironmentFile(
                installed_python=installed_python,
                case_data=case_data,
            )

            lock_filename = updateCondaEnvironmentLockFile(
                logger=watch_logger,
                installed_python=installed_python,
                case_data=case_data,
            )
            yield os.path.abspath(lock_filename), None
        else:
            assert False, preferred_package_type


def _getReportUserDataValue(report_root, key):
    user_data = report_root.find("user-data")
    if user_data is not None:
        value = user_data.find(key)
        if value is not None:
            return value.text
    return None


def _getNuitkaExtraOptionsHash(nuitka_extra_options):
    if not nuitka_extra_options:
        return None

    return getStringHash(nuitka_extra_options)


def _getReportCommandLineOptions(report_root):
    command_line = report_root.find("command_line")
    if command_line is None:
        return set()

    return set(
        option.attrib["value"]
        for option in command_line.findall("option")
        if "value" in option.attrib
    )


def _hasChangedNuitkaExtraOptions(old_report_root, nuitka_extra_options):
    current_hash = _getNuitkaExtraOptionsHash(nuitka_extra_options)
    old_hash = _getReportUserDataValue(old_report_root, "nuitka_extra_options")

    if old_hash is not None:
        return old_hash != current_hash

    # Older reports predate the user data entry; use the recorded command
    # line to tell whether the options were already active.
    if not nuitka_extra_options:
        return False

    old_options = _getReportCommandLineOptions(old_report_root)

    return any(option not in old_options for option in nuitka_extra_options.split())


def _isCompilationNeeded(
    case_data,
    case_dir,
    lock_filename,
    old_report_root,
    nuitka_update_mode,
    installed_python,
):
    if old_report_root is None:
        return True

    existing_hash = getFileContentsHash(lock_filename)
    old_report_root_hash = _getReportUserDataValue(old_report_root, "pipenv_hash")

    case_filename = os.path.join(case_dir, case_data["filename"])
    existing_case_hash = getFileContentsHash(case_filename)
    old_case_hash = _getReportUserDataValue(old_report_root, "case_hash")

    existing_case_version = case_data.get("version")
    old_case_version = _getReportUserDataValue(old_report_root, "case_version")

    old_nuitka_version = old_report_root.attrib["nuitka_version"]

    if nuitka_update_mode == "force":
        need_compile = True
    elif nuitka_update_mode != "newer":
        need_compile = False
    elif _compareNuitkaVersions(old_nuitka_version, nuitka_version, consider_rc=True):
        need_compile = True
    elif existing_hash != old_report_root_hash:
        watch_logger.info(
            "Recompilation with identical Nuitka for '%s' due to changed pipfile."
            % lock_filename
        )

        need_compile = True
    elif existing_case_hash != old_case_hash:
        watch_logger.info(
            "Recompilation with identical Nuitka for '%s' due to changed case program."
            % case_filename
        )

        need_compile = True
    elif (
        existing_case_version is not None
        and str(existing_case_version) != old_case_version
    ):
        watch_logger.info(
            "Recompilation with identical Nuitka for '%s' due to changed case version."
            % case_filename
        )

        need_compile = True
    elif old_nuitka_version != nuitka_version:
        watch_logger.info(
            "Skipping compilation of old Nuitka %s result with Nuitka %s for '%s'."
            % (old_nuitka_version, nuitka_version, lock_filename)
        )

        need_compile = False
    elif _hasChangedNuitkaExtraOptions(
        old_report_root=old_report_root,
        nuitka_extra_options=os.getenv("NUITKA_EXTRA_OPTIONS"),
    ):
        watch_logger.info(
            "Recompilation with identical Nuitka for '%s' due to changed Nuitka extra options."
            % lock_filename
        )

        need_compile = True
    elif getCompilationPythonVersion(old_report_root) not in (
        None,
        installed_python.getPythonFullVersion(),
    ):
        watch_logger.info(
            "Recompilation with identical Nuitka for '%s' due to changed Python (%s -> %s)."
            % (
                lock_filename,
                getCompilationPythonVersion(old_report_root),
                installed_python.getPythonFullVersion(),
            )
        )

        need_compile = True
    elif not wasCompilationSuccessful(old_report_root):
        need_compile = True
    else:
        watch_logger.info(
            "Skipping compilation with identical Nuitka for '%s'." % lock_filename
        )

        need_compile = False

    return need_compile


def _updateCase(
    case_dir,
    case_data,
    reset_pipenv,
    no_pipenv_update,
    nuitka_update_mode,
    installed_python,
    result_path,
    jobs,
):
    # We trust the case yaml files, pylint: disable=eval-used
    wait_for_req = case_data.get("wait_for", "False")
    if eval(
        wait_for_req,
        None,
        {
            "python_version": installed_python.getHexVersion(),
            "win32": isWin32Windows(),
            "linux": isLinux(),
            "macos": isMacOS(),
        },
    ):
        try:
            with _withUpdatedCaseLock(
                installed_python=installed_python,
                case_data=case_data,
                reset_pipenv=True,
                no_pipenv_update=False,
                result_path=result_path,
            ):
                pass
        except subprocess.CalledProcessError:
            watch_logger.info("  ... wait_for not yet met, skipping.")
            removeDirectory(
                path=result_path,
                logger=watch_logger,
                ignore_errors=True,
                extra_recommendation="",
            )
            return
        else:
            return watch_logger.sysexit(
                "Error, test case '%s' has 'wait_for' condition '%s' now met for Python %s. "
                "The wait_for can be dropped."
                % (case_dir, wait_for_req, installed_python.getPythonVersion())
            )

    lock_completed = False

    try:
        with _withUpdatedCaseLock(
            installed_python=installed_python,
            case_data=case_data,
            reset_pipenv=reset_pipenv,
            no_pipenv_update=no_pipenv_update,
            result_path=result_path,
        ) as (lock_filename, pipenv_environment):
            lock_completed = True

            old_report_root = convertFileToXML("compilation-report.xml")

            need_compile = _isCompilationNeeded(
                case_data=case_data,
                case_dir=case_dir,
                lock_filename=lock_filename,
                old_report_root=old_report_root,
                nuitka_update_mode=nuitka_update_mode,
                installed_python=installed_python,
            )

            if not need_compile and os.path.exists("compiled-exit.txt"):
                watch_logger.info(
                    "Enforcing compilation of compiled program that failed to run."
                )
                need_compile = True

            if need_compile:
                _compileCase(
                    case_data=case_data,
                    case_dir=case_dir,
                    installed_python=installed_python,
                    lock_filename=lock_filename,
                    pipenv_environment=pipenv_environment,
                    jobs=jobs,
                )
    except subprocess.CalledProcessError as e:
        if lock_completed:
            raise

        e.nuitka_watch_case = case_data.get("case", case_dir)  # type: ignore[attr-defined]
        e.nuitka_watch_python = installed_python.getPythonVersion()  # type: ignore[attr-defined]
        e.nuitka_watch_result_path = result_path  # type: ignore[attr-defined]
        watch_logger.warning(
            "Failed to lock/update for case '%s' with Python %s at '%s': %s"
            % (e.nuitka_watch_case, e.nuitka_watch_python, result_path, e)
        )
        raise


def updateCase(
    case_dir, case_data, reset_pipenv, no_pipenv_update, nuitka_update_mode, jobs
):
    case_name = case_data["case"]

    watch_logger.info("Consider '%s' ... " % case_name)

    # Wrong OS maybe.
    os_name = selectOS(case_data["os"])
    if os_name is None:
        watch_logger.info("  ... not on this OS")
        return

    nuitka_min_version = case_data.get("nuitka")

    # Too old Nuitka version maybe.
    if nuitka_min_version is not None and _compareNuitkaVersions(
        nuitka_version, nuitka_min_version, consider_rc=False
    ):
        watch_logger.info("  ... not for this Nuitka version")
        return

    selected_pythons = tuple(
        selectPythons(
            anaconda="Anaconda" in os_name,
            msys2_mingw64="MSYS2" in os_name,
            python_version_req=case_data.get("python_version_req"),
        )
    )

    if not selected_pythons:
        watch_logger.info("  ... no suitable Python installations")
        return

    # For all relevant Pythons applicable to this case.
    for installed_python in selectPythons(
        anaconda="Anaconda" in os_name,
        msys2_mingw64="MSYS2" in os_name,
        python_version_req=case_data.get("python_version_req"),
    ):
        watch_logger.info("Consider with Python %s." % installed_python)

        result_path = getNormalizedPath(
            "result/%(nuitka_flavor)s/%(case_name)s/%(python_version)s-%(os_name)s"
            % {
                "case_name": case_name,
                "nuitka_flavor": nuitka_flavor,
                "os_name": os_name,
                "python_version": installed_python.getPythonVersion(),
            }
        )

        _updateCase(
            case_dir=case_dir,
            case_data=case_data,
            reset_pipenv=reset_pipenv,
            no_pipenv_update=no_pipenv_update,
            nuitka_update_mode=nuitka_update_mode,
            installed_python=installed_python,
            result_path=result_path,
            jobs=jobs,
        )


def updateCases(case_dir, reset_pipenv, no_pipenv_update, nuitka_update_mode, jobs):
    for case_data in parseYaml(
        logger=watch_logger,
        data=getFileContents("case.yml", mode="rb"),
        assume_yes_for_downloads=True,
        error_message="Error, empty (or malformed?) case.yml used.",
    ):
        updateCase(
            case_dir=case_dir,
            case_data=case_data,
            reset_pipenv=reset_pipenv,
            no_pipenv_update=no_pipenv_update,
            nuitka_update_mode=nuitka_update_mode,
            jobs=jobs,
        )


installed_pythons = OrderedDict()

nuitka_binary = None
nuitka_version = None
nuitka_flavor = None


def main():
    # Avoid localized output of compilers and tools for reproducible reports,
    # and avoid pipenv warning about a missing 'LANG' environment variable.
    # spell-checker: ignore VSLANG
    os.environ["LC_ALL"] = "C"
    os.environ["LANG"] = "C"
    os.environ["VSLANG"] = "1033"

    global nuitka_binary  # shared for all run, pylint: disable=global-statement
    nuitka_binary = os.path.normpath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "bin", "nuitka")
    )

    parser = makeOptionsParser(usage=None, epilog=None)

    parser.add_option(
        "--python-version",
        action="append",
        dest="python_versions",
        default=[],
        help="""\
Python versions to consider, by default all supported versions in descending order or in given order.""",
    )

    parser.add_option(
        "--nuitka-binary",
        action="store",
        dest="nuitka_binary",
        default=nuitka_binary,
        help="""\
Nuitka binary to compile with. Defaults to one near the nuitka-watch usage.""",
    )

    parser.add_option(
        "--reset-pipenv",
        action="store_true",
        dest="reset_pipenv",
        default=False,
        help="""\
Recreate each shared virtualenv for the selected Python and lock file once per
Watch run instead of reusing the existing cache entry. Default %default.""",
    )

    parser.add_option(
        "--no-pipenv-update",
        action="store_true",
        dest="no_pipenv_update",
        default=False,
        help="""\
Do not update the pipenv environment. Best to see only effect of Nuitka update. Default %default.""",
    )

    parser.add_option(
        "--nuitka-update-mode",
        action="store",
        choices=("newer", "force", "never"),
        dest="nuitka_update_mode",
        default="newer",
        help="""\
Recompile even if the versions seems not changed. Default %default.""",
    )

    parser.add_option(
        "--pr",
        action="store",
        dest="nuitka_pr_mode",
        default=None,
        help="""\
PR to create. Default not making a PR.""",
    )

    parser.add_option(
        "--jobs",
        action="store",
        dest="jobs",
        default=None,
        help="""\
Argument for jobs, in order to be nice use negative values
to reserve cores.""",
    )

    options, positional_args = parser.parse_args()

    assert len(positional_args) <= 1, positional_args

    if positional_args:
        base_dir = getUserInputNormalizedPath(positional_args[0])

        if not os.path.isdir(base_dir):
            watch_logger.sysexit("Error, '%s' is not a directory" % base_dir)

    else:
        base_dir = os.getcwd()

    for python_version in options.python_versions or reversed(
        getTestExecutionPythonVersions()
    ):
        installed_pythons[python_version] = _findPythons(
            python_version=python_version,
        )

    nuitka_binary = getUserInputNormalizedAbsolutePath(options.nuitka_binary)
    assert os.path.exists(nuitka_binary)

    global nuitka_version  # singleton, pylint: disable=global-statement
    nuitka_version = extractNuitkaVersionFromFilePath(
        os.path.join(os.path.dirname(nuitka_binary), "..", "nuitka", "Version.py")
    )

    global nuitka_flavor  # singleton, pylint: disable=global-statement
    nuitka_flavor = _getNuitkaFlavor(nuitka_binary)

    watch_logger.info(
        "Working with Nuitka %s (%s flavor)." % (nuitka_version, nuitka_flavor)
    )

    base_dir = getNormalizedAbsolutePath(base_dir)

    if options.nuitka_pr_mode is not None:
        pr_category, pr_description = options.nuitka_pr_mode.split(",")
    else:
        pr_category = pr_description = None

    with withDirectoryChange(base_dir):
        for case_filename in scanCases(base_dir):
            case_relpath = relpath(case_filename, start=base_dir)

            watch_logger.info(
                "Consider watch cases from Yaml file '%s'." % case_relpath
            )

            with withDirectoryChange(os.path.dirname(case_filename)):
                updateCases(
                    case_dir=os.path.dirname(case_filename),
                    reset_pipenv=options.reset_pipenv,
                    no_pipenv_update=options.no_pipenv_update,
                    nuitka_update_mode=options.nuitka_update_mode,
                    jobs=options.jobs,
                )

        if pr_category is not None:
            createNuitkaWatchPR(category=pr_category, description=pr_description)


if __name__ == "__main__":
    main()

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
