#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Access to standard library distinction.

For code to be in the standard library means that it's not written by the
user for sure. We treat code differently based on that information, by e.g.
including as byte code.

To determine standard library paths, ``getStandardLibraryPaths`` inspects the
``__file__`` attribute of the ``types`` module.
"""

import os
import types

from nuitka.PythonVersions import getSitePackageCandidateNames, python_version
from nuitka.targets.Targets import getTargetSpecification
from nuitka.utils.FileOperations import (
    getFileContents,
    getFilenameRealPath,
    getNormalizedPath,
    isFilenameBelowPath,
)
from nuitka.utils.ModuleNames import ModuleName
from nuitka.utils.Utils import (
    isAIX,
    isAndroidBasedLinux,
    isIOS,
    isMacOS,
    isNetBSD,
    isPosixWindows,
    isWin32OrPosixWindows,
    isWin32Windows,
)


def getStandardLibraryPaths():
    """Get the standard library paths."""

    # Many cases to deal with, to make detection of standard library paths
    # for different OSes and flavors, pylint: disable=too-many-branches

    # Using the function object to cache its result, avoiding global variable
    # usage.
    if not hasattr(getStandardLibraryPaths, "result"):
        _stdlib_filename = types.__file__
        if _stdlib_filename.endswith((".pyc", ".pyo")):
            _stdlib_filename = _stdlib_filename[:-1]

        _stdlib_path = os.path.normcase(
            getNormalizedPath(os.path.dirname(_stdlib_filename))
        )

        stdlib_paths = set([_stdlib_path])

        # Happens for virtualenv situation, some modules will come from the link
        # this points to.
        if os.path.islink(_stdlib_filename):
            _stdlib_filename = os.readlink(_stdlib_filename)
            stdlib_paths.add(os.path.normcase(os.path.dirname(_stdlib_filename)))

        # Another possibility is "orig-prefix.txt" file near the reference
        # module, which points to the original install.
        orig_prefix_filename = os.path.join(_stdlib_path, "orig-prefix.txt")

        if os.path.isfile(orig_prefix_filename):
            # Scan upwards, until we find a "bin" folder, with "activate" to
            # locate the structural path to be added. We do not know for sure
            # if there is a sub-directory under "lib" to use or not. So we try
            # to detect it.
            search = _stdlib_path
            lib_part = ""

            while os.path.splitdrive(search)[1] not in (os.path.sep, ""):
                if os.path.isfile(
                    os.path.join(search, "bin/activate")
                ) or os.path.isfile(os.path.join(search, "scripts/activate")):
                    break

                lib_part = os.path.join(os.path.basename(search), lib_part)

                search = os.path.dirname(search)

            assert search and lib_part

            stdlib_paths.add(
                os.path.normcase(
                    os.path.join(getFileContents(orig_prefix_filename), lib_part)
                )
            )

        # And yet another possibility, for macOS Homebrew created virtualenv
        # at least is a link ".Python", which points to the original install.
        python_link_filename = os.path.join(_stdlib_path, "..", ".Python")
        if os.path.islink(python_link_filename):
            stdlib_paths.add(
                os.path.normcase(os.path.join(os.readlink(python_link_filename), "lib"))
            )

        for stdlib_path in set(stdlib_paths):
            candidate = os.path.join(stdlib_path, "lib-tk")

            if os.path.isdir(candidate):
                stdlib_paths.add(candidate)

        if isWin32OrPosixWindows():
            try:
                import _ctypes
            except ImportError:
                pass
            else:
                # Some flavors like MonolithPy, do not have a "__file__" attribute.
                if getattr(_ctypes, "__file__", None) is not None:
                    stdlib_paths.add(os.path.dirname(_ctypes.__file__))

        getStandardLibraryPaths.result = tuple(
            os.path.normcase(getNormalizedPath(stdlib_path))
            for stdlib_path in stdlib_paths
        )

    return getStandardLibraryPaths.result


def _isStandardLibraryPath(filename):
    # These never are in standard library paths.
    if any(candidate in filename for candidate in getSitePackageCandidateNames()):
        return False

    stdlib_paths = getStandardLibraryPaths()

    for candidate in stdlib_paths:
        if isFilenameBelowPath(path=candidate, filename=filename):
            return True

    # Also check the realpath, as there can be symlinks in directory
    # components, e.g. with Python Build Standalone.
    real_filename = getFilenameRealPath(filename)
    if real_filename != filename:
        for candidate in stdlib_paths:
            if isFilenameBelowPath(path=candidate, filename=real_filename):
                return True

    return False


_is_standard_library_path_cache = {}


def isStandardLibraryPath(filename):
    """Check if a path is in the standard library."""

    filename = os.path.normcase(getNormalizedPath(filename))

    if filename not in _is_standard_library_path_cache:
        _is_standard_library_path_cache[filename] = _isStandardLibraryPath(filename)

    return _is_standard_library_path_cache[filename]


def _removeIfPresent(values, *remove_values):
    for remove_value in remove_values:
        if type(remove_value) in (tuple, list):
            _removeIfPresent(values, *remove_value)
            continue

        if remove_value in values:
            values.remove(remove_value)


def scanStandardLibraryPath(stdlib_dir):
    # There is a lot of filtering here, done in branches, so there is many of
    # them, but that's acceptable, pylint: disable=too-many-branches

    for root, dirs, filenames in os.walk(stdlib_dir):
        import_path = root[len(stdlib_dir) :].strip("/\\")
        import_path = import_path.replace("\\", ".").replace("/", ".")

        _removeIfPresent(dirs, "__pycache__")

        # Ignore ".idea", ".git" and similar folders, they are not modules
        dirs[:] = [dirname for dirname in dirs if not dirname.startswith(".")]

        if import_path == "":
            # Ignore "lib-dynload" and "lib-tk" and alike, spell-checker: ignore dynload
            dirs[:] = [
                dirname
                for dirname in dirs
                if not dirname.startswith("lib-")
                if not dirname.startswith("plat-")
            ]

            _removeIfPresent(
                dirs,
                getSitePackageCandidateNames(),
                "test",
                "ensurepip",
                "turtledemo",
                "Tools",
            )

            if not isIOS():
                _removeIfPresent(filenames, "_ios_support.py")

            if not isMacOS():
                _removeIfPresent(filenames, "_osx_support.py")

            if not isMacOS() and not isIOS():
                _removeIfPresent(filenames, "_apple_support.py")

            if not isAndroidBasedLinux():
                _removeIfPresent(filenames, "_android_support.py")

            if not isAIX():
                _removeIfPresent(filenames, "_aix_support.py")

        # Ignore tests from selected packages, spell-checker: ignore bsddb
        if import_path in (
            "tkinter",
            "Tkinter",
            "importlib",
            "ctypes",
            "unittest",
            "sqlite3",
            "distutils",
            "email",
            "bsddb",
        ):
            _removeIfPresent(dirs, "test")

        if import_path in ("lib2to3", "json", "distutils"):
            _removeIfPresent(dirs, "tests")

        if import_path == "distutils.command":
            # Misbehaving and crashing while importing the world.
            _removeIfPresent(filenames, "bdist_conda.py")

        if import_path == "asyncio":
            _removeIfPresent(filenames, "test_utils.py")

        if (
            import_path == "multiprocessing"
            and python_version >= 0x340
            and isWin32Windows()
        ):
            _removeIfPresent(
                filenames,
                "popen_fork.py",
                "popen_forkserver.py",
                "popen_spawn_posix.py",
            )

        if import_path == "curses" and python_version >= 0x300 and isPosixWindows():
            _removeIfPresent(filenames, "has_key.py")

        if isNetBSD() and import_path == "xml.sax":
            _removeIfPresent(filenames, "expatreader.py")

        _removeIfPresent(filenames, "__main__.py", "__init__.py", "antigravity.py")

        if not isWin32Windows():
            # On POSIX systems, and on POSIX Python variants on Windows, this
            # won't work.
            _removeIfPresent(filenames, "wintypes.py", "cp65001.py")

        for filename in filenames:
            if filename.endswith(".py"):
                module_name = filename[:-3]

                if import_path == "":
                    yield ModuleName(module_name)
                else:
                    yield ModuleName(import_path + "." + module_name)

        for dirname in dirs:
            if import_path == "":
                yield ModuleName(dirname)
            else:
                yield ModuleName(import_path + "." + dirname)


_stdlib_no_auto_inclusion_list = (
    # Avoid this to be included, implicit usages will be rare, but it triggers
    # the Nuitka plugin "multiprocessing" that is always enabled.
    # spell-checker: ignore _posixsubprocess,_pydecimal,pyexpat,sitecustomize
    "multiprocessing",
    "_multiprocessing",
    # These are embedded as frozen modules in the Python binary, so avoid
    # keeping the originals too.
    "importlib._bootstrap",
    "importlib._bootstrap_external",
    # Implicit usages of these will be rare, but it can have that costly extension module
    "curses",
    "_curses",
    "ctypes",
    "_ctypes",
    "_curses_panel",
    "sqlite3",
    "_sqlite3",
    "shelve",
    "dbm",
    "_dbm",
    "bdb",
    "xml",
    "_elementtree",
    "queue",
    "_queue",
    "uuid",
    "_uuid",
    "hashlib",
    "_hashlib",
    "secrets",
    "hmac",
    "fractions",
    "decimal",
    "_pydecimal",
    "_decimal",
    "statistics",
    "csv",
    "_csv",
    "lzma",
    "_lzma",
    "bz2",
    "_bz2",
    "logging",
    "tempfile",
    "subprocess",
    "_posixsubprocess",
    "socket",
    "selectors",
    "select",
    "_socket",
    "ssl",
    "_ssl",
    "pyexpat",
    # This one can have license issues attached, so avoid it.
    "readline",
    # Avoid tests and doc stuff, profiling, etc. if not used.
    "unittest",
    "pydoc",
    "pydoc_data",
    "profile",
    "cProfile",
    "profiling",
    "trace",
    "optparse",
    "pdb",
    "site",
    "sitecustomize",
    "runpy",
    "lib2to3",
    "doctest",
    # Optional dependency of json need not by collect by itself, but usage will
    # go through "json.encoder/json.decoder/json.scanner" of course.
    "_json",
    # Optional dependency of "bisect" need not by collect by itself, but usage will
    # go through "bisect" of course.
    "_bisect",
    # Optional dependency of "heapq" need not by collect by itself, but usage will
    # go through "heapq" of course.
    "_heapq",
    # Optional dependency of "datetime" need not be collected by itself, but usage
    # will go through "datetime" of course.
    "_datetime",
    # Dependency of crypt, that may not be used, requiring this to be explicit.
    "_crypt",
    # Dependency of contextvars, that may not be used, requiring this to be explicit.
    "_contextvars",
    # Dependency of random, that may not be used, requiring this to be explicit.
    "random",
    # Avoid this one if not built-in, since it's an extension module.
    "array",
    # Runners for programs
    "json.tool",
    "zipapp",
    "tabnanny",
    # Packages that will be imported rarely by extension modules
    "email",
    "mailbox",
    "argparse",
    "telnetlib",
    "smtplib",
    "smtpd",
    "nntplib",
    "http",
    "xmlrpc",
    "urllib",
    "wsgiref",
    "sunau",
    "aifc",
    "wave",
    "audioop",
    "getpass",
    "grp",
    "pty",
    "tty",
    "termios",
    "this",
    "textwrap",
    # Distribution and bytecode related stuff
    "plistlib",
    "distutils",
    "sysconfig",
    "_aix_support",
    "_osx_support",
    "compileall",
    "venv",
    "py_compile",
    "msilib",
    "_opcode",
    # time zone data is not always needed
    "zoneinfo",
    # tkinter under all its names
    "Tkinter",
    "tkinter",
    "_tkinter",
    # lib-tk from Python2, spell-checker: ignore Tkconstants,Tkdnd
    "Tix",
    "FixTk",
    "ScrolledText",
    "turtle",
    "antigravity",
    "Dialog",
    "Tkdnd",
    "tkMessageBox",
    "tkSimpleDialog",
    "tkFileDialog",
    "Canvas",
    "tkCommonDialog",
    "Tkconstants",
    "FileDialog",
    "SimpleDialog",
    "ttk",
    "tkFont",
    "tkColorChooser",
    "idlelib",
    # test code in standard modules
    "asyncio.test_utils",
    # strange OS specific extensions
    "_distutils_system_mod",
    # async libraries
    "concurrent",
    "asyncio",
    "asyncore",
    "asynchat",
)

# This was removed, but can exist in some circumstances still.
if python_version >= 0x3D0:
    _stdlib_no_auto_inclusion_list += ("cgi",)


def isStandardLibraryNoAutoInclusionModule(module_name):
    # "ntpath" is only meaningful for Windows targets, and is excluded on
    # POSIX hosts to avoid auto-including it there.
    if module_name == "ntpath":
        return not getTargetSpecification().isWin32Target()

    return module_name.hasOneOfNamespaces(*_stdlib_no_auto_inclusion_list)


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
