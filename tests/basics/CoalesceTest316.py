#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Python 3.16 None-coalescing expressions."""

import sys


class Marker:
    def __bool__(self):
        raise AssertionError("unexpected truth test")

    def __eq__(self, other):
        raise AssertionError("unexpected equality test")


def trace(name, value):
    print(name)
    return value


def fail():
    raise ValueError("fallback")


def choose(first, second):
    return trace("first", first) ?? trace("second", second) ?? fail()


marker = Marker()

for item in (False, 0, "", [], {}, marker):
    print(choose(item, None) is item)
    print(choose(None, item) is item)

try:
    choose(None, None)
except ValueError as error:
    print(error)

print(None ?? None, None ?? 0 ?? 1, False ?? True)
print((None ?? marker) is marker)

for item in (None, False, True):
    if item ?? True:
        print("true")
    else:
        print("false")

    item ?? trace("discarded", None)


def coalesceCalls(a, b, c):
    return (
        a()
        ?? b()
        ?? c()
    )


def missing():
    return None


def coalesceLoop(a, b, c):
    while (
        a()
        ?? b()
        ?? c()
    ):
        break
    else:
        return 0
    return 1


def coalesceExpression(a, b, c):
    return 1 if (
        a()
        ?? b()
        ?? c()
    ) else 0


class TruthProbe:
    def __bool__(self):
        print("truth test")
        return False


for operator in (coalesceCalls, coalesceLoop, coalesceExpression):
    for index in range(3):
        operands = [missing] * 3
        operands[index] = None

        try:
            operator(*operands)
        except TypeError:
            print(sys.exc_info()[2].tb_next.tb_lineno)
        else:
            raise AssertionError

        if operator is coalesceCalls:
            continue

        operands[index] = Marker
        try:
            operator(*operands)
        except AssertionError:
            print(sys.exc_info()[2].tb_next.tb_lineno)
        else:
            raise AssertionError

        operands[index] = TruthProbe
        print(operator(*operands))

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
