#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tests for asynchronous generator exception state."""

import asyncio
import gc
import inspect
import sys
import threading
import weakref


def current_exception():
    return sys.exc_info()[1]


def run_async(awaitable):
    if hasattr(asyncio, "run"):
        asyncio.run(awaitable)
    else:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(awaitable)


# Async generator athrow context, and state restored on a later resume.
async def agen_context():
    try:
        raise KeyError("agen handled")
    except KeyError:
        yield 1


async def run_agen_context():
    agen = agen_context()
    await agen.__anext__()
    try:
        await agen.athrow(ValueError("agen thrown"))
    except ValueError as e:
        print("Async generator throw context: %r" % (e.__context__,))


run_async(run_agen_context())


def checkResume(step, expected=1):
    try:
        step.send(None)
    except StopIteration as result:
        assert result.value == expected
    else:
        raise AssertionError("Generator did not resume")


def checkClose(agen):
    close = agen.aclose()
    try:
        close.send(None)
    except StopIteration:
        return close
    raise AssertionError("Generator did not close")


def checkInvalidAthrow(args):
    agen = agen_context()
    try:
        raise LookupError("caller")
    except LookupError as original:
        step = agen.athrow(*args)
        try:
            step.send(None)
        except TypeError as error:
            print("Invalid async generator throw", error)
            assert error.__context__ is original
        else:
            raise AssertionError("Invalid async generator throw accepted")
        assert not agen.ag_running

    checkResume(agen.__anext__())
    if sys.version_info >= (3, 8, 2):
        checkReuse(step.send, None)
    checkClose(agen)


def checkAthrowArity(args):
    agen = agen_context()
    step = None
    try:
        step = agen.athrow(*args)
        step.send(None)
    except TypeError as error:
        print("Wrong athrow argument count", error, step is None, agen.ag_running)
    else:
        raise AssertionError("Wrong athrow argument count accepted")

    if step is not None:
        checkResume(step)
    checkClose(agen)


def checkCompletionContext():
    async def catchAndReturn():
        try:
            yield 1
        except ValueError:
            return

    agen = agen_context()
    exhausted = agen_context()
    caught = catchAndReturn()
    checkResume(exhausted.__anext__())
    checkResume(caught.__anext__())
    try:
        raise LookupError("caller")
    except LookupError as original:
        for step in (
            agen.__anext__(),
            agen.aclose(),
            agen.athrow(ValueError),
            agen.asend(None),
            exhausted.__anext__(),
            caught.athrow(ValueError),
        ):
            try:
                step.send(None)
            except (StopIteration, StopAsyncIteration) as error:
                print(
                    "Async completion",
                    type(error).__name__,
                    error.args,
                    error.__context__ is original,
                )
            else:
                raise AssertionError("Awaitable did not finish")
            assert current_exception() is original

    agen = agen_context()
    checkResume(agen.__anext__())
    try:
        agen.athrow(GeneratorExit).send(None)
    except (GeneratorExit, StopIteration) as error:
        print("Uncaught async generator exit", type(error).__name__)
    else:
        raise AssertionError("GeneratorExit lost")


def checkFreshThrowContext():
    agen = agen_context()
    try:
        raise LookupError("caller")
    except LookupError as original:
        for step in (agen.athrow(ValueError), agen.aclose()):
            try:
                step.throw(KeyError)
            except RuntimeError as error:
                assert error.__context__ is original
            else:
                raise AssertionError("Fresh awaitable accepted throw")
    checkClose(agen)


def checkAthrowReuse():
    async def generate():
        try:
            yield 1
        except ValueError:
            yield 2
        except GeneratorExit:
            raise LookupError("close failed")
        yield 3

    agen = generate()
    checkResume(agen.__anext__())
    step = agen.athrow(ValueError)
    for _ in range(2):
        try:
            step.send(None)
        except (StopIteration, RuntimeError) as error:
            print("Repeated athrow send", type(error).__name__, error.args)
        else:
            raise AssertionError("Unexpected suspension")
    checkClose(agen)

    agen = generate()
    checkResume(agen.__anext__())
    close = agen.aclose()
    try:
        close.send(None)
    except LookupError:
        pass
    else:
        raise AssertionError("Close error lost")
    try:
        close.throw(KeyError)
    except (RuntimeError, KeyError) as error:
        print("Reused failed aclose", type(error).__name__)
    else:
        raise AssertionError("Failed aclose accepted throw")


def checkInvalidInitialSend():
    def send():
        start.wait()
        for _ in range(20000):
            try:
                step.send(1)
            except RuntimeError as error:
                assert "non-None" in str(error)
            else:
                raise AssertionError("Invalid initial send accepted")
        completed.append(True)

    agen = agen_context()
    checkResume(agen.__anext__())
    step = agen.athrow(KeyError())
    start = threading.Barrier(2)
    completed = []
    worker = threading.Thread(target=send)
    worker.start()
    start.wait()
    try:
        while worker.is_alive():
            assert not agen.ag_running
    finally:
        worker.join()
    assert completed == [True]
    try:
        step.send(None)
    except KeyError:
        pass
    else:
        raise AssertionError("Lost exception after invalid send")


def checkResumedAthrow():
    class Pause:
        def __await__(self):
            yield "pause"

    async def generate():
        try:
            yield 1
        except KeyError:
            await Pause()
            yield 2
        if sys.version_info >= (3, 12):
            assert not agen.ag_running
            expected = "AGEN_CREATED" if sys.version_info < (3, 15) else "AGEN_RUNNING"
            assert inspect.getasyncgenstate(agen) == expected
        yield "resumed"
        await Pause()
        yield 3

    agen = generate()
    checkResume(agen.__anext__())
    step = agen.athrow(KeyError())
    first = step.send(None)
    assert first == "pause"
    checkResume(step, 2)
    assert not agen.ag_running
    checkResume(step, "resumed")

    # After an intermediate await, CPython lets the original athrow
    # resume the frame even while another asend is suspended.
    other = agen.asend(None)
    second = other.send(None)
    assert second == "pause" and agen.ag_running
    checkResume(step, 3)
    assert not agen.ag_running
    checkClose(agen)


def checkReuse(operation, argument):
    try:
        raise LookupError("caller")
    except LookupError as original:
        try:
            operation(argument)
        except (RuntimeError, StopIteration) as error:
            print("Reused awaitable", type(error).__name__, error)
            assert error.__context__ is original
        else:
            raise AssertionError("Reused awaitable accepted")


def checkAsendOwnership():
    def checkStates(coro_state, agen_state):
        assert inspect.getcoroutinestate(driver) == coro_state
        if sys.version_info >= (3, 11):
            assert driver.cr_suspended is (coro_state == inspect.CORO_SUSPENDED)
        if sys.version_info >= (3, 12):
            assert agen.ag_suspended is (agen_state == "AGEN_SUSPENDED")
            if sys.version_info < (3, 15) and agen.ag_running:
                assert inspect.getasyncgenstate(agen) == "AGEN_RUNNING"
            else:
                assert inspect.getasyncgenstate(agen=agen) == agen_state
        if sys.version_info >= (3, 15):
            assert driver.cr_state == coro_state
            assert agen.ag_state == agen_state

    class Marker(Exception):
        pass

    class Pause:
        def __await__(self):
            yield "pause"
            yield "again"

    async def generate():
        assert agen.ag_running
        checkStates(inspect.CORO_RUNNING, "AGEN_RUNNING")
        await Pause()
        yield "done"
        yield "retry"

    async def drive():
        await step

    agen = generate()
    step = agen.asend(None)
    driver = drive()
    checkStates(inspect.CORO_CREATED, "AGEN_CREATED")
    first = driver.send(None)
    assert first == "pause"
    checkStates(inspect.CORO_SUSPENDED, "AGEN_SUSPENDED")
    assert agen.ag_running is (sys.version_info >= (3, 8))

    try:
        agen.asend(None).throw()
    except (TypeError, RuntimeError) as error:
        print("Competing asend throw", error, agen.ag_running)
    else:
        raise AssertionError("Competing throw accepted")

    second = step.send(None)
    assert second == "again"
    print("Resumed asend", agen.ag_running)

    if sys.version_info >= (3, 8):
        try:
            agen.athrow(KeyError).send(1)
        except RuntimeError as error:
            assert "already running" in str(error)
        else:
            raise AssertionError("Busy async generator accepted athrow")

        competing = agen.asend(None)
        try:
            competing.send(None)
        except RuntimeError as error:
            print("Competing asend", error)
        else:
            raise AssertionError("Competing asend accepted")

    try:
        step.send(None)
    except StopIteration as result:
        assert result.value == "done"
    else:
        raise AssertionError("asend did not finish")

    checkStates(inspect.CORO_SUSPENDED, "AGEN_SUSPENDED")
    assert not agen.ag_running
    checkReuse(step.send, None)
    checkReuse(step.throw, ValueError())

    marker = Marker()
    reference = weakref.ref(marker)
    try:
        driver.throw(marker)
    except (RuntimeError, StopIteration) as error:
        print("Delegated to completed asend", type(error).__name__, error)
    else:
        raise AssertionError("Delegated throw accepted")

    if sys.version_info >= (3, 8):
        checkReuse(competing.send, None)

    close = checkClose(agen)
    checkStates(inspect.CORO_CLOSED, "AGEN_CLOSED")
    checkReuse(close.throw, ValueError())
    return reference


def checkThrowLookupReentry():
    class Delegate:
        started = False

        def __await__(self):
            return self

        def __next__(self):
            if self.started:
                raise StopIteration
            self.started = True
            return "pause"

        @property
        def throw(self):
            if closing:
                raise AttributeError
            assert agen.ag_suspended is (sys.version_info < (3, 15))
            try:
                step.send(None)
            except StopAsyncIteration:
                assert sys.version_info < (3, 15)
            except ValueError:
                assert sys.version_info >= (3, 15)
            else:
                raise AssertionError("Unexpected result during lookup")
            return lambda *args: "handled"

    async def generate():
        await Delegate()
        if False:
            yield

    agen = generate()
    step = agen.__anext__()
    first = step.send(None)
    assert first == "pause"
    closing = False
    result = step.throw(KeyError)
    assert result == "handled"
    assert agen.ag_suspended is (sys.version_info >= (3, 15))
    if sys.version_info >= (3, 15):
        closing = True
        checkClose(agen)
    assert agen.ag_frame is None


def checkSharedAwaitables():
    class Pause:
        def __await__(self):
            entered.set()
            if not resume.wait(10):
                raise AssertionError("Timed out waiting to resume")
            yield "pause"

    async def coroutine():
        await Pause()

    async def generate():
        await Pause()
        yield "value"

    def run():
        results.append(step.send(None))

    for prefix, owner in (("cr", coroutine()), ("ag", generate())):
        entered = threading.Event()
        resume = threading.Event()
        results = []
        step = owner if prefix == "cr" else owner.__anext__()
        suspended = prefix + "_suspended"
        state = prefix + "_state"
        kind = "CORO" if prefix == "cr" else "AGEN"

        for name in (suspended, state):
            if hasattr(owner, name):
                try:
                    setattr(owner, name, False)
                except AttributeError:
                    pass
                else:
                    raise AssertionError(name)

        worker = threading.Thread(target=run)
        worker.start()
        try:
            if not entered.wait(10):
                raise AssertionError("Timed out waiting for the worker")
            assert getattr(owner, prefix + "_running")
            assert not getattr(owner, suspended)
            frame = getattr(owner, prefix + "_frame")
            assert frame.f_code is getattr(owner, prefix + "_code")
            if sys.version_info >= (3, 15):
                assert getattr(owner, state) is getattr(inspect, kind + "_RUNNING")

            if prefix == "cr":
                for method, args in (
                    (owner.send, (None,)),
                    (owner.throw, (KeyError(),)),
                    (owner.close, ()),
                ):
                    try:
                        method(*args)
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("Busy coroutine accepted reentry")
            else:
                for other in (
                    owner.__anext__(),
                    owner.athrow(KeyError),
                    owner.aclose(),
                ):
                    try:
                        other.send(None)
                    except RuntimeError:
                        pass
                    else:
                        raise AssertionError("Busy async generator accepted reentry")
                    assert owner.ag_running
        finally:
            resume.set()
            worker.join()

        assert results == ["pause"]
        assert getattr(owner, suspended)
        delegate = getattr(owner, prefix + "_await")
        assert delegate is not None
        if sys.version_info >= (3, 15):
            assert getattr(owner, state) is getattr(inspect, kind + "_SUSPENDED")

        if prefix == "cr":
            assert not owner.cr_running
            owner.close()
        else:
            assert owner.ag_running
            try:
                step.send(None)
            except StopIteration as result:
                assert result.value == "value"
            else:
                raise AssertionError("Missing async generator value")
            assert not owner.ag_running
            checkClose(owner)

        assert not getattr(owner, suspended)
        assert getattr(owner, prefix + "_frame") is None
        assert getattr(owner, prefix + "_await") is None
        assert frame.f_code is getattr(owner, prefix + "_code")
        if sys.version_info >= (3, 15):
            assert getattr(owner, state) is getattr(inspect, kind + "_CLOSED")


def checkSameAwaitable(kind):
    async def generate():
        try:
            yield 1
        finally:
            entered.set()
            if not resume.wait(10):
                raise AssertionError("Timed out waiting to resume")

    def run():
        try:
            step.send(None)
        except (StopAsyncIteration, KeyError, StopIteration) as error:
            completed.append(type(error))

    for method, args in (("send", (None,)), ("throw", (KeyError(),)), ("close", ())):
        agen = generate()
        checkResume(agen.__anext__())
        if kind == "asend":
            step = agen.asend(None)
            expected = StopAsyncIteration
        elif kind == "athrow":
            step = agen.athrow(KeyError())
            expected = KeyError
        else:
            step = agen.aclose()
            expected = StopIteration

        entered = threading.Event()
        resume = threading.Event()
        completed = []
        worker = threading.Thread(target=run)
        worker.start()
        try:
            if not entered.wait(10):
                raise AssertionError("Timed out waiting for the worker")
            try:
                getattr(step, method)(*args)
            except ValueError as error:
                assert str(error) == "async generator already executing"
            else:
                raise AssertionError("Busy awaitable accepted reentry")
            assert not agen.ag_running

            # Only a resumed athrow.send() leaves this wrapper usable.
            if kind == "athrow" and method == "send":
                try:
                    step.send(None)
                except ValueError as error:
                    assert str(error) == "async generator already executing"
                else:
                    raise AssertionError("Busy athrow accepted reentry")
            else:
                checkReuse(step.send, None)
                step.close()
        finally:
            resume.set()
            worker.join()
        assert completed == [expected]
        checkClose(agen)


if sys.version_info >= (3, 8):
    checkResumedAthrow()

if sys.version_info >= (3, 13):
    checkInvalidInitialSend()
    checkThrowLookupReentry()
    checkSharedAwaitables()
    for awaitable_kind in ("asend", "athrow", "aclose"):
        checkSameAwaitable(awaitable_kind)


for invalid_args in ((42,), (ValueError(), 1, None), (ValueError, None, 2)):
    checkInvalidAthrow(invalid_args)

checkAthrowArity(())
checkAthrowArity((ValueError, 1, 2, 3))
checkCompletionContext()
if sys.version_info < (3, 7, 5):
    checkFreshThrowContext()
checkAthrowReuse()

marker_ref = checkAsendOwnership()
gc.collect()
assert marker_ref() is None


async def agen_leak():
    yield 0
    try:
        raise KeyError("agen in generator")
    except KeyError:
        yield 1
    yield 2


async def caller_agen_leak():
    agen = agen_leak()
    await agen.__anext__()
    try:
        raise ValueError("agen caller")
    except ValueError:
        await agen.__anext__()
    await agen.__anext__()
    try:
        await agen.__anext__()
    except StopAsyncIteration:
        pass
    print("Async generator after handler: %r" % (current_exception(),))


run_async(caller_agen_leak())


async def check_invalid_asyncgen_iterables():
    try:
        _ = (x async for x in [1, 2, 3])
    except Exception as e:
        print("Asyncgen over list raised:", type(e).__name__)
    else:
        print("Asyncgen over list did not raise.")

    try:
        _ = ((x async for x in 42), 1)[1]
    except Exception as e:
        print("Asyncgen side effect over int raised:", type(e).__name__, e)
    else:
        print("Asyncgen side effect over int did not raise.")

    try:
        _ = (y async for y in (x async for x in agen_leak()))
    except Exception as e:
        print("Nested asyncgen expression raised:", type(e).__name__, e)
    else:
        print("Nested asyncgen expression created OK.")


run_async(check_invalid_asyncgen_iterables())


def check_asyncgen_athrow_genexit_nested_uncompiled():
    ns = {}
    exec(
        """
import types

class CustomLeafIter:
    def __init__(self, events):
        self.events = events

    def __iter__(self):
        return self

    def __await__(self):
        return self

    def __next__(self):
        self.events.append("custom:start")
        return "suspended"

    def throw(self, *args):
        self.events.append(("custom:throw", args[0].__name__))
        raise StopIteration("from-custom-throw")

    def close(self):
        self.events.append("custom:close")

@types.coroutine
def uncomp_leaf(events, behavior="normal"):
    events.append("leaf:start")
    try:
        yield "suspended"
    except GeneratorExit:
        events.append("leaf:genexit")
        if behavior == "ignore":
            yield "ignored"
        if behavior == "error":
            raise ValueError("leaf close error")
        if behavior == "catch":
            return "caught-in-leaf"
        raise

async def uncomp_coro_inner(events, behavior="normal"):
    events.append("coro_inner:start")
    try:
        if behavior == "custom":
            return await CustomLeafIter(events)
        return await uncomp_leaf(events, behavior)
    finally:
        events.append("coro_inner:finally")

async def uncomp_coro_mid(events, behavior="normal"):
    events.append("coro_mid:start")
    try:
        return await uncomp_coro_inner(events, behavior)
    finally:
        events.append("coro_mid:finally")

async def uncomp_coro_outer(events, behavior="normal", catch_genexit=False):
    events.append("coro_outer:start")
    try:
        return await uncomp_coro_mid(events, behavior)
    except GeneratorExit:
        events.append("coro_outer:genexit")
        if catch_genexit:
            return "caught-in-outer"
        raise
    finally:
        events.append("coro_outer:finally")

@types.coroutine
def uncomp_gen_inner(events, behavior="normal"):
    events.append("gen_inner:start")
    try:
        return (yield from uncomp_leaf(events, behavior))
    finally:
        events.append("gen_inner:finally")

@types.coroutine
def uncomp_gen_mid(events, behavior="normal"):
    events.append("gen_mid:start")
    try:
        return (yield from uncomp_gen_inner(events, behavior))
    finally:
        events.append("gen_mid:finally")

@types.coroutine
def uncomp_gen_outer(events, behavior="normal"):
    events.append("gen_outer:start")
    try:
        return (yield from uncomp_gen_mid(events, behavior))
    finally:
        events.append("gen_outer:finally")
""",
        ns,
    )

    async def comp_coro_catch(events):
        events.append("comp_coro:start")
        try:
            return await ns["uncomp_leaf"](events, "catch")
        except GeneratorExit:
            events.append("comp_coro:genexit")
            return "caught-in-comp-coro"
        finally:
            events.append("comp_coro:finally")

    async def comp_agen(factory, caught=None):
        try:
            res = await factory()
        except BaseException as exc:
            if caught is None:
                print("comp_agen caught:", type(exc).__name__, exc.args)
            else:
                caught.append((type(exc).__name__, exc.args))
            raise
        print("comp_agen await result:", res)
        yield ("yielded", res)

    for label, factory_fn, throw_arg in (
        (
            "coro-normal",
            lambda ev: ns["uncomp_coro_outer"](ev, "normal"),
            GeneratorExit,
        ),
        (
            "coro-caught",
            lambda ev: ns["uncomp_coro_outer"](ev, "normal", True),
            GeneratorExit,
        ),
        (
            "coro-leaf-caught",
            lambda ev: ns["uncomp_coro_outer"](ev, "catch"),
            GeneratorExit,
        ),
        (
            "coro-caught-instance",
            lambda ev: ns["uncomp_coro_outer"](ev, "normal", True),
            GeneratorExit("inst-msg"),
        ),
        ("comp-coro-caught", comp_coro_catch, GeneratorExit),
        ("custom-direct", lambda ev: ns["CustomLeafIter"](ev), GeneratorExit),
        (
            "coro-custom",
            lambda ev: ns["uncomp_coro_outer"](ev, "custom"),
            GeneratorExit,
        ),
        ("coro-error", lambda ev: ns["uncomp_coro_outer"](ev, "error"), GeneratorExit),
        (
            "coro-ignore",
            lambda ev: ns["uncomp_coro_outer"](ev, "ignore"),
            GeneratorExit,
        ),
        ("gen-normal", lambda ev: ns["uncomp_gen_outer"](ev, "normal"), GeneratorExit),
        ("gen-error", lambda ev: ns["uncomp_gen_outer"](ev, "error"), GeneratorExit),
        ("gen-ignore", lambda ev: ns["uncomp_gen_outer"](ev, "ignore"), GeneratorExit),
    ):
        events = []
        agen = comp_agen(lambda ev=events, fn=factory_fn: fn(ev))
        step = agen.asend(None)
        first = step.send(None)
        print(label, "first:", first)
        try:
            out = step.throw(throw_arg)
        except BaseException as exc:
            print(label, "raised:", type(exc).__name__, exc.args)
        else:
            print(label, "returned:", out)
        print(label, "events:", events)

    # athrow(ValueError).throw(GeneratorExit) and aclose().throw(GeneratorExit)
    # while suspended at an await whose coroutine catches GeneratorExit.
    async def comp_agen_athrow_await(events):
        try:
            yield "y1"
        except ValueError:
            try:
                res = await ns["uncomp_coro_outer"](events, "normal", True)
            except BaseException as exc:
                print("athrow-await caught:", type(exc).__name__, exc.args)
                raise
            yield ("yielded", res)

    events = []
    agen = comp_agen_athrow_await(events)
    try:
        agen.asend(None).send(None)
    except StopIteration as exc:
        print("athrow-await y1:", exc.value)
    athrow_step = agen.athrow(ValueError)
    print("athrow-await first:", athrow_step.send(None))
    try:
        out = athrow_step.throw(GeneratorExit)
    except BaseException as exc:
        print("athrow-await raised:", type(exc).__name__, exc.args)
    else:
        print("athrow-await returned:", out)
    print("athrow-await events:", events)

    async def comp_agen_aclose_await(events):
        try:
            yield "y1"
        except GeneratorExit:
            try:
                res = await ns["uncomp_coro_outer"](events, "normal", True)
            except BaseException as exc:
                print("aclose-await caught:", type(exc).__name__, exc.args)
                raise
            print("aclose-await res:", res)

    events = []
    agen = comp_agen_aclose_await(events)
    try:
        agen.asend(None).send(None)
    except StopIteration as exc:
        print("aclose-await y1:", exc.value)
    aclose_step = agen.aclose()
    print("aclose-await first:", aclose_step.send(None))
    try:
        out = aclose_step.throw(GeneratorExit)
    except BaseException as exc:
        print("aclose-await raised:", type(exc).__name__, exc.args)
    else:
        print("aclose-await returned:", out)
    print("aclose-await events:", events)

    # athrow(GeneratorExit).send(None) while suspended at yield:
    async def comp_agen_yield_athrow_genexit():
        try:
            yield "y1"
        except GeneratorExit:
            yield "y2-after-athrow-genexit"

    agen = comp_agen_yield_athrow_genexit()
    try:
        agen.asend(None).send(None)
    except StopIteration as exc:
        print("yield-athrow-genexit y1:", exc.value)
    try:
        out = agen.athrow(GeneratorExit).send(None)
    except BaseException as exc:
        print("yield-athrow-genexit raised:", type(exc).__name__, exc.args)
    else:
        print("yield-athrow-genexit returned:", out)
    try:
        agen.aclose().send(None)
    except StopIteration:
        pass

    # Compiled driver coroutine awaiting asend, then driver.throw(GeneratorExit)
    events = []
    # The async generator gets closed during the throw in CPython 3.13+ and only
    # when the exception traceback releases the driver frame before 3.13.
    caught = []
    driver_agen = comp_agen(
        lambda: ns["uncomp_coro_outer"](events, "normal", True), caught
    )

    async def comp_driver():
        return await driver_agen.asend(None)

    driver = comp_driver()
    print("driver first:", driver.send(None))
    try:
        out = driver.throw(GeneratorExit)
    except BaseException as exc:
        print("driver raised:", type(exc).__name__, exc.args)
    else:
        print("driver returned:", out)
    print("driver agen caught:", caught)
    print("driver events before aclose:", events)
    try:
        driver_agen.aclose().send(None)
    except BaseException as exc:
        print("driver aclose raised:", type(exc).__name__, exc.args)
    print("driver events after aclose:", events)


check_asyncgen_athrow_genexit_nested_uncompiled()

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
