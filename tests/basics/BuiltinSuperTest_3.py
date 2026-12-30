#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test zero-argument super() inside comprehensions and generator expressions."""

# pylint: disable=broad-exception-caught,invalid-name,no-self-use,super-with-arguments

import sys


class Base:
    def items(self):
        return [1, 2]

    def value(self):
        return 42


def describe(proxy):
    print(
        "  __thisclass__=%s __self_class__=%s"
        % (
            proxy.__thisclass__.__name__,
            None if proxy.__self_class__ is None else proxy.__self_class__.__name__,
        )
    )
    return [1, 2]


class Child(Base):
    def __init__(self):
        self._iter_n = 0

    def __iter__(self):
        self._iter_n = 0
        return self

    def __next__(self):
        if self._iter_n < 2:
            self._iter_n += 1
            return self._iter_n
        raise StopIteration

    def plain(self):
        return describe(super())

    def list_outer(self):
        return [x for x in describe(super())]

    def set_outer(self):
        return sorted({x for x in super().items()})

    def dict_outer(self):
        return {x: x for x in super().items()}

    def gen_outer(self):
        return list(x for x in super().items())

    def gen_outer_freevars(self):
        g1 = (x for x in super().items())
        g2 = ([x for x in super().items()] for _ in [1])
        return (g1.gi_code.co_freevars, list(g1), g2.gi_code.co_freevars, list(g2))

    def list_body_range(self):
        return [super().value() for _ in range(2)]

    def set_body_range(self):
        return {super().value() for _ in range(2)}

    def dict_body_range(self):
        return {super().value(): 1 for _ in range(2)}

    def gen_body_range(self):
        return list(super().value() for _ in range(2))

    def list_body_self(self):
        return [super().value() for _ in self]

    def set_body_self(self):
        return {super().value() for _ in self}

    def dict_body_self(self):
        return {super().value(): 1 for _ in self}

    def gen_body_self(self):
        return list(super().value() for _ in self)

    def list_if_self(self):
        return [x for x in self if super().value()]

    def list_if_range(self):
        return [x for x in range(2) if super().value()]

    def list_inner_for_self(self):
        return [y for _ in self for y in super().items()]

    def list_inner_for_range(self):
        return [y for _ in range(1) for y in super().items()]

    def gen_if_self(self):
        return list(x for x in self if super().value())

    def gen_if_range(self):
        return list(x for x in range(1) if super().value())

    def gen_inner_for_self(self):
        return list(y for _ in self for y in super().items())

    def gen_inner_for_range(self):
        return list(y for _ in range(1) for y in super().items())

    def nested_outer_outer(self):
        return [x for x in [y for y in super().items()]]

    def nested_outer_body_self(self):
        return [x for x in [super().value() for _ in self]]

    def nested_outer_body_range(self):
        return [x for x in [super().value() for _ in range(1)]]

    def nested_body_outer_self(self):
        return [[y for y in super().items()] for _ in self]

    def nested_body_outer_range(self):
        return [[y for y in super().items()] for _ in range(1)]

    def nested_body_body_self_range(self):
        return [[super().value() for _ in range(1)] for _ in self]

    def nested_list_in_gen_outer(self):
        return list(x for x in [y for y in super().items()])

    def nested_gen_in_list_outer(self):
        return [x for x in (y for y in super().items())]

    def nested_list_outer_in_gen_body_self(self):
        return list([y for y in super().items()] for _ in self)

    def nested_list_outer_in_gen_body_range(self):
        return list([y for y in super().items()] for _ in range(1))

    def nested_gen_outer_in_list_body_self(self):
        return [list(y for y in super().items()) for _ in self]

    def nested_gen_outer_in_list_body_range(self):
        return [list(y for y in super().items()) for _ in range(1)]

    def list_body_in_gen_body_self(self):
        return list([super().value() for _ in range(1)] for _ in self)

    def list_body_in_gen_body_self_self(self):
        return list([super().value() for _ in self] for _ in range(1))

    def gen_body_in_list_body_self(self):
        return [list(super().value() for _ in range(1)) for _ in self]

    def gen_body_in_list_body_self2(self):
        return [list(super().value() for _ in self) for _ in range(1)]

    @staticmethod
    def no_args_outer():
        return [x for x in super().items()]

    @staticmethod
    def no_args_body():
        return [super().value() for _ in range(1)]

    @staticmethod
    def no_args_gen_body():
        return list(super().value() for _ in range(1))

    def gen_method_outer(self):
        yield [x for x in super().items()]

    def gen_method_body_self(self):
        yield [super().value() for _ in self]

    def gen_method_body_range(self):
        yield [super().value() for _ in range(1)]

    def lambda_in_outer(self):
        return [x for x in (lambda self: super().items())(self)]

    def lambda_in_body(self):
        return [(lambda self: super().value())(self) for _ in range(1)]

    def default_arg_in_outer(self):
        return [x for x in (lambda s=super(): s.items())()]

    def nested_class_body(self):
        class Inner(Base):
            try:
                outer = [x for x in super().items()]
            except Exception as exc:
                outer = "%s: %s" % (type(exc).__name__, exc)

            try:
                body = [super().value() for _ in range(1)]
            except Exception as exc:
                body = "%s: %s" % (type(exc).__name__, exc)

            if sys.version_info >= (3, 12):
                try:
                    gen = list(super().value() for _ in range(1))
                except Exception as exc:
                    gen = "%s: %s" % (type(exc).__name__, exc)
            else:
                gen = None

        return (Inner.outer, Inner.body, Inner.gen)

    def finally_cloned_outer(self, flag):
        res = None
        try:
            if flag:
                return res
        finally:
            res = [x for x in super().items()]
        return res

    def finally_cloned_body_self(self, flag):
        res = None
        try:
            if flag:
                return res
        finally:
            res = [super().value() for _ in self]
        return res

    def finally_cloned_body_range(self, flag):
        res = None
        try:
            if flag:
                return res
        finally:
            res = [super().value() for _ in range(1)]
        return res

    def finally_cloned_gen_self(self, flag):
        res = None
        try:
            if flag:
                return res
        finally:
            res = list(super().value() for _ in self)
        return res

    def finally_cloned_gen_range(self, flag):
        res = None
        try:
            if flag:
                return res
        finally:
            res = list(super().value() for _ in range(1))
        return res


for name in (
    "plain",
    "list_outer",
    "set_outer",
    "dict_outer",
    "gen_outer",
    "gen_outer_freevars",
    "list_body_range",
    "set_body_range",
    "dict_body_range",
    "gen_body_range",
    "list_body_self",
    "set_body_self",
    "dict_body_self",
    "gen_body_self",
    "list_if_self",
    "list_if_range",
    "list_inner_for_self",
    "list_inner_for_range",
    "gen_if_self",
    "gen_if_range",
    "gen_inner_for_self",
    "gen_inner_for_range",
    "nested_outer_outer",
    "nested_outer_body_self",
    "nested_outer_body_range",
    "nested_body_outer_self",
    "nested_body_outer_range",
    "nested_body_body_self_range",
    "nested_list_in_gen_outer",
    "nested_gen_in_list_outer",
    "nested_list_outer_in_gen_body_self",
    "nested_list_outer_in_gen_body_range",
    "nested_gen_outer_in_list_body_self",
    "nested_gen_outer_in_list_body_range",
    "list_body_in_gen_body_self",
    "list_body_in_gen_body_self_self",
    "gen_body_in_list_body_self",
    "gen_body_in_list_body_self2",
    "no_args_outer",
    "no_args_body",
    "no_args_gen_body",
    "gen_method_outer",
    "gen_method_body_self",
    "gen_method_body_range",
    "lambda_in_outer",
    "lambda_in_body",
    "default_arg_in_outer",
    "nested_class_body",
):
    print(name)
    try:
        result = getattr(Child(), name)()
        if name.startswith("gen_method"):
            result = list(result)
        print("  ->", result)
    except Exception as exc:
        print("  -> %s: %s" % (type(exc).__name__, exc))

for name in (
    "finally_cloned_outer",
    "finally_cloned_body_self",
    "finally_cloned_body_range",
    "finally_cloned_gen_self",
    "finally_cloned_gen_range",
):
    for flag in (False, True):
        print("%s(%s)" % (name, flag))
        try:
            print("  ->", getattr(Child(), name)(flag))
        except Exception as exc:
            print("  -> %s: %s" % (type(exc).__name__, exc))


class TopLevelClass(Base):
    try:
        outer = [x for x in super().items()]
    except Exception as exc:
        outer = "%s: %s" % (type(exc).__name__, exc)

    try:
        body = [super().value() for _ in range(1)]
    except Exception as exc:
        body = "%s: %s" % (type(exc).__name__, exc)

    if sys.version_info >= (3, 12):
        try:
            gen = list(super().value() for _ in range(1))
        except Exception as exc:
            gen = "%s: %s" % (type(exc).__name__, exc)
    else:
        gen = None

    try:
        zero_arg_lambda = (lambda: super())()
    except Exception as exc:
        zero_arg_lambda = "%s: %s" % (type(exc).__name__, exc)

    def _deleted_arg0(a):
        del a
        return super()

    try:
        deleted_arg0 = _deleted_arg0(1)
    except Exception as exc:
        deleted_arg0 = "%s: %s" % (type(exc).__name__, exc)


print(
    "TopLevelClass",
    (
        TopLevelClass.outer,
        TopLevelClass.body,
        TopLevelClass.gen,
        TopLevelClass.zero_arg_lambda,
        TopLevelClass.deleted_arg0,
    ),
)


class SeparateIterator:
    def __init__(self):
        self._n = 0

    def __iter__(self):
        return self

    def __next__(self):
        if self._n < 2:
            self._n += 1
            return self._n
        raise StopIteration


class SeparateIterChild(Base):
    def __iter__(self):
        return SeparateIterator()

    def gen_body_self(self):
        return list(super().value() for _ in self)


print("separate_iter_gen_body_self")
try:
    print("  ->", SeparateIterChild().gen_body_self())
except Exception as exc:
    print("  -> %s: %s" % (type(exc).__name__, exc))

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
