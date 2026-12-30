#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Playing around with constants only."""

# pylint: disable=invalid-name,redefined-outer-name

from __future__ import print_function

try:
    long
except NameError:
    long = int


def displayDict(d):
    result = "{"
    first = True
    for key, value in sorted(d.items()):
        if not first:
            result += ","

        result += "%s: %s" % (repr(key), repr(value))
        first = False
    result += "}"

    return result


print("A bunch of constants and their representation:")
for value in (0, 3, -4, 17, "hey", (0,), 0.0, -0.0):
    print(value, ":", repr(value))

print("Comparing constants, optimizable:")
print(1 == 0)

print("Representation of long constants:")
a = long(0)
print(repr(long(0)), repr(a) == "0L")

print("Identity of empty dictionary constants:")
print({} is {})

a = ({}, [])

a[0][1] = 2
a[1].append(3)

print("Mutable list and dict inside an immutable tuple:")
print(a)

print("Empty list and dict are hopefully unchanged:")
print(({}, []))


def argChanger(a):
    a[0][1] = 2
    a[1].append(3)

    return a


print("Mutable list and dict inside an immutable tuple as arguments:")
print(argChanger(({}, [])))

print("Empty list and dict are hopefully still unchanged:")
print(({}, []))

print("Set constants:")
print(set(["foo"]))


def mutableConstantChanger():
    a = ([1, 2], [3])

    print("Start out with value:")
    print(a)

    a[1].append(5)
    print("Changed to value:")
    print(a)

    d = {"l": [], "m": []}
    print("Start out with value:")
    print(d)

    d["l"].append(7)
    print("Changed to value:")
    print(d)

    spec = dict(qual=[], storage=set(), type=[], function=set(), q=1)
    spec["type"].insert(0, 2)
    spec["storage"].add(3)
    print("Dictionary created from dict built-in.")
    print(sorted(spec))


mutableConstantChanger()
print("Redo constant changes, to catch corruptions:")
mutableConstantChanger()


def defaultKeepsIdentity(arg="str_value"):
    print("Default constant values are still shared if immutable:", arg is "str_value")


defaultKeepsIdentity()


# Dictionary creation from call arguments.
def dd(**d):
    return d


def f():
    def one():
        print("one")

    def two():
        print("two")

    a = dd(qual=one(), storage=two(), type=[], function=[])
    print("f mutable", displayDict(a))
    a = dd(qual=1, storage=2, type=3, function=4)
    print("f immutable", displayDict(a))

    x = {"p": 7}
    a = dd(qual=[], storage=[], type=[], function=[], **x)
    print("f ext mutable", displayDict(a))
    x = {"p": 8}
    a = dd(qual=1, storage=2, type=3, function=4, **x)
    print("f ext immutable", displayDict(a))


f()

# Dictionary creation one after another
x = {}
x["function"] = []
x["type"] = []
x["storage"] = []
x["qual"] = []
print("Manual built dictionary:", x)
x = {}
x["function"] = 1
x["type"] = 2
x["storage"] = 3
x["qual"] = 4
print("Manual built dictionary:", x)

# Constants in the code must be created differently.
d = {"qual": [], "storage": [], "type2": [], "function": []}
print("Mutable values dictionary constant:", displayDict(d))
d = {"qual": 1, "storage": 2, "type2": 3, "function": 4}
print("Immutable values dictionary constant:", displayDict(d))

# Constants that might be difficult
min_signed_int = int(-(2 ** (8 * 8 - 1) - 1) - 1)
print("Small int:", min_signed_int, type(min_signed_int))
min_signed_int = int(-(2 ** (8 * 4 - 1) - 1) - 1)
print("Small int", min_signed_int, type(min_signed_int))

# Constants that might be difficult
min_signed_long = long(-(2 ** (8 * 8 - 1) - 1) - 1)
print("Small long", min_signed_long, type(min_signed_long))
min_signed_long = long(-(2 ** (8 * 4 - 1) - 1) - 1)
print("Small long", min_signed_long, type(min_signed_long))

try:
    type_prepare = type.__prepare__
except AttributeError:
    print("Python2 has no type.__prepare__")
else:
    print("Type prepare", type_prepare)


# Mutation of a constant dictionary aliased in a container must not affect
# compile time "in" decisions on the original constant.
def aliasMutationInCheck():
    d = {"a": 1}

    lst = [d]
    lst[0]["b"] = 2

    tup = (d,)
    tup[0]["c"] = 3

    outer = {"inner": d}
    outer["inner"]["e"] = 4

    appended = []
    appended.append(d)
    appended[0]["f"] = 5

    via_dict = dict(inner=d)
    via_dict["inner"]["g"] = 6

    via_fromkeys = dict.fromkeys(["i"], d)
    via_fromkeys["i"]["j"] = 7

    return (
        "b" in d,
        "c" in d,
        "e" in d,
        "f" in d,
        "g" in d,
        "j" in d,
        displayDict(d),
    )


print("Aliased constant dict mutation:", aliasMutationInCheck())


def uncalledLargeConstantFolding():
    return (
        "a".zfill(10**9),
        "a".ljust(10**9),
        "a".rjust(10**9, "*"),
        "a".center(10**9),
        "\t".expandtabs(10**9),
        b"a".zfill(10**9),
        b"\t".expandtabs(10**9),
        bytes(10**9) if str is not bytes else b"",
        bytearray(10**9),
        list(range(10**9)),
        tuple(range(10**9)),
        "{0:1000000000}".format("a"),
        "{0:{1}}".format("a", 10**9),
        "{0:.1000000000f}".format(1.0),
        "{0:{1:1000000000}}".format("a", "1"),
    )


def largeStringMethodConstants():
    try:
        len("a".zfill(10**18))
        zfill_oom = "unexpected"
    except (MemoryError, OverflowError):
        zfill_oom = "caught"

    try:
        len(b"a".zfill(10**18))
        bytes_zfill_oom = "unexpected"
    except (MemoryError, OverflowError):
        bytes_zfill_oom = "caught"

    try:
        len("\t".expandtabs(10**18))
        expandtabs_oom = "unexpected"
    except (MemoryError, OverflowError):
        expandtabs_oom = "caught"

    # On 32-bit CPython, a format spec width above the Py_ssize_t maximum raises ValueError.
    try:
        len("{0:1000000000000000000}".format("a"))
        format_oom = "unexpected"
    except (MemoryError, OverflowError, ValueError):
        format_oom = "caught"

    try:
        len("{0:{1}}".format("a", 10**18))
        format_nested_oom = "unexpected"
    except (MemoryError, OverflowError, ValueError):
        format_nested_oom = "caught"

    try:
        "{0:1000000000000000000d}".format("a")
        bad_format_code = "unexpected"
    except ValueError:
        bad_format_code = "caught"

    try:
        "a".ljust(10**18, "xy")
        bad_fillchar = "unexpected"
    except (TypeError, OverflowError):
        bad_fillchar = "caught"

    try:
        ("a" * 3000).join(("x", 123, "z"))
        bad_join = "unexpected"
    except TypeError:
        bad_join = "caught"

    try:
        len(bytearray(10**18))
        bytearray_oom = "unexpected"
    except (MemoryError, OverflowError):
        bytearray_oom = "caught"

    try:
        len(list(range(10**18)))
        list_range_oom = "unexpected"
    except (MemoryError, OverflowError):
        list_range_oom = "caught"

    if str is not bytes:
        try:
            "{0:1000000000000000000}".format(None)
            bad_format_type = "unexpected"
        except (TypeError, MemoryError, OverflowError, ValueError):
            bad_format_type = "caught"

        try:
            len(range(10**30))
            range_len_overflow = "unexpected"
        except OverflowError:
            range_len_overflow = "caught"

        try:
            len(bytes(10**18))
            bytes_oom = "unexpected"
        except (MemoryError, OverflowError):
            bytes_oom = "caught"

        try:
            len(bytes(10**30))
            bytes_overflow = "unexpected"
        except (MemoryError, OverflowError):
            bytes_overflow = "caught"

        try:
            len(list(range(10**30)))
            list_range_overflow = "unexpected"
        except (MemoryError, OverflowError):
            list_range_overflow = "caught"

        bytes_large_len = len(bytes(10000))
        translated_len = len(("a" * 1000).translate({97: "b" * 10}))
    else:
        bad_format_type = "caught"
        range_len_overflow = "caught"
        bytes_oom = "caught"
        bytes_overflow = "caught"
        list_range_overflow = "caught"
        bytes_large_len = 10000
        translated_len = 10000

    return (
        zfill_oom,
        bytes_zfill_oom,
        expandtabs_oom,
        format_oom,
        format_nested_oom,
        bad_format_code,
        bad_format_type,
        bad_fillchar,
        bad_join,
        bytearray_oom,
        list_range_oom,
        range_len_overflow,
        bytes_oom,
        bytes_overflow,
        list_range_overflow,
        bytes_large_len,
        len(bytearray(10000)),
        len(list(range(1000))),
        len("a".ljust(10000)),
        len("a".rjust(10000, "*")),
        len("a".center(10000)),
        len("a".zfill(10000)),
        len(("\t" * 1000).expandtabs()),
        len("\t".expandtabs(10000)),
        len(b"a".ljust(10000)),
        len(b"a".rjust(10000, b"*")),
        len(b"a".center(10000)),
        len((b"\t" * 1000).expandtabs()),
        len(("a" * 1000).replace("a", "b" * 10)),
        len(("a" * 1000).replace("a", "b" * 10, 5)),
        len(("a" * 1000).join(("x", "y", "z", "w", "v", "u"))),
        len("{0:10000}".format("a")),
        len("{0:{1}}".format("a", 10000)),
        len("{0:.10000f}".format(1.0)),
        len(("{0}" * 100).format("a" * 100)),
        len("{0:.1000000000s}".format("a")),
        translated_len,
    )


print("Large string method constants:", largeStringMethodConstants())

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
