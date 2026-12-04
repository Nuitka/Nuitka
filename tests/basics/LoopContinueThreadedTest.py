#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""A thread whose loop only ever continues must still let other threads work."""

from __future__ import print_function

import gc
import threading

COLLECTIONS = 20

finished = False


def spinner(started):
    started.set()

    while True:
        if finished:
            break

        try:
            int("x")
        except ValueError:
            continue


def main():
    global finished

    started = threading.Event()
    thread = threading.Thread(target=spinner, args=(started,))
    thread.start()
    started.wait()

    # Without the GIL, a collection has to stop all other threads first.
    for _i in range(COLLECTIONS):
        gc.collect()

    finished = True
    thread.join()

    print("OK")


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
