#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tests to cover default parameter behaviors."""

from __future__ import print_function

import gc
import sys
import weakref

# pylint: disable=dangerous-default-value,unused-argument

module_level = 1


def defaultValueTest1(no_default, some_default_constant=1):
    return some_default_constant


def defaultValueTest2(no_default, some_default_computed=module_level * 2):
    local_var = no_default
    return local_var, some_default_computed


def defaultValueTest3(no_default, func_defaulted=defaultValueTest1(module_level)):
    return [func_defaulted for _i in range(8)]


def defaultValueTest4(no_default, lambda_defaulted=lambda x: x**2):
    c = 1
    d = 1
    return (i + c + d for i in range(8))


def defaultValueTest5(no_default, tuple_defaulted=(1, 2, 3)):
    return tuple_defaulted


def defaultValueTest6(no_default, list_defaulted=[1, 2, 3]):
    list_defaulted.append(5)

    return list_defaulted


print(defaultValueTest1("ignored"))

# The change of the default variable doesn't influence the default
# parameter of defaultValueTest2, that means it's also calculated
# at the time the function is defined.
module_level = 7
print(defaultValueTest2("also ignored"))

print(defaultValueTest3("no-no not again"))

print(list(defaultValueTest4("unused")))

print(defaultValueTest5("unused"))

print(defaultValueTest6("unused"), end="")
print(defaultValueTest6("unused"))

print(defaultValueTest6.__defaults__)

defaultValueTest6.func_defaults = ([1, 2, 3],)
print(defaultValueTest6.__defaults__)

print(defaultValueTest6(1))


def testPositionalDefaults():
    def target(a, b, c=3, d=4):
        return a, b, c, d

    method = target.__get__(1, int)
    assert target(1, 2) == method(2) == (1, 2, 3, 4)
    assert target(1, 2, 5) == method(2, 5) == (1, 2, 5, 4)
    assert target(1, 2, 5, 6) == method(2, 5, 6) == (1, 2, 5, 6)

    target.__defaults__ = (7, 8, 9)
    assert target(1) == method() == (1, 7, 8, 9)
    assert target(1, 2) == method(2) == (1, 2, 8, 9)
    assert target(1, c=0) == method(c=0) == (1, 7, 0, 9)

    target.__defaults__ = (10,)
    assert target(1, 2, 5) == method(2, 5) == (1, 2, 5, 10)

    class Example(object):
        run = target

    instance = Example()
    assert instance.run(2, 5) == (instance, 2, 5, 10)

    def large(a, b, c, d, e=5, f=6, g=7, h=8, i=9):
        return a, b, c, d, e, f, g, h, i

    method = large.__get__(1, int)
    assert large(1, 2, 3, 4) == method(2, 3, 4) == (1, 2, 3, 4, 5, 6, 7, 8, 9)
    large.__defaults__ = (60, 70, 80, 90)
    expected = (1, 2, 3, 4, instance, 6, 70, 80, 90)
    assert large(1, 2, 3, 4, instance, 6) == method(2, 3, 4, instance, 6) == expected

    def variadic(a, b=2, *args, **kwargs):
        return a, b, args, kwargs

    variadic.__defaults__ = (9,)
    assert variadic(1, x=4) == (1, 9, (), {"x": 4})
    assert variadic(1, 2, 3, x=4) == (1, 2, (3,), {"x": 4})


testPositionalDefaults()


def testDefaultsReplacement():
    def target(a, b):
        return a, b

    seen = []

    class Finalizer(object):
        def __del__(self):
            seen.append((target(7), target(a=8), list(map(target, [9]))))

    target.__defaults__ = (Finalizer(),)
    target.__defaults__ = (1, 2)
    gc.collect()
    assert seen == [((7, 2), (8, 2), [(9, 2)])]

    method = target.__get__(10, int)
    assert method() == (10, 2)
    assert target() == (1, 2)
    assert target(b=3) == (1, 3)

    target.__defaults__ = (4, 5, 6)
    assert target() == (5, 6)
    assert target(7) == (7, 6)
    assert method() == (10, 6)
    assert target(b=8) == (5, 8)

    target.__defaults__ = ()
    assert target.__defaults__ == ()
    assert target(1, 2) == (1, 2)

    try:
        target(1)
    except TypeError as error:
        print(error)
    else:
        raise AssertionError("Missing argument accepted with empty defaults")

    try:
        target(1, 2, 3)
    except TypeError as error:
        print(error)
    else:
        raise AssertionError("Extra argument accepted with empty defaults")

    del target.__defaults__
    assert target.__defaults__ is None

    try:
        raise LookupError("outer")
    except LookupError as outer:
        try:
            target.__defaults__ = []
        except TypeError as error:
            if sys.version_info >= (3,):
                assert error.__context__ is outer
        else:
            raise AssertionError("Invalid positional defaults accepted")


testDefaultsReplacement()


def testDefaultsCycle():
    def target(value):
        return value

    target.__defaults__ = (target,)
    ref = weakref.ref(target)
    del target
    gc.collect()
    assert ref() is None


testDefaultsCycle()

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
