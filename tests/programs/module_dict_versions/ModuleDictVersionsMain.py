#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test that compiled modules do not confuse attribute caches of the interpreter.

Python 3.11 bytecode caches module attribute lookups by the version of the
module dictionary keys, so compiled modules must not share one.
"""

from __future__ import print_function

import FirstModule
import SecondModule

modules = (FirstModule, SecondModule)

for _i in range(100):
    for module in modules:
        module.getValue()

namespace = {}

# Only bytecode has inline caches, therefore this must not be compiled.
exec(
    """
def readAttributes(module):
    return module.value, module.__name__
""",
    namespace,
)

results = []
for _i in range(100):
    for module in modules:
        result = namespace["readAttributes"](module)

        if result not in results:
            results.append(result)

print("Attributes read:", results)


def checkModuleVariableChanges(module):
    try:
        module.getLateValue()
    except NameError as e:
        print("Missing:", e)

    module.late_value = "late"
    print("Added:", module.getLateValue())

    module.late_value = "changed"
    print("Changed:", module.getLateValue())

    del module.late_value

    try:
        module.getLateValue()
    except NameError as e:
        print("Deleted:", e)

    for count in range(50):
        setattr(module, "extra_%d" % count, count)

    print("After growth:", module.getValue())


class ChangingKey(str):
    matches = True
    __hash__ = str.__hash__

    def __eq__(self, other):
        return self.matches and str.__eq__(self, other)


def checkGeneralKeyChanges(module):
    key = ChangingKey("late_value")
    module.__dict__[key] = "custom key"

    for matches in (True, False, True):
        key.matches = matches

        try:
            print("General key:", module.getLateValue())
        except NameError:
            print("General key: missing")

    del module.__dict__[key]


for module in modules:
    checkModuleVariableChanges(module)
    checkGeneralKeyChanges(module)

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
