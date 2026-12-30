#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test opt-in lazy-imports transform and no-auto-follow integration."""

# nuitka-project: --mode=standalone
# nuitka-project: --user-package-configuration-file={MAIN_DIRECTORY}/test_case.nuitka-package.config.yml

import sys

import lazy_pkg.deferred_excluded as deferred_excluded
import lazy_pkg.deferred_included as deferred_included

# 1. Local shadowing inside deferred_excluded must never trigger lazy import.
print("shadow-param:", deferred_excluded.non_optional_work("ok"))
print("shadow-local:", deferred_excluded.local_shadow_work())

# 2. Excluded deferred imports fail only when their using functions are called.
for label, fn in (
    ("plain", deferred_excluded.call_plain),
    ("alias", deferred_excluded.call_alias),
    ("from", lambda: deferred_excluded.call_from("x")),
    ("relative", deferred_excluded.call_relative),
):
    try:
        res = fn()
    except ImportError:
        print(label + ": excluded-importerror")
    else:
        print(label + ": " + str(res))

# 3. Deferred imports that ARE included load lazily on first use.
print("before-inc-loaded: " + str("lazy_pkg.opt_included" in sys.modules))
print("escape: " + str(deferred_included.check_escape()))
print("inc-ok:", deferred_included.call_included("hello"))
print("inc-err:", deferred_included.call_included("err"))
print("after-inc-loaded:", "lazy_pkg.opt_included" in sys.modules)

# 4. Deferred import shadowing builtin name 'format' must not return builtin format.
print("shadow-builtin:", deferred_included.call_shadowed_builtin("abc"))

# nuitka-test-compiled-only:stdout: plain: excluded-importerror
# nuitka-test-uncompiled-only:stdout: plain: excluded-plain
# nuitka-test-compiled-only:stdout: alias: excluded-importerror
# nuitka-test-uncompiled-only:stdout: alias: excluded-alias
# nuitka-test-compiled-only:stdout: from: excluded-importerror
# nuitka-test-uncompiled-only:stdout: from: parsed:x
# nuitka-test-compiled-only:stdout: relative: excluded-importerror
# nuitka-test-uncompiled-only:stdout: relative: excluded-relative
# nuitka-test-compiled-only:stdout: before-inc-loaded: False
# nuitka-test-uncompiled-only:stdout: before-inc-loaded: True
# nuitka-test-compiled-only:stdout: escape: (2, 1)
# nuitka-test-uncompiled-only:stdout: escape: (1, 1)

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
