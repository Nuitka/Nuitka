#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


from __future__ import print_function

import sys

from import_from_semantics_package import sub as package_sub

# A missing name on a module (not a package) must not find a sibling module of
# the package that the module itself lives in.
try:
    from import_from_semantics_package.sub import x
except ImportError:
    print("sibling: ImportError")
else:
    print("sibling: unexpected")

if sys.version_info >= (3, 7):
    import import_from_semantics_package.attr_module as attr_module

    try:
        from import_from_semantics_package.attr_module import missing_name
    except ImportError:
        print("pep562: ImportError", attr_module.calls)
    else:
        print("pep562: unexpected")
else:
    print("pep562: skipped")

if sys.version_info >= (3, 5):
    import import_from_semantics_package.plain_module

    sys.modules["import_from_semantics_package.plain_module.sub"] = None

    try:
        from import_from_semantics_package.plain_module import sub
    except Exception as exception:
        print("none:", type(exception).__name__)
    else:
        print("none:", sub)
else:
    print("none: skipped")


print("normal:", package_sub.value)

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
