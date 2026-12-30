#!/usr/bin/env python
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Runner for Python PGO tests of Nuitka.

PGO tests attempt to cover inclusion/non-inclusion of code and detection of
types.

"""

import os
import sys

# Find nuitka package relative to us.
sys.path.insert(
    0,
    os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    ),
)

# isort:start

from nuitka.reports.CompilationReportReader import (
    extractModulesUsedByModule,
    parseCompilationReport,
)
from nuitka.tools.testing.Common import (
    compareWithCPython,
    createSearchMode,
    scanDirectoryForTestCaseFolders,
    setup,
)
from nuitka.utils.Json import loadJsonFromFilename


def main():
    setup(suite="pgo", needs_io_encoding=True)

    search_mode = createSearchMode()

    # Now run all the tests in this directory.
    for filename, filename_main in scanDirectoryForTestCaseFolders("."):
        active = search_mode.consider(dirname=None, filename=filename)

        if active:
            report_filename = "compilation-report-%s.xml" % filename
            json_filename = os.path.abspath("%s.nuitka-pgo.json" % filename)

            extra_flags = [
                # No error exits normally, unless we break tests, and that we would
                # like to know.
                "expect_success",
                # Keep no temporary files.
                "remove_output",
                # Include imported files, PGO will then have to deal with unused ones.
                "--follow-imports",
                # The output during compilation from PGO capture is harmful, so
                # split compilation and execution of final result.
                "two_step_execution",
                # Inclusion report is used by the testing of expected things included
                # or not.
                "--report=%s" % report_filename,
                # Dump the PGO data read to JSON, and test its contents.
                "env:NUITKA_EXTRA_OPTIONS=--pgo-json=%s" % json_filename,
                # Cache the CPython results for reuse, they will normally not change.
                "cpython_cache",
            ]

            compareWithCPython(
                dirname=filename,
                filename=filename_main,
                extra_flags=extra_flags,
                search_mode=search_mode,
            )

            compilation_report = parseCompilationReport(report_filename)

            if filename == "unused_module":
                modules_used = extractModulesUsedByModule(
                    compilation_report=compilation_report, module_name="__main__"
                )
                assert (
                    modules_used["ImportedButMaybeNotUsed"]["exclusion_reason"]
                    == "PGO based decision."
                ), modules_used

            pgo_json = loadJsonFromFilename(json_filename)

            assert pgo_json is not None, json_filename

            modules_entered = [
                probe["module"]
                for probe in pgo_json["probes"]
                if probe["probe"] == "ModuleEnter"
            ]

            assert "__main__" in modules_entered, modules_entered

            if filename == "unused_module":
                assert "ImportedButMaybeNotUsed" not in modules_entered, modules_entered
            elif filename == "class_prepare_3":
                class_prepare_probes = [
                    probe
                    for probe in pgo_json["probes"]
                    if probe["probe"]
                    in ("ClassPrepareResult", "ClassPrepareResultOnce")
                ]

                assert class_prepare_probes, pgo_json["probes"]

                for probe in class_prepare_probes:
                    assert probe["value"] == {}, probe
                    assert probe.get("count", 1) >= 1, probe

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
