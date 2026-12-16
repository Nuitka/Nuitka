#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tests for generator and coroutine close(), throw() and delegation.

Also covers cancellation across await and special method lookup order in "async with".
"""

import asyncio
import inspect
import sys


class AwaitException(Exception):
    pass


throw_namespace = {"AwaitException": AwaitException}

exec(
    """\
import types

@types.coroutine
def awaitable():
    yield ("throw",)

async def leaf():
    try:
        await awaitable()
    except AwaitException:
        return b"payload"

async def mid():
    body = await leaf()
    return {"body": body}

async def leaf_empty():
    try:
        await awaitable()
    except AwaitException:
        return

async def mid_empty():
    body = await leaf_empty()
    return {"body": body}
""",
    throw_namespace,
)

mid = throw_namespace["mid"]
mid_empty = throw_namespace["mid_empty"]


def run_until_complete(coro):
    exc = False

    while True:
        try:
            if exc:
                exc = False
                fut = coro.throw(AwaitException)
            else:
                fut = coro.send(None)
        except StopIteration as ex:
            return ex.args[0] if ex.args else None

        if fut == ("throw",):
            exc = True


async def top():
    return await mid()


async def top_empty():
    return await mid_empty()


print(run_until_complete(top()))
print(run_until_complete(top_empty()))

send_namespace = {}

exec(
    """\
import types

@types.coroutine
def resume_with_value():
    result = yield ("send",)
    return result
""",
    send_namespace,
)


def run_until_complete_with_send(coro, value):
    first = coro.send(None)
    assert first == ("send",), first

    try:
        coro.send(value)
    except StopIteration as ex:
        return ex.args[0] if ex.args else None

    assert False, "coroutine should have completed"


async def top_send_value_bridge():
    result = await send_namespace["resume_with_value"]()
    print(type(result).__module__, type(result).__name__, repr(result))


run_until_complete_with_send(top_send_value_bridge(), {"sent": 17})

# Keep the inner coroutine uncompiled so the await path crosses the
# compiled/uncompiled coroutine boundary during cancellation handling.
bridge_namespace = {}

exec(
    """\
import asyncio

def get_current_task(loop):
    if hasattr(asyncio, "current_task"):
        return asyncio.current_task()

    return asyncio.Task.current_task(loop=loop)

def create_future(loop):
    if hasattr(loop, "create_future"):
        return loop.create_future()

    return asyncio.Future(loop=loop)

def create_task(loop, coro):
    if hasattr(asyncio, "create_task"):
        return asyncio.create_task(coro)

    return asyncio.ensure_future(coro, loop=loop)

async def run_inner():
    loop = asyncio.get_event_loop()
    current_task = get_current_task(loop)
    result_future = create_future(loop)

    async def request_cancel():
        current_task.cancel()

    cancel_task = create_task(loop, request_cancel())

    def deliver_result(_task):
        if not result_future.done():
            result_future.set_result(42)

    cancel_task.add_done_callback(deliver_result)

    try:
        await asyncio.sleep(3600)
    except asyncio.CancelledError:
        return await result_future
""",
    bridge_namespace,
)


async def top_cancel_await_bridge():
    result = await bridge_namespace["run_inner"]()
    print(type(result).__module__, type(result).__name__, repr(result))


def run_async(coro):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        return loop.run_until_complete(coro)
    finally:
        asyncio.set_event_loop(None)
        loop.close()


run_async(top_cancel_await_bridge())

print("Closing coroutine before start:")


async def close_before_start():
    return 1


coro = close_before_start()
coro.close()
print("Coroutine state after close is", inspect.getcoroutinestate(coro))

coro.close()
print("Closed again without trouble")


def testDelegationInspection():
    def checkState(expected):
        assert inspect.getgeneratorstate(outer) == expected
        if sys.version_info >= (3, 11):
            assert outer.gi_suspended is (expected == inspect.GEN_SUSPENDED)
        if sys.version_info >= (3, 15):
            assert outer.gi_state == expected

    def checkRunning(where, expected):
        checkState(inspect.GEN_RUNNING)
        assert outer.gi_running
        assert outer.gi_yieldfrom is expected, where
        calls.append(where)

    class Iterable:
        def __iter__(self):
            checkRunning("iter", None)
            return delegate

    class Delegate:
        def __next__(self):
            checkRunning("next", None)
            return 1

        def throw(self, *args):
            checkRunning("throw", visible_during_exception)
            return 2

        def close(self):
            checkRunning("close", visible_during_exception)

    def generate():
        yield from Iterable()

    delegate = Delegate()
    visible_during_exception = delegate if sys.version_info < (3, 13) else None
    for throw_exit in (False, True):
        calls = []
        outer = generate()
        checkState(inspect.GEN_CREATED)
        assert outer.gi_yieldfrom is None
        first = next(outer)
        assert first == 1
        checkState(inspect.GEN_SUSPENDED)
        assert outer.gi_yieldfrom is delegate
        second = outer.throw(KeyError())
        assert second == 2
        checkState(inspect.GEN_SUSPENDED)
        assert outer.gi_yieldfrom is delegate
        if throw_exit:
            error = GeneratorExit()
            try:
                outer.throw(error)
            except GeneratorExit as caught:
                assert caught is error
            else:
                raise AssertionError("GeneratorExit did not propagate")
        else:
            outer.close()
        assert calls == ["iter", "next", "throw", "close"]
        checkState(inspect.GEN_CLOSED)
        assert outer.gi_yieldfrom is None
        assert not outer.gi_running


testDelegationInspection()


def testReentrantThrow():
    def generate():
        for value in (123, KeyError()):
            try:
                generator.throw(value)
            except (TypeError, ValueError) as error:
                errors.append(type(error))
        yield 1

    errors = []
    generator = generate()
    items = list(generator)
    assert items == [1]
    assert errors == [
        ValueError if sys.version_info >= (3, 15) else TypeError,
        ValueError,
    ]


testReentrantThrow()


def testCloseDuringThrowLookup():
    class Delegate:
        def __await__(self):
            return self

        def __next__(self):
            return "pause"

        @property
        def throw(self):
            try:
                outer.close()
            except ValueError:
                assert sys.version_info >= (3, 15)
            else:
                assert inspect.getcoroutinestate(outer) == inspect.CORO_CLOSED
            return self.handle

        def handle(self, *args):
            assert inspect.getcoroutinestate(outer) == inspect.CORO_RUNNING
            return "handled"

    async def run():
        await Delegate()

    outer = run()
    first = outer.send(None)
    assert first == "pause"
    result = outer.throw(KeyError)
    assert result == "handled"
    if sys.version_info >= (3, 15):
        assert outer.cr_suspended
        outer.close()
    assert inspect.getcoroutinestate(outer) == inspect.CORO_CLOSED


# CPython 3.10 can crash when the delegate closes the coroutine during lookup.
if sys.version_info >= (3, 11):
    testCloseDuringThrowLookup()


def gen_return():
    try:
        yield
    except GeneratorExit:
        return "closed"


def gen_none():
    try:
        yield
    except GeneratorExit:
        pass


g = gen_return()
next(g)
print("Generator close return:", repr(g.close()))

g = gen_none()
next(g)
print("Generator close none:", repr(g.close()))

g = gen_return()
print("Generator close unstarted:", repr(g.close()))

g = gen_return()
next(g)
try:
    next(g)
except StopIteration:
    pass
print("Generator close exhausted:", repr(g.close()))


class Suspend:
    """Awaitable that gives control back to the caller of the coroutine."""

    def __await__(self):
        yield None


async def coro_return():
    try:
        await Suspend()
    except GeneratorExit:
        return "closed"


async def coro_none():
    try:
        await Suspend()
    except GeneratorExit:
        pass


for factory in (coro_return, coro_none):
    coro = factory()
    coro.send(None)
    print("Coroutine close %s:" % factory.__name__, repr(coro.close()))

coro = coro_return()
print("Coroutine close unstarted:", repr(coro.close()))

print("Class body reads local assigned later in coroutine:")


async def class_body_reads_later_local():
    class C:
        x = 1
        y = x

    x = 5

    return C.y, x


print(run_async(class_body_reads_later_local()))

print("Coroutine exception state:")


def current_exception():
    return sys.exc_info()[1]


async def coro_context():
    try:
        raise KeyError("coro handled")
    except KeyError:
        await Suspend()


coro = coro_context()
coro.send(None)
try:
    coro.throw(ValueError("coro thrown"))
except ValueError as e:
    print("Coroutine throw context: %r" % (e.__context__,))


coro = coro_context()
try:
    raise LookupError("caller")
except LookupError as original:
    try:
        coro.throw(ValueError(), 1, None)
    except TypeError as error:
        print("Invalid coroutine throw", error, error.__context__ is original)
    else:
        raise AssertionError("Invalid coroutine throw accepted")
finally:
    coro.close()


async def coro_leak():
    await Suspend()
    try:
        raise KeyError("coro in generator")
    except KeyError:
        await Suspend()
    await Suspend()


coro = coro_leak()
coro.send(None)
try:
    raise ValueError("coro caller")
except ValueError:
    coro.send(None)
coro.send(None)
print("Coroutine after handler: %r" % (current_exception(),))


async def coro_after_handler():
    try:
        raise KeyError("coro handled")
    except KeyError:
        pass
    await Suspend()
    print("Coroutine after handler await: %r" % (current_exception(),))


coro = coro_after_handler()
coro.send(None)
try:
    coro.send(None)
except StopIteration:
    pass
print("Caller after coroutine: %r" % (current_exception(),))

print("Async with statement special method ordering:")


class NonContextManager1:
    async def __aenter__(self):
        print("Called __aenter__ despite missing __aexit__")
        return self


class NonContextManager2:
    async def __aexit__(self, exc_type, exc_value, traceback):
        print("Called __aexit__ despite missing __aenter__")
        return False


class NotAtAllContextManager:
    pass


class AsyncContextManager(object):
    async def __aenter__(self):
        print("Entered async context manager")
        return 42

    async def __aexit__(self, exc_type, exc_value, traceback):
        print("Async context manager exit sees", exc_type, exc_value)
        return False


async def useAsyncWithStatements():
    try:
        async with NonContextManager1():
            pass
    except Exception as e:
        print("Caught for async context manager without __aexit__", repr(e))

    try:
        async with NonContextManager2():
            pass
    except Exception as e:
        print("Caught for async context manager without __aenter__", repr(e))

    try:
        async with NotAtAllContextManager():
            pass
    except Exception as e:
        print("Caught for async context manager without any special methods", repr(e))

    async with AsyncContextManager() as value:
        print("Async context manager value", value)


run_async(useAsyncWithStatements())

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
