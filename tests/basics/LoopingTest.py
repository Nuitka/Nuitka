#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Looping in various forms."""

from __future__ import print_function

import os

# pylint: disable=superfluous-parens,useless-else-on-loop,using-constant-test


def cond():
    return False


def loopingFunction(a=1 * 2):
    c = []
    f = [c, a]

    for a in range(6 or 8):
        for b in range(8):
            if a == b:
                c.append((a, b, True))
            elif a < b:
                c.append((b, a, False))
            else:
                c.append((a, b, False))

            if a != b:
                z = 1
            else:
                z = 0

            if z == 0:
                continue

            if z == 1 and b == 6:
                break

            if a == b:
                z = 0

    print(c)
    print(f)

    f = 1

    while f < (10 or 8):
        m = 1
        f += 1

    print("m=", m)

    x = [u for u in range(8)]
    print(x)

    x = [(u, v) for (u, v) in zip(range(8), reversed(range(8)))]
    print(x)

    x = [(index, value) for (index, value) in enumerate(range(8), 2)]
    print(x)

    x = [(u if u % 2 == 0 else 0) for u in range(10)]
    print(x)

    x = [(u if u % 2 == 0 else 0) for u in (a if cond() else range(9))]
    print(x)

    y = [[3 + (l if l else -1) for l in [m, m + 1]] for m in [f for f in range(2)]]
    print("f=", f)
    print("y=", y)

    if x:
        l = "YES"
    else:
        l = "NO"

    if x:
        l = "yes"
    else:
        if True:
            l = "no"

    print("Triple and chain")

    if m and l and f:
        print("OK")

    print("Triple or chain")
    if m or l or f:
        print("Okay")

    print("Nested if not chain")
    if not m:
        if not l:
            print("ok")

    print("Braced if not chain with 'or'")
    if not (m or l):
        print("oki")

    print("Braced if not chain with 'and'")
    if not (m and l):
        print("oki")

    d = 1
    print("Nested if chain with outer else")
    if a:
        if b or c:
            if d:
                print("inside nest")

    else:
        print("outer else")

    print(x)

    while False:
        pass
    else:
        print("Executed else branch for False condition while loop")

    while True:
        break
    else:
        print("Executed else branch for True condition while loop")

    for x in range(7):
        pass
    else:
        print("Executed else branch for no break for loop")

    for x in range(7):
        break
    else:
        print("Executed else branch despite break in for loop")

    x = iter(range(5))

    while next(x):
        pass
    else:
        print("Executed else branch of while loop without break")


loopingFunction()


def nestedLoopingVariable():
    value = None
    for outer in ([1, 2, 3],):
        for inner in outer:
            value = [inner]
    return iter(value)


print("Nested loop variable iteration:", nestedLoopingVariable())


def veryTrustedLoopingVariable():
    x = os

    for i in range(3):
        print("Very trusted loop variable reassigned:", x is os)
        x = i

    x = os

    for _i in range(3):
        print("Very trusted loop variable unchanged:", x is os)


veryTrustedLoopingVariable()


def veryTrustedEscapedLoopingVariable():
    x = os

    for _i in range(3):
        print("Very trusted escaped loop variable:", getattr(x, "__name__"))


veryTrustedEscapedLoopingVariable()


class DictSubclass(dict):
    def __getitem__(self, key):
        print("dict subclass item", key)
        return dict.__getitem__(self, key)


def chooseBest(results):
    best = {"fun": float("inf")}

    try:
        for result in results:
            if result["fun"] < best["fun"]:
                best = result
    except ValueError:
        raise

    return best["fun"]


print(
    "dict result",
    chooseBest([DictSubclass(fun=2), DictSubclass(fun=1), DictSubclass(fun=3)]),
)


class ListSubclass(list):
    def append(self, value):
        list.append(self, value + 1)


def testList(values):
    value = []

    for other in values:
        value.append(1)
        print("list", value)
        value = other


testList([ListSubclass(), ListSubclass()])


class StrSubclass(str):
    def upper(self):
        return "custom upper"


def testStr(values):
    value = "initial"

    for other in values:
        print("str", value.upper())
        value = other


testStr([StrSubclass("second"), StrSubclass("third")])


class BytesSubclass(bytes):
    def upper(self):
        return b"custom bytes"


def testBytes(values):
    value = b"initial"

    for other in values:
        print("bytes", value.upper())
        value = other


testBytes([BytesSubclass(b"second"), BytesSubclass(b"third")])


if str is bytes:
    unicode_type = unicode
else:
    unicode_type = str


class UnicodeSubclass(unicode_type):
    def upper(self):
        return unicode_type("custom unicode")


def testUnicode(values):
    value = unicode_type("initial")

    for other in values:
        print("unicode", value.upper())
        value = other


testUnicode([UnicodeSubclass("second"), UnicodeSubclass("third")])


class Truth(object):
    def __bool__(self):
        print("custom truth")
        return True

    __nonzero__ = __bool__


def testBool(values):
    value = True

    for other in values:
        result = bool(value)
        print("bool", type(result).__name__, result is True)
        value = other


testBool([Truth(), Truth()])


if str is not bytes:

    class Meta(type):
        def __getattribute__(self, name):
            if name == "__prepare__":
                return lambda name, bases: {"custom": True}

            return type.__getattribute__(self, name)

    def testType(values):
        value = type

        for other in values:
            print("prepare", value.__prepare__("Test", ()))
            value = other

    testType([Meta("First", (object,), {}), Meta("Second", (object,), {})])


def stableDictLoop(items):
    result = {"key": 0}
    total = 0

    for item in items:
        total += result["key"]
        result = {"key": item}

    return total


print("stable exact dict", stableDictLoop([1, 2, 3]))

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
