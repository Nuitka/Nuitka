#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""CPython 3.15 supports concurrent attempts to resume the same generator."""

import inspect
import threading


def numbers(count):
    for i in range(count):
        yield i


def drain(generator, start, batches, index):
    items = []
    start.wait()
    while True:
        try:
            if index % 2:
                item = next(generator)
            else:
                item = generator.send(None)
        except ValueError as error:
            assert str(error) == "generator already executing"
        except StopIteration:
            break
        else:
            items.append(item)
    batches[index] = items


def testConcurrentResume():
    count = 20000
    generator = numbers(count)
    start = threading.Barrier(4)
    batches = [None] * 4
    threads = [
        threading.Thread(target=drain, args=(generator, start, batches, i))
        for i in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(sum(batches, [])) == list(range(count))


def testExhaustedGenerator():
    def worker(index):
        start.wait()
        for _ in range(5000):
            if index == 0:
                item = next(generator, None)
                assert item is None
            elif index == 1:
                try:
                    generator.send(None)
                except StopIteration:
                    pass
                else:
                    raise AssertionError("Exhausted generator accepted send")
            elif index == 2:
                result = generator.close()
                assert result is None
            elif index == 3:
                error = KeyError()
                try:
                    generator.throw(error)
                except KeyError as caught:
                    assert caught is error
                else:
                    raise AssertionError("Exhausted generator swallowed throw")
            else:
                assert not generator.gi_running
                assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
        completed[index] = True

    generator = numbers(1)
    items = list(generator)
    assert items == [0]
    start = threading.Barrier(5)
    completed = [False] * 5
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(completed)


def testBusyGenerator():
    entered = threading.Event()
    resume = threading.Event()
    items = []

    def blocked():
        entered.set()
        if not resume.wait(10):
            raise AssertionError("Timed out waiting to resume")
        yield 1
        yield 2

    def delegate():
        yield from blocked()

    def run():
        items.append(next(generator))

    generator = delegate()
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CREATED
    try:
        generator.send(1)
    except TypeError:
        pass
    else:
        raise AssertionError("New generator accepted a non-None value")
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CREATED
    thread = threading.Thread(target=run)
    thread.start()
    try:
        if not entered.wait(10):
            raise AssertionError("Timed out waiting for the generator to start")
        assert inspect.getgeneratorstate(generator) == inspect.GEN_RUNNING
        assert generator.gi_running
        assert generator.gi_state is inspect.GEN_RUNNING
        assert not generator.gi_suspended
        assert generator.gi_yieldfrom is None
        assert generator.gi_frame.f_code is generator.gi_code
        for operation, args in (
            (next, (generator,)),
            (generator.send, (None,)),
            (generator.throw, (RuntimeError("busy"),)),
            (generator.close, ()),
            (sum, (generator,)),
        ):
            try:
                operation(*args)
            except ValueError as error:
                assert str(error) == "generator already executing"
            else:
                raise AssertionError("Concurrent generator operation succeeded")
            assert inspect.getgeneratorstate(generator) == inspect.GEN_RUNNING
    finally:
        resume.set()
        thread.join()

    assert items == [1]
    assert inspect.getgeneratorstate(generator) == inspect.GEN_SUSPENDED
    assert not generator.gi_running
    assert generator.gi_yieldfrom is not None
    frame = generator.gi_frame
    assert frame.f_code is generator.gi_code
    remaining = sum(generator)
    assert remaining == 2
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert generator.gi_frame is generator.gi_yieldfrom is None
    assert frame.f_code is generator.gi_code
    result = generator.close()
    assert result is None


def testGeneratorInspection():
    def delegate():
        for _ in range(5000):
            yield from numbers(1)

    def run():
        try:
            results.append(next(generator))
            suspended.set()
            if not resume.wait(10):
                raise AssertionError("Timed out waiting for inspection")
            results.append(len(list(generator)))
        finally:
            done.set()

    generator = delegate()
    suspended = threading.Event()
    resume = threading.Event()
    done = threading.Event()
    results = []
    thread = threading.Thread(target=run)
    thread.start()
    try:
        if not suspended.wait(10):
            raise AssertionError("Timed out waiting for the first yield")
        assert inspect.getgeneratorstate(generator) == inspect.GEN_SUSPENDED
        first_frame = generator.gi_frame
        first_delegate = generator.gi_yieldfrom
        assert first_frame.f_code is generator.gi_code
        assert first_delegate.gi_code is numbers.__code__
    finally:
        resume.set()
    while not done.is_set():
        frame = generator.gi_frame
        if frame is not None:
            assert frame.f_code is generator.gi_code
        subiterator = generator.gi_yieldfrom
        if subiterator is not None:
            assert subiterator.gi_code is numbers.__code__
    thread.join()
    assert results == [0, 4999]
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert generator.gi_frame is generator.gi_yieldfrom is None
    assert first_frame.f_code is generator.gi_code
    assert first_delegate.gi_code is numbers.__code__


def testSharedTraceback():
    error = LookupError()
    start = threading.Barrier(2)
    completed = []

    def replaceTraceback():
        start.wait()
        for _ in range(2000):
            try:
                raise KeyError()
            except KeyError as caught:
                error.__traceback__ = caught.__traceback__
            error.__traceback__ = None
        completed.append(True)

    thread = threading.Thread(target=replaceTraceback)
    thread.start()
    start.wait()
    for _ in range(2000):
        generator = numbers(1)
        try:
            generator.throw(error, None)
        except LookupError as caught:
            assert caught is error
        else:
            raise AssertionError("Missing thrown exception")
        error.__traceback__ = None
    thread.join()
    assert completed == [True]


def checkNames(generator, wrapper=None):
    generator.__name__ = "name_initial"
    generator.__qualname__ = "qualified_initial"
    start = threading.Barrier(4)
    completed = [False] * 4

    def worker(index):
        start.wait()
        for i in range(5000):
            if index < 2:
                generator.__name__ = f"name_{index}_{i}"
                generator.__qualname__ = f"qualified_{index}_{i}"
            else:
                assert generator.__name__.startswith("name_")
                assert generator.__qualname__.startswith("qualified_")
                assert "qualified_" in repr(generator)
                if wrapper is not None:
                    assert repr(wrapper)
        completed[index] = True

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(completed)


def testGeneratorNames():
    async def coroutine():
        pass

    async def generate():
        yield 1

    generator = numbers(1)
    checkNames(generator)
    assert list(generator) == [0]

    coro = coroutine()
    checkNames(coro, coro.__await__())
    coro.close()

    agen = generate()
    checkNames(agen, agen.asend(None))
    try:
        agen.aclose().send(None)
    except StopIteration:
        pass


testConcurrentResume()
testExhaustedGenerator()
testBusyGenerator()
testGeneratorInspection()
testSharedTraceback()
testGeneratorNames()
print("OK")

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
