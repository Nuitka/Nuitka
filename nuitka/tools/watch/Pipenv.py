#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Pipenv backend for maintaining locked package state with nuitka-watch."""

import os
import subprocess
from contextlib import contextmanager

from nuitka.utils.AppDirs import getCacheDir
from nuitka.utils.Execution import check_call
from nuitka.utils.FileOperations import (
    changeTextFileContents,
    getFileContents,
    getFilenameNextTo,
    getFilenameRealPath,
    makePath,
    putTextFileContents,
    removeDirectory,
    withTemporaryDirectory,
)
from nuitka.utils.Hashing import HashSHA256

from .Common import getPlatformRequirements

_pipenv_venv_name = "venv"


def _getPipenvEnvironment(pipenv_filename_full, pipenv_dir):
    environment = os.environ.copy()
    environment.update(
        {
            "PIPENV_PIPFILE": pipenv_filename_full,
            "WORKON_HOME": pipenv_dir,
            "PIPENV_CUSTOM_VENV_NAME": _pipenv_venv_name,
            "PIPENV_IGNORE_VIRTUALENVS": "1",
            "PIPENV_VENV_IN_PROJECT": "0",
            "PIPENV_DONT_LOAD_ENV": "1",
        }
    )
    for variable in (
        "VIRTUAL_ENV",
        "PIPENV_ACTIVE",
        "PIPENV_PYTHON",
        "PIPENV_SYSTEM",
        "PIPENV_USE_SYSTEM",
        "PIPENV_SITE_PACKAGES",
        "PIPENV_DEV",
        "PIPENV_CATEGORIES",
        "PIPENV_SKIP_LOCK",
        "PIPENV_IGNORE_PIPFILE",
    ):
        environment.pop(variable, None)

    return environment


def _removePipenvDirectory(logger, pipenv_dir):
    if os.path.isdir(pipenv_dir):
        removeDirectory(
            path=pipenv_dir,
            logger=logger,
            ignore_errors=False,
            extra_recommendation=None,
        )


def _execPipenvCommand(logger, installed_python, environment, command):
    # Pipenv can leave a partly installed environment after a failed sync.
    # Retry in a fresh virtualenv.
    for retry in (False, True):
        try:
            check_call(
                [
                    installed_python.getPythonExe(),
                    "-m",
                    "pipenv",
                    command,
                    "--python",
                    installed_python.getPythonExe(),
                ],
                env=environment,
                logger=logger,
            )
            return
        except subprocess.CalledProcessError as e:
            _removePipenvDirectory(logger=logger, pipenv_dir=environment["WORKON_HOME"])

            if retry:
                e.pipenv_command = command  # type: ignore[attr-defined]
                e.pipenv_python = installed_python.getPythonExe()  # type: ignore[attr-defined]
                raise

            logger.warning(
                "pipenv %r failed for Python %s (%s), retrying in a fresh virtualenv: %s"
                % (
                    command,
                    installed_python.getPythonVersion(),
                    installed_python.getPythonExe(),
                    e,
                )
            )

            makePath(environment["WORKON_HOME"])


def _getPipenvCacheKey(python_exe, python_identity, lock_contents):
    return (
        HashSHA256()
        .updateFromValues(
            getFilenameRealPath(python_exe),
            b"\0",
            python_identity,
            b"\0",
            lock_contents,
        )
        .asHexDigest()[:16]
    )


def _getPipenvCachePaths(cache_key, create):
    pipenv_cache_dir = os.path.join(getCacheDir("watch", create=create), cache_key)
    return (
        pipenv_cache_dir,
        os.path.join(pipenv_cache_dir, _pipenv_venv_name),
        os.path.join(pipenv_cache_dir, "complete"),
    )


def getCachedPipenvEnvironment(installed_python, lock_filename):
    """Find the complete shared virtualenv for a result's lock and interpreter.

    Returns None if no complete entry exists; never creates or modifies a virtualenv.
    The returned environment is shared and must not be changed manually.
    """
    lock_contents = getFileContents(lock_filename, mode="rb")

    # Watch uses index packages, not local or editable packages.
    cache_key = _getPipenvCacheKey(
        python_exe=installed_python.getPythonExe(),
        python_identity=installed_python.getPythonIdentity(),
        lock_contents=lock_contents,
    )
    _pipenv_cache_dir, venv_path, complete_filename = _getPipenvCachePaths(
        cache_key, create=False
    )

    if os.path.isfile(complete_filename) and os.path.isdir(venv_path):
        return venv_path

    return None


def updatePipenvFile(installed_python, case_data):
    pipenv_filename = "Pipfile"
    pipenv_package_requirements = []

    for requirement in getPlatformRequirements(
        installed_python=installed_python, case_data=case_data
    ):
        # Ignore spaces in requirements.
        requirement = requirement.replace(" ", "")

        if all(char not in requirement for char in "=><"):
            pipenv_package_requirements.append('"%s" = "*"' % requirement)
        else:
            operator_index = min(
                requirement.find(char) for char in "=><" if char in requirement
            )

            pipenv_package_requirements.append(
                '"%s" = "%s"'
                % (requirement[:operator_index], requirement[operator_index:])
            )

    # TODO: Other indexes, e.g. nvidia might be needed too
    changeTextFileContents(
        pipenv_filename,
        """\
[[source]]
name = "pypi"
url = "https://pypi.org/simple"
verify_ssl = true

[requires]
python_version = "%(python_version)s"

[packages]
%(pipenv_package_requirements)s
"""
        % {
            "pipenv_package_requirements": "\n".join(pipenv_package_requirements),
            "python_version": installed_python.getPythonVersion(),
        },
    )

    return pipenv_filename


def updatePipenvLockFile(
    logger, installed_python, pipenv_filename_full, no_pipenv_update
):
    lock_filename = os.path.abspath("Pipfile.lock")

    # A result-local .venv can override WORKON_HOME regardless of the custom name.
    if os.path.exists(getFilenameNextTo(path=pipenv_filename_full, filename=".venv")):
        return logger.sysexit(
            "Error, cannot use the Watch cache with a result-local '.venv'."
        )

    if no_pipenv_update and os.path.exists(lock_filename):
        logger.info(
            "Keeping existing lock file with pipenv file '%s'." % pipenv_filename_full
        )
    else:
        logger.info("Resolving lock file for pipenv file '%s'." % pipenv_filename_full)

        # A plain pipenv update locks and installs; lock independently so that
        # resolution cannot modify a virtualenv belonging to a previous lock.
        with withTemporaryDirectory(
            logger=logger,
            prefix="resolve-",
            directory=getCacheDir("watch", create=True),
        ) as pipenv_dir:
            environment = _getPipenvEnvironment(
                pipenv_filename_full=pipenv_filename_full, pipenv_dir=pipenv_dir
            )
            _execPipenvCommand(
                logger=logger,
                installed_python=installed_python,
                environment=environment,
                command="lock",
            )

    return lock_filename


_reset_pipenv_cache_keys = set()


@contextmanager
def withPipenvEnvironment(logger, installed_python, lock_filename, reset_pipenv):
    """Provide a Pipenv environment for the selected interpreter and lock file."""
    pipenv_filename_full = getFilenameNextTo(path=lock_filename, filename="Pipfile")
    lock_contents = getFileContents(lock_filename, mode="rb")

    # Watch uses index packages, not local or editable packages.
    cache_key = _getPipenvCacheKey(
        python_exe=installed_python.getPythonExe(),
        python_identity=installed_python.getPythonIdentity(),
        lock_contents=lock_contents,
    )
    pipenv_cache_dir, venv_path, complete_filename = _getPipenvCachePaths(
        cache_key, create=True
    )
    environment = _getPipenvEnvironment(
        pipenv_filename_full=pipenv_filename_full, pipenv_dir=pipenv_cache_dir
    )

    is_complete = os.path.isfile(complete_filename)

    if (reset_pipenv and cache_key not in _reset_pipenv_cache_keys) or not is_complete:
        _removePipenvDirectory(logger=logger, pipenv_dir=pipenv_cache_dir)
        makePath(pipenv_cache_dir)
        _execPipenvCommand(
            logger=logger,
            installed_python=installed_python,
            environment=environment,
            command="sync",
        )
        putTextFileContents(complete_filename, "")
        if reset_pipenv:
            _reset_pipenv_cache_keys.add(cache_key)
    else:
        logger.info("Using cached pipenv environment '%s'." % venv_path)

    yield environment


# TODO: For running in containers, this might be easier for caching.
# os.environ["PIPENV_VENV_IN_PROJECT"] = "1"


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
