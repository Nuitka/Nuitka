#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Program regression test for forkserver module preloading."""

# nuitka-skip-unless-expression: hasattr(__import__("multiprocessing"), "get_all_start_methods") and "forkserver" in __import__("multiprocessing").get_all_start_methods()

from __future__ import print_function

import multiprocessing
import os
import sys


def worker():
    import forkserver_preload_marker

    print("Worker result", forkserver_preload_marker.value, flush=True)


if __name__ == "__main__":
    # CPython gh-117378: Older forkservers do not restore 'sys.path'.
    if sys.version_info < (3, 12, 8) or (3, 13) <= sys.version_info < (3, 13, 1):
        os.chdir(os.path.dirname(os.path.abspath(__file__)))

    multiprocessing.set_forkserver_preload(["forkserver_preload_marker"])
    context = multiprocessing.get_context("forkserver")

    for _i in range(2):
        process = context.Process(target=worker)
        process.start()
        process.join(10)
        if process.is_alive():
            process.terminate()
            process.join(5)
            raise RuntimeError("Forkserver worker did not finish")
        assert process.exitcode == 0, process.exitcode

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
