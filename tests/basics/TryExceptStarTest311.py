#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


import sys
import traceback


def test_raise_and_catch_no_assign():
    try:
        raise ExceptionGroup("test", [ValueError("1")])
    except* ValueError:
        print("caught")


test_raise_and_catch_no_assign()


def test_raise_and_catch():
    try:
        raise ExceptionGroup("test", [ValueError("1")])
    except* ValueError as error:
        print(repr(error))
        print(error.exceptions)


test_raise_and_catch()


def test_raise_and_catch_non_exception_group():
    try:
        raise ValueError("Nobody expects the Spanish Inquisition")
    except* ValueError as error:
        print(repr(error))
        print(error.exceptions)


test_raise_and_catch_non_exception_group()


def test_raise_and_dont_catch():
    try:
        try:
            raise TypeError("123")
        except* ValueError:
            print("bad!")
    except Exception as outer:
        print(repr(outer))


test_raise_and_dont_catch()


def test_remaining_exceptions():
    try:
        try:
            raise ExceptionGroup("test", [ValueError("1"), TypeError("2")])
        except* ValueError as error:
            print(repr(error))
            print(error.exceptions)
    except Exception as outer:
        print(outer)


test_remaining_exceptions()


def test_multiple_handlers():
    try:
        raise ExceptionGroup("test", [ValueError("1"), TypeError("2")])
    except* ValueError as error:
        print(type(error))
        print(repr(error))
        print(error.exceptions)
    except* TypeError as error:
        print(type(error))
        print(repr(error))
        print(error.exceptions)


test_multiple_handlers()


def test_multiple_handlers_with_remaining():
    try:
        try:
            raise ExceptionGroup(
                "test", [ValueError("1"), TypeError("2"), RuntimeError("3")]
            )
        except* ValueError as error:
            print(type(error))
            print(repr(error))
            print(error.exceptions)
        except* TypeError as error:
            print(type(error))
            print(repr(error))
            print(error.exceptions)
    except Exception as outer:
        print(outer)


test_multiple_handlers_with_remaining()


def test_catch_multiple_types():
    try:
        raise ExceptionGroup("test", [ValueError("1"), TypeError("2")])
    except* (ValueError, TypeError) as error:
        print(repr(error))
        print(error.exceptions)


test_catch_multiple_types()


def test_catch_multiple_types_with_remaining():
    try:
        try:
            raise ExceptionGroup(
                "test", [ValueError("1"), TypeError("2"), RuntimeError("3")]
            )
        except* (ValueError, TypeError) as error:
            print(repr(error))
            print(error.exceptions)
    except Exception as outer:
        print(outer)


test_catch_multiple_types_with_remaining()


def test_reraise_leaf_exception():
    try:
        try:
            raise ExceptionGroup("test", [ValueError("1")])
        except* ValueError as error:
            raise error.exceptions[0]
    except Exception as outer:
        print(repr(outer))
        print(repr(outer.__context__))


# Before Python 3.11.4, a single exception raised from an "except*" clause
# was wrapped in an exception group, see CPython issue #103590. Nuitka
# implements the fixed behavior for all versions.
if sys.version_info >= (3, 11, 4):
    test_reraise_leaf_exception()


def test_raise_new_group_with_same_leaf():
    try:
        try:
            raise ExceptionGroup("test", [ValueError("1")])
        except* ValueError as error:
            raise ExceptionGroup("new", [error.exceptions[0]])
    except Exception as outer:
        print(repr(outer))
        print(repr(outer.__context__))


if sys.version_info >= (3, 11, 4):
    test_raise_new_group_with_same_leaf()


def test_nested_scopes_in_handler():
    try:
        raise ExceptionGroup("test", [ValueError("1")])
    except* ValueError:

        def nested_return():
            return "nested return"

        print(nested_return())

    try:
        raise ExceptionGroup("test", [ValueError("1")])
    except* ValueError:
        for _i in range(1):
            break
        print("nested break")

    try:
        raise ExceptionGroup("test", [ValueError("1")])
    except* ValueError:
        for _i in range(2):
            continue
        print("nested continue")

    try:
        raise ExceptionGroup("test", [ValueError("1")])
    except* ValueError:
        print((lambda: "nested lambda")())


test_nested_scopes_in_handler()


def make_eg():
    return ExceptionGroup("eg", [ValueError(1), TypeError(2), ValueError(3)])


def is_value_error(exc):
    return isinstance(exc, ValueError)


def is_type_error(exc):
    return isinstance(exc, TypeError)


def test_basic_split_and_subgroup():
    eg = make_eg()

    match, rest = eg.split(lambda e: isinstance(e, ValueError))
    print("split lambda:", repr(match), repr(rest))

    match, rest = eg.split(is_type_error)
    print("split def:", repr(match), repr(rest))

    sub = eg.subgroup(lambda e: isinstance(e, ValueError))
    print("subgroup lambda:", repr(sub))

    sub = eg.subgroup(is_type_error)
    print("subgroup def:", repr(sub))


test_basic_split_and_subgroup()


def test_passthrough_and_no_match():
    eg = make_eg()

    match, rest = eg.split(lambda e: True)
    print("split passthrough:", match is eg, rest)

    sub = eg.subgroup(lambda e: True)
    print("subgroup passthrough:", sub is eg)

    match, rest = eg.split(lambda e: False)
    print("split no match:", match, rest is eg, repr(rest))

    sub = eg.subgroup(lambda e: False)
    print("subgroup no match:", sub)


test_passthrough_and_no_match()


def test_closures_and_callables():
    eg = make_eg()

    def make_pred(target_type):
        return lambda e: isinstance(e, target_type)

    print("closure split:", repr(eg.split(make_pred(ValueError))))
    print("closure subgroup:", repr(eg.subgroup(make_pred(TypeError))))

    class Helper:
        def bound_method(self, exc):
            return isinstance(exc, ValueError)

        @staticmethod
        def static_method(exc):
            return isinstance(exc, ValueError)

        @classmethod
        def class_method(cls, exc):
            return isinstance(exc, ValueError)

    class CallableObj:
        def __call__(self, exc):
            return isinstance(exc, ValueError)

    helper = Helper()
    print("staticmethod class:", repr(eg.split(Helper.static_method)))
    print("staticmethod instance:", repr(eg.subgroup(helper.static_method)))

    for label, candidate in (
        ("bound_method", helper.bound_method),
        ("unbound_method", Helper.bound_method),
        ("class_method", Helper.class_method),
        ("callable_obj", CallableObj()),
        ("builtin_func", callable),
        ("non_exc_type", int),
        ("bad_str", "not a matcher"),
        ("bad_tuple", (ValueError, 42)),
    ):
        for method_name in ("split", "subgroup"):
            try:
                res = getattr(eg, method_name)(candidate)
                print(label, method_name, "ok:", repr(res))
            except TypeError as err:
                print(label, method_name, "TypeError:", err)


test_closures_and_callables()


def test_nested_and_base_exception_group():
    inner_a = ExceptionGroup("inner_a", [ValueError(1), KeyError(2)])
    inner_b = BaseExceptionGroup("inner_b", [KeyboardInterrupt(3), TypeError(4)])
    outer = BaseExceptionGroup("outer", [inner_a, inner_b, ValueError(5)])

    match, rest = outer.split(lambda e: isinstance(e, ValueError))
    print("nested leaf split:", repr(match), repr(rest))

    match, rest = outer.split(
        lambda e: isinstance(e, BaseExceptionGroup) and e.message == "inner_a"
    )
    print("nested group match identity:", match.exceptions[0] is inner_a, repr(rest))

    sub = outer.subgroup(lambda e: isinstance(e, KeyboardInterrupt))
    print("nested base subgroup:", type(sub).__name__, repr(sub))


test_nested_and_base_exception_group()


def test_metadata_and_notes():
    cause = RuntimeError("cause")
    try:
        try:
            raise OSError("context")
        except OSError:
            raise ExceptionGroup("meta", [ValueError(1), TypeError(2)]) from cause
    except ExceptionGroup as caught:
        caught.add_note("note1")
        match, rest = caught.split(is_value_error)

        print("tb preserved:", match.__traceback__ is caught.__traceback__)
        print("tb rest preserved:", rest.__traceback__ is caught.__traceback__)
        print("cause preserved:", match.__cause__ is cause, rest.__cause__ is cause)
        print(
            "context preserved:",
            match.__context__ is caught.__context__,
            rest.__context__ is caught.__context__,
        )
        print("notes copied:", match.__notes__, rest.__notes__)
        match.__notes__.append("only_match")
        print("notes independent:", caught.__notes__, match.__notes__, rest.__notes__)

    eg_bad_notes = make_eg()
    eg_bad_notes.__notes__ = 123
    match, rest = eg_bad_notes.split(is_value_error)
    print(
        "non-sequence notes:",
        hasattr(match, "__notes__"),
        hasattr(rest, "__notes__"),
    )


test_metadata_and_notes()


def test_subclasses_and_unbound():
    class CustomEG(ExceptionGroup):
        def __new__(cls, message, excs, tag):
            obj = super().__new__(cls, message, excs)
            obj.tag = tag
            return obj

        def derive(self, excs):
            return CustomEG(self.message, excs, self.tag)

        def split(self, condition):
            return super().split(condition)

        def subgroup(self, condition):
            return super().subgroup(condition)

    custom = CustomEG("custom", [ValueError(1), TypeError(2)], "t1")
    match, rest = custom.split(is_value_error)
    print(
        "custom split:", type(match).__name__, match.tag, type(rest).__name__, rest.tag
    )

    sub = custom.subgroup(is_type_error)
    print("custom subgroup:", type(sub).__name__, sub.tag)

    eg = make_eg()
    print("unbound Base split:", repr(BaseExceptionGroup.split(eg, is_value_error)))
    print("unbound EG split:", repr(ExceptionGroup.split(eg, is_type_error)))
    print(
        "unbound Base subgroup:", repr(BaseExceptionGroup.subgroup(eg, is_value_error))
    )

    class BadDeriveEG(ExceptionGroup):
        def derive(self, excs):
            return 42

    bad = BadDeriveEG("bad", [ValueError(1), TypeError(2)])
    for method_name in ("split", "subgroup"):
        try:
            getattr(bad, method_name)(is_value_error)
        except TypeError as err:
            print("bad derive", method_name, "TypeError:", err)


test_subclasses_and_unbound()


def test_truthiness_and_errors():
    eg = make_eg()

    match, rest = eg.split(lambda e: "yes" if isinstance(e, ValueError) else "")
    print("truthy str:", repr(match), repr(rest))

    class BadBool:
        def __bool__(self):
            raise RuntimeError("bool failed")

    try:
        eg.split(lambda e: BadBool())
    except RuntimeError as err:
        print("bad bool:", err)

    def raising_predicate(exc):
        if isinstance(exc, TypeError):
            raise ZeroDivisionError("predicate failed")
        return False

    try:
        eg.split(raising_predicate)
    except ZeroDivisionError as err:
        frame_names = [frame.name for frame in traceback.extract_tb(err.__traceback__)]
        print("raising predicate:", err, frame_names)

    uncompiled_pred = eval("lambda e: isinstance(e, ValueError)")
    print("eval pred:", repr(eg.split(uncompiled_pred)))
    print("type matcher:", repr(eg.split(ValueError)))
    print("tuple matcher:", repr(eg.subgroup((ValueError, TypeError))))

    for label, call in (
        ("no_args", lambda: eg.split()),
        ("two_args", lambda: eg.split(ValueError, TypeError)),
        ("kw_arg", lambda: eg.split(condition=ValueError)),
        ("wrong_self", lambda: BaseExceptionGroup.split(123, is_value_error)),
    ):
        try:
            call()
        except TypeError as err:
            print("arg error", label, ":", type(err).__name__)


test_truthiness_and_errors()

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
