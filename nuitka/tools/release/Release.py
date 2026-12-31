#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Release related common functionality."""

import os
import shutil

from nuitka.tools.Basics import getHomePath
from nuitka.tools.environments.Virtualenv import withVirtualenv
from nuitka.Tracing import tools_logger
from nuitka.utils.Execution import NuitkaCalledProcessError, check_output
from nuitka.utils.FileOperations import (
    deleteFile,
    getFileContents,
    getFileFirstLine,
    getNormalizedPath,
    listDir,
    removeDirectory,
    withDirectoryChange,
)
from nuitka.utils.InstalledPythons import findInstalledPython
from nuitka.utils.Utils import isLinux
from nuitka.Version import getNuitkaVersion, getNuitkaVersionTuple


def getGitDir():
    git_dir = getNormalizedPath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", ".git")
    )

    if os.path.isdir(git_dir):
        return git_dir

    line = getFileFirstLine(git_dir, "r").strip()
    return getNormalizedPath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", line[8:])
    )


def checkAtHome(expected="Nuitka Staging"):
    assert os.path.isfile("setup.py")

    git_dir = getGitDir()

    git_description_filename = os.path.join(git_dir, "description")
    description = getFileContents(git_description_filename).strip()

    assert description == expected, (expected, description)


def _getGitCommandOutput(command):
    if type(command) is str:
        command = command.split()

    home_path = getHomePath()

    with withDirectoryChange(home_path):
        output = check_output(command).strip()

    if str is not bytes:
        output = output.decode()

    return output


def getBranchName():
    """Get the current git branch name, or None for a detached HEAD."""
    # Older Git versions do not support 'git branch --show-current'.
    try:
        return _getGitCommandOutput("git branch --show-current") or None
    except NuitkaCalledProcessError:
        try:
            return _getGitCommandOutput("git symbolic-ref --quiet --short HEAD")
        except NuitkaCalledProcessError as e:
            if e.returncode == 1:
                return None

            raise


def _getGitConfigValue(key):
    try:
        return _getGitCommandOutput(["git", "config", "--get", key]) or None
    except NuitkaCalledProcessError as e:
        if e.returncode == 1:
            return None

        raise


def getBranchRemoteName():
    """Get the current git branch remote name, or None if absent."""
    branch_name = getBranchName()

    if branch_name is None:
        return None

    return _getGitConfigValue("branch.%s.remote" % branch_name)


def getBranchRemoteUrl():
    """Get the current git branch remote URL, or None if absent."""
    branch_remote_name = getBranchRemoteName()

    if branch_remote_name is None:
        return None

    return _getGitConfigValue("remote.%s.url" % branch_remote_name)


def getBranchRemoteIdentifier():
    """Get the git remote identifier of the branch currently running from.

    This identifier is used to classify git origins, they might be github,
    private git, or unknown.
    """

    branch_remote_url = getBranchRemoteUrl()

    if branch_remote_url is None:
        return "unknown"

    branch_remote_host = branch_remote_url.split(":", 1)[0].split("@")[-1]

    if branch_remote_host.endswith(".home"):
        branch_remote_host = branch_remote_host.rsplit(".", 1)[0]

    if branch_remote_host == "git-server":
        return "internal"
    elif branch_remote_host.endswith("nuitka.net"):
        return "private"
    elif branch_remote_host == "github":
        return "public"
    else:
        return "unknown"


def checkBranchName():
    branch_name = getBranchName()

    if branch_name is None:
        return tools_logger.sysexit("Error, release requires a named Git branch.")

    nuitka_version = getNuitkaVersion()

    assert branch_name in (
        "main",
        "develop",
        "factory",
        "release/" + nuitka_version,
        "hotfix/" + nuitka_version,
    ), branch_name

    return branch_name


def getBranchCategory(branch_name):
    """There are 3 categories of releases. Map branch name on them."""

    if branch_name.startswith(("release", "hotfix/")) or branch_name == "main":
        category = "stable"
    elif branch_name == "factory":
        category = "factory"
    elif branch_name == "develop":
        category = "develop"
    else:
        assert False

    return category


def _makeDistFilenameBase(nuitka_version):
    if nuitka_version[3] is False:
        return "dist/nuitka-%d.%drc%d" % (
            nuitka_version[0],
            nuitka_version[1],
            nuitka_version[-1],
        )
    else:
        if nuitka_version[2] == 0:
            return "dist/nuitka-%d.%d" % (
                nuitka_version[0],
                nuitka_version[1],
            )
        else:
            return "dist/nuitka-%d.%d.%d" % nuitka_version[:3]


def cleanupSourceDistributionState():
    """Remove cached source distribution metadata from the checkout.

    Persistent release worker checkouts can keep an outdated 'MANIFEST' or
    project '.egg-info' directory around. That may cause 'setup.py sdist' to
    omit newly added non-code files from the next source archive.
    """

    deleteFile("MANIFEST", must_exist=False)

    for fullpath, filename in listDir("."):
        if filename.lower().endswith(".egg-info") and os.path.isdir(fullpath):
            removeDirectory(
                path=fullpath,
                logger=tools_logger,
                ignore_errors=True,
                extra_recommendation=None,
            )


def makeNuitkaSourceDistribution(formats=None, sign=True):
    # spell-checker: ignore bztar,gztar
    if formats is None:
        formats = ("bztar", "gztar", "zip")

    checkAtHome()

    python = findInstalledPython(
        python_versions=("3.10", "3.11", "3.12"),
        module_specs=None,
    )

    cleanupSourceDistributionState()

    # Avoid strange permissions in archive
    os.system("umask 0022 && chmod -R a+rX .")

    filenames = []

    with withVirtualenv(
        "venv_nuitka",
        logger=tools_logger,
        style="blue",
        delete=False,
        python=python.getPythonExe(),
    ) as venv:
        # TODO: Should use a newer one, and predict more compliant filename, and
        # release 75.3.0 ought to work fine.
        venv.runCommand("python -m pip install -U 'setuptools==75.3.0'")
        venv.runCommand(
            "python setup.py sdist --formats=%s" % ",".join(formats), keep_cwd=True
        )

    # Cleanup the build directory, not needed.
    shutil.rmtree("build", ignore_errors=True)

    nuitka_version = getNuitkaVersionTuple()

    filename = _makeDistFilenameBase(nuitka_version) + ".tar.gz"
    assert os.path.exists(filename), filename

    # Delete requires.txt as it confuses poetry and potentially other tools
    assert os.system("gunzip -9 %s" % filename) == 0
    os.system(
        "tar --wildcards --delete --file %s nuitka-*/Nuitka.egg-info/requires.txt"
        % filename[:-3]
    )

    assert os.system("gzip -9 %s" % filename[:-3]) == 0
    assert os.path.exists(filename), filename

    assert os.system("chmod 644 %s" % filename) == 0

    filenames.append(filename)

    filename = _makeDistFilenameBase(nuitka_version) + ".tar.bz2"

    if os.path.exists(filename):
        # Delete requires.txt as it confuses poetry and potentially other tools,
        # spell-checker: ignore bunzip2
        assert os.system("bunzip2 %s" % filename) == 0
        os.system(
            "tar --wildcards --delete --file %s nuitka-*/Nuitka.egg-info/requires.txt"
            % filename[:-4]
        )
        assert os.system("bzip2 -9 %s" % filename[:-4]) == 0
        assert os.path.exists(filename), filename

        filenames.append(filename)

    filename = _makeDistFilenameBase(nuitka_version) + ".zip"

    if os.path.exists(filename):
        # Delete requires.txt as it confuses poetry and potentially other tools
        os.system("zip -d %s nuitka-*/Nuitka.egg-info/requires.txt" % filename)
        assert os.path.exists(filename), filename

        filenames.append(filename)

    for filename in filenames:
        assert os.system("chmod 644 %s" % filename) == 0

        if sign:
            assert (
                os.system("gpg --local-user 2912B99C --detach-sign %s" % filename) == 0
            )

    tools_logger.info("Created source distribution as '%s'." % filenames[0])
    return filenames


def syncTime():
    """Update WSL clock just in case, it can be skewed."""
    if isLinux() and "Microsoft" in getFileContents("/proc/version"):
        os.system("sudo hwclock -s")  # spell-checker: ignore hwclock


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
