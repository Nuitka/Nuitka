#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Utilities for private pip space to download packages into."""

import os
import re
import subprocess
import sys

from nuitka.__past__ import total_ordering
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.PythonPrefixes import getSystemPrefixExecutable
from nuitka.PythonVersions import (
    getSitePackageCandidateNames,
    python_version,
    python_version_str,
)
from nuitka.Tracing import isTerminalStream

from .Download import (
    DOWNLOAD_MODE_ASK,
    DOWNLOAD_MODE_YES,
    getDownloadCacheDir,
    getDownloadMode,
    shouldDownload,
)
from .Execution import (
    NuitkaCalledProcessError,
    check_output,
    getEnvironmentWithPathAdded,
    getExecutablePath,
    getNullOutput,
)
from .FileOperations import (
    deleteFile,
    getFileContentByLine,
    getFilenameNextTo,
    getNormalizedPathJoin,
    putBinaryFileContents,
    removeDirectory,
    withTemporaryFilename,
)
from .Hashing import HashCRC32
from .Importing import withTemporarySysPathExtension
from .Utils import getArchitecture, getOS, isWin32Windows


def _getCandidateBinPaths(site_packages):
    """Get the candidate binary paths for the private pip space."""
    download_folder = getPrivatePipBaseFolder()

    candidate_bin_paths = [
        os.path.join(download_folder, "bin"),
        os.path.join(download_folder, "usr", "bin"),
        os.path.join(download_folder, "usr", "local", "bin"),
    ]

    if isWin32Windows():
        candidate_bin_paths.insert(0, os.path.join(download_folder, "Scripts"))

    if site_packages is None:
        site_packages_folders = _getPrivatePipSitePackagesDirs()
    else:
        site_packages_folders = (site_packages,)

    preferred_bin_paths = []

    for site_packages_folder in site_packages_folders:
        if isWin32Windows():
            preferred_bin_paths.append(
                os.path.join(
                    os.path.dirname(os.path.dirname(site_packages_folder)), "Scripts"
                )
            )
        else:
            preferred_bin_paths.append(
                os.path.join(
                    os.path.dirname(
                        os.path.dirname(os.path.dirname(site_packages_folder))
                    ),
                    "bin",
                )
            )

    return preferred_bin_paths + candidate_bin_paths


def _normalizePrivatePipPackageName(package_name):
    """Normalize a package name to the dist-info naming convention."""
    return re.sub(r"[-_.]+", "_", package_name)


def _clearPrivatePipBinaryCheckCache(binary_path):
    """Invalidate cached checks for a private pip binary path."""
    _check_required_version_cache.pop((binary_path, "--version"), None)
    _check_mdformat_usability_cache.pop(binary_path, None)


def _removePrivatePipInstalledPath(logger, path):
    """Remove a private pip installation path if it exists."""
    if not os.path.lexists(path):
        return False

    if os.path.isdir(path) and not os.path.islink(path):
        removeDirectory(
            path=path,
            logger=logger,
            ignore_errors=False,
            extra_recommendation="Please remove the private pip cache folder manually and retry",
        )
    else:
        deleteFile(path, must_exist=False)

    return True


def _cleanupPrivatePipModuleState(logger, site_packages_folder, module_name):
    """Remove stale module files for a package refresh."""
    if module_name is None:
        return False

    removed = False

    if site_packages_folder is not None and os.path.isdir(site_packages_folder):
        module_path = getNormalizedPathJoin(
            site_packages_folder, module_name.replace(".", os.path.sep)
        )

        for candidate in (
            module_path,
            module_path + ".py",
            module_path + ".pyc",
            module_path + ".pyo",
        ):
            if _removePrivatePipInstalledPath(logger=logger, path=candidate):
                removed = True

        pycache_dir = getNormalizedPathJoin(os.path.dirname(module_path), "__pycache__")
        if os.path.isdir(pycache_dir):
            module_basename = os.path.basename(module_path)

            for filename in os.listdir(pycache_dir):
                if (
                    filename.startswith(module_basename + ".")
                    and filename.endswith(".pyc")
                    and _removePrivatePipInstalledPath(
                        logger=logger,
                        path=os.path.join(pycache_dir, filename),
                    )
                ):
                    removed = True

    return removed


def _cleanupPrivatePipMetadataState(logger, site_packages_folder, package_name):
    """Remove stale package metadata for a package refresh."""
    removed = False

    if site_packages_folder is not None and os.path.isdir(site_packages_folder):
        dist_info_prefix = _normalizePrivatePipPackageName(package_name) + "-"

        for filename in os.listdir(site_packages_folder):
            if (
                filename.startswith(dist_info_prefix)
                and filename.endswith((".dist-info", ".egg-info"))
                and _removePrivatePipInstalledPath(
                    logger=logger,
                    path=os.path.join(site_packages_folder, filename),
                )
            ):
                removed = True

    return removed


def _getPrivatePipBinaryCleanupPaths(candidate_bin_path, binary_name):
    """Get the binary wrapper paths to replace during a refresh."""
    if isWin32Windows():
        return (
            os.path.join(candidate_bin_path, binary_name + ".exe"),
            os.path.join(candidate_bin_path, binary_name + ".exe.manifest"),
            os.path.join(candidate_bin_path, binary_name + ".cmd"),
            os.path.join(candidate_bin_path, binary_name + "-script.py"),
            os.path.join(candidate_bin_path, binary_name + "-script.pyw"),
        )
    else:
        return (os.path.join(candidate_bin_path, binary_name),)


def _cleanupPrivatePipBinaryState(logger, site_packages_folder, binary_names):
    """Remove stale binary wrappers for a package refresh."""
    removed = False
    seen_bin_paths = set()

    for candidate_bin_path in _getCandidateBinPaths(site_packages=site_packages_folder):
        if candidate_bin_path in seen_bin_paths:
            continue

        seen_bin_paths.add(candidate_bin_path)

        for binary_name in binary_names:
            binary_paths = _getPrivatePipBinaryCleanupPaths(
                candidate_bin_path=candidate_bin_path,
                binary_name=binary_name,
            )

            _clearPrivatePipBinaryCheckCache(binary_paths[0])

            for binary_path in binary_paths:
                if _removePrivatePipInstalledPath(logger=logger, path=binary_path):
                    removed = True

    return removed


def _cleanupPrivatePipPackageState(
    logger,
    package_name,
    module_name,
    binary_names,
):
    """Remove stale package metadata, modules, and scripts before a refresh."""
    removed = False

    for site_packages_folder in _getPrivatePipSitePackagesDirs():
        removed = (
            _cleanupPrivatePipModuleState(
                logger=logger,
                site_packages_folder=site_packages_folder,
                module_name=module_name,
            )
            or removed
        )
        removed = (
            _cleanupPrivatePipMetadataState(
                logger=logger,
                site_packages_folder=site_packages_folder,
                package_name=package_name,
            )
            or removed
        )

    removed = (
        _cleanupPrivatePipBinaryState(
            logger=logger,
            site_packages_folder=None,
            binary_names=binary_names,
        )
        or removed
    )

    return removed


def _checkPrivatePipBinaryPath(
    logger,
    binary_name,
    binary_path,
    version,
    dependencies,
    check_binary,
    report_rejection,
):
    """Check if a binary path is version compatible and usable."""

    if version is None:
        ok = True
        message = None
    else:
        ok, message = _checkRequiredVersion(
            logger=logger,
            tool=binary_name,
            tool_call=[binary_path],
            dependencies=dependencies,
        )

    if ok and check_binary is not None:
        ok, message = check_binary(
            logger=logger,
            binary_path=binary_path,
        )

    if report_rejection and not ok and message is not None and logger is not None:
        logger.info(
            "Rejecting '%s' binary '%s' due to: %s"
            % (binary_name, binary_path, message)
        )

    return ok, message


def _getPrivatePipBinaryPath(
    logger,
    binary_name,
    package_name,
    module_name,
    dependencies,
    check_binary,
    assume_yes_for_downloads,
    reject_message,
):
    """Get the path of a binary from the private pip space or globally.

    This first checks the system PATH for the binary. If found, it checks if its
    version and its dependencies' versions match the requirements. If they match,
    it returns the global binary.

    Otherwise, it downloads the package and its dependencies into the private pip
    space, verifies the installed binary there, and returns its path.
    """
    # Complex code, pylint: disable=too-many-locals

    download_mode = getDownloadMode(assume_yes_for_downloads)

    version = getRequiredVersion(logger, package_name)
    report_rejection = reject_message is not None

    candidate_bin_paths = _getCandidateBinPaths(site_packages=None)

    # Construct an extra_dir for search
    extra_dir = os.pathsep.join(candidate_bin_paths)

    binary_path = getExecutablePath(binary_name, extra_dir=extra_dir)
    force_package_update = False

    if binary_path is not None:
        ok, _message = _checkPrivatePipBinaryPath(
            logger=logger,
            binary_name=binary_name,
            binary_path=binary_path,
            version=version,
            dependencies=dependencies,
            check_binary=check_binary,
            report_rejection=report_rejection,
        )

        if ok:
            return binary_path, None, download_mode

        force_package_update = True

    if reject_message is None:
        return None, None, download_mode

    if force_package_update:
        cleaned_private_pip = _cleanupPrivatePipPackageState(
            logger=logger,
            package_name=package_name,
            module_name=module_name,
            binary_names=(binary_name,),
        )

        for dep_package_name, dep_module_name, _dep_reject_message in dependencies:
            cleaned_private_pip = (
                _cleanupPrivatePipPackageState(
                    logger=logger,
                    package_name=dep_package_name,
                    module_name=dep_module_name,
                    binary_names=(),
                )
                or cleaned_private_pip
            )

        if cleaned_private_pip and logger is not None:
            logger.info(
                "Removed stale private pip package state for '%s' before refresh."
                % binary_name
            )

    # Download, avoiding to use the result, which is the site-packages
    # folder
    site_packages_folder, download_mode = tryDownloadPackageName(
        logger=logger,
        package_name=package_name,
        module_name=module_name,
        package_version=version,
        force_update=force_package_update,
        download_mode=download_mode,
        reject_message=reject_message,
    )

    if site_packages_folder:
        for dep_package_name, dep_module_name, dep_reject_message in dependencies:
            _, download_mode = tryDownloadPackageName(
                logger=logger,
                package_name=dep_package_name,
                module_name=dep_module_name,
                package_version=getRequiredVersion(logger, dep_package_name),
                force_update=force_package_update,
                download_mode=download_mode,
                reject_message=dep_reject_message,
            )

        # Check standard locations in the downloaded environment.
        for candidate in _getCandidateBinPaths(site_packages=site_packages_folder):
            possible = os.path.join(candidate, binary_name)
            if isWin32Windows():
                possible += ".exe"

            # Clear any cached version check failure from the first
            # attempt, since the binary was re-downloaded and might
            # work now.
            _check_required_version_cache.pop((possible, "--version"), None)

            if os.path.exists(possible):
                ok, _message = _checkPrivatePipBinaryPath(
                    logger=logger,
                    binary_name=binary_name,
                    binary_path=possible,
                    version=version,
                    dependencies=dependencies,
                    check_binary=check_binary,
                    report_rejection=report_rejection,
                )

                if not ok:
                    continue

                return possible, site_packages_folder, download_mode

    return None, site_packages_folder, download_mode


def getPrivatePipBaseFolder():
    """Get the inline copy folder for a given name."""
    return os.path.join(
        getDownloadCacheDir(),
        "pip",
        "private-%s" % _getPrivatePipHash(),
    )


_private_pip_site_packages_dirs = None


def _getPreferredPrivatePipSitePackagesDir():
    """Get the site-packages folder that pip installs into for this Python.

    Notes:
        The private pip space can contain the layouts of different Python
        distributions with the same version, e.g. the system Python using
        'dist-packages' and a standalone Python using 'site-packages'. The
        layout of the Python that runs pip has to be preferred, because mixing
        the layouts on the 'PYTHONPATH' can cause incompatible package files to
        be loaded, e.g. compiled extensions from a different package version.
    """
    try:
        # Python 2.6 does not provide it, and the layouts that need to be
        # distinguished are all much newer.
        import sysconfig
    except ImportError:
        return None

    # Pip is called with "--root" and "--prefix .", so the paths have to be
    # calculated relative to the download folder.
    paths = sysconfig.get_paths(
        vars={
            "base": ".",
            "platbase": ".",
            "installed_base": ".",
            "installed_platbase": ".",
        }
    )

    for key in ("purelib", "platlib"):
        relative_path = paths.get(key)

        if relative_path:
            return os.path.normpath(
                os.path.join(getPrivatePipBaseFolder(), relative_path)
            )

    return None


def _getPrivatePipSitePackagesDirs():
    """Get the site-packages directories of the private pip space.

    Notes:
        There can be more than one of them, e.g. when the private pip space has
        been used by different Python installations, which install into
        different locations, or when an older Nuitka version used a different
        pip layout. All of them are considered, to be robust against stale
        layouts, but the one of the current Python is used first.
    """
    # We use the global statement to cache the result across calls.
    # pylint: disable=global-statement
    global _private_pip_site_packages_dirs

    if _private_pip_site_packages_dirs is None:
        download_folder = getPrivatePipBaseFolder()

        site_packages_dirs = []

        for root, dirnames, _filenames in os.walk(download_folder):
            for candidate in getSitePackageCandidateNames():
                if candidate in dirnames:
                    site_packages_dirs.append(os.path.join(root, candidate))

                    # Do not descend into the site-packages folders, only the
                    # folders themselves are of interest.
                    dirnames.remove(candidate)

        preferred_site_packages_dir = _getPreferredPrivatePipSitePackagesDir()

        if preferred_site_packages_dir is not None:
            site_packages_dirs.sort(
                key=lambda site_packages_dir: os.path.normpath(site_packages_dir)
                != preferred_site_packages_dir
            )

        _private_pip_site_packages_dirs = site_packages_dirs

    return _private_pip_site_packages_dirs


def _invalidatePrivatePipSitePackagesDirs():
    """Invalidate the cached site-packages directories after installation."""
    # We use the global statement to reset the cache.
    # pylint: disable=global-statement
    global _private_pip_site_packages_dirs

    _private_pip_site_packages_dirs = None


def _getPrivatePipSitePackagesDirForBinary(binary_path):
    """Get the site-packages folder that a private pip binary belongs to.

    Notes:
        The binary can come from any of the layouts in the private pip space,
        not necessarily the one that pip of the current Python uses, e.g. when
        a tool was downloaded by a different Python distribution before.
    """
    binary_dir = os.path.normpath(os.path.dirname(binary_path))

    for site_packages_folder in _getPrivatePipSitePackagesDirs():
        if isWin32Windows():
            scripts_dir = os.path.join(
                os.path.dirname(os.path.dirname(site_packages_folder)), "Scripts"
            )
        else:
            scripts_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(site_packages_folder))),
                "bin",
            )

        if os.path.normpath(scripts_dir) == binary_dir:
            return site_packages_folder

    return None


def getPrivatePipSitePackagesEnvironment(binary_path):
    """Get environment with private pip site-packages added to PYTHONPATH.

    Args:
        binary_path: path to the binary that is going to be executed, used to
            prefer the site-packages folder it was installed into.
    """
    site_packages_dirs = _getPrivatePipSitePackagesDirs()

    preferred_site_packages_dir = _getPrivatePipSitePackagesDirForBinary(binary_path)

    if preferred_site_packages_dir is not None:
        site_packages_dirs = [preferred_site_packages_dir] + [
            site_packages_dir
            for site_packages_dir in site_packages_dirs
            if site_packages_dir != preferred_site_packages_dir
        ]

    return getEnvironmentWithPathAdded("PYTHONPATH", *site_packages_dirs, prefix=True)


def _isPackageInstalled(site_packages_folder, package_name, package_version):
    """Check if a package is installed in the given site-packages folder."""
    if package_version is None:
        return True

    # Basic check for dist-info specific to version
    normalized_name = _normalizePrivatePipPackageName(package_name)
    dist_info_name = "%s-%s" % (
        normalized_name,
        package_version,
    )

    dist_info_path = getNormalizedPathJoin(
        site_packages_folder,
        "%s.dist-info" % dist_info_name,
    )
    egg_info_path = getNormalizedPathJoin(
        site_packages_folder,
        "%s.egg-info" % dist_info_name,
    )

    if not os.path.isdir(dist_info_path) and not os.path.isdir(egg_info_path):
        return False
    else:
        # Metadata found, but check for conflicts with other versions,
        # e.g. when an upgrade was done, but not fully clean.
        for filename in os.listdir(site_packages_folder):
            if (
                filename.startswith(normalized_name + "-")
                and filename.endswith((".dist-info", ".egg-info"))
                and filename != os.path.basename(dist_info_path)
                and filename != os.path.basename(egg_info_path)
            ):
                return False

    return True


def _isPackageMetadataPresent(site_packages_folder, package_name):
    """Check if a package has metadata in the given site-packages folder."""
    normalized_name = _normalizePrivatePipPackageName(package_name) + "-"

    try:
        filenames = os.listdir(site_packages_folder)
    except OSError:
        return False

    return any(
        filename.startswith(normalized_name)
        and filename.endswith((".dist-info", ".egg-info"))
        for filename in filenames
    )


def _findPrivatePipSitePackagesDir(
    package_name,
    module_name,
    package_version,
):
    """Find the site-packages directory that contains a package.

    Notes:
        Folders where the requested version of the package is installed are
        preferred, but a folder with a different version is used as fallback,
        so that packages in stale layouts can be found and refreshed.

        Packages that only install binaries, e.g. 'patchelf', have no module,
        and are found by their metadata instead.
    """
    fallback = None

    for site_packages_folder in _getPrivatePipSitePackagesDirs():
        if module_name is None:
            if not _isPackageMetadataPresent(
                site_packages_folder=site_packages_folder,
                package_name=package_name,
            ):
                continue
        else:
            module_path = getNormalizedPathJoin(
                site_packages_folder, module_name.replace(".", os.path.sep)
            )

            if not os.path.exists(module_path):
                continue

        if _isPackageInstalled(
            site_packages_folder=site_packages_folder,
            package_name=package_name,
            package_version=package_version,
        ):
            return site_packages_folder

        if fallback is None:
            fallback = site_packages_folder

    return fallback


def tryDownloadPackageName(
    logger,
    package_name,
    module_name,
    package_version,
    force_update,
    download_mode,
    reject_message,
):
    """Try to download a package from the private pip space.

    Args:
        download_mode: One of DOWNLOAD_MODE_NO, DOWNLOAD_MODE_ASK,
            DOWNLOAD_MODE_YES, deciding if and how downloads are made.

    Returns:
        tuple: Site packages folder or None, and the updated download mode.
    """
    download_folder = getPrivatePipBaseFolder()

    site_packages_folder = _findPrivatePipSitePackagesDir(
        package_name=package_name,
        module_name=module_name,
        package_version=package_version,
    )

    # If version is specified, check if it looks installed.
    if (
        site_packages_folder is not None
        and not force_update
        and _isPackageInstalled(
            site_packages_folder=site_packages_folder,
            package_name=package_name,
            package_version=package_version,
        )
    ):
        return (
            site_packages_folder,
            download_mode,
        )

    if not _checkPackageConstraint(logger, package_name):
        return None, download_mode

    if shouldDownload(
        message="Nuitka depends on '%s' to compile code, it is recommended."
        % package_name,
        reject_message=reject_message,
        download_mode=download_mode,
    ):
        if download_mode == DOWNLOAD_MODE_ASK:
            download_mode = DOWNLOAD_MODE_YES

        if site_packages_folder is not None:
            _cleanupPrivatePipMetadataState(
                logger=logger,
                site_packages_folder=site_packages_folder,
                package_name=package_name,
            )

        if package_version is not None:
            package_spec = "%s==%s" % (package_name, package_version)
        else:
            package_spec = package_name

        command = (
            getSystemPrefixExecutable(),
            "-m",
            "pip",
            "install",
            "--no-warn-script-location",
            "--disable-pip-version-check",
            "--ignore-installed",
            "--upgrade",
            "--root",
            download_folder,
            "--prefix",
            ".",
            package_spec,
        )

        interactive = isTerminalStream(sys.stdout)

        with getNullOutput() as null_output:
            exit_code = subprocess.call(
                command,
                shell=False,
                stdout=None if interactive else null_output,
                stderr=None if interactive else null_output,
            )

        if exit_code != 0:
            return None, download_mode

        # The package may have been installed into a different site-packages
        # folder than it was previously found in, e.g. when the private pip
        # space contains stale layouts of other Python installations, so the
        # locations have to be found again.
        _invalidatePrivatePipSitePackagesDirs()

        site_packages_folder = _findPrivatePipSitePackagesDir(
            package_name=package_name,
            module_name=module_name,
            package_version=package_version,
        )

        if site_packages_folder is None or not _isPackageInstalled(
            site_packages_folder=site_packages_folder,
            package_name=package_name,
            package_version=package_version,
        ):
            return logger.sysexit(
                "Error, failed to download package %r into private pip space."
                % package_name
            )

    if site_packages_folder is not None:
        return (
            site_packages_folder,
            download_mode,
        )

    return None, download_mode


def _evaluateConstraint(logger, constraint, package_name):
    """Evaluate a package constraint."""
    try:
        # We trust the file content, pylint: disable=eval-used
        return eval(
            constraint,
            {
                "python_version": _PythonVersion(python_version_str),
                "os": os,
                "sys": sys,
            },
        )
    except Exception as e:  # pylint: disable=broad-except
        return logger.sysexit(
            "Error, checking constraint %r for package %r gave error: %r"
            % (constraint, package_name, e)
        )


def _checkPackageConstraint(logger, package_name):
    """Check if a package constraint is met."""
    # Make sure we have the constraints loaded.
    _parseRequirements(logger)

    constraints = _private_pip_constraints.get(package_name)

    if not constraints:
        return True

    for constraint in constraints:
        if _evaluateConstraint(logger, constraint, package_name):
            return True

    return False


def _getInstalledPackageVersion(package_name):
    """Get the version of an installed package, if it can be determined.

    Notes:
        This uses the standard library 'importlib.metadata' when available,
        and falls back to 'pkg_resources' for older Python versions.

    Args:
        package_name: name of the package to check

    Returns:
        str or None: installed version, or None if it cannot be determined
    """
    try:
        # Available from Python 3.8 onwards.
        from importlib.metadata import PackageNotFoundError
        from importlib.metadata import version as get_version
    except ImportError:
        try:
            from pkg_resources import (
                DistributionNotFound as PackageNotFoundError,
            )
            from pkg_resources import get_distribution
        except ImportError:
            return None

        try:
            return get_distribution(package_name).version
        except PackageNotFoundError:
            return None

    try:
        return get_version(package_name)
    except PackageNotFoundError:
        return None


def arePackagesInstalledGlobally(package_versions):
    """Check if packages are installed globally in the required versions.

    Args:
        package_versions: Iterable of (package_name, package_version) tuples,
            with None as version to accept any version.

    Returns:
        bool: True if all packages are installed in matching versions
    """
    for package_name, package_version in package_versions:
        installed_version = _getInstalledPackageVersion(package_name)

        if installed_version is None:
            return False

        if package_version is not None and installed_version != package_version:
            return False

    return True


def getPrivatePackage(
    logger,
    package_name,
    module_name,
    package_version,
    submodule_names,
    assume_yes_for_downloads,
    reject_message,
):
    """Get a package from the private pip space or globally.

    Args:
        package_name: name of the package to download
        module_name: name of the module to import
        package_version: version of the package to download
        submodule_names: tuple of submodule names to import before returning
        assume_yes_for_downloads: if tools should be downloaded automatically

    Returns:
        module: the imported module or None if not found
    """
    installed_version = _getInstalledPackageVersion(package_name)

    if package_version is None or installed_version == package_version:
        try:
            module = __import__(module_name, fromlist=["*"])

            if submodule_names:
                for submodule_name in submodule_names:
                    __import__(module_name + "." + submodule_name)

            return module
        except Exception:  # Catch all the things, pylint: disable=broad-except
            pass

    site_packages_folder, _download_mode = tryDownloadPackageName(
        logger=logger,
        package_name=package_name,
        module_name=module_name.split(".")[0],
        package_version=package_version,
        force_update=False,
        download_mode=getDownloadMode(assume_yes_for_downloads),
        reject_message=reject_message,
    )

    if site_packages_folder:
        with withTemporarySysPathExtension([site_packages_folder], prepend=True):
            module = __import__(module_name, fromlist=["*"])

            if submodule_names:
                for submodule_name in submodule_names:
                    __import__(module_name + "." + submodule_name)

        return module

    return None


def getZigBinaryPath(logger, download_mode, reject_message):
    """Get the path of the Zig binary from the private pip space."""
    # spell-checker: ignore ziglang

    site_packages_folder, _download_mode = tryDownloadPackageName(
        logger=logger,
        package_name="ziglang",
        module_name="ziglang",
        package_version="0.17.1",
        force_update=False,
        download_mode=download_mode,
        reject_message=reject_message,
    )

    # The "ziglang" package puts a "python-zig.exe" in the scripts folder, and
    # not found due to mismatch, but the actual "zig.exe" is in the site-packages
    # folder.
    if site_packages_folder:
        zig_exe_path = getNormalizedPathJoin(site_packages_folder, "ziglang", "zig")

        if isWin32Windows():
            zig_exe_path += ".exe"

        if os.path.exists(zig_exe_path):
            return zig_exe_path

    return None


def downloadPatchElfBinaryPath(
    logger, check_binary, assume_yes_for_downloads, reject_message
):
    """Download a 'patchelf' binary into the private pip space.

    Args:
        check_binary: Callable taking 'logger' and 'binary_path', returning a
            tuple of bool and reason for rejection.
        reject_message: Error message to use if the download is not permitted,
            or None to return None instead of exiting.

    Returns:
        Path of the binary, or None if no suitable binary could be obtained.
    """
    # The PyPI package version uses a fourth component, while the binary
    # reports e.g. 0.19.3. Release 0.18.0 is known to be broken, and newer
    # releases require Python 3.7, so older Python uses 0.17.2.1.
    package_version = "0.19.3.0" if python_version >= 0x370 else "0.17.2.1"

    site_packages_folder, _download_mode = tryDownloadPackageName(
        logger=logger,
        package_name="patchelf",
        module_name=None,
        package_version=package_version,
        force_update=False,
        download_mode=getDownloadMode(assume_yes_for_downloads),
        reject_message=reject_message,
    )

    if site_packages_folder:
        for candidate in _getCandidateBinPaths(site_packages=site_packages_folder):
            possible = os.path.join(candidate, "patchelf")

            if os.path.exists(possible):
                ok, _message = check_binary(logger=logger, binary_path=possible)

                if ok:
                    return possible

    return None


def getPatchElfBinaryPath(
    logger, check_binary, assume_yes_for_downloads, reject_message
):
    """Get a 'patchelf' binary, downloading one if the system version is unsuitable.

    Args:
        check_binary: Callable taking 'logger' and 'binary_path', returning a
            tuple of bool and reason for rejection.
        reject_message: Error message to use if the download is not permitted.

    Returns:
        Path of the binary, or None if no suitable binary could be obtained.
    """
    binary_path = getExecutablePath("patchelf")

    if binary_path is not None:
        ok, _message = check_binary(logger=logger, binary_path=binary_path)

        if ok:
            return binary_path

    return downloadPatchElfBinaryPath(
        logger=logger,
        check_binary=check_binary,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message=reject_message,
    )


def getClangFormatBinaryPath(logger, assume_yes_for_downloads, reject_message):
    """Get the path of the clang-format binary from the private pip space."""
    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="clang-format",
        package_name="clang-format",
        module_name="clang_format",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message=reject_message,
    )
    return binary_path


def getClangdBinaryPath(logger, assume_yes_for_downloads):
    """Get the path of the clangd binary from the private pip space."""
    # The clangd wheel requires Python 3.9 or newer.
    if sys.version_info < (3, 9):
        return None

    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="clangd",
        package_name="clangd",
        module_name="clangd",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Checking C source code needs to use 'clangd'.",
    )
    return binary_path


def getCodespellBinaryPath(logger, assume_yes_for_downloads):
    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="codespell",
        package_name="codespell",
        module_name="codespell_lib",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Spell checking needs to use 'codespell'.",
    )
    return binary_path


def getBlackBinaryPath(logger, assume_yes_for_downloads):
    """Get the path of the black binary from the private pip space."""
    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="black",
        package_name="black",
        module_name="black",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Python formatting needs to use 'black'.",
    )
    return binary_path


def getIsortBinaryPath(logger, assume_yes_for_downloads):
    """Get the path of the isort binary from the private pip space."""
    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="isort",
        package_name="isort",
        module_name="isort",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Python formatting needs to use 'isort'.",
    )
    return binary_path


def getRuffBinaryPath(logger, assume_yes_for_downloads):
    """Get the path of the ruff binary from the private pip space."""
    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="ruff",
        package_name="ruff",
        module_name="ruff",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Source code checking needs to use 'ruff'.",
    )
    return binary_path


def _checkMdformatUsability(logger, binary_path):
    """Check if mdformat can format a minimal markdown file."""
    # Not logging these calls, pylint: disable=unused-argument

    if binary_path in _check_mdformat_usability_cache:
        return _check_mdformat_usability_cache[binary_path]

    result = True, None

    with withTemporaryFilename(suffix=".md") as temp_filename:
        try:
            putBinaryFileContents(temp_filename, b"# smoke\n")
            check_output(
                [binary_path, "--check", temp_filename],
                env=getPrivatePipSitePackagesEnvironment(binary_path=binary_path),
            )
        except NuitkaCalledProcessError as e:
            stderr = e.stderr

            if str is not bytes and stderr is not None:
                stderr = stderr.decode("utf8", "ignore")

            result = (
                False,
                "failed to format a test file: %s" % (stderr or e),
            )
        except OSError:
            # A binary that cannot be executed at all is best silently treated
            # as not existing, the private pip space is used instead.
            result = False, None

    _check_mdformat_usability_cache[binary_path] = result

    return result


def getMdformatBinaryPath(logger, assume_yes_for_downloads):
    """Get the path of the mdformat binary from the private pip space."""

    dependencies = (
        (
            "mdformat-gfm",
            "mdformat_gfm",
            "Markdown formatting needs to use 'mdformat-gfm'.",
        ),
        (
            "mdformat-frontmatter",
            "mdformat_frontmatter",
            "Markdown formatting needs to use 'mdformat-frontmatter'.",
        ),
        (
            "mdformat-footnote",
            "mdformat_footnote",
            "Markdown formatting needs to use 'mdformat-footnote'.",
        ),
    )

    mdformat_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="mdformat",
        package_name="mdformat",
        module_name="mdformat",
        dependencies=dependencies,
        check_binary=_checkMdformatUsability,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Markdown formatting needs to use 'mdformat'.",
    )

    return mdformat_path


def getRstfmtBinaryPath(logger, assume_yes_for_downloads):
    """Get the path of the rstfmt binary from the private pip space."""
    binary_path, _site_packages_folder, _download_mode = _getPrivatePipBinaryPath(
        logger=logger,
        binary_name="rstfmt",
        package_name="rstfmt",
        module_name="rstfmt",
        dependencies=(),
        check_binary=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="ReStructuredText formatting needs to use 'rstfmt'.",
    )
    return binary_path


@total_ordering
class _PythonVersion(object):
    def __init__(self, version_str):
        self.version = tuple(int(x) for x in version_str.split("."))

    @staticmethod
    def _makeTuple(other):
        if str is not bytes and isinstance(other, (str, bytes)):
            return tuple(int(x) for x in other.split("."))
        return other

    def __eq__(self, other):
        return self.version == self._makeTuple(other)

    def __lt__(self, other):
        return self.version < self._makeTuple(other)


_private_pip_requirements = None
_private_pip_constraints = None


def _parseRequirements(logger):
    """Parse the requirements-private.txt file."""
    # We use the global statement to cache the result across calls.
    # pylint: disable=global-statement
    global _private_pip_requirements, _private_pip_constraints

    if _private_pip_requirements is None:
        _private_pip_requirements = OrderedDict()
        _private_pip_constraints = OrderedDict()

        for line in getFileContentByLine(
            getFilenameNextTo(path=__file__, filename="requirements-private.txt")
        ):
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            parts = re.split(r"\s*;\s*", line, maxsplit=1)

            if len(parts) > 1:
                tool_part = parts[0]
                constraint_part = parts[1]
            else:
                tool_part = line
                constraint_part = None

            if "==" in tool_part:
                tool_name = tool_part.split("==")[0].strip()
            else:
                for other_comparison in (">=", "<=", ">", "<", "~="):
                    if other_comparison in tool_part:
                        msg = (
                            """\
Error, invalid requirement format in 'requirements-private.txt' line %r, only '==' is allowed."""
                            % line
                        )

                        return logger.sysexit(msg)

                tool_name = tool_part.strip()

            if tool_name not in _private_pip_requirements:
                _private_pip_requirements[tool_name] = []
                _private_pip_constraints[tool_name] = []

            _private_pip_requirements[tool_name].append(line)
            if constraint_part is not None:
                _private_pip_constraints[tool_name].append(constraint_part)

    return _private_pip_requirements


def _getPrivatePipHash():
    """Calculate the hash of the private pip space."""
    private_pip_hash = HashCRC32()
    private_pip_hash.updateFromValues(
        python_version_str,
        getOS(),
        getArchitecture(),
    )
    private_pip_hash.updateFromValues(_parseRequirements(logger=None))

    return private_pip_hash.asHexDigest()


def getRequiredVersion(logger, tool):
    """Get the required version of a tool from requirements-private.txt."""
    requirements = _parseRequirements(logger)

    if tool not in requirements:
        return logger.sysexit(
            "Error, cannot find %r in 'requirements-private.txt' file." % tool
        )

    for line in requirements[tool]:
        parts = re.split(r"\s*;\s*", line, maxsplit=1)

        if len(parts) > 1:
            constraint = parts[1]
            if not _evaluateConstraint(logger, constraint, tool):
                continue

        tool_part = parts[0]

        # TODO: This is not quite correct for all packages, but we only have equality
        # checks right now.
        if "==" in tool_part:
            return tool_part.split("==")[1].strip()
        else:
            return None

    return None


_check_required_version_cache = {}
_check_mdformat_usability_cache = {}


def _checkRequiredVersion(logger, tool, tool_call, dependencies):
    """Check if the version of a tool matches the requirement."""

    # Complex code, pylint: disable=too-many-branches,too-many-locals
    required_version = getRequiredVersion(logger=logger, tool=tool)

    tool_call = tuple(list(tool_call) + ["--version"])

    if tool_call in _check_required_version_cache:
        return _check_required_version_cache[tool_call]

    try:
        version_output = check_output(
            tool_call,
            env=getPrivatePipSitePackagesEnvironment(binary_path=tool_call[0]),
        )
    except NuitkaCalledProcessError as e:
        result = False, "failed to execute: %s" % e.stderr
        _check_required_version_cache[tool_call] = result
        return result
    except OSError:
        # A binary that cannot be executed at all is best silently treated as
        # not existing, the private pip space is used instead.
        result = False, None
        _check_required_version_cache[tool_call] = result
        return result

    if str is not bytes:
        version_output = version_output.decode("utf8")

    if dependencies:
        for dep_package_name, _dep_module_name, _dep_reject_message in dependencies:
            plugin_ver = getRequiredVersion(logger, dep_package_name)
            if plugin_ver:
                search_name_1 = dep_package_name
                search_name_2 = _normalizePrivatePipPackageName(dep_package_name)

                if not any(
                    "%s %s" % (name, plugin_ver) in version_output
                    for name in (search_name_1, search_name_2)
                ):
                    result = (
                        False,
                        "Missing or mismatched dependency '%s %s' in '%s'."
                        % (dep_package_name, plugin_ver, tool),
                    )
                    _check_required_version_cache[tool_call] = result
                    return result

    actual_version = None
    version_lines = version_output.splitlines()
    for line in version_lines:
        line = line.strip()

        if line.startswith(
            (
                "black, ",
                "python -m black,",
                "__main__.py, ",
                "mdformat ",
                "ruff ",
                "VERSION ",
            )
        ):
            if "(" in line:
                line = line[: line.rfind("(")].strip()

            actual_version = line.split()[-1]
            break
        # spell-checker: ignore rstfmt
        if line.startswith("rstfmt "):
            actual_version = line.split()[-1]
            break
        if "clang-format version " in line:
            actual_version = line.split()[2]
            break
        if "clangd version " in line:
            actual_version = line.split()[2]
            break

    if not actual_version and len(version_lines) == 1:
        candidate = version_lines[0].strip()
        if re.match(r"^\d[\d.]*$", candidate):
            actual_version = candidate

    if not actual_version:
        result = False, "Error, couldn't determine version output of '%s' ('%s')" % (
            tool,
            " ".join(tool_call),
        )
        _check_required_version_cache[tool_call] = result
        return result

    message = "Version of '%s' via '%s' is required to be %r and not %r." % (
        tool,
        " ".join(tool_call),
        required_version,
        actual_version,
    )

    result = required_version == actual_version, message
    _check_required_version_cache[tool_call] = result
    return result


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
