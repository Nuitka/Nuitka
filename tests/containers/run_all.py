#!/usr/bin/env python
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Exercise the container compilation entry point using standalone and onefile.

Run explicitly, as this suite may pull and build a large number of images.
"""

import os
import sys

sys.path.insert(
    0,
    os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    ),
)

# isort:start

from nuitka.reports.CompilationReportReader import (
    parseCompilationReport,
    wasCompilationSuccessful,
)
from nuitka.tools.testing.Common import (
    createSearchMode,
    getPythonBinary,
    setup,
    test_logger,
)
from nuitka.utils.Execution import executeProcess
from nuitka.utils.FileOperations import withTemporaryDirectory


def _runCommand(command):
    result = executeProcess(command, stderr=None, logger=test_logger)

    stdout = result.stdout.decode("utf-8", "replace")
    if stdout:
        sys.stdout.write(stdout)
        sys.stdout.flush()

    if result.exit_code:
        raise RuntimeError("Command exited with code %d" % result.exit_code)

    return stdout.splitlines()


def _testContainer(name, extra_options):
    command = [
        getPythonBinary(),
        "-m",
        "nuitka",
        "--container=" + name,
        "--container-python-version=container",
    ]
    if "--container-no-build" in extra_options:
        command.append("--container-no-build")

    tests = (
        ("standalone", "tests/standalone/CtypesUsing.py", "OK."),
        ("onefile", "tests/onefile/HelloWorldTest.py", "Hello Onefile World!"),
    )
    with withTemporaryDirectory(
        test_logger, prefix="container-test-", directory="."
    ) as output_dir:
        output_dir = os.path.relpath(output_dir)

        for mode, filename, expected in tests:
            report = os.path.join(output_dir, mode + ".xml").replace(os.sep, "/")
            flags = [
                "--run",
                "--assume-yes-for-downloads",
                "--output-dir=" + output_dir.replace(os.sep, "/"),
                "--report=" + report,
                filename,
            ]
            lines = _runCommand(
                command
                + [
                    option
                    for option in extra_options
                    if option != "--container-no-build"
                ]
                + flags
            )
            if expected not in lines:
                raise RuntimeError("Missing expected program output: %r" % expected)
            compilation_report = parseCompilationReport(report)
            if compilation_report is None:
                raise RuntimeError("Missing compilation report: %s" % report)
            if not wasCompilationSuccessful(compilation_report):
                raise RuntimeError("Incomplete compilation report: %s" % report)

            # The image was built or updated on the initial invocation.
            if "--container-no-build" not in command:
                command.append("--container-no-build")


def main():
    setup(suite="containers", needs_io_encoding=True)

    search_mode = createSearchMode()
    extra_options = os.getenv("NUITKA_EXTRA_OPTIONS", "").split()

    # The container mounts the current directory at /src. Both existing test
    # programs and the compiler checkout must be visible from there.
    os.chdir(os.path.join("..", ".."))

    cases = _runCommand([getPythonBinary(), "-m", "nuitka", "--list-containers"])

    for name in cases:
        if not search_mode.consider(dirname=None, filename=name):
            continue

        # Windows containers require a Windows container backend, not Podman.
        if name == "Windows-isolated":
            test_logger.info("Skipped %s: requires Windows containers." % name)
            continue

        try:
            _testContainer(name, extra_options)
        except RuntimeError as error:
            test_logger.warning("%s: %s" % (name, error))
            if search_mode.abortOnFinding(dirname=None, filename=name):
                search_mode.onErrorDetected(str(error))
        else:
            test_logger.info("%s: standalone and onefile passed" % name)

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
