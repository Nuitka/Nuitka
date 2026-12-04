#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""A dictionary merged into others by threads while another thread modifies it."""

import threading

WRITER_ITERATIONS = 20000

writers_active = True
errors = []


class Payload(object):
    def __init__(self, n):
        self.n = n
        self.items = [n, n + 1]


def check(value):
    assert type(value) is Payload, type(value)
    assert value.items[0] == value.n, (value.items, value.n)


shared_dict = {"a": Payload(0), "b": Payload(1)}


def update_reader():
    d = shared_dict

    while writers_active:
        snapshot = {}

        # CPython may notice the modification and raise.
        try:
            snapshot.update(d)
        except RuntimeError:
            pass

        for value in snapshot.values():
            check(value)


def unpack_reader():
    d = shared_dict

    while writers_active:
        try:
            merged = {"z": Payload(0), **d}
        except RuntimeError:
            merged = {}

        for value in merged.values():
            check(value)


def star_dict_target(**kw):
    for value in kw.values():
        check(value)


def star_dict_reader():
    d = shared_dict

    while writers_active:
        try:
            star_dict_target(**d)
        except RuntimeError:
            pass


def writer():
    d = shared_dict

    for i in range(WRITER_ITERATIONS):
        d["a"] = Payload(i)
        d["k%d" % (i % 40)] = Payload(i)
        d.pop("k%d" % ((i + 20) % 40), None)


def guarded(function, start_event):
    def run():
        start_event.wait()

        try:
            function()
        except BaseException as e:  # pylint: disable=broad-except
            errors.append("%s: %r" % (function.__name__, e))

    return run


def main():
    global writers_active

    start_event = threading.Event()

    readers = [
        threading.Thread(target=guarded(function, start_event))
        for function in (update_reader, unpack_reader, star_dict_reader) * 2
    ]
    writer_thread = threading.Thread(target=guarded(writer, start_event))

    for thread in readers + [writer_thread]:
        thread.start()

    start_event.set()

    writer_thread.join()

    writers_active = False

    for thread in readers:
        thread.join()

    print(errors[:3] or "OK")


main()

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
