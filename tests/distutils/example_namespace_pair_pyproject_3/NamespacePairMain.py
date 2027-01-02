#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


import importlib
import os
import sys

import shared_ns

assert shared_ns.__spec__.origin is None

parts = ("one", "two") if sys.argv[1] == "both" else (sys.argv[1],)

for part in ("one", "two"):
    module_name = "shared_ns." + ("one" if part == "one" else "shared_ns")

    if part not in parts:
        try:
            importlib.import_module(module_name)
        except ImportError:
            pass
        else:
            raise AssertionError(module_name)
        continue

    module = importlib.import_module(module_name)
    if part == "one":
        assert module.identity() == (part, module_name, module_name, ("one", ""))
    else:
        assert module.identity() == (
            part,
            module_name,
            module_name,
            (
                True,
                True,
                ("shared_ns.shared_ns.bar", "shared_ns.shared_ns"),
                ("shared_ns.shared_ns.shared_ns.bar", "shared_ns.shared_ns.shared_ns"),
            ),
        )

    direct_module = importlib.import_module("shared_ns." + part + "_direct")
    assert direct_module.value == part

    for directory in shared_ns.__path__:
        data_filename = os.path.join(directory, part + ".txt")
        if os.path.isfile(data_filename):
            with open(data_filename) as data_file:
                assert data_file.read().strip() == part
            break
    else:
        raise AssertionError(part)

print("Namespace portions:", parts)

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
