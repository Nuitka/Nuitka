#!/usr/bin/env python
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Runner for distutils integration

Tests for example packages demonstrating that wheel creation with Nuitka
is compatible to standard packaging tools.

"""

import os
import sys

# Find nuitka package relative to us. The replacement is for POSIX python
# and Windows paths on command line.
sys.path.insert(
    0,
    os.path.normpath(
        os.path.join(
            os.path.dirname(os.path.abspath(__file__.replace("\\", os.sep))), "..", ".."
        )
    ),
)

# isort:start

import subprocess

from nuitka.reports.CompilationReportReader import (
    getCompilationOutputBinary,
    parseCompilationReport,
)
from nuitka.tools.environments.Virtualenv import (
    NuitkaCalledProcessError,
    withVirtualenv,
)
from nuitka.tools.testing.Common import (
    createSearchMode,
    getPythonBinary,
    my_print,
    reportSkip,
    scanDirectoryForTestCaseFolders,
    setup,
    test_logger,
)
from nuitka.tools.testing.OutputComparison import compareOutput
from nuitka.utils.Execution import wrapCommandForDebuggerForSubprocess
from nuitka.utils.FileOperations import (
    deleteFile,
    getFileContents,
    putTextFileContents,
    removeDirectory,
)
from nuitka.utils.Utils import getArchitecture, isMacOS
from nuitka.utils.Zipfiles import getZipFile


def _adaptPyProjectFile(case_dir, variant):
    assert variant in ("cpython", "nuitka"), variant

    source_filename = "pyproject.%s.toml" % variant

    pyproject_filename = os.path.join(case_dir, "pyproject.toml")

    contents = getFileContents(os.path.join(case_dir, source_filename)).replace(
        "file:../../..",
        "file:%s"
        % (
            os.path.abspath(os.path.join(case_dir, "..", "..", "..")).replace("\\", "/")
        ),
    )

    extra_options = []
    nuitka_extra_options = os.getenv("NUITKA_EXTRA_OPTIONS")

    if nuitka_extra_options and variant == "nuitka":
        extra_options.extend(nuitka_extra_options.split())

    if extra_options:
        extra_option_lines = []

        for extra_option in extra_options:
            assert extra_option.startswith("--"), extra_option

            if "=" not in extra_option:
                extra_option += "=true"

            extra_option_lines.append(extra_option)

        contents_lines = contents.splitlines()

        try:
            insert_at = contents_lines.index("[tool.nuitka]") + 1
        except ValueError:
            contents_lines.append("[tool.nuitka]")
            insert_at = len(contents_lines)

        contents_lines[insert_at:insert_at] = extra_option_lines

        contents = "\n".join(contents_lines) + "\n"

    putTextFileContents(
        filename=pyproject_filename,
        contents=contents,
    )

    return pyproject_filename


def installBuildTools(venv, filename, is_nuitka):
    install_command = "pip install "

    if is_nuitka:
        install_command += "setuptools "

    install_command += "build "

    if "_uv_" in filename:
        install_command += "uv_build"
    elif "_poetry_" in filename:
        install_command += "poetry-core"
    else:
        install_command += "setuptools wheel"

    venv.runCommand(
        install_command,
        style="test-prepare",
    )


def _checkMacOSWheelTag(wheel_filename):
    if not isMacOS():
        return

    wheel_tag = "-".join(os.path.basename(wheel_filename)[:-4].rsplit("-", 3)[1:])
    assert wheel_tag.endswith("_" + getArchitecture()), wheel_tag

    with getZipFile(
        zip_path=wheel_filename, error_exit=True, logger=test_logger
    ) as wheel_file:
        for filename in wheel_file.namelist():
            if filename.endswith(".dist-info/WHEEL"):
                metadata = wheel_file.read(filename).decode("ascii")
                assert "Tag: " + wheel_tag in metadata.splitlines(), metadata
                break
        else:
            assert False, wheel_filename


def _getWheelPayload(wheel_filename):
    with getZipFile(
        zip_path=wheel_filename, error_exit=True, logger=test_logger
    ) as wheel_file:
        return set(
            name
            for name in wheel_file.namelist()
            if ".dist-info/" not in name and not name.endswith("/")
        )


def _handleNamespaceWheelPair(python_version, nuitka_dir, filename):
    if python_version < (3,):
        reportSkip("Namespace packages require Python 3.", ".", filename)
        return

    case_dir = os.path.abspath(filename)
    probe_filename = os.path.join(case_dir, "NamespacePairMain.py")

    for variant in ("cpython", "nuitka"):
        with withVirtualenv(
            "venv_namespace_" + variant, python=getPythonBinary(), logger=test_logger
        ) as venv:
            installBuildTools(
                venv=venv, filename=filename, is_nuitka=variant == "nuitka"
            )

            if variant == "nuitka":
                venv.runCommand(
                    commands=['cd "%s"' % nuitka_dir, "python setup.py install"],
                    style="test-prepare",
                    env={"PYTHONWARNINGS": "ignore"},
                )
                removeDirectory(
                    path=os.path.join(nuitka_dir, "Nuitka.egg-info"),
                    logger=test_logger,
                    ignore_errors=False,
                    extra_recommendation=None,
                )

            wheels = {}

            for part in ("one", "two"):
                project_dir = os.path.join(case_dir, part)

                for directory in ("build", "dist"):
                    removeDirectory(
                        os.path.join(project_dir, directory),
                        logger=test_logger,
                        ignore_errors=False,
                        extra_recommendation=None,
                    )

                pyproject_filename = _adaptPyProjectFile(
                    case_dir=project_dir, variant=variant
                )

                try:
                    venv.runCommand(
                        commands=[
                            'cd "%s"' % project_dir,
                            "python -m build --wheel --no-isolation",
                        ],
                        style="test-execution",
                    )
                finally:
                    deleteFile(pyproject_filename, must_exist=True)

                dist_dir = os.path.join(project_dir, "dist")
                wheels[part] = os.path.join(dist_dir, os.listdir(dist_dir)[0])

            assert not (
                _getWheelPayload(wheels["one"]) & _getWheelPayload(wheels["two"])
            )

            for first, second in (("one", "two"), ("two", "one")):
                for part in (first, second):
                    venv.runCommand('pip install --no-deps "%s"' % wheels[part])

                venv.runCommand('python "%s" both' % probe_filename)
                venv.runCommand("pip uninstall -y example-namespace-pair-%s" % second)
                venv.runCommand('python "%s" %s' % (probe_filename, first))
                venv.runCommand("pip uninstall -y example-namespace-pair-%s" % first)


def _handleCase(python_version, nuitka_dir, filename):
    # Complex stuff, pylint: disable=too-many-branches,too-many-locals,too-many-statements

    my_print("Consider distutils example: '%s'" % filename, style="blue")

    if "dependencies" in filename:
        # TODO: Dependencies are not yet supported, but need to create a virtualenv in Nuitka
        # during compilation to achieve that, but it's not done yet.
        reportSkip(
            "Skipped, dependencies are not yet supported",
            ".",
            filename,
        )
        return

    is_pyproject = "_pyproject" in filename

    if is_pyproject and python_version < (3,):
        reportSkip(
            "Skipped, pyproject cases are not for Python2",
            ".",
            filename,
        )
        return

    case_dir = os.path.join(os.getcwd(), filename)

    removeDirectory(
        os.path.join(case_dir, "build"),
        logger=test_logger,
        ignore_errors=False,
        extra_recommendation=None,
    )
    removeDirectory(
        os.path.join(case_dir, "dist"),
        logger=test_logger,
        ignore_errors=False,
        extra_recommendation=None,
    )

    with withVirtualenv(
        "venv_cpython", python=getPythonBinary(), logger=test_logger
    ) as venv:
        installBuildTools(
            venv=venv,
            filename=filename,
            is_nuitka=False,
        )

        if is_pyproject:
            pyproject_filename = _adaptPyProjectFile(
                case_dir=case_dir, variant="cpython"
            )

            venv.runCommand(
                commands=['cd "%s"' % case_dir, "python -m build"], style="test-prepare"
            )
            deleteFile(pyproject_filename, must_exist=True)
        else:
            venv.runCommand(
                commands=['cd "%s"' % case_dir, "python setup.py bdist_wheel"],
                style="test-prepare",
            )

        dist_dir = os.path.join(case_dir, "dist")

        venv.runCommand(
            'pip install "%s"' % (os.path.join(dist_dir, os.listdir(dist_dir)[0]))
        )

        runner_binary = venv.getBinaryPath("runner")
        # pylint: disable=consider-using-with

        if os.path.exists(runner_binary):
            # Need to call CPython binary for Windows.
            process = subprocess.Popen(
                args=[
                    venv.getBinaryPath("python"),
                    venv.getBinaryPath("runner"),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        else:
            assert os.path.exists(runner_binary + ".exe")

            process = subprocess.Popen(
                args=[runner_binary + ".exe"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

        stdout_cpython, stderr_cpython = process.communicate()
        exit_cpython = process.returncode

        my_print("STDOUT CPython:")
        my_print(stdout_cpython)
        my_print("STDERR CPython:")
        my_print(stderr_cpython)

        assert exit_cpython == 0, exit_cpython
        my_print("EXIT was OK.")

    removeDirectory(
        os.path.join(case_dir, "build"),
        logger=test_logger,
        ignore_errors=False,
        extra_recommendation=None,
    )
    removeDirectory(
        os.path.join(case_dir, "dist"),
        logger=test_logger,
        ignore_errors=False,
        extra_recommendation=None,
    )

    with withVirtualenv(
        "venv_nuitka", python=getPythonBinary(), logger=test_logger
    ) as venv:
        installBuildTools(
            venv=venv,
            filename=filename,
            is_nuitka=True,
        )

        venv.runCommand(
            commands=['cd "%s"' % nuitka_dir, "python setup.py install"],
            style="test-prepare",
            env={"PYTHONWARNINGS": "ignore"},
        )
        # Remove that left over from the install command.
        removeDirectory(
            path=os.path.join(nuitka_dir, "Nuitka.egg-info"),
            logger=test_logger,
            ignore_errors=False,
            extra_recommendation=None,
        )

        build_commands = []

        if not is_pyproject:
            build_commands.append("python setup.py bdist_nuitka")

        if "versioneer" not in case_dir:  # spell-checker: ignore versioneer
            build_commands.append(
                "python -m nuitka --project --mode=standalone --report=compilation-report.xml"
            )

        for command_desc in build_commands:
            # Create the wheel or standalone binary with Nuitka compilation.
            if is_pyproject:
                pyproject_filename = _adaptPyProjectFile(
                    case_dir=case_dir, variant="nuitka"
                )

                venv.runCommand(
                    commands=['cd "%s"' % case_dir, command_desc],
                    style="test-execution",
                )

                deleteFile(pyproject_filename, must_exist=True)
            else:
                venv.runCommand(
                    commands=['cd "%s"' % case_dir, command_desc],
                    style="test-execution",
                )

            if "--project" not in command_desc:
                dist_dir = os.path.join(case_dir, "dist")
                wheel_filename = os.path.join(dist_dir, os.listdir(dist_dir)[0])
                _checkMacOSWheelTag(wheel_filename)
                venv.runCommand('pip install "%s"' % wheel_filename)

                runner_binary = os.path.join(
                    venv.getVirtualenvDir(),
                    "bin" if os.name != "nt" else "scripts",
                    "runner",
                )

                # TODO: Is this something to be abstracted into a function.
                # pylint: disable=consider-using-with
                if os.path.exists(runner_binary):
                    command = [
                        os.path.join(
                            venv.getVirtualenvDir(),
                            "bin" if os.name != "nt" else "scripts",
                            "python",
                        ),
                        runner_binary,
                    ]
                else:
                    assert os.path.exists(runner_binary + ".exe")

                    command = [runner_binary + ".exe"]

                process = subprocess.Popen(
                    args=command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )

                stdout_nuitka, stderr_nuitka = process.communicate()
                exit_nuitka = process.returncode

                if exit_nuitka == -11:
                    command = wrapCommandForDebuggerForSubprocess(
                        command=command, debugger=os.getenv("NUITKA_DEBUGGER_CHOICE")
                    )

                    test_logger.warning("Rerunning due to segfault in debugger.")
                    stdout_nuitka, stderr_nuitka = process.communicate()

                    process = subprocess.Popen(
                        args=command,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )

                    stdout_nuitka, stderr_nuitka = process.communicate()

                my_print("STDOUT Nuitka:")
                my_print(stdout_nuitka)
                my_print("STDERR Nuitka:")
                my_print(stderr_nuitka)

                if exit_nuitka == -11:
                    my_print("EXIT was segfault.")
                    os._exit(2)

                assert exit_nuitka == 0, exit_nuitka
                my_print("EXIT was OK.")
            else:
                my_print("Matching output of '%s' against CPython..." % command_desc)

                compilation_report = parseCompilationReport(
                    os.path.join(case_dir, "compilation-report.xml")
                )

                binary_filename = getCompilationOutputBinary(
                    compilation_report=compilation_report,
                    prefixes=(("${cwd}", case_dir),),
                )

                process = subprocess.Popen(
                    args=[binary_filename],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )

                stdout_nuitka, stderr_nuitka = process.communicate()
                exit_nuitka = process.returncode

            exit_code_stdout = compareOutput(
                "stdout",
                stdout_cpython,
                stdout_nuitka,
                ignore_warnings=True,
                syntax_errors=True,
            )

            exit_code_stderr = compareOutput(
                "stderr",
                stderr_cpython,
                stderr_nuitka,
                ignore_warnings=True,
                syntax_errors=True,
            )

            exit_code_return = exit_cpython != exit_nuitka

            if exit_code_return:
                my_print("""\
Exit codes %d (CPython) != %d (Nuitka)""" % (exit_cpython, exit_nuitka))

            exit_code = exit_code_stdout or exit_code_stderr or exit_code_return

            if exit_code:
                sys.exit("Error, outputs differed.")

            my_print("OK, outputs matched.")


def main():
    python_version = setup(suite="distutils", needs_io_encoding=True)

    search_mode = createSearchMode()

    nuitka_dir = os.path.abspath(os.path.join(os.getcwd(), "..", ".."))

    for filename, _filename_main in scanDirectoryForTestCaseFolders("."):
        active = search_mode.consider(dirname=None, filename=filename)

        if active:
            try:
                if filename == "example_namespace_pair_pyproject_3":
                    _handleNamespaceWheelPair(python_version, nuitka_dir, filename)
                else:
                    _handleCase(python_version, nuitka_dir, filename)
            except NuitkaCalledProcessError:
                test_logger.sysexit("Error in test case '%s'." % filename)

    search_mode.finish()


if __name__ == "__main__":
    main()

#     Python test originally created or extracted from other peoples work. The
#     parts from me are licensed as below. It is at least Free Software where
#     it's copied from other people. In these cases, that will normally be
#     indicated.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
