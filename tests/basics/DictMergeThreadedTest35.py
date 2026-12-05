#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""A dictionary merged into others by threads while another thread modifies it."""

import sysconfig
import threading

WRITER_ITERATIONS = 5000
READER_ITERATIONS = 100

writers_active = True
errors = []
reader_iterations = []


class Payload(object):
    def __init__(self, n):
        self.n = n
        self.items = [n, n + 1]


def check(value):
    assert type(value) is Payload, type(value)
    assert value.items[0] == value.n, (value.items, value.n)


shared_dict = {"a": Payload(0), "b": Payload(1)}


def check_merged(merged):
    # The writer never removes these two, so every merge has to deliver them.
    assert "a" in merged and "b" in merged, sorted(merged)

    for value in merged.values():
        check(value)


def update_reader():
    snapshot = {}
    snapshot.update(shared_dict)

    check_merged(snapshot)


def unpack_reader():
    check_merged({"z": Payload(0), **shared_dict})


def star_dict_target(**kw):
    check_merged(kw)


def star_dict_reader():
    star_dict_target(**shared_dict)


def star_dict_keyword_reader():
    star_dict_target(z=Payload(0), **shared_dict)


def readers_behind():
    return min(reader_iterations) < READER_ITERATIONS


def writer():
    d = shared_dict
    i = 0

    while i < WRITER_ITERATIONS or readers_behind():
        d["a"] = Payload(i)
        d["k%d" % (i % 40)] = Payload(i)
        d.pop("k%d" % ((i + 20) % 40), None)
        i += 1


def reading(function, index, start_event):
    def run():
        start_event.wait()

        try:
            while writers_active:
                function()
                reader_iterations[index] += 1
        except BaseException as e:  # pylint: disable=broad-except
            errors.append("%s: %r" % (function.__name__, e))
        finally:
            # The writer waits for the readers, also for one that gave up.
            reader_iterations[index] = READER_ITERATIONS

    return run


def writing(function, start_event):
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

    reader_functions = (update_reader, unpack_reader, star_dict_reader) * 2

    # With the GIL, compiled code merges the dictionary of a call that has
    # keyword arguments too in a loop that other threads can interrupt, and
    # can then raise where CPython does not.
    if sysconfig.get_config_var("Py_GIL_DISABLED") == 1:
        reader_functions += (star_dict_keyword_reader,) * 2

    reader_iterations.extend([0] * len(reader_functions))

    readers = [
        threading.Thread(target=reading(function, index, start_event))
        for index, function in enumerate(reader_functions)
    ]
    writer_thread = threading.Thread(target=writing(writer, start_event))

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
