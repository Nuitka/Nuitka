#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tests for exception state with "yield from" delegation."""

import sys
import threading


def current_exception():
    return sys.exc_info()[1]


# Thrown exception through yield from, using the delegating handler state.
def inner_plain():
    yield "inner"
    yield "inner-end"


def outer_handled():
    try:
        raise KeyError("outer handled")
    except KeyError:
        yield from inner_plain()


g = outer_handled()
next(g)
try:
    g.throw(ValueError("through"))
except ValueError as e:
    print("Yield from throw context: %r" % (e.__context__,))


# Nested generators see the exception state of the delegating generator.
def inner_state():
    print("Inner sees: %r" % (current_exception(),))
    yield
    print("Inner resumed sees: %r" % (current_exception(),))


def outer_state():
    try:
        raise KeyError("outer")
    except KeyError:
        print("Outer sees: %r" % (current_exception(),))
        yield from inner_state()
        print("Outer after inner sees: %r" % (current_exception(),))


g = outer_state()
next(g)
try:
    next(g)
except StopIteration:
    pass
print("Module after: %r" % (current_exception(),))


# A yield from after leaving an except block must not leak its state.
def inner_after_handler():
    yield 1


def outer_after_handler():
    try:
        raise KeyError("handled")
    except KeyError:
        pass
    yield from inner_after_handler()
    print("Outer after yield from: %r" % (current_exception(),))


g = outer_after_handler()
print("First: %r" % (next(g),))
try:
    next(g)
except StopIteration:
    pass
print("Caller after yield from: %r" % (current_exception(),))


# GeneratorExit thrown through yield from must not chain the close error.
def gen_finally():
    try:
        yield "first"
    finally:
        yield "second"


def gen_yield_from_finally():
    yield from gen_finally()


g = gen_yield_from_finally()
next(g)
try:
    g.throw(GeneratorExit())
except RuntimeError as e:
    print("Yield from close context: %r" % (e.__context__,))


class PlainIter:
    def __iter__(self):
        return self

    def __next__(self):
        return "plain"


class ThrowIter(PlainIter):
    def throw(self, *args):
        return args

    def close(self):
        print("Delegate closed")


def catch_delegated_error(child):
    try:
        yield from child
    except TypeError as error:
        yield str(error)


child = inner_plain()
g = catch_delegated_error(child)
print("Delegated generator first:", next(g))
print("Delegated invalid throw:", g.throw(42))
print("Child after invalid throw:", next(child))
g.close()

g = catch_delegated_error(ThrowIter())
print("Delegated iterator first:", next(g))
print("Delegated throw class:", g.throw(ValueError))
instance = ValueError()
forwarded = g.throw(instance)
assert len(forwarded) == 1 and forwarded[0] is instance
print("Delegated throw arguments:", g.throw(42, None, None))
try:
    g.throw(GeneratorExit(), 1, None)
except TypeError as error:
    print("Invalid delegated exit:", error)
else:
    raise AssertionError("Invalid GeneratorExit accepted")
print("After invalid delegated exit:", next(g))
g.close()


def testDelegatedExit():
    class Exit(GeneratorExit):
        def __init__(self):
            try:
                if close:
                    print("Close during exit:", generator.close())
                else:
                    print("Resume during exit:", next(generator, "finished"))
            except ValueError as error:
                print("Exit reentry rejected:", error)

    for close in (False, True):
        generator = catch_delegated_error(inner_plain())
        next(generator)
        try:
            generator.throw(Exit)
        except Exit:
            print("Delegated exit propagated")
        else:
            raise AssertionError("Delegated exit lost")


testDelegatedExit()


def testDelegateDuringThrow():
    def generate():
        yield "start"
        try:
            yield from ThrowIter()
        except Reenter:
            yield "caught in parent"

    def resume():
        try:
            print("Resume during throw:", next(generator))
        except ValueError as error:
            print("Resume rejected:", error)

    class Reenter(Exception):
        def __init__(self):
            if threaded:
                thread = threading.Thread(target=resume)
                thread.start()
                thread.join(10)
                assert not thread.is_alive()
            else:
                resume()

    for threaded in (False, True):
        generator = generate()
        next(generator)
        try:
            print("Throw during transition:", generator.throw(Reenter))
        except Reenter:
            print("Exception propagated at first yield")
        generator.close()


testDelegateDuringThrow()


def testBusyThrowInstance():
    checks = []

    class Meta(type):
        def __subclasscheck__(cls, other):
            checks.append(other)
            return True

    class Error(Exception, metaclass=Meta):
        pass

    def generate():
        try:
            generator.throw(Error())
        except ValueError as error:
            yield str(error)
        else:
            raise AssertionError("Busy throw accepted")

    generator = generate()
    print("Busy throw:", next(generator))
    assert not checks
    generator.close()


testBusyThrowInstance()


def testDelegateFinalizer():
    class Delegate(PlainIter):
        def __del__(self):
            try:
                print("Finalizer resumed generator:", next(generator, "finished"))
            except ValueError as error:
                print("Finalizer reentry rejected:", error)

    def generate():
        yield from Delegate()

    generator = generate()
    next(generator)
    try:
        generator.throw(GeneratorExit)
    except GeneratorExit:
        print("Exit after finalizer")
    else:
        raise AssertionError("Exit lost in finalizer")


testDelegateFinalizer()


class BadThrowAttrIter:
    def __iter__(self):
        return self

    def __next__(self):
        return "bad-attr"

    def __getattr__(self, name):
        if name == "throw":
            raise RuntimeError("lookup failed")
        raise AttributeError(name)


# A native generator between the compiled generator and the iterator handles
# a missing throw method differently from a failing attribute lookup.
_uncomp_ns = {}
exec(
    """
def uncomp_delegator(it):
    try:
        yield from it
    except Exception as e:
        yield ("caught", type(e).__name__, e.args)

def uncomp_suspended(error):
    try:
        raise error
    except LookupError:
        yield
""",
    _uncomp_ns,
)


def comp_outer_delegator(it):
    yield from _uncomp_ns["uncomp_delegator"](it)


g = comp_outer_delegator(PlainIter())
print("Uncompiled yf plain iter first:", next(g))
print("Uncompiled yf plain iter throw:", g.throw(ValueError("boom")))

g = comp_outer_delegator(BadThrowAttrIter())
print("Uncompiled yf bad attr first:", next(g))
try:
    g.throw(ValueError("boom"))
except RuntimeError as e:
    print("Uncompiled yf bad attr throw:", type(e).__name__, e.args)


def testCyclicContext():
    def suspended(error):
        try:
            raise error
        except LookupError:
            yield

    def delegating(error):
        yield from _uncomp_ns["uncomp_suspended"](error)

    for generate in (None, suspended, delegating):
        for length in (1, 2, 6, 7):
            handled = LookupError()
            chain = [handled] + [RuntimeError() for _ in range(length - 1)]
            for index in range(length - 1):
                chain[index].__context__ = chain[index + 1]

            for closes_cycle in (False, True):
                raised = ValueError()
                if generate is not None:
                    generator = generate(handled)
                    next(generator)

                target = raised if closes_cycle else chain[length // 2]
                chain[-1].__context__ = target
                try:
                    if generate is None:
                        try:
                            raise handled
                        except LookupError:
                            raise raised
                    else:
                        generator.throw(raised)
                except ValueError as caught:
                    assert caught is raised
                    assert caught.__context__ is handled
                    assert chain[-1].__context__ is (None if closes_cycle else target)
                else:
                    raise AssertionError("Exception lost")


# Older CPython versions can loop forever on a pre-existing context cycle.
if sys.version_info >= (3, 11):
    testCyclicContext()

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
