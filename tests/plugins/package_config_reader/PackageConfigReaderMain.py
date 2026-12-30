#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test the forms of YAML that the package configuration reader supports."""

# nuitka-project: --mode=standalone
# nuitka-project: --user-package-configuration-file={MAIN_DIRECTORY}/test_case_reader_forms.yml
# nuitka-project: --user-plugin={MAIN_DIRECTORY}/package_config_reader_test_plugin.py

import reader_pkg

print("PLAIN: %s" % reader_pkg.PLAIN)
print("DOUBLE: %s" % reader_pkg.DOUBLE)
print("SINGLE: %s" % reader_pkg.SINGLE)
print("LITERAL: %s" % reader_pkg.LITERAL)
print("POST: %s" % reader_pkg.POST)
print("EXPLICIT: %s" % reader_pkg.EXPLICIT)

# nuitka-test-compiled-only:stdout: PLAIN: replaced plain
# nuitka-test-compiled-only:stdout: DOUBLE: AB
# nuitka-test-compiled-only:stdout: SINGLE: it's
# nuitka-test-compiled-only:stdout: LITERAL: first second
# nuitka-test-compiled-only:stdout: POST: post import code ran
# nuitka-test-compiled-only:stdout: EXPLICIT: explicit key
# nuitka-test-uncompiled-only:stdout: PLAIN: original
# nuitka-test-uncompiled-only:stdout: DOUBLE: original
# nuitka-test-uncompiled-only:stdout: SINGLE: original
# nuitka-test-uncompiled-only:stdout: LITERAL: original
# nuitka-test-uncompiled-only:stdout: POST: original
# nuitka-test-uncompiled-only:stdout: EXPLICIT: original

print("OK.")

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
