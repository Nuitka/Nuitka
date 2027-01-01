#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Standalone regression test for multiprocess spawn."""

# nuitka-project: --mode=standalone
# nuitka-project: --enable-plugin=dill-compat
# nuitka-skip-unless-expression: sys.version_info >= (3, 8)
# nuitka-skip-unless-imports: multiprocess

import os

import multiprocess
from multiprocess_worker import makeWorker

if __name__ == "__main__":
    context = multiprocess.get_context("spawn")
    results = context.Queue()
    process = context.Process(target=makeWorker(1), args=(results, 41), daemon=True)
    process.start()
    process.join(timeout=15)

    assert process.exitcode == 0, process.exitcode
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
