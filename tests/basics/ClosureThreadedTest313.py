#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Exercise concurrent access to closures, methods, defaults and mutable names."""

import gc
import sys
import threading
import weakref
from concurrent.futures import ThreadPoolExecutor


def makeAccessors():
    value = [0]

    def read():
        return value

    def write(item):
        nonlocal value
        value = item

    def remove():
        nonlocal value
        del value

    def snapshot():
        nonlocal value
        return locals().get("value")

    def extend():
        nonlocal value
        value += [2]

    return read, write, remove, snapshot, extend


def checkValue(item):
    assert type(item) is list and len(item) == 1 and type(item[0]) is int


def testSharedCell():
    read, write, remove, snapshot, extend = makeAccessors()
    cell = read.__closure__[0]
    other_cell = makeAccessors()[0].__closure__[0]
    start = threading.Barrier(4)
    completed = [False] * 4

    def worker(index):
        start.wait()
        for i in range(10000):
            if index == 0:
                write([i])
                remove()
            elif index == 1:
                cell.cell_contents = [i]
            elif index == 2:
                try:
                    item = read()
                except NameError:
                    continue
                checkValue(item)
            else:
                try:
                    item = snapshot()
                except KeyError:
                    # CPython 3.14t can lose a key while copying the frame locals proxy.
                    item = None
                if item is not None:
                    checkValue(item)
                try:
                    item = cell.cell_contents
                except ValueError:
                    continue
                checkValue(item)
                if sys.version_info >= (3, 15):
                    repr(cell)
                    assert type(cell == other_cell) is bool
        completed[index] = True

    # CPython 3.13t can abort in PyMutex_Unlock during concurrent cell access.
    if sys.version_info >= (3, 14) or sys._is_gil_enabled():
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert all(completed)

    write([1])
    assert cell != other_cell
    assert repr(cell)
    extend()
    assert read() == snapshot() == [1, 2]
    remove()
    assert snapshot() is None
    for operation in (read, remove, extend):
        try:
            operation()
        except NameError:
            pass
        else:
            raise AssertionError("Expected an empty closure")


def testEmptyCellRelease():
    class Marker:
        pass

    def abortClass(saved):
        class Aborted:
            def read():
                return __class__

            saved.append(read)
            raise ValueError

    def abortFunction(saved):
        value: object

        def read():
            return value

        saved.append(read)
        raise ValueError

    def fillCell(abort):
        saved = []
        try:
            abort(saved)
        except ValueError:
            pass

        read = saved.pop()
        marker = Marker()
        read.__closure__[0].cell_contents = marker
        assert read() is marker
        return weakref.ref(marker)

    for abort in abortClass, abortFunction:
        ref = fillCell(abort)
        gc.collect()
        assert ref() is None


def testBoundMethods():
    instance = object()
    start = threading.Barrier(6)
    batches = [None] * 6

    def makeMethod():
        def method(self):
            return self

        return method.__get__(instance)

    def worker(index):
        start.wait()
        batches[index] = [makeMethod() for _ in range(2000)]

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    methods = sum(batches, [])
    assert len(set(methods)) == len(methods)
    assert all(method() is instance for method in methods)


def testSharedNames():
    class Owner:
        def method(self, required):
            return required

    def numbers():
        yield 0

    async def coroutine():
        pass

    async def generate():
        yield 1

    method = Owner().method
    generator = numbers()
    coro = coroutine()
    agen = generate()
    wrappers = (coro.__await__(), agen.asend(None))
    owners = (Owner.method, generator, coro, agen)

    def rename(owner):
        owner.__name__ = name
        owner.__qualname__ = qualname

    def check(owner):
        assert owner.__name__ == name
        assert owner.__qualname__ == qualname
        assert qualname in repr(owner)
        if owner is Owner.method:
            assert qualname in repr(method)
            assert method.__reduce__()[1][1] == name
            try:
                method()
            except TypeError as error:
                assert str(error).startswith(qualname + "()")
            else:
                raise AssertionError("Missing argument accepted")

    # Free-threaded CPython can crash or deadlock if a name changes during access.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(100):
            name = f"name_{i}"
            qualname = f"qualified_{i}"
            list(pool.map(rename, owners))
            list(pool.map(check, owners * 4))
            for wrapper in wrappers:
                assert repr(wrapper)

    assert list(generator) == [0]
    for wrapper in wrappers:
        wrapper.close()
    try:
        agen.aclose().send(None)
    except StopIteration:
        pass


def testSharedDefaults():
    def target(a, b, c):
        return a, b, c

    marker = object()
    target.__defaults__ = (marker, marker)
    method = target.__get__(marker)
    start = threading.Barrier(4)

    def worker(index):
        start.wait()
        for i in range(500):
            if index == 0:
                value = object()
                target.__defaults__ = (value,) * (2 + i % 2)
            else:
                defaults = target.__defaults__
                assert defaults[-1] is defaults[-2]
                for a, b, c in (target(marker), target(a=marker), method()):
                    assert a is marker and b is c
                try:
                    a, b, c = target()
                except TypeError as error:
                    assert "missing 1 required positional argument: 'a'" in str(error)
                else:
                    assert a is b is c

                try:
                    target(1, 2, 3, 4)
                except TypeError as error:
                    assert str(error).endswith(
                        (
                            "takes from 0 to 3 positional arguments but 4 were given",
                            "takes from 1 to 3 positional arguments but 4 were given",
                        )
                    )
                else:
                    raise AssertionError("Too many arguments accepted")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(worker, range(4)))


testSharedCell()
testEmptyCellRelease()
testBoundMethods()
testSharedNames()
# Free-threaded CPython before 3.14.7 races when replacing __defaults__ (gh-154821).
if sys.version_info >= (3, 14, 7) or sys._is_gil_enabled():
    testSharedDefaults()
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
