#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Exercise module variables rebound or deleted by another thread between their assignment and use."""

import os
import threading
from sys import platform

ITERATIONS = 100000


def appendToReassignedImport(item):
    global os
    os = item
    try:
        os.append(1)
    except (AttributeError, NameError):
        return False
    return True


def setItemOfReassignedImport(item):
    global platform
    platform = item
    try:
        platform["key"] = 1
    except (TypeError, NameError):
        return False
    return True


def testReassignedImports():
    start = threading.Barrier(3)
    done = []
    lost = []
    errors = []

    def worker():
        start.wait()
        try:
            for _i in range(ITERATIONS):
                item = []
                if appendToReassignedImport(item) and len(item) != 1:
                    lost.append("append")
                item = {}
                if setItemOfReassignedImport(item) and len(item) != 1:
                    lost.append("set item")
        except BaseException as exc:
            errors.append(exc)
        finally:
            done.append(True)

    def resetter():
        global os, platform
        start.wait()
        while not done:
            os = None
            platform = None
            try:
                del os, platform
            except NameError:
                pass

    threads = [
        threading.Thread(target=function) for function in (worker, resetter, resetter)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    if errors:
        raise errors[0]
    assert not lost, lost[:5]


testReassignedImports()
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
