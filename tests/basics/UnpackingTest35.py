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


class DictUnpackingProbe(dict):
    def __init__(self, fail):
        dict.__init__(self, a=2, b=3)
        self.events = []
        self.fail = fail

    def __getattribute__(self, name):
        if name == "keys":
            self.events.append("lookup keys")

        return dict.__getattribute__(self, name)

    def keys(self):
        self.events.append("keys")
        return ["a", "b"]

    def __getitem__(self, key):
        self.events.append(("get", key))

        if self.fail:
            raise ValueError("custom lookup")

        return dict.__getitem__(self, key)


class DictUnpackingIterationProbe(DictUnpackingProbe):
    def __iter__(self):
        self.events.append("iter")
        return dict.__iter__(self)


class DictUnpackingGeneratorProbe(DictUnpackingIterationProbe):
    def keys(self):
        self.events.append("yield a")
        yield "a"
        self.events.append("yield b")
        yield "b"


class DictUnpackingViewProbe(DictUnpackingIterationProbe):
    def keys(self):
        self.events.append("keys")
        return dict.keys(self)

    def __getitem__(self, key):
        self["extra"] = 5
        return DictUnpackingIterationProbe.__getitem__(self, key)


def keywordUnpackingProbe(mapping, mode):
    try:
        if mode == "single":
            return sorted(keywordTarget(**mapping).items())
        if mode == "keyword before":
            return sorted(keywordTarget(a=1, **mapping).items())
        if mode == "keyword after":
            return sorted(keywordTarget(**mapping, a=1).items())
        if mode == "mapping before":
            return sorted(keywordTarget(**{"a": 1}, **mapping).items())
        if mode == "mapping after":
            return sorted(keywordTarget(**mapping, **{"a": 1}).items())

        return sorted(keywordTarget(z=1, **mapping).items())
    except Exception as e:
        return type(e).__name__


for probe in (
    DictUnpackingProbe,
    DictUnpackingIterationProbe,
    DictUnpackingGeneratorProbe,
    DictUnpackingViewProbe,
):
    for fail_lookup in (False, True):
        for mode in (
            "single",
            "keyword before",
            "keyword after",
            "mapping before",
            "mapping after",
            "no duplicate",
        ):
            mapping = probe(fail_lookup)
            print(
                probe.__name__,
                fail_lookup,
                mode,
                keywordUnpackingProbe(mapping, mode),
                mapping.events,
            )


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


class BadIterType(object):
    def __iter__(self):
        raise TypeError("boom")


class BadIterValue(object):
    def __iter__(self):
        raise ValueError("boom")


class MappingIterType(dict):
    def __iter__(self):
        raise TypeError("boom")


class MappingIterAttributeError(dict):
    def __iter__(self):
        raise AttributeError("boom")


class KeysOnly(object):
    def keys(self):
        return ["a"]


class DuplicateThenRaise(object):
    def __init__(self):
        self.steps = 0

    def __iter__(self):
        yield "a"
        yield "b"
        self.steps += 1
        raise ValueError("after duplicate")

    def keys(self):
        return ["a", "b"]

    def __getitem__(self, key):
        return 1


def keywordUnpackingErrorProbe(mapping_factory):
    mapping = mapping_factory()
    try:
        result = sorted(keywordTarget(**{"a": 1}, **mapping).items())
    except Exception as e:
        result = type(e).__name__, str(e)
    return result, getattr(mapping, "steps", None)


for factory in (
    BadIterType,
    BadIterValue,
    lambda: MappingIterType(a=1),
    lambda: MappingIterAttributeError(a=1),
    KeysOnly,
    DuplicateThenRaise,
):
    print("Keyword unpack error probe", keywordUnpackingErrorProbe(factory))


def makeClassWithKeywords(mapping, mode):
    try:
        if mode == "single":

            class C(**mapping):
                pass

        elif mode == "before":

            class C(x=1, **mapping):
                pass

        else:

            class C(**mapping, x=1):
                pass

        return "ok"
    except Exception as e:
        return type(e).__name__


for mode in ("single", "before", "after"):
    mapping = DictUnpackingIterationProbe(False)
    print(
        "Class keyword probe",
        mode,
        makeClassWithKeywords(mapping, mode),
        mapping.events,
    )


def dictUnpackingAndUpdate(value, unpack):
    result = {"r": 1}
    if unpack:
        return {**result, "t": value}
    result.update(k=1)
    return result


def dictUpdateAndUnpacking(value, unpack):
    result = {"r": 1}
    result.update(k=1)
    if unpack:
        return {**result, "t": value}
    return result


for operation in (dictUnpackingAndUpdate, dictUpdateAndUnpacking):
    for unpack in (False, True):
        print("Dict unpacking and update", sorted(operation(42, unpack).items()))


def sortedDictItems(value):
    if type(value) is dict:
        return sorted((key, sortedDictItems(item)) for key, item in value.items())
    return value


def dictUnpackingNested(a, b, c):
    return {**a, "k1": b, "k2": {**c, "z": 1}}


def dictUnpackingNestedGenerator(a, b, c):
    yield {**a, "k1": (yield b), "k2": {**c, "z": 1}}


print(
    "Dict unpacking nested",
    sortedDictItems(dictUnpackingNested({"r": 1}, 10, {"q": 2})),
)

generator = dictUnpackingNestedGenerator({"r": 1}, 10, {"q": 2})
print("Dict unpacking nested generator", next(generator))
print("Dict unpacking nested generator", sortedDictItems(generator.send(5)))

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
