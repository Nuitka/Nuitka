#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Standalone regression test for multiprocess spawn."""

# nuitka-project: --mode=standalone
# nuitka-project: --enable-plugin=dill-compat
# nuitka-skip-unless-expression: sys.version_info >= (3, 8)
# nuitka-skip-unless-imports: multiprocess

import os

import multiprocess
from multiprocess_worker import makeWorker


class MainWorker:
    def __init__(self, offset):
        self.offset = offset

    def run(self, queue, value):
        queue.put((os.getpid(), value + self.offset))


def makeMainWorker(offset):
    def worker(queue, value):
        queue.put((os.getpid(), value + offset))

    return worker


def mainTarget(queue, value):
    queue.put((os.getpid(), value + 4))


if __name__ == "__main__":
    # The main-only lambda makes the two compiled function tables differ.
    def sortDescending(values):
        return sorted(values, key=lambda value: -value)

    assert sortDescending([1, 2]) == [2, 1]

    context = multiprocess.get_context("spawn")
    results = context.Queue()
    for target, value in (
        (makeWorker(1), 41),
        (MainWorker(2).run, 40),
        (makeMainWorker(3), 39),
        (mainTarget, 38),
    ):
        process = context.Process(target=target, args=(results, value), daemon=True)
        process.start()
        process.join(timeout=15)

        assert process.exitcode == 0, (target, process.exitcode)
        child_pid, result = results.get(timeout=15)
        assert child_pid == process.pid != os.getpid()
        assert result == 42, result
    print("OK")

#     Python test originally created or extracted from other peoples work. The
#     parts from me are licensed as below. It is at least Free Software where
#     it's copied from other people. In these cases, that will normally be
#     indicated.
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
