#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


def tupleUnpacking():
    return (*a, b, *c)


def listUnpacking():
    return [*a, b, *c]


def setUnpacking():
    return {*a, b, *c}


def dictUnpacking():
    return {"a": 1, **d}


def keywordTarget(**kwargs):
    return kwargs


def keywordUnpacking():
    class _Str(str):
        pass

    return keywordTarget(**d, **{_Str("b"): 2})


a = range(3)
b = 5
c = range(8, 10)
d = {"a": 2}

print("Tuple unpacked", tupleUnpacking())
print("List unpacked", listUnpacking())
print("Set unpacked", setUnpacking())
print("Dict unpacked", dictUnpacking())
print("Keyword unpacked", keywordUnpacking())


non_iterable = 2.0


def tupleUnpackingError():
    try:
        return (*a, *non_iterable, *c)
    except Exception as e:
        return e


def listUnpackingError():
    try:
        return [*a, *non_iterable, *c]
    except Exception as e:
        return e


def setUnpackingError():
    try:
        return {*a, *non_iterable, *c}
    except Exception as e:
        return e


def dictUnpackingError():
    try:
        return {"a": 1, **non_iterable}
    except Exception as e:
        return e


def keywordUnpackingError():
    try:
        return keywordTarget(**d, **{2: 2})
    except Exception as e:
        return e


class NonIterableKeys:
    def keys(self):
        return 2.0


def dictUnpackingKeysError():
    try:
        return {"a": 1, **NonIterableKeys()}
    except Exception as e:
        return e


def dictConstructorKeysError():
    try:
        return dict(NonIterableKeys())
    except Exception as e:
        return e


def mappingUnpacking(key_a, key_b):
    key1, key2 = {key_a: 1, key_b: 2}
    return key1, key2


print("Tuple unpacked error:", tupleUnpackingError())
print("List unpacked error:", listUnpackingError())
print("Set unpacked error:", setUnpackingError())
print("Dict unpacked error:", dictUnpackingError())
print("Keyword unpacked error:", keywordUnpackingError())
print("Dict unpacked keys error:", dictUnpackingKeysError())
print("Dict constructor keys error:", dictConstructorKeysError())
print("Mapping unpacked:", sorted(mappingUnpacking("a", "b")))


class SparseCopyKey(str):
    def __hash__(self):
        print("hash", self)
        return str.__hash__(self)


def sparseDictCopy():
    mapping = {}

    for i in range(80):
        mapping[str(i)] = i

    mapping[SparseCopyKey("x")] = 1

    for i in range(80):
        del mapping[str(i)]

    print("copy sparse dict")
    print(sorted(mapping.copy().items()))
    print("construct sparse dict")
    print(sorted(dict(mapping).items()))


sparseDictCopy()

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
