#!/usr/bin/env python
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Upload the packaging results and/or push branches."""

import os
import subprocess
import sys

# Unchanged, running from checkout, use the parent directory, the nuitka
# package ought be there.
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), "..")))

# isort:start

from nuitka.tools.release.Release import checkAtHome, checkBranchName
from nuitka.Tracing import tools_logger
from nuitka.utils.Execution import check_call, check_output
from nuitka.utils.Utils import decoratorRetries


@decoratorRetries(
    logger=tools_logger,
    purpose="upload the release files",
    consequence="the release files could not be uploaded",
    attempts=10,
    sleep_time=30,
    exception_type=subprocess.CalledProcessError,
)
def _uploadReleaseFiles():
    check_call(
        (
            "rsync",
            "-rvlpt",
            "--exclude=deb_dist",
            "--chmod=D755,F644",
            "dist/",
            "deploy@ssh.nuitka.net:/var/www/releases/",
        )
    )


checkAtHome()

nuitka_version = check_output(
    "%s ./bin/nuitka --version" % sys.executable, shell=True
).strip()

branch_name = checkBranchName()

if branch_name == "factory":
    for remote in "origin", "github":
        assert (
            os.system(
                "git push --recurse-submodules=no --force-with-lease %s factory"
                % remote
            )
            == 0
        ), remote

    sys.exit(0)

_uploadReleaseFiles()

if branch_name.startswith("release") or branch_name == "main":
    pass
elif branch_name == "develop":
    for remote in "origin", "github":
        assert (
            os.system(
                "git push --recurse-submodules=no --tags --force-with-lease %s develop"
                % remote
            )
            == 0
        )
        assert os.system("git push %s main" % remote) == 0, remote
else:
    sys.stdout.write("Skipping for branch '%s'" % branch_name)

#     Part of "Nuitka", an optimizing Python compiler that is compatible and
#     integrates with CPython, but also works on its own.
#
#     Licensed under the GNU Affero General Public License, Version 3 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        https://www.gnu.org/licenses/agpl-3.0.txt
#
#     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
#     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
