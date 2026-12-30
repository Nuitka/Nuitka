#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Utils for file and directory operations.

This provides enhanced and more error resilient forms of standard
stuff. It will also frequently add sorting for determinism.

"""

from __future__ import print_function

import codecs
import errno
import fnmatch
import glob
import io
import ntpath
import os
import pickle
import shutil
import stat
import sys
import tempfile
import time
import unicodedata
from contextlib import contextmanager

from nuitka.__past__ import (  # pylint: disable=redefined-builtin
    FileNotFoundError,
    PermissionError,
    basestring,
    fcntl,
    unicode,
)
from nuitka.containers.Decisions import makeDecisionClass
from nuitka.Errors import NuitkaFilenameError
from nuitka.PythonVersions import python_version
from nuitka.Tracing import general, my_print, options_logger, queryUser

from .Hashing import Hash
from .InlineCopies import importFromInlineCopy
from .ThreadedExecutor import RLock, getThreadIdent
from .Utils import (
    decoratorRetries,
    isCaseInsensitiveOS,
    isLinux,
    isMacOS,
    isWin32OrPosixWindows,
    isWin32Windows,
    raiseWindowsError,
)

PathValidityDecision = makeDecisionClass("PathValidityDecision")

# Locking seems to be only required for Windows mostly, but we can keep
# it for all.
file_lock = RLock()

# Use this in case of dead locks or even to see file operations being done.
_lock_tracing = False


@contextmanager
def withFileLock(reason="unknown"):
    """Acquire file handling lock.

    Args:
        reason: What is being done.

    Notes: This is most relevant for Windows, but prevents concurrent access
    from threads generally, which could lead to observing half ready things.
    """

    if _lock_tracing:
        my_print(getThreadIdent(), "Want file lock for %s" % reason)
    file_lock.acquire()
    if _lock_tracing:
        my_print(getThreadIdent(), "Acquired file lock for %s" % reason)
    try:
        yield
    finally:
        if _lock_tracing:
            my_print(getThreadIdent(), "Released file lock for %s" % reason)
        file_lock.release()


@contextmanager
def withTemporaryDirectory(
    logger,
    prefix=None,
    suffix=None,
    directory=None,
    ignore_errors=False,
    extra_recommendation=None,
):
    """Create a temporary directory and remove it afterwards.

    Args:
        logger: Logger to use for error reporting.
        prefix: Prefix of the directory name.
        suffix: Suffix of the directory name.
        directory: Directory where to create it.
        ignore_errors: Ignore errors when removing the directory.
        extra_recommendation: Recommendation what to do if removal fails.

    Yields:
        The path of the temporary directory.
    """
    # Python2 will raise an error if None is passed for prefix or suffix,
    # whereas Python3 uses defaults gracefully. We build kwargs to avoid
    # passing None and rely on tempfile's built-in defaults.
    kwargs = {}
    if prefix is not None:
        kwargs["prefix"] = prefix
    if suffix is not None:
        kwargs["suffix"] = suffix
    if directory is not None:
        kwargs["dir"] = directory

    temp_dir = tempfile.mkdtemp(**kwargs)

    try:
        yield temp_dir
    finally:
        removeDirectory(
            temp_dir,
            logger=logger,
            ignore_errors=ignore_errors,
            extra_recommendation=extra_recommendation,
        )


def _normalizePathCase(path):
    """Normalize path casing for comparisons on case insensitive file systems."""
    path = os.path.normcase(path)

    # 'os.path.normcase' is a no-op on macOS and MSYS2 POSIX Python, despite
    # their file systems being case insensitive.
    if isCaseInsensitiveOS():
        path = path.lower()

    return path


def areSamePaths(path1, path2):
    """Decide if two paths the same.

    Args:
        path1: First path
        path2: Second path

    Returns:
        Boolean value indicating if the two paths point to the
        same path.

    Notes:

        Case differences ignored on platforms where that is the
        norm, and with it normalized, and turned absolute paths, and
        even short paths, it then becomes a mere string compare after that.
    """

    if path1 == path2:
        return True

    path1 = getNormalizedAbsolutePath(path1)
    path2 = getNormalizedAbsolutePath(path2)

    if path1 == path2:
        return True

    exists1 = os.path.exists(path1)
    exists2 = os.path.exists(path2)

    if exists1 != exists2:
        return False

    if exists1 and exists2:
        path1 = getExternalUsePath(path1)
        path2 = getExternalUsePath(path2)

    path1 = _normalizePathCase(path1)
    path2 = _normalizePathCase(path2)

    return path1 == path2


def isCaseInsensitiveFileSystem(path):
    """Check if the file system of a path is case insensitive.

    Notes:
        On macOS and Windows, the file systems are typically case insensitive
        by default, so this is assumed. On other platforms, a temporary file
        is used to detect the case sensitivity.

    Args:
        path: The directory to check.

    Returns:
        bool: True if the file system is case insensitive.
    """
    if isCaseInsensitiveOS():
        return True

    file_descriptor, filename = tempfile.mkstemp(prefix=".nuitka_case_check_", dir=path)

    try:
        os.close(file_descriptor)

        dirname, basename = os.path.split(filename)
        other_filename = os.path.join(dirname, basename.upper())

        try:
            return os.stat(filename) == os.stat(other_filename)
        except OSError as exception:
            if exception.errno != errno.ENOENT:
                raise

            return False
    finally:
        deleteFile(filename, must_exist=False)


def areInSamePaths(path1, path2):
    """Decide if two paths are in the same directory

    Args:
        path1: First path
        path2: Second path

    Returns:
        Boolean value indicating if the two paths point into the
        same directory."""
    return areSamePaths(os.path.dirname(path1), os.path.dirname(path2))


def haveSameFileContents(path1, path2):
    """Check if two files have the same contents.

    Args:
        path1: First path
        path2: Second path

    Returns:
        bool: True if files have same content.
    """
    # Local import, to avoid this for normal use cases.
    import filecmp

    return filecmp.cmp(path1, path2)


def getFileSize(path):
    """Get the size of a file.

    Args:
        path: File path

    Returns:
        int: File size in bytes.
    """
    return os.path.getsize(path)


def getFileModificationTime(path):
    """Get the modification time of a file.

    Args:
        path: File path

    Returns:
        float: File modification time.
    """
    return os.stat(path).st_mtime


def relpath(path, start="."):
    """Make it a relative path, if possible.

    Args:
        path: path to work on
        start: where to start from, defaults to current directory

    Returns:
        Changed path, pointing to the same path relative to current
        directory if possible.

    Notes:
        On Windows, a relative path is not possible across device
        names, therefore it may have to return the absolute path
        instead.
    """
    if start == ".":
        start = os.curdir

    try:
        return os.path.relpath(path, start)
    except ValueError:
        # On Windows, paths on different devices prevent it to work. Use that
        # full path then.
        if isWin32OrPosixWindows():
            return os.path.abspath(path)
        raise


def isRelativePath(path):
    """Check if a path is relative.

    Args:
        path: Path to check

    Returns:
        bool: True if path is relative.
    """
    if os.path.isabs(path):
        return False
    if path.startswith((".." + os.path.sep, "../")):
        return False

    return True


def cheapCopyFile(source_path, dest_path):
    makeContainingPath(dest_path)

    if isWin32Windows():
        # Windows has symlinks these days, but they do not integrate well
        # with Python2 at least. So make a copy in any case.
        deleteFile(dest_path, must_exist=False)
        copyFile(source_path, dest_path)
    else:
        # Relative paths work badly for links. Creating them relative is
        # not worth the effort.
        src = os.path.abspath(source_path)

        try:
            link_target = os.readlink(dest_path)

            # If it's already a proper link, do nothing then.
            if link_target == src:
                return

            deleteFile(dest_path, must_exist=True)
        except OSError as _e:
            # Broken links work like that, remove them, so we can replace
            # them.
            try:
                deleteFile(dest_path, must_exist=False)
            except OSError:
                pass

        try:
            os.symlink(src, dest_path)
        except OSError:
            copyFile(src, dest_path)


def makePath(path):
    """Create a directory if it doesn't exist.

    Args:
        path: path to create as a directory

    Notes:
        This also is thread safe on Windows, i.e. no race is
        possible.

    """

    with withFileLock("creating directory %s" % path):
        if not os.path.isdir(path):
            try:
                os.makedirs(path)
            except OSError:
                if not os.path.isdir(path):
                    raise


def makeContainingPath(filename):
    """Create the directory for containing a file if it doesn't exist.

    Args:
        filename: Path to the file.
    """
    target_dir = os.path.dirname(filename)

    if target_dir and not os.path.isdir(target_dir):
        makePath(target_dir)


def isPathExecutable(path):
    """Check if the given path is executable.

    Args:
        path: Path to check.

    Returns:
        bool: True if executable.
    """
    return os.path.isfile(path) and os.access(path, os.X_OK)


def hasDirectoryContents(path):
    """Check if a directory has contents.

    Args:
        path: directory to check

    Returns:
        bool: True if directory exists and has contents, False otherwise.
    """
    if not os.path.isdir(path):
        return False

    if python_version >= 0x350:
        try:
            scan = os.scandir(path)
            result = next(scan, None) is not None
        except OSError:
            return False

        if python_version >= 0x360:
            scan.close()

        return result
    else:
        try:
            return bool(os.listdir(path))
        except OSError:
            return False


# Make sure we don't repeat this too much.
_real_path_windows_cache = {}
_powershell_path = None


def _getRealPathWindows(path):
    # Slow on Python2, because we are using an external process.
    # Singleton, pylint: disable=global-statement
    global _powershell_path
    if _powershell_path is None:
        from .Execution import getExecutablePath

        _powershell_path = getExecutablePath("powershell")

        # Try to find it only once, otherwise ignore its absence, symlinks are not
        # that important.
        if _powershell_path is None:
            _powershell_path = False

    if path not in _real_path_windows_cache:
        if _powershell_path:
            from .Execution import check_output

            result = check_output(
                [
                    _powershell_path,
                    "-NoProfile",
                    'Get-Item "%s" | Select-Object -ExpandProperty Target' % path,
                ],
                shell=False,
            )

            if str is not bytes:
                result = result.decode("utf8")

            if result.startswith("UNC\\"):
                # Avoid network mounts being converted to UNC shared paths by newer
                # Python versions, many tools won't work with those.
                _real_path_windows_cache[path] = path
            else:
                _real_path_windows_cache[path] = getNormalizedPathJoin(
                    os.path.dirname(path), result.rstrip("\r\n")
                )
        else:
            _real_path_windows_cache[path] = path

    return _real_path_windows_cache[path]


def getDirectoryRealPath(path):
    """Get os.path.realpath with Python2 and Windows symlink workaround applied.

    Args:
        path: path to get realpath of

    Returns:
        path with symlinks resolved

    Notes:
        Workaround for Windows symlink is applied. This function is not recursive
        at all with older Python, i.e. only the last part, the directory itself
        is being resolved there.

    """
    path = os.path.realpath(path)

    # Attempt to resolve Windows symlinks older Python
    if os.name == "nt" and (
        os.path.islink(path) or (not os.path.isdir(path) and os.path.exists(path))
    ):
        path = _getRealPathWindows(path)

    return path


def _restoreWindowsPath(orig_path, path):
    if path.startswith("\\\\"):
        drive, _remaining_path = os.path.splitdrive(orig_path)

        if drive and not drive.startswith("\\\\"):
            drive_real_path = os.path.realpath(drive + "\\").rstrip("\\/")

            # Windows drive letters and share names are case insensitive
            if os.path.normcase(path).startswith(os.path.normcase(drive_real_path)):
                remainder = path[len(drive_real_path) :]

                # Do not turn a UNC path into a drive path unless the share
                # root is actually a prefix and not just a prefix by name.
                if not remainder or remainder[0] in ("\\", "/"):
                    path = getNormalizedPath(drive + "\\" + remainder)
    else:
        path = path.strip(os.path.sep)

        if os.path.sep in path:
            dirname = os.path.dirname(path)
            filename = os.path.basename(path)

            if dirname:
                dirname = getDirectoryRealPath(dirname)

                # Drive letters do not get slashes from 'os.path.join', so
                # we inject this here and normalize the path afterwards to
                # remove any duplication added.
                if os.path.sep not in dirname:
                    dirname = dirname + os.path.sep

                path = getNormalizedPathJoin(dirname, filename)
        elif path.endswith(":"):
            # Drive roots need their separator to remain absolute paths.
            path = path + os.path.sep

    return path


# Make sure we don't repeat this too much.
_filename_real_path_cache = {}


def getFilenameRealPath(path):
    """Get os.path.realpath with Python2 and Windows symlink workaround applied.

    Args:
        path: path to get realpath of

    Returns:
        path with symlinks resolved

    Notes:
        Workaround for Windows symlinks are applied, this works recursive and
        handles both files and directories, but it does not resolve a symlink
        at the end on older Python, and we shouldn't deal with those anyway.
    """
    orig_path = path

    if orig_path not in _filename_real_path_cache:
        path = os.path.realpath(path)

        # Avoid network mounts being converted to UNC shared paths by newer
        # Python versions, many tools won't work with those.
        if os.name == "nt":
            path = _restoreWindowsPath(orig_path=orig_path, path=path)

        _filename_real_path_cache[orig_path] = path

    return _filename_real_path_cache[orig_path]


def listDir(path, ignore_permission_error=False):
    """Give a sorted listing of a path.

    Args:
        path: directory to create a listing from
        ignore_permission_error: When True, permission errors are
            silently ignored and an empty list is returned.

    Returns:
        Sorted list of tuples of full filename, and basename of
        files in that directory.

    Notes:
        Typically the full name and the basename are both needed
        so this function simply does both, for ease of use on the
        calling side.

        This should be used, because it makes sure to resolve the
        symlinks to directories on Windows, that a naive 'os.listdir'
        won't do by default.
    """
    real_path = getDirectoryRealPath(path)

    # The 'os.listdir' output needs to be unicode paths, or else it can be unusable
    # for Python2 on Windows at least. We try to go back on the result.
    if str is bytes and type(real_path) is str:
        real_path = unicode(real_path)

    try:
        filenames = os.listdir(real_path)
    except OSError:
        if ignore_permission_error:
            return []
        raise

    def _tryEncodeToFilesystemEncoding(value):
        try:
            return encodeToFilesystemEncoding(value)
        except UnicodeEncodeError:
            return value

    return sorted(
        (
            _tryEncodeToFilesystemEncoding(getNormalizedPathJoin(path, filename)),
            _tryEncodeToFilesystemEncoding(filename),
        )
        for filename in filenames
    )


def getFileList(
    path,
    ignore_dirs=(),
    ignore_filenames=(),
    ignore_suffixes=(),
    only_suffixes=(),
    normalize=True,
):
    """Get all files below a given path.

    Args:
        path: directory to create a recursive listing from
        ignore_dirs: Don't descend into these directory, ignore them
        ignore_filenames: Ignore files named exactly like this
        ignore_suffixes: Don't return files with these suffixes, single string allowed
        only_suffixes: If not empty, limit returned files to these suffixes, single
            string allowed

    Returns:
        Sorted list of all filenames below that directory,
        include the path given.

    Notes:
        This function descends into directories, but does
        not follow symlinks.
    """
    # We work with a lot of details here
    result = []

    ignore_dirs = set(os.path.normcase(ignore_dir) for ignore_dir in ignore_dirs)
    ignore_filenames = set(
        os.path.normcase(ignore_filename) for ignore_filename in ignore_filenames
    )

    for root, dirnames, filenames in os.walk(path):
        dirnames.sort()
        filenames.sort()

        dirnames[:] = [
            dirname
            for dirname in dirnames
            if os.path.normcase(dirname) not in ignore_dirs
        ]

        for filename in filenames:
            if os.path.normcase(filename) in ignore_filenames:
                continue

            if hasFilenameSuffix(filename, ignore_suffixes):
                continue

            if only_suffixes and not hasFilenameSuffix(filename, only_suffixes):
                continue

            fullname = getNormalizedPathJoin(root, filename)

            if normalize:
                fullname = getNormalizedPath(fullname)

            result.append(fullname)

    return result


def getSubDirectories(path, ignore_dirs=(), ignore_permission_error=False):
    """Get all directories below a given path.

    Args:
        path: directory to create a recursive listing from
        ignore_dirs: directory basenames to ignore
        ignore_permission_error: When True, permission errors from
            'os.walk' are silently ignored.

    Returns:
        Sorted list of directory paths below 'path' (prefixed with 'path').

    Notes:
        This function descends into directories, but does
        not follow symlinks.
    """

    result = []

    ignore_dirs = set(os.path.normcase(ignore_dir) for ignore_dir in ignore_dirs)

    def _onError(_error):
        pass

    # The 'onerror' parameter is available on Python 3 only.
    if ignore_permission_error and python_version >= 0x300:
        walk_kwargs = {"onerror": _onError}
    else:
        walk_kwargs = {}

    try:
        for root, dirnames, _filenames in os.walk(path, **walk_kwargs):
            dirnames[:] = [
                dirname
                for dirname in dirnames
                if os.path.normcase(dirname) not in ignore_dirs
            ]

            dirnames.sort()

            for dirname in dirnames:
                result.append(getNormalizedPathJoin(root, dirname))
    except OSError:
        if not ignore_permission_error:
            raise

    result.sort()
    return result


def getDllBasename(path):
    """Get the basename of a DLL file, stripping version and extension.

    Args:
        path: Path to DLL file.

    Returns:
        str or None: Basename of DLL or None if not a DLL.
    """
    compare_path = os.path.normcase(path)

    for suffix in (".dll", ".so", ".dylib"):
        if compare_path.endswith(suffix):
            return path[: -len(suffix)]

    # Linux is not case sensitive, but lets still do it properly, sometimes, it
    # is done macOS too. So we split on the normcase, but only to find out what
    # is going on there.
    if ".so." in compare_path:
        return path[: len(compare_path.split(".so.")[0])]

    return None


def listDllFilesFromDirectory(
    path, prefix=None, suffixes=None, ignore_permission_error=False
):
    """Yield DLL filenames in 'path' in sorted order.

    Args:
        path: directory to scan for DLLs
        prefix: shell pattern to match filename start against, can be None
        suffixes: shell patterns to match filename extension against, defaults to platform ones
        ignore_permission_error: When True, permission errors are
            silently ignored.

    Yields:
        Tuples of '(fullpath, filename)' for matching DLLs in 'path'.
    """

    prefix = prefix or ""

    suffixes = suffixes or ("dll", "so.*", "so", "dylib")

    pattern_list = [prefix + "*." + suffix for suffix in suffixes]

    for fullpath, filename in listDir(
        path, ignore_permission_error=ignore_permission_error
    ):
        for pattern in pattern_list:
            if fnmatch.fnmatch(filename, pattern):
                yield fullpath, filename
                break


def listExeFilesFromDirectory(path, prefix=None, suffixes=None):
    """Yield executable filenames in 'path' in sorted order.

    Args:
        path: directory to scan for executables
        prefix: shell pattern to match filename start against, can be None
        suffixes: shell patterns to match filename extension against, can be None

    Yields:
        Tuples of '(fullpath, filename)' for matching executables in 'path'.
    """

    prefix = prefix or ""

    # On Windows, we check exe suffixes, on other platforms we shell all filenames,
    # matching the prefix, but they have to the executable bit set.
    if not suffixes and isWin32OrPosixWindows():
        suffixes = ("exe", "bin")

    if suffixes:
        pattern_list = [prefix + "*." + suffix for suffix in suffixes]
    else:
        pattern_list = [prefix + "*"]

    for fullpath, filename in listDir(path):
        for pattern in pattern_list:
            if fnmatch.fnmatch(filename, pattern):
                if not isWin32OrPosixWindows():
                    if not isPathExecutable(fullpath):
                        continue

                    if getDllBasename(fullpath) is not None:
                        continue

                yield fullpath, filename
                break


def getSubDirectoriesWithDlls(path, ignore_dirs=(), ignore_permission_error=False):
    """Get all subdirectories below 'path' containing DLLs or macOS frameworks.

    Args:
        path: directory to create a recursive listing from
        ignore_dirs: directory basenames to ignore, in addition to defaults
        ignore_permission_error: When True, permission errors are
            silently ignored.

    Returns:
        Sorted tuple of directory paths below 'path' (prefixed with 'path')
        that contain DLL files or macOS frameworks, including intermediate
        parent directories below 'path'.

    Notes:
        This function descends into directories, but does
        not follow symlinks.
    """

    result = set()

    for dll_sub_directory in _getSubDirectoriesWithDlls(
        path,
        ignore_dirs=ignore_dirs,
        ignore_permission_error=ignore_permission_error,
    ):
        result.add(dll_sub_directory)

    return tuple(sorted(result))


def _getSubDirectoriesWithDlls(path, ignore_dirs=(), ignore_permission_error=False):
    isValidPath(path).raiseExceptionUnlessPositive(
        exception_class=NuitkaFilenameError,
        template="Cannot scan DLL directories below '%(path)s', %(reason)s.",
        template_args={"path": path},
    )

    path = getNormalizedPath(path)

    ignore_dirs = ["__pycache__"] + list(ignore_dirs)

    # On macOS the "Resources" directories of frameworks contain no DLLs and
    # can have restrictive permissions, so we exclude them from the scan.
    if isMacOS():
        ignore_dirs.append("Resources")

    for sub_directory in getSubDirectories(
        path=path,
        ignore_dirs=ignore_dirs,
        ignore_permission_error=ignore_permission_error,
    ):
        if any(
            listDllFilesFromDirectory(
                path=sub_directory,
                ignore_permission_error=ignore_permission_error,
            )
        ) or _isMacOSFramework(sub_directory):
            yield sub_directory

            candidate = getNormalizedPath(os.path.dirname(sub_directory))

            while candidate != path:
                yield candidate

                previous_candidate = candidate
                candidate = getNormalizedPath(os.path.dirname(candidate))
                assert candidate != previous_candidate, (path, sub_directory)


def _isMacOSFramework(path):
    """Decide if a folder is a framework folder."""
    return isMacOS() and os.path.isdir(path) and path.endswith(".framework")


_win32_get_file_attributes = None


def _getWin32FileAttributes():
    """Get the Win32 'GetFileAttributesW' function, cached.

    Returns:
        Function of the Windows API returning file attributes as int.
    """
    global _win32_get_file_attributes  # singleton, pylint: disable=global-statement

    if _win32_get_file_attributes is None:
        import ctypes.wintypes

        result = ctypes.windll.kernel32.GetFileAttributesW
        result.restype = ctypes.wintypes.DWORD
        result.argtypes = (ctypes.wintypes.LPCWSTR,)

        _win32_get_file_attributes = result

    return _win32_get_file_attributes


def isLink(path):
    """Check if a path is a symbolic link (or junction on Windows).

    Args:
        path: Path to check.

    Returns:
        bool: True if path is a link.
    """
    result = os.path.islink(path)

    # Special handling for Junctions, which "os.path.islink" does not detect,
    # and for Python2, where it detects nothing at all on Windows.
    if not result and isWin32Windows():
        INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
        FILE_ATTRIBUTE_REPARSE_POINT = 0x00400

        attributes = _getWin32FileAttributes()(path)

        if attributes == INVALID_FILE_ATTRIBUTES:
            result = False
        else:
            result = bool(attributes & FILE_ATTRIBUTE_REPARSE_POINT)

    return result


def deleteFile(path, must_exist):
    """Delete a file, potentially making sure it exists.

    Args:
        path: file to delete

    Notes:
        This also is thread safe on Windows, i.e. no race is
        possible.
    """
    with withFileLock("deleting file %s" % path):
        if isLink(path) or os.path.isfile(path):
            try:
                os.unlink(path)
            except OSError:
                if must_exist:
                    raise
        elif must_exist:
            raise OSError("Does not exist", path)


def searchPrefixPath(path, element):
    """Search element and return prefix in path, if any.

    Args:
        path: Path to search in.
        element: Element to search for.

    Returns:
         str or None: Prefix path if found, None otherwise.
    """

    while path:
        if os.path.normcase(os.path.basename(path)) == os.path.normcase(element):
            return path

        new_path = os.path.dirname(path)
        if new_path == path:
            break
        path = new_path

    return None


def getFilenameNextTo(path, filename):
    """Get the path for a filename next to the given path."""
    return os.path.join(os.path.dirname(path), filename)


def getFilenameExtension(path):
    """Get the filename extension (dot included)

    Note: The extension is case normalized, i.e. it may actually be ".TXT"
    rather than ".txt", use "changeFilenameExtension" if you want to replace
    it with something else.

    Note: For checks on extension, use hasFilenameExtension instead.
    """
    return os.path.splitext(os.path.normcase(path))[1]


def changeFilenameExtension(path, extension):
    """Change the filename extension.

    Args:
        path: Path to change.
        extension: New extension (including dot).

    Returns:
        str: Path with new extension.
    """

    isLegalPath(path).raiseExceptionUnlessPositive(
        exception_class=NuitkaFilenameError,
        template="Cannot change filename extension of '%(path)s', %(reason)s.",
        template_args={"path": path},
    )

    result = os.path.splitext(path)[0] + extension

    isLegalPath(result).raiseExceptionUnlessPositive(
        exception_class=NuitkaFilenameError,
        template="Cannot change filename extension of '%(path)s', %(reason)s.",
        template_args={"path": result},
    )

    return result


def switchFilenameExtension(path, old_extension, new_extension):
    """Switch the filename extension specified to another one.

    Args:
        path: Path to check.
        old_extension: Extension expected.
        new_extension: Extension to switch to.

    Returns:
        str: Path with switched extension.
    """
    assert path.endswith(old_extension)
    return path[: -len(old_extension)] + new_extension


def hasFilenameExtension(path, extensions):
    """Has a filename one of the given extensions.

    Note: The extensions should be normalized, i.e. lower case and will match other
    cases where the file system does that on a platform. Also they include a dot,
    e.g. ".qml" is a good value.
    """

    extension = getFilenameExtension(path)

    if isinstance(extensions, basestring):
        return extension == extensions
    else:
        return extension in extensions


def hasFilenameSuffix(filename, suffixes):
    """Check if a filename ends with one of the given suffixes.

    Args:
        filename: Filename or path to check.
        suffixes: Suffix or iterable of suffixes, e.g. '.so'.

    Returns:
        bool: True if the filename ends with one of the suffixes.

    Notes:
        Both sides are normalized with 'os.path.normcase' before the
        comparison, and a single string is treated as one suffix rather
        than an iterable of characters.
    """
    if isinstance(suffixes, basestring):
        suffixes = (suffixes,)

    return os.path.normcase(filename).endswith(
        tuple(os.path.normcase(suffix) for suffix in suffixes)
    )


def addFilenameExtension(path, extension):
    """Add an extension to a filename if it doesn't already have it.

    Args:
        path: Path to add extension to.
        extension: Extension to add (including dot).

    Returns:
        str: Path with extension added if missing.
    """
    if not hasFilenameExtension(path, extension):
        path += extension

    return path


def _onErrorRaise(func, path, exc_info):
    """Error handler that raises the error.

    Args:
        func: Function that failed, passed to it.
        path: Path that failed.
        exc_info: Exception info tuple.
    """
    raise exc_info[1]


def _onErrorIgnore(func, path, exc_info):  # pylint: disable=unused-argument
    """Error handler that ignores the error.

    Args:
        func: Function that failed, passed to it.
        path: Path that failed.
        exc_info: Exception info tuple.
    """


def _needsLinkSafeRemoval():
    """Decide if the link safe directory removal must be used.

    Notes:
        Python2 on Windows does not detect symlinks and junctions at all,
        and until Python3.8, "shutil.rmtree" follows junctions there and
        deletes the contents of the directories they point to instead of
        only the junction, which loses unrelated files, e.g. of the Python
        installation.

    Returns:
        bool: True if 'removeDirectory' must use its own removal.
    """
    return isWin32Windows() and python_version < 0x380


def _removeDirectoryTree(path, on_error):
    """Remove a directory tree, never following links.

    Args:
        path: Directory to remove.
        on_error: Error handler, same calling convention as the "onerror"
            argument of 'shutil.rmtree'.
    """
    if isLink(path):
        # Never remove what a link points to, remove only the link itself.
        try:
            os.unlink(path)
        except OSError:
            # Directory links and junctions must use the directory API.
            try:
                os.rmdir(path)
            except OSError:
                on_error(os.rmdir, path, sys.exc_info())

        return

    try:
        entry_names = os.listdir(path)
    except OSError:
        on_error(os.listdir, path, sys.exc_info())
        entry_names = ()

    for entry_name in entry_names:
        entry_path = getNormalizedPathJoin(path, entry_name)

        if isLink(entry_path):
            try:
                os.unlink(entry_path)
            except OSError:
                # Directory links and junctions must use the directory API.
                try:
                    os.rmdir(entry_path)
                except OSError:
                    on_error(os.rmdir, entry_path, sys.exc_info())
        elif os.path.isdir(entry_path):
            # Recursion intentionally uses this function, not "shutil.rmtree".
            _removeDirectoryTree(path=entry_path, on_error=on_error)
        else:
            try:
                os.unlink(entry_path)
            except OSError:
                on_error(os.unlink, entry_path, sys.exc_info())

    try:
        os.rmdir(path)
    except OSError:
        on_error(os.rmdir, path, sys.exc_info())


def removeDirectory(path, logger, ignore_errors, extra_recommendation):
    """Remove a directory recursively.

    On Windows, it happens that operations fail, and succeed when retried,
    so added a retry and small delay, then another retry. Should make it
    much more stable during tests.

    All kinds of programs that scan files might cause this, but they do
    it hopefully only briefly.
    """

    with withFileLock("removing directory %s" % path):
        if isWin32Windows() and isLink(path):
            # On Windows, a link must not reach "shutil.rmtree", which would
            # either delete the contents of the linked to directory, or
            # refuse with an error, while removing the link is the safe and
            # presumably wanted thing to do.
            _removeDirectoryTree(
                path=path,
                on_error=_onErrorIgnore if ignore_errors else _onErrorRaise,
            )
        elif os.path.exists(path):

            @decoratorRetries(
                logger=logger,
                purpose="delete '%s'" % path,
                consequence="the path is not fully removed",
                extra_recommendation=extra_recommendation,
            )
            def _removeDirectory():
                def onError(func, path, exc_info):
                    # Record what happened what happened, pylint: disable=unused-argument
                    last_error.append((func, path))

                previous_error = []

                # Try deleting while ignoring errors first.
                while True:
                    last_error = []
                    if _needsLinkSafeRemoval():
                        _removeDirectoryTree(path=path, on_error=onError)
                    else:
                        shutil.rmtree(path, ignore_errors=False, onerror=onError)

                    # onError as a side effect, modifies last_error
                    if previous_error == last_error:
                        break

                    previous_error = list(last_error)
                    time.sleep(0.2)

                # If it still exists, try one more time, this time not ignoring errors.
                if os.path.exists(path):
                    if _needsLinkSafeRemoval():
                        _removeDirectoryTree(
                            path=path,
                            on_error=_onErrorIgnore if ignore_errors else _onErrorRaise,
                        )
                    else:
                        try:
                            shutil.rmtree(path, ignore_errors=ignore_errors)
                        except OSError:
                            if not ignore_errors:
                                raise

            _removeDirectory()


def resetDirectory(path, logger, ignore_errors, extra_recommendation):
    """Reset a directory, removing it if it exists and recreating it empty.

    Args:
        path: Path to reset.
        logger: Logger for output.
        ignore_errors: Whether to ignore errors during removal.
        extra_recommendation: Recommendation message for errors.
    """
    removeDirectory(
        path=path,
        logger=logger,
        ignore_errors=ignore_errors,
        extra_recommendation=extra_recommendation,
    )
    makePath(path)


@contextmanager
def withTemporaryFile(prefix="", suffix="", mode="w", delete=True, temp_path=None):
    """Provide a temporary file opened and potentially deleted.

    Args:
        prefix: Filename prefix.
        suffix: Filename suffix.
        mode: Open mode.
        delete: Whether to delete the file on exit.
        temp_path: Directory for temporary file.

    Yields:
        file: The temporary file object.
    """
    with tempfile.NamedTemporaryFile(
        prefix=prefix, suffix=suffix, mode=mode, delete=delete, dir=temp_path
    ) as temp_file:
        yield temp_file


@contextmanager
def withTemporaryFilename(prefix="", suffix="", temp_path=None):
    """Provide a temporary filename.

    Args:
        prefix: Filename prefix.
        suffix: Filename suffix.
        temp_path: Directory for temporary file.

    Yields:
        str: The temporary filename.
    """
    with tempfile.NamedTemporaryFile(
        prefix=prefix,
        suffix=suffix,
        mode="wb",
        delete=False,
        dir=temp_path,
    ) as temp_file:
        filename = getNormalizedPath(temp_file.name)
        temp_file.close()
        deleteFile(filename, must_exist=True)

        try:
            yield filename
        finally:
            deleteFile(filename, must_exist=False)


def getFileContentByLine(filename, mode="r", encoding=None, errors=None):
    """Get the contents of a file as lines.

    Args:
        filename: str with the file to be read
        mode: "r" for str, "rb" for bytes result
        encoding: optional encoding to used when reading the file, e.g. "utf8"
        errors: optional error handler decoding the content, as defined in `codecs`

    Returns:
        list: List of lines.
    """
    # We read the whole, to keep lock times minimal. We only deal with small
    # files like this normally.
    return getFileContents(
        filename, mode, encoding=encoding, errors=errors
    ).splitlines()


def getFileContents(filename, mode="r", encoding=None, errors=None):
    """Get the contents of a file.

    Args:
        filename: str with the file to be read
        mode: "r" for str, "rb" for bytes result
        encoding: optional encoding to used when reading the file, e.g. "utf8"
        errors: optional error handler decoding the content, as defined in `codecs`

    Returns:
        str or bytes - depending on mode.

    """

    with withFileLock("reading file %s" % filename):
        with openTextFile(filename, mode, encoding=encoding, errors=errors) as f:
            return f.read()


def stripFileContentsBOM(contents):
    """Strip UTF-8 BOM from byte contents.

    Args:
        contents: Byte contents to normalize.

    Returns:
        tuple: Stripped contents, indicator if BOM was removed.
    """

    if contents.startswith(codecs.BOM_UTF8):
        return contents[len(codecs.BOM_UTF8) :], True

    return contents, False


def addFileContentsBOM(contents):
    """Add UTF-8 BOM to byte contents.

    Args:
        contents: Byte contents to normalize.

    Returns:
        bytes: Contents with BOM prefix.
    """

    contents, _bom = stripFileContentsBOM(contents)

    return codecs.BOM_UTF8 + contents


def getFileFirstLine(filename, mode="r", encoding=None):
    """Get the first line of a file.

    Args:
        filename: str with the file to be read
        mode: "r" for str, "rb" for bytes result
        encoding: optional encoding to use when reading the file, e.g. "utf8"

    Returns:
        str or bytes - depending on mode.
    """

    with withFileLock("reading file %s" % filename):
        with openTextFile(filename, mode, encoding=encoding) as f:
            return f.readline()


def openTextFile(filename, mode, encoding=None, errors=None):
    """Open a text file with proper handling.

    Args:
        filename: Path to file.
        mode: Open mode.
        encoding: Encoding to use.
        errors: Error handling.

    Returns:
        file: Opened file object.
    """
    # Do not attempt to create files with what we consider
    # illegal filenames.
    if "w" in mode:
        isLegalPath(filename).raiseExceptionUnlessPositive(
            exception_class=NuitkaFilenameError,
            template="Cannot create file '%(filename)s', %(reason)s.",
            template_args={"filename": filename},
        )

    # Doesn't exist anymore for Python3.7 or later.
    if python_version >= 0x370:
        mode = mode.replace("U", "")

    if str is bytes:
        return codecs.open(filename, mode, encoding=encoding, errors=errors)
    else:
        return io.open(filename, mode, encoding=encoding, errors=errors)


def putTextFileContents(filename, contents, encoding=None):
    """Write a text file from given contents.

    Args:
        filename: str with the file to be created
        contents: str or iterable of strings with what should be written into the file
        encoding: optional encoding to used when writing the file

    Returns:
        None
    """

    def _writeContents(output_file):
        if isinstance(contents, basestring):
            print(contents, file=output_file, end="")
        else:
            for line in contents:
                print(line, file=output_file)

    with withFileLock("writing file %s" % filename):
        with openTextFile(filename, "w", encoding=encoding) as output_file:
            _writeContents(output_file)


def putBinaryFileContents(filename, contents):
    """Write a binary file from given contents.

    Args:
        filename: str with the file to be created
        contents: bytes that should be written into the file

    Returns:
        None
    """

    with withFileLock("writing file %s" % filename):
        with openTextFile(filename, "wb") as output_file:
            output_file.write(contents)


def changeTextFileContents(filename, contents, encoding=None, compare_only=False):
    """Write a text file from given contents.

    Args:
        filename: str with the file to be created or updated
        contents: str
        encoding: optional encoding to used when writing the file

    Returns:
        change indication for existing file if any
    """

    if (
        not os.path.isfile(filename)
        or getFileContents(filename, encoding=encoding) != contents
    ):
        if not compare_only:
            putTextFileContents(filename, contents, encoding=encoding)

        return True
    else:
        return False


@contextmanager
def withPreserveFileMode(filenames):
    """Context manager to preserve file modes.

    Args:
        filenames: Single filename or list of filenames.
    """
    if isinstance(filenames, basestring):
        filenames = [filenames]

    old_modes = {}
    for filename in filenames:
        if os.path.exists(filename):
            old_modes[filename] = os.stat(filename).st_mode

    try:
        yield
    finally:
        for filename in filenames:
            if filename in old_modes and os.path.exists(filename):
                os.chmod(filename, old_modes[filename])


@contextmanager
def withMadeWritableFileMode(filenames):
    """Context manager to make files writable temporarily.

    Args:
        filenames: Single filename or list of filenames.
    """
    if isinstance(filenames, basestring):
        filenames = [filenames]

    with withPreserveFileMode(filenames):
        for filename in filenames:
            old_stat = os.stat(filename)
            mode = old_stat.st_mode
            if not mode & stat.S_IWUSR:
                os.chmod(filename, mode | stat.S_IWUSR)

        yield


def removeFileExecutablePermission(filename):
    """Remove executable permission from a file.

    Args:
        filename: Path to file.
    """
    old_stat = os.stat(filename)

    mode = old_stat.st_mode
    mode &= ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    if mode != old_stat.st_mode:
        os.chmod(filename, mode)


def addFileExecutablePermission(filename):
    """Add executable permission to a file.

    Args:
        filename: Path to file.
    """
    old_stat = os.stat(filename)

    mode = old_stat.st_mode
    mode |= stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH

    if mode != old_stat.st_mode:
        os.chmod(filename, mode)


def renameDirectory(source_path, dest_path):
    """Rename a directory.

    Args:
        source_path: Source path.
        dest_path: Destination path.
    """
    os.rename(source_path, dest_path)


def renameFile(source_filename, dest_filename):
    """Rename a file, with failover to copy+delete on Windows.

    Args:
        source_filename: Source path.
        dest_filename: Destination path.
    """
    # There is no way to safely update a file on Windows, but lets
    # try on Linux at least.
    old_stat = os.stat(source_filename)

    try:
        os.rename(source_filename, dest_filename)
    except OSError:
        copyFile(source_filename, dest_filename)
        os.unlink(source_filename)

    os.chmod(dest_filename, old_stat.st_mode)


def copyTree(source_path, dest_path):
    """Copy whole directory tree, preserving attributes.

    Args:
        source_path: where to copy from
        dest_path: where to copy to, may already exist

    Notes:
        This must be used over 'shutil.copytree' which has troubles
        with existing directories on some Python versions.
    """
    if python_version >= 0x380:
        # Python 3.8+ has dirs_exist_ok
        return shutil.copytree(source_path, dest_path, dirs_exist_ok=True)
    else:

        from distutils.dir_util import (  # Older Python only, pylint: disable=I0021,import-error
            copy_tree,
        )

        return copy_tree(source_path, dest_path)


def resolveSymlink(path):
    """Resolve a symlink, to a relative path.

    Args:
        path: Path to symlink.

    Returns:
        str: Relative path to link target.
    """
    link_source_abs = os.path.abspath(path)
    link_target_abs = os.path.abspath(
        getNormalizedPathJoin(os.path.dirname(path), os.readlink(path))
    )
    link_target_rel = relpath(link_target_abs, os.path.dirname(link_source_abs))

    return link_target_rel


def copyFileWithPermissions(source_path, dest_path, target_dir):
    """Improved version of 'shutil.copy2' for putting things to dist folder.

    File systems might not allow to transfer extended attributes, which we then
    ignore and only copy permissions.

    Args:
        source_path: Source file.
        dest_path: Destination file.
        target_dir: Target directory (to check for symlink containment and
            target presence).
    """

    if os.path.islink(source_path) and not isWin32Windows():
        link_target_rel = resolveSymlink(source_path)

        resolved_target_path = getNormalizedPathJoin(
            os.path.dirname(dest_path), link_target_rel
        )

        # Only preserve the symlink, if its target is present in the target
        # directory, otherwise it would be dangling in the result.
        if isFilenameBelowPath(
            path=target_dir, filename=resolved_target_path
        ) and os.path.exists(resolved_target_path):
            os.symlink(link_target_rel, dest_path)
            return

    try:
        shutil.copy2(
            source_path,
            dest_path,
        )
    except PermissionError as e:
        if e.errno != errno.EACCES:
            raise

        source_mode = os.stat(source_path).st_mode
        shutil.copy(source_path, dest_path)
        os.chmod(dest_path, source_mode)


def copyFile(source_path, dest_path):
    """Improved version of 'shutil.copy'.

    This handles errors with a chance to correct them, e.g. on Windows, files
    might be locked by running program or virus checkers.

    Args:
        source_path: Source file.
        dest_path: Destination file.
    """

    while 1:
        try:
            shutil.copyfile(source_path, dest_path)
        except PermissionError as e:
            if e.errno != errno.EACCES:
                raise

            general.warning("Problem copying file %s:" % e)

            if (
                queryUser(
                    "Retry?",
                    choices=("yes", "no"),
                    default="yes",
                    default_non_interactive="no",
                )
                == "yes"
            ):
                continue

            raise

        break


def appendFileToFile(source_path, dest_path):
    """Append a file to another file.

    Args:
        source_path: Source file to append.
        dest_path: Destination file to append to.
    """

    with openTextFile(source_path, "rb") as source_file:
        with openTextFile(dest_path, "ab") as dest_file:
            shutil.copyfileobj(source_file, dest_file)


def getWindowsDrive(path):
    """Windows drive for a given path.

    Args:
        path: Path to check.

    Returns:
        str: Drive letter with colon, normalized.

    Notes:
        The 'ntpath' module is used, because POSIX Python variants like MSYS2
        do not split or normalize drive letters properly.
    """

    drive, _ = ntpath.splitdrive(ntpath.abspath(path))
    return ntpath.normcase(drive)


def _isPathBelow(path, filename):
    path = _normalizePathCase(path)
    filename = _normalizePathCase(filename)

    return os.path.relpath(filename, path).split(os.path.sep, 1)[0] != ".."


def isFilenameBelowPath(path, filename, consider_short=True):
    """Is a filename inside of a given directory path.

    Args:
        path: Location to be below (can be tuple/list of paths).
        filename: Candidate being checked.
        consider_short: Whether to consider short paths on Windows.

    Returns:
        bool: True if filename is below path.
    """
    if type(path) in (tuple, list):
        for p in path:
            if isFilenameBelowPath(
                path=p, filename=filename, consider_short=consider_short
            ):
                return True

        return False

    path = os.path.abspath(path)
    filename = os.path.abspath(filename)

    if isWin32Windows():
        # Resolve junctions before comparing drive letters. A junction from
        # C:\Users\... to D:\... would otherwise look like two drives and
        # skip the consider_short fallback. Use getFilenameRealPath on both
        # sides so mapped-drive paths stay mapped; getDirectoryRealPath
        # would turn them into UNC and fail the same drive check.
        path = getFilenameRealPath(path)
        filename = getFilenameRealPath(filename)

        if getWindowsDrive(path) != getWindowsDrive(filename):
            return False

    result = _isPathBelow(path, filename)

    if (
        not result
        and consider_short
        and os.path.exists(filename)
        and os.path.exists(path)
    ):
        filename = getExternalUsePath(filename)
        path = getExternalUsePath(path)

        if isWin32Windows() and getWindowsDrive(path) != getWindowsDrive(filename):
            return False

        result = _isPathBelow(path, filename)

    return result


def isFilenameSameAsOrBelowPath(path, filename):
    """Is a filename inside of a given directory path or the same path as that directory."""
    if type(path) in (tuple, list):
        return any(isFilenameSameAsOrBelowPath(path=p, filename=filename) for p in path)

    return isFilenameBelowPath(path, filename) or areSamePaths(path, filename)


def getWindowsShortPathName(filename):
    """Gets the short path name of a given long path.

    Args:
        filename - long Windows filename
    Returns:
        Path that is a short filename pointing at the same file.
    Notes:
        Originally from http://stackoverflow.com/a/23598461/200291
    """
    import ctypes.wintypes

    GetShortPathNameW = ctypes.windll.kernel32.GetShortPathNameW
    GetShortPathNameW.argtypes = (
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.LPWSTR,
        ctypes.wintypes.DWORD,
    )
    GetShortPathNameW.restype = ctypes.wintypes.DWORD

    output_buf_size = 0
    while True:
        output_buf = ctypes.create_unicode_buffer(output_buf_size)
        needed = GetShortPathNameW(
            os.path.abspath(filename), output_buf, output_buf_size
        )

        if needed == 0:
            # Windows only code, pylint: disable=I0021,undefined-variable

            # Permission denied.
            if ctypes.GetLastError() == 5:
                return filename

            raiseWindowsError("getWindowsShortPathName for %s" % filename)
        if output_buf_size >= needed:
            # Short paths should be ASCII. Don't return unicode without a need,
            # as e.g. Scons hates that in environment variables.
            if str is bytes:
                return output_buf.value.encode("utf8")
            else:
                return output_buf.value
        else:
            output_buf_size = needed


def getWindowsLongPathName(filename):
    """Gets the long path name of a given short path.

    Args:
        filename - short Windows filename
    Returns:
        Path that is a long filename pointing at the same file.
    """
    import ctypes.wintypes

    GetLongPathNameW = ctypes.windll.kernel32.GetLongPathNameW
    GetLongPathNameW.argtypes = (
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.LPWSTR,
        ctypes.wintypes.DWORD,
    )
    GetLongPathNameW.restype = ctypes.wintypes.DWORD

    output_buf_size = 0
    while True:
        output_buf = ctypes.create_unicode_buffer(output_buf_size)
        needed = GetLongPathNameW(
            getNormalizedAbsolutePath(filename), output_buf, output_buf_size
        )

        if needed == 0:
            # Windows only code, pylint: disable=I0021,undefined-variable

            # Permission denied.
            if ctypes.GetLastError() == 5:
                return filename

            raiseWindowsError("getWindowsLongPathName for '%s'" % filename)
        if output_buf_size >= needed:
            return output_buf.value
        else:
            output_buf_size = needed


_external_use_path_cache = {}


def getExternalUsePath(filename, only_dirname=False):
    """Gets the externally usable absolute path for a given relative path.

    Args:
        filename - filename, potentially relative
    Returns:
        Path that is a absolute and (on Windows) short filename pointing at the same file.
    Notes:
        This is only 'os.path.abspath' except on Windows, where is converts
        to a short path too.
    """

    filename = os.path.abspath(filename)
    key = filename, only_dirname

    if key not in _external_use_path_cache:
        if os.name == "nt":
            filename = getFilenameRealPath(filename)

            if only_dirname:
                dirname = getWindowsShortPathName(os.path.dirname(filename))
                assert os.path.exists(dirname)
                filename = getNormalizedPathJoin(dirname, os.path.basename(filename))
            else:
                filename = getWindowsShortPathName(filename)

            # Cache result
            _external_use_path_cache[key] = filename

            # Looking the resolved path up again should give same result immediately.
            key = filename, only_dirname
            _external_use_path_cache[key] = filename
        else:
            _external_use_path_cache[key] = filename

    return _external_use_path_cache[key]


_report_path_cache = {}


def getReportSourceReference(source_ref):
    """Convert a source ref into a path suitable for user output.

    Args:
        source_ref: Source reference object.

    Returns:
        str: String representation for reporting.
    """
    return "%s:%s" % (
        getReportPath(source_ref.getFilename()),
        source_ref.getLineNumber(),
    )


def getReportPath(filename, prefixes=()):
    """Convert filename into a path suitable for reporting, avoiding home directory paths.

    Args:
        filename: Path to convert.
        prefixes: Optional prefixes to relativize against.

    Returns:
        str: Path suitable for reporting.
    """
    key = filename, tuple(prefixes)

    if key not in _report_path_cache:
        _report_path_cache[key] = _getReportPath(filename, prefixes)

    return _report_path_cache[key]


def isNonLocalPath(path):
    """Tell if a path is potentially outside of current directory.

    This is not reliable and mainly for reporting purposes to identify paths
    work looking to abbreviate.

    Args:
        path: Path to check.

    Returns:
        bool: True if path is likely non-local.
    """
    return path.startswith("..") or os.path.isabs(path)


def _getReportRelativePath(filename, start):
    """Get relative path of a filename below a start path for reporting.

    Args:
        filename: File path to be made relative.
        start: Directory path to make it relative to.

    Returns:
        str: Relative path, on Windows with junctions resolved.
    """

    if isWin32Windows():
        # The check for being below the start path resolves junctions, so
        # the relative path must be made from the resolved paths too, or else
        # it would escape the prefix.
        return relpath(
            path=getFilenameRealPath(filename),
            start=getFilenameRealPath(os.path.abspath(start)),
        )

    return relpath(path=filename, start=start)


def _getReportLongPathRelativePath(filename, start):
    """Get relative path of a filename below a start path for reporting.

    Args:
        filename: File path to be made relative.
        start: Directory path to make it relative to.

    Returns:
        str: Relative path, on Windows with short file names expanded.
    """

    return relpath(
        path=getWindowsLongPathName(filename),
        start=getWindowsLongPathName(os.path.abspath(start)),
    )


def _getReportPath(filename, prefixes):
    if os.path.isabs(os.path.expanduser(filename)):
        prefixes = list(prefixes)
        prefixes.append(
            ("~", os.path.expanduser("~")),
        )

        abs_filename = os.path.abspath(os.path.expanduser(filename))

        for prefix_name, prefix_path in prefixes:
            if isFilenameBelowPath(
                path=prefix_path, filename=abs_filename, consider_short=False
            ):
                return getNormalizedPathJoin(
                    prefix_name,
                    _getReportRelativePath(abs_filename, prefix_path),
                )

            if isFilenameBelowPath(
                path=prefix_path, filename=abs_filename, consider_short=True
            ):
                # The check above needed Windows short file names to match.
                # This is also needed for Python before 3.8, where short file
                # names and junctions are not resolved by 'os.path.realpath'.
                return getNormalizedPathJoin(
                    prefix_name,
                    _getReportLongPathRelativePath(abs_filename, prefix_path),
                )

    if isWin32Windows():
        try:
            old_filename = filename

            filename = getWindowsLongPathName(filename)
        except FileNotFoundError:
            dirname = os.path.dirname(filename)

            if dirname:
                try:
                    dirname = getWindowsLongPathName(dirname)
                except FileNotFoundError:
                    pass
                else:
                    filename = getNormalizedPathJoin(
                        dirname, os.path.basename(filename)
                    )
        else:
            if old_filename != filename:
                return _getReportPath(filename, prefixes)

    return filename


def getLinkTarget(filename):
    """Return the path a link is pointing too, if any.

    Args:
        filename - check this path, need not be a filename

    Returns:
        (bool, link_target) - first value indicates if it is a link, second the link target

    Notes:
        This follows symlinks to the very end.
    """
    is_link = False
    while os.path.exists(filename) and os.path.islink(filename):
        link_target = os.readlink(filename)

        filename = getNormalizedPathJoin(os.path.dirname(filename), link_target)
        is_link = True

    return is_link, filename


def _replaceFileAtomicWindows(source_path, dest_path):
    import ctypes.wintypes

    MoveFileEx = ctypes.windll.kernel32.MoveFileExW
    MoveFileEx.argtypes = (
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.DWORD,
    )
    MoveFileEx.restype = ctypes.wintypes.BOOL

    MOVEFILE_REPLACE_EXISTING = 0x1
    MOVEFILE_WRITE_THROUGH = 0x8

    if hasattr(os, "fspath"):
        source_path = os.fspath(source_path)
        dest_path = os.fspath(dest_path)

    if hasattr(os, "fsdecode"):
        source_path = os.fsdecode(source_path)
        dest_path = os.fsdecode(dest_path)
    else:
        if not isinstance(source_path, unicode):
            source_path = source_path.decode(sys.getfilesystemencoding() or "utf8")
        if not isinstance(dest_path, unicode):
            dest_path = dest_path.decode(sys.getfilesystemencoding() or "utf8")

    if not MoveFileEx(
        source_path,
        dest_path,
        MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH,
    ):
        raiseWindowsError("Failed to replace file atomically")


def _replaceFileAtomicPosix(source_path, dest_path):
    if python_version >= 0x300:
        os.replace(source_path, dest_path)
    else:
        os.rename(source_path, dest_path)

    directory_fd = os.open(getNormalizedPath(os.path.dirname(dest_path)), os.O_RDONLY)
    try:
        # On macOS, 'os.fsync' does not flush the drive cache, but
        # 'F_FULLFSYNC' does.
        if fcntl is not None and hasattr(fcntl, "F_FULLFSYNC"):
            fcntl.fcntl(directory_fd, fcntl.F_FULLFSYNC)
        else:
            os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def replaceFileAtomic(source_path, dest_path):
    """
    Move ``src`` to ``dst``. If ``dst`` exists, it will be silently
    overwritten.

    Both paths must reside on the same filesystem for the operation to be
    atomic.
    """

    if isWin32Windows():
        _replaceFileAtomicWindows(source_path=source_path, dest_path=dest_path)
    else:
        _replaceFileAtomicPosix(source_path=source_path, dest_path=dest_path)


@contextmanager
def withAtomicWrite(path):
    """Open a temporary file, flushing it atomically to 'path' on success.

    Args:
        path: Destination filename, overwritten if it exists.

    Yields:
        file: Temporary text file to write to.
    """

    file_descriptor, temp_path = tempfile.mkstemp(
        dir=getNormalizedPath(os.path.dirname(path))
    )
    os.close(file_descriptor)
    try:
        with io.open(temp_path, "w", encoding="utf8") as output_file:
            yield output_file
            output_file.flush()
            os.fsync(output_file.fileno())
        replaceFileAtomic(source_path=temp_path, dest_path=path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def resolveShellPatternToFilenames(pattern):
    """Resolve shell pattern to filenames.

    Args:
        pattern - str

    Returns:
        list - filenames that matched.
    """

    if "**" in pattern:
        if python_version >= 0x350:
            result = glob.glob(pattern, recursive=True)
        else:
            glob2 = importFromInlineCopy("glob2", must_exist=False)

            if glob2 is None:
                options_logger.sysexit(
                    "Using pattern with '**' is not supported before Python 3.5 unless glob2 is installed."
                )

            result = glob2.glob(pattern)
    else:
        result = glob.glob(pattern)

    result = [os.path.normpath(filename) for filename in result]
    result.sort()
    return result


def resolveShellPatternsToFilenames(patterns):
    """Resolve shell patterns to filenames.

    Args:
        patterns: Iterable of shell patterns.

    Returns:
        list: Filenames that matched.
    """

    return [
        filename
        for pattern in patterns
        for filename in resolveShellPatternToFilenames(pattern)
    ]


@contextmanager
def withDirectoryChange(path, allow_none=False):
    """Change current directory temporarily in a context.

    Args:
        path: Director to be currently in.
        allow_none: If None is passed, do nothing associated with this.
    """

    # spell-checker: ignore chdir

    if path is not None or not allow_none:
        old_cwd = os.getcwd()
        os.chdir(path)

    try:
        yield
    finally:
        if path is not None or not allow_none:
            os.chdir(old_cwd)


def containsPathElements(path, elements):
    """Test if a path contains any unwanted elements.

    Args:
        path: directory path to check
        elements: iterable of elements that must not be in the path

    Returns:
        bool - True if any of elements is part of the path name
    """

    elements = tuple(os.path.normcase(element) for element in elements)
    path = os.path.normpath(path)

    parts = os.path.normpath(path).split(os.path.sep)

    return any(element in parts for element in elements)


def syncFileOutput(file_handle):
    """Synchronize a file contents to disk

    On this, this not only flushes, but calls "syncfs" to make sure things work
    properly.

    # spell-checker: ignore syncfs
    """

    file_handle.flush()

    if isLinux():
        import ctypes

        try:
            libc = ctypes.CDLL("libc.so.6")
        except OSError:
            # We cannot do it easily for this Linux apparently.
            return

        try:
            libc.syncfs(file_handle.fileno())
        except AttributeError:
            # Too old to have "syncfs" available.
            return


def isFilesystemEncodable(filename):
    """Decide if a filename is safe for use as a file system path with tools."""
    if os.name == "nt" and type(filename) is unicode:
        value = (
            unicodedata.normalize("NFKD", filename)
            .encode("ascii", "ignore")
            .decode("ascii")
        )

        return value == filename
    else:
        return True


def makeFilesystemEncodable(filename):
    """Make a filename safe for filesystem usage.

    Args:
        filename: Path to make safe.

    Returns:
        str: Safe filename (short path on Windows if necessary).
    """
    if not os.path.isabs(filename):
        filename = os.path.abspath(filename)

    if not isFilesystemEncodable(filename):
        filename = getExternalUsePath(filename)

    return filename


def openPickleFile(filename, mode, protocol=-1):
    """Open a pickle file with proper handling.

    Args:
        filename: Path to pickle file.
        mode: Open mode.
        protocol: Pickle protocol version.

    Returns:
        tuple: (file_handle, pickler)
    """
    file_handle = openTextFile(filename, mode)

    if python_version < 0x300:
        return file_handle, pickle.Pickler(file_handle, protocol)
    else:
        return file_handle, pickle._Pickler(  # pylint: disable=protected-access
            file_handle, protocol
        )


def isLegalPath(path):
    """Check if a path is legal on the current platform.

    Args:
        path: Path to check.

    Returns:
        PathValidityDecision: Decision with 'decision' and 'reason'.
    """
    illegal_suffixes = "/\\"
    illegal_chars = "\0"

    if path == "":
        return PathValidityDecision.decideNo("is empty")

    if isWin32Windows():
        illegal_chars += r'*"/<>:|?'

        illegal_chars += "".join(chr(x) for x in range(1, 32))
        illegal_suffixes += " ."

    if isMacOS():
        illegal_chars += ":"

    for pos, c in enumerate(path):
        if c == ":" and pos == 1 and isWin32Windows():
            continue

        if c in illegal_chars:
            return PathValidityDecision.decideNo("contains illegal character %r" % c)

    for illegal_suffix in illegal_suffixes:
        if path.endswith(illegal_suffix):
            return PathValidityDecision.decideNo(
                "contains illegal suffix %r" % illegal_suffix
            )

        for part in path.split(os.path.sep):
            if part in (".", ".."):
                continue

            if part.endswith(illegal_suffix):
                return PathValidityDecision.decideNo(
                    "contains illegal suffix %r in path part %r"
                    % (illegal_suffix, part)
                )

            part_length = len(part)
            if part_length > 255:
                return PathValidityDecision.decideNo(
                    "contains too long (%d) name part %r" % (part_length, part)
                )

    return PathValidityDecision.decideYes()


def isValidPath(path):
    """Check if a path is usable without being relative to an unknown drive.

    This is a syntactic check and does not test for the path existing.

    Notes:
        On Windows, 'C:', '\\', '\\foo', '/', and '/foo' are not usable,
        while 'C:\\' and '\\\\server\\share' are complete. On POSIX, '/'
        is complete, and '.' and '..' are valid relative directories.

    Args:
        path: Path to check.

    Returns:
        PathValidityDecision: Decision with 'decision' and 'reason'.
    """
    # Each rejected path shape needs its own reason, pylint: disable=too-many-return-statements
    if not path:
        return PathValidityDecision.decideNo("is empty")

    path = getNormalizedPath(path)

    if isWin32Windows():
        drive, tail = os.path.splitdrive(path)

        is_unc_path = path.startswith("\\\\")

        if drive and not tail and not is_unc_path:
            return PathValidityDecision.decideNo("is a drive without a path")

        if drive and not os.path.isabs(path):
            return PathValidityDecision.decideNo("is relative to a drive")

        if len(drive) == 2 and not drive[0].isalpha():
            return PathValidityDecision.decideNo("has an invalid drive letter")

        if not drive and path.startswith("\\") and not is_unc_path:
            return PathValidityDecision.decideNo("is a root without a drive")

    check_path = path.rstrip(os.path.sep)

    if not check_path:
        if isWin32Windows():
            return PathValidityDecision.decideNo("is a root without a path")

        return PathValidityDecision.decideYes()

    path_parts = check_path.split(os.path.sep)

    if all(part in (".", "..") for part in path_parts):
        return PathValidityDecision.decideYes()

    return isLegalPath(check_path)


def getParentDirectories(path):
    """Get all parent directories of a path in descending order.

    Args:
        path: Path to start from.

    Yields:
        str: Parent directory paths.
    """

    while 1:
        old_path = path
        path = os.path.dirname(path)

        if not path or path == old_path:
            return

        yield path


def getNormalizedPath(path):
    """Return normalized path that is also a native path, i.e. only legal characters.

    Needed, because MSYS2 likes to keep "/" in normalized paths.
    """
    path = os.path.normpath(path)
    if isWin32Windows():
        path = path.replace("/", "\\")

    return path


def _expandUserPath(path):
    """Expand a leading home directory shortcut.

    Notes:
        On Windows, 'ntpath.expanduser' treats any leading '~name' as
        '~user' and guesses a sibling of the current home directory,
        which would turn a filename like '~1.txt' into a path below the
        home parent, and Python 2 prefers the 'HOME' variable, which
        MSYS2 and Git Bash set to a POSIX path. Therefore only the '~'
        home shorthand is expanded on Windows using 'USERPROFILE',
        while POSIX also supports '~user'.
    """
    if isWin32Windows() and path.startswith("~"):
        if len(path) > 1 and path[1] not in "/\\":
            return path

        user_home = os.getenv("USERPROFILE")

        if user_home is None:
            home_path = os.getenv("HOMEPATH")

            if home_path is None:
                return path

            user_home = os.path.join(os.getenv("HOMEDRIVE", ""), home_path)

        return user_home + path[1:]

    return os.path.expanduser(path)


def getUserInputNormalizedPath(path):
    """Return a normalized path for a path from user or environment input."""
    if path == "":
        return path

    return getNormalizedPath(_expandUserPath(path))


def getNormalizedAbsolutePath(path):
    """Return an absolute normalized path for an internal path."""
    return getNormalizedPath(os.path.abspath(path))


def getUserInputNormalizedAbsolutePath(path):
    """Return an absolute normalized path for a path from user or environment input."""
    if path == "":
        return path

    return getNormalizedAbsolutePath(_expandUserPath(path))


def getNormalizedPathJoin(*paths):
    """Return join of path elements as a normalized path that is also a native path,
       i.e. only legal characters.

    Needed, because MSYS2 likes to keep "/" in normalized paths.
    """
    return getNormalizedPath(os.path.join(*paths))


def getNormalizedPathSep():
    """Return the normalized native path separator.

    Needed, because on MSYS2 'os.path.sep' is '/' rather than the native '\\'.
    """
    return getNormalizedPath(os.path.sep)


def getPathWithForwardSlashes(path):
    """Convert the path separators to forward slashes.

    Args:
        path: Path as a string.

    Returns:
        str: Path with forward slashes.
    """
    if os.path.sep != "/":
        path = path.replace(os.path.sep, "/")

    return path


def doesFileStartWithBytes(filename, search):
    """Check if a file starts with a specific byte sequence.

    Args:
        filename: Path to the file.
        search: Bytes to check for at the start, or a tuple of byte sequences.

    Returns:
        bool: True if the file starts with the byte sequence or any of the
        sequences in the tuple.
    """
    if type(search) is tuple:
        search_sequences = search
    else:
        search_sequences = (search,)

    with open(filename, "rb") as f:
        file_start = f.read(
            max(len(search_sequence) for search_sequence in search_sequences)
        )

    return any(
        file_start.startswith(search_sequence) for search_sequence in search_sequences
    )


def doesFileContainBytes(filename, search):
    """Check if a file contains a specific byte sequence.

    Args:
        filename: Path to the file.
        search: Bytes to search for.

    Returns:
        bool: True if the byte sequence was found.
    """
    try:
        with open(filename, "rb") as f:
            chunk = f.read(65536)
            while chunk:
                if search in chunk:
                    return True
                chunk = f.read(65536)
    except OSError:
        pass

    return False


def getFileContentsHash(filename, as_string=True, line_filter=None):
    """Get the hash of a file's content.

    Args:
        filename: Path to file.
        as_string: Return as string (hex digest) or bytes (digest).
        line_filter: Optional filter function for lines.

    Returns:
        str or bytes: Hash result.
    """
    result = Hash()
    result.updateFromFile(filename=filename, line_filter=line_filter)

    if as_string:
        return result.asHexDigest()
    else:
        return result.asDigest()


def encodeToFilesystemEncoding(path):
    """Encode a path to filesystem encoding.

    Args:
        path: Path to encode.

    Returns:
        Encoded path (bytes on Python 2, str on Python 3).

    Raises:
        UnicodeEncodeError: If the path cannot be encoded in the filesystem encoding.
    """
    if str is bytes and type(path) is unicode:
        # spell-checker: ignore getfilesystemencoding
        return path.encode(sys.getfilesystemencoding() or "utf8")

    return path


def getFilesystemEncodedSize(value):
    if str is bytes:
        return len(encodeToFilesystemEncoding(value))
    else:
        return len(os.fsencode(value))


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
