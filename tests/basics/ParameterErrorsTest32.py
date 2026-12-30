#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tests to cover parameter error messages for Python3 syntax."""


def kwfunc(a, *, k):
    pass


print("Call function with mixed arguments with too wrong keyword argument.")

try:
    kwfunc(k=3, b=5)
except TypeError as e:
    print(repr(e))

print("Call function with mixed arguments with too little positional arguments.")

try:
    kwfunc(k=3)
except TypeError as e:
    print(repr(e))


print("Call function with mixed arguments with too little positional arguments.")

try:
    kwfunc(3)
except TypeError as e:
    print(repr(e))

print("Call function with mixed arguments with too many positional arguments.")

try:
    kwfunc(1, 2, k=3)
except TypeError as e:
    print(repr(e))


def kwfuncdefaulted(a, b=None, *, c=None):
    pass


print(
    "Call function with mixed arguments and defaults but too many positional arguments."
)

try:
    kwfuncdefaulted(1, 2, 3)
except TypeError as e:
    print(repr(e))


def kwfunc2(a, *, k, l, m):
    pass


print(
    "Call function with mixed arguments with too little positional and keyword-only arguments."
)

try:
    kwfunc2(1, l=2)
except TypeError as e:
    print(repr(e))

try:
    kwfunc2(1)
except TypeError as e:
    print(repr(e))


def testRenamedArguments():
    class Name(str):
        def __str__(self):
            raise AssertionError("Unexpected name conversion")

    def empty():
        pass

    def optional(a=None):
        pass

    def keywordOnly(*, k):
        pass

    for function, args, kwargs in (
        (kwfunc, (), {}),
        (kwfunc, (1,), {}),
        (kwfunc, (1, 2), {}),
        (kwfunc, (1,), {"a": 2}),
        (kwfunc, (), {"wrong": 1}),
        (optional, (1, 2), {}),
        (empty, (1,), {}),
        (empty, (1, 2), {}),
        (empty, (), {"wrong\x00key": 1}),
        (empty, (), {"wrong\ud801key": 1}),
        (empty, (), {1: 2}),
        (keywordOnly, (1,), {}),
        (keywordOnly, (1,), {"k": 2}),
    ):
        function.__name__ = "renamed"
        function.__qualname__ = Name("outer\x00name\ud800")
        try:
            raise LookupError("caller")
        except LookupError as original:
            try:
                function(*args, **kwargs)
            except TypeError as error:
                print(repr(error))
                assert error.__context__ is original
            else:
                raise AssertionError("Invalid arguments accepted")


testRenamedArguments()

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
