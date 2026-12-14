#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Exercise shared closure variables through both Python and compiled cell access."""

import gc
import sys
import threading
import weakref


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


testSharedCell()
testEmptyCellRelease()
testBoundMethods()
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
