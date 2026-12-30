#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test that broken anti-bloat context imports do not abort compilation."""

# nuitka-project: --mode=standalone
# nuitka-project: --user-package-configuration-file={MAIN_DIRECTORY}/test_case.nuitka-package.config.yml

import broken_context_pkg

assert broken_context_pkg.PLAIN_MARKER == 1, broken_context_pkg.PLAIN_MARKER
assert broken_context_pkg.CODE_MARKER == 1, broken_context_pkg.CODE_MARKER
assert broken_context_pkg.DELETION_MARKER == "AXXB", broken_context_pkg.DELETION_MARKER
assert broken_context_pkg.changed_function() == 1, broken_context_pkg.changed_function()
assert broken_context_pkg.ChangedClass() is not None

print("SIBLING_MARKER: %d" % broken_context_pkg.SIBLING_MARKER)

# nuitka-test-compiled-only:stdout: SIBLING_MARKER: 2
# nuitka-test-uncompiled-only:stdout: SIBLING_MARKER: 1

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
