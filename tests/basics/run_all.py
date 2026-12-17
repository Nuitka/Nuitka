#!/usr/bin/env python
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Runner for basic tests of Nuitka.

Basic tests are those that cover our back quickly, but need not necessarily,
be complete.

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

from nuitka.tools.testing.Common import (
    compareWithCPython,
    createSearchMode,
    getDebugPython,
    reportSkip,
    scanDirectoryForTestCases,
    setup,
)


def skipBrokenCPythonTest(python_version, filename):
    # CPython 3.12.0 through 3.12.2 raise a SystemError while compiling
    # class-scope inlined comprehensions that reference `__class__`,
    # see gh-114828, fixed in 3.12.3.
    if (3, 12, 0) <= python_version < (3, 12, 3) and filename in (
        "BuiltinSuperTest_3.py",
        "ClassesDeadComprehensionTest312.py",
        "ClassesTest36.py",
    ):
        reportSkip(
            "CPython 3.12.0 through 3.12.2 cannot compile this, see gh-114828",
            ".",
            filename,
        )
        return True

    # CPython 3.12.3 through 3.12.4 crash while compiling multiple class-scope
    # inlined comprehensions that reference `__class__`, see gh-119666, fixed
    # in 3.12.5.
    if (3, 12, 3) <= python_version < (3, 12, 5) and filename == "ClassesTest36.py":
        reportSkip(
            "CPython 3.12.3 through 3.12.4 crash on this, see gh-119666",
            ".",
            filename,
        )
        return True

    return False


def main():
    python_version = setup(suite="basics", needs_io_encoding=True)

    search_mode = createSearchMode()

    # Now run all the tests in this directory.
    for filename in scanDirectoryForTestCases("."):
        extra_flags = [
            # No error exits normally, unless we break tests, and that we would
            # like to know.
            "expect_success",
            # Keep no temporary files.
            "remove_output",
            # Use the original __file__ value, at least one case warns about things
            # with filename included.
            "--file-reference-choice=original",
            # Cache the CPython results for reuse, they will normally not change.
            "cpython_cache",
            # To understand what is slow.
            "timing",
            # We annotate some tests, use that to lower warnings.
            "plugin_enable:pylint-warnings",
        ]

        # This test should be run with the debug Python, and makes outputs to
        # standard error that might be ignored.
        if filename.startswith("Referencing") and getDebugPython() is not None:
            extra_flags.append("--python-debug")

        # This tests warns about __import__() used.
        if filename == "OrderChecksTest.py":
            extra_flags.append("ignore_warnings")

        # This tests warns about an package relative import despite
        # being in no package.
        if filename == "ImportingTest.py":
            extra_flags.append("ignore_warnings")

        # TODO: Nuitka does not give output for ignored exception in dtor, this is
        # not fully compatible and potentially an error.
        if filename == "YieldFromTest33.py":
            extra_flags.append("ignore_stderr")

        # For Python2 there is a "builtins" package that gives warnings. TODO: We
        # ought to NOT import that package and detect statically that __builtins__
        # import won't raise ImportError.
        if filename == "BuiltinOverloadTest.py":
            extra_flags.append("ignore_warnings")

        active = search_mode.consider(dirname=None, filename=filename)

        if active:
            if python_version >= (3, 13, 1):
                if filename in ("GeneratorExpressionsTest.py", "ImportingTest.py"):
                    reportSkip(
                        "Regression of CPython 3.13.1 not followed", ".", filename
                    )
                    continue

            if skipBrokenCPythonTest(python_version, filename):
                continue

            if "Wip" in filename:
                reportSkip("Test not for automatic execution.", ".", filename)
                continue

            compareWithCPython(
                dirname=None,
                filename=filename,
                extra_flags=extra_flags,
                search_mode=search_mode,
            )

    search_mode.finish()


if __name__ == "__main__":
    main()

#     Python tests originally created or extracted from other peoples work. The
#     parts were too small to be protected.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
