#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""A dictionary merged into others by threads while another thread modifies it."""

import threading
import time

# Keep the concurrent part short, but long enough that every reader form races
# with the writer many times over.
WRITER_SECONDS = 0.1
WRITER_TIMEOUT = 10
YIELD_INTERVAL = 1000
YIELD_TIME = 0.001
JOIN_TIMEOUT = 10

writers_active = True
errors = []
reader_merges = []


class Payload(object):
    def __init__(self, n):
        self.n = n
        self.items = [n, n + 1]


class SubDict(dict):
    pass


class KeysSubDict(dict):
    def keys(self):
        return ["missing"]


def check(value):
    assert type(value) is Payload, type(value)
    assert value.items[0] == value.n, (value.items, value.n)


shared_dict = {"a": Payload(0), "b": Payload(1)}
shared_subdict = SubDict(shared_dict)
shared_keys_subdict = KeysSubDict(shared_dict)
shared_mappings = (
    shared_dict,
    shared_subdict,
    shared_keys_subdict,
)


def check_merged(merged):
    # The writer never removes these two, so every merge has to deliver them.
    assert "a" in merged and "b" in merged, sorted(merged)

    for value in merged.values():
        check(value)


def update_reader():
    snapshot = {}
    snapshot.update(shared_dict)

    check_merged(snapshot)


def update_subdict_reader():
    snapshot = SubDict()
    snapshot.update(shared_subdict)

    check_merged(snapshot)


def unpack_reader():
    check_merged({"z": Payload(0), **shared_dict})


def unpack_subdict_reader():
    check_merged({"z": Payload(0), **shared_subdict})


def star_dict_target(**kw):
    check_merged(kw)


def star_dict_reader():
    star_dict_target(**shared_dict)


def star_subdict_reader():
    star_dict_target(**shared_subdict)


def star_keys_subdict_reader():
    star_dict_target(**shared_keys_subdict)


def star_dict_keyword_reader():
    star_dict_target(z=Payload(0), **shared_dict)


def star_subdict_keyword_reader():
    star_dict_target(z=Payload(0), **shared_subdict)


def star_keys_subdict_keyword_reader():
    star_dict_target(z=Payload(0), **shared_keys_subdict)


def star_dict_before_keyword_reader():
    star_dict_target(**shared_dict, z=Payload(0))


def star_keys_subdict_before_keyword_reader():
    star_dict_target(**shared_keys_subdict, z=Payload(0))


def multi_star_reader():
    star_dict_target(**{"z": Payload(0)}, **shared_dict)


def writer():
    i = 0
    started = time.time()

    while True:
        elapsed = time.time() - started

        if elapsed > WRITER_TIMEOUT:
            errors.append("writer timeout")
            break

        # Wait for every reader form to have raced at least once.
        if elapsed >= WRITER_SECONDS and min(reader_merges) >= 1:
            break

        for shared_mapping in shared_mappings:
            shared_mapping["a"] = Payload(i)
            shared_mapping["k%d" % (i % 40)] = Payload(i)
            shared_mapping.pop("k%d" % ((i + 20) % 40), None)

        i += 1

        # Let readers run on builds with a GIL. A short sleep instead of
        # "time.sleep(0)" avoids a GIL hand-off storm that starves threads.
        if i % YIELD_INTERVAL == 0:
            time.sleep(YIELD_TIME)


def reading(function, index, start_event):
    def run():
        try:
            start_event.wait()

            while writers_active:
                function()
                reader_merges[index] += 1
        except BaseException as e:  # pylint: disable=broad-except
            errors.append("%s: %r" % (function.__name__, e))
        finally:
            # The writer waits for every reader, also for one that gave up.
            if not reader_merges[index]:
                reader_merges[index] = 1

    return run


def writing(function, start_event):
    def run():
        try:
            start_event.wait()
            function()
        except BaseException as e:  # pylint: disable=broad-except
            errors.append("%s: %r" % (function.__name__, e))

    return run


def main():
    global writers_active

    start_event = threading.Event()

    reader_functions = (
        update_reader,
        update_subdict_reader,
        unpack_reader,
        unpack_subdict_reader,
        star_dict_reader,
        star_subdict_reader,
        star_keys_subdict_reader,
        star_dict_keyword_reader,
        star_subdict_keyword_reader,
        star_keys_subdict_keyword_reader,
        star_dict_before_keyword_reader,
        star_keys_subdict_before_keyword_reader,
        multi_star_reader,
    )

    reader_merges.extend([0] * len(reader_functions))

    readers = [
        threading.Thread(target=reading(function, index, start_event))
        for index, function in enumerate(reader_functions)
    ]
    writer_thread = threading.Thread(target=writing(writer, start_event))

    for thread in readers + [writer_thread]:
        thread.daemon = True
        thread.start()

    start_event.set()

    writer_thread.join(JOIN_TIMEOUT)
    if writer_thread.is_alive():
        errors.append("writer join timeout")

    writers_active = False

    for thread in readers:
        thread.join(JOIN_TIMEOUT)
        if thread.is_alive():
            errors.append("reader join timeout")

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
