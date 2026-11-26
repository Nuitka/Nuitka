#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Pack and copy files for standalone mode.

This is expected to work for macOS, Windows, and Linux. Other things like
FreeBSD are also very welcome, but might break with time and need your
help.
"""

import os

from nuitka.containers.OrderedSets import OrderedSet
from nuitka.Errors import NuitkaForbiddenDLLEncounter, NuitkaNotYetSupported
from nuitka.importing.Importing import locateModule
from nuitka.importing.StandardLibrary import isStandardLibraryPath
from nuitka.options.Options import (
    isShowProgress,
    shallCreateAppBundle,
    shallNotStoreDependsExeCachedResults,
    shallNotUseDependsExeCachedResults,
)
from nuitka.plugins.Hooks import (
    decideAllowOutsideDependencies,
    onCopiedDLLs,
    removeDllDependencies,
)
from nuitka.Progress import reportProgressBar, withProgressBar
from nuitka.PythonFlavors import isMonolithPy
from nuitka.targets.Targets import isElfTarget, isRPathUsingTarget
from nuitka.Tracing import general, inclusion_logger
from nuitka.utils.Execution import executeToolChecked
from nuitka.utils.FileOperations import (
    areInSamePaths,
    getFileList,
    getNormalizedPathJoin,
    getSubDirectories,
    isFilenameBelowPath,
    isLink,
    makePath,
    relpath,
    withMadeWritableFileMode,
)
from nuitka.utils.SharedLibraries import (
    copyDllFile,
    detectBinaryPathDLLsCoff,
    getStandaloneEntryPointRPATHs,
    setSharedLibraryRPATH,
)
from nuitka.utils.Signing import addMacOSCodeSignature
from nuitka.utils.Timing import TimerReport
from nuitka.utils.Utils import (
    getOS,
    isCoffUsingPlatform,
    isDebianBasedLinux,
    isMacOS,
    isPosixWindows,
    isWin32Windows,
)

from .DllDependenciesMacOS import (
    detectBinaryPathDLLsMacOS,
    fixupBinaryDLLPathsMacOS,
)
from .DllDependenciesPosix import detectBinaryPathDLLsPosix
from .DllDependenciesWin32 import detectBinaryPathDLLsWin32
from .DllPaths import classifyDllPath
from .IncludedDataFiles import (
    addIncludedPdbFile,
    getIncludedFrameworkDistPathFromSourcePath,
)
from .IncludedEntryPoints import (
    addIncludedEntryPoint,
    getIncludedExtensionModule,
    getStandaloneEntryPointForSourceFile,
    getStandaloneEntryPointForSourceFileAnyPackage,
    makeDllEntryPoint,
)
from .MacOSApp import createEntitlementsInfoFile
from .MacOSFrameworkBundles import normalizeMacOSFrameworkBundleLayouts


def checkFreezingModuleSet():
    """Check the module set for troubles.

    Typically Linux OS specific packages must be avoided, e.g. Debian packaging
    does make sure the packages will not run on other OSes.
    """
    # Cyclic dependency
    from nuitka import ModuleRegistry

    problem_modules = OrderedSet()

    if isDebianBasedLinux():
        message = "Standalone with Python package from Debian installation may not be working."
        mnemonic = "debian-dist-packages"

        def checkModulePath(module):
            module_filename = module.getCompileTimeFilename()
            module_filename_parts = module_filename.split("/")

            if (
                "dist-packages" in module_filename_parts
                and "local" not in module_filename_parts
            ):
                module_name = module.getFullName()

                package_name = module_name.getTopLevelPackageName()

                if package_name is not None:
                    problem_modules.add(package_name)
                else:
                    problem_modules.add(module_name)

    else:
        checkModulePath = None
        message = None
        mnemonic = None

    # We intend for other platforms to join, e.g. Fedora, etc. but currently
    # only Debian is done.
    if checkModulePath is not None:
        for module in ModuleRegistry.getDoneModules():
            if not module.getFullName().isFakeModuleName():
                checkModulePath(module)

    if problem_modules:
        general.info("Using Debian packages for '%s'." % ",".join(problem_modules))
        general.warning(message=message, mnemonic=mnemonic)


def _detectBinaryDLLs(
    is_main_executable,
    source_dir,
    original_filename,
    binary_filename,
    package_name,
    use_path,
    use_cache,
    update_cache,
):
    """Detect the DLLs used by a binary.

    Using "ldd" (Linux), "depends.exe" (Windows), or
    "otool" (macOS) the list of used DLLs is retrieved.
    """

    if is_main_executable and isMonolithPy():
        return OrderedSet()
    elif isCoffUsingPlatform():
        return detectBinaryPathDLLsCoff(
            filename=original_filename,
            package_name=package_name,
        )
    elif getOS() in ("Linux", "NetBSD", "FreeBSD", "OpenBSD") or isPosixWindows():
        return detectBinaryPathDLLsPosix(
            dll_filename=original_filename,
            package_name=package_name,
            original_dir=os.path.dirname(original_filename),
        )
    elif isWin32Windows():
        with TimerReport(
            logger=inclusion_logger,
            message="Detecting dependencies for %s took %%.2f seconds"
            % binary_filename,
            decider=isShowProgress,
        ):
            return detectBinaryPathDLLsWin32(
                is_main_executable=is_main_executable,
                source_dir=source_dir,
                original_dir=os.path.dirname(original_filename),
                binary_filename=binary_filename,
                package_name=package_name,
                use_path=use_path,
                use_cache=use_cache,
                update_cache=update_cache,
            )
    elif isMacOS():
        return detectBinaryPathDLLsMacOS(
            original_dir=os.path.dirname(original_filename),
            binary_filename=original_filename,
            package_name=package_name,
            keep_unresolved=False,
            recursive_dlls=OrderedSet(),
            parent_rpaths=OrderedSet(),
        )
    else:
        # Support your platform above, for many platforms the POSIX branch will
        # be working and its parser for "ldd" just need fixes for specialties
        # maybe.
        raise NuitkaNotYetSupported(
            "DLL dependency detection for '%s', please help adding it." % getOS()
        )


def copyDllsUsed(dist_dir, standalone_entry_points, for_c_pgo):
    """Copy the DLLs used into the standalone distribution.

    Args:
        dist_dir: Distribution directory to copy to.
        standalone_entry_points: Entry points of the distribution.
        for_c_pgo: Whether this is the distribution for the C level PGO
            profiling run, which is discarded later, and therefore must not
            register the main binary PDB file for inclusion.
    """

    # Only do ones not ignored
    copy_standalone_entry_points = [
        standalone_entry_point
        for standalone_entry_point in standalone_entry_points[1:]
        if not standalone_entry_point.kind.endswith("_ignored")
        if "copy" in standalone_entry_point.tags
    ]
    main_standalone_entry_point = standalone_entry_points[0]

    if isMacOS():
        fixupBinaryDLLPathsMacOS(
            binary_filename=getNormalizedPathJoin(
                dist_dir, main_standalone_entry_point.dest_path
            ),
            package_name=main_standalone_entry_point.package_name,
            original_location=main_standalone_entry_point.source_path,
            standalone_entry_points=standalone_entry_points,
            removed_dll_paths=getRemovedUsedDllPaths(main_standalone_entry_point),
            dist_dir=dist_dir,
        )

    # After dependency detection, we can change the RPATH for main binary.
    if isRPathUsingTarget():
        main_binary_rpath = "$ORIGIN"

        if isElfTarget():
            # Allow basename based "dlopen()" calls from the program to find
            # copied shared libraries below the distribution root.
            main_binary_rpath = ":".join(
                getStandaloneEntryPointRPATHs(
                    dest_path=standalone_entry_points[0].dest_path,
                    other_entry_points=copy_standalone_entry_points,
                    rpath_mode="dirs",
                )
            )

        setSharedLibraryRPATH(
            getNormalizedPathJoin(dist_dir, standalone_entry_points[0].dest_path),
            main_binary_rpath,
        )

    with withProgressBar(
        stage="Copying used DLLs",
        unit="DLL",
        total=len(copy_standalone_entry_points),
    ):
        # Copy symlinks last, so their targets are present in the distribution,
        # and the symlinks can be preserved, rather than being dereferenced.
        for standalone_entry_point in sorted(
            copy_standalone_entry_points,
            key=lambda standalone_entry_point: os.path.islink(
                standalone_entry_point.source_path
            ),
        ):
            reportProgressBar(standalone_entry_point.dest_path)

            copyDllFile(
                source_path=standalone_entry_point.source_path,
                dist_dir=dist_dir,
                dest_path=standalone_entry_point.dest_path,
                executable=standalone_entry_point.executable,
                other_entry_points=copy_standalone_entry_points,
            )

            if isMacOS():
                binary_filename = getNormalizedPathJoin(
                    dist_dir, standalone_entry_point.dest_path
                )

                if not isLink(binary_filename):
                    fixupBinaryDLLPathsMacOS(
                        binary_filename=binary_filename,
                        package_name=standalone_entry_point.package_name,
                        original_location=standalone_entry_point.source_path,
                        standalone_entry_points=standalone_entry_points,
                        removed_dll_paths=getRemovedUsedDllPaths(
                            standalone_entry_point
                        ),
                        dist_dir=dist_dir,
                    )

    if isMacOS():
        # Some dependencies, e.g. copied libpython variants, are only fully
        # resolvable once their standalone copies exist already.
        fixupBinaryDLLPathsMacOS(
            binary_filename=getNormalizedPathJoin(
                dist_dir, main_standalone_entry_point.dest_path
            ),
            package_name=main_standalone_entry_point.package_name,
            original_location=main_standalone_entry_point.source_path,
            standalone_entry_points=standalone_entry_points,
            removed_dll_paths=getRemovedUsedDllPaths(main_standalone_entry_point),
            dist_dir=dist_dir,
        )

    onCopiedDLLs(
        dist_dir=dist_dir,
        standalone_entry_points=copy_standalone_entry_points,
    )

    if not for_c_pgo:
        addIncludedPdbFile(main_standalone_entry_point)

    return main_standalone_entry_point, copy_standalone_entry_points


def signDistributionMacOS(
    dist_dir, data_file_paths, main_standalone_entry_point, copy_standalone_entry_points
):
    # Make all top level directories symlinks for signing issues with MacOS
    # bundles. Also strip all extended attributes. This is complex, because we
    # also need to handle the need to symlink and track information.

    filenames_to_make_writable = getFileList(dist_dir) + getSubDirectories(dist_dir)
    translations = ()
    framework_paths = ()

    with withMadeWritableFileMode(filenames_to_make_writable):
        # spell-checker: ignore xattr
        executeToolChecked(
            logger=inclusion_logger,
            command=("/usr/bin/xattr", "-cr", dist_dir),
            absence_message="needs 'xattr' to remove extended attributes",
        )

        if shallCreateAppBundle():
            translations, framework_paths = _relocateMacOSAppBundleDirectories(
                dist_dir=dist_dir, data_file_paths=data_file_paths
            )

    addMacOSCodeSignature(
        filenames=_getMacOSCodeSigningPaths(
            dist_dir=dist_dir,
            data_file_paths=data_file_paths,
            translations=translations,
            framework_paths=framework_paths,
            main_standalone_entry_point=main_standalone_entry_point,
            copy_standalone_entry_points=copy_standalone_entry_points,
        ),
        entitlements_filename=createEntitlementsInfoFile(),
    )


def _translateMacOSCodeSigningPath(path, translations):
    for old_path, new_path in translations:
        if path == old_path:
            return new_path

        path = path.replace(old_path + "/", new_path + "/", 1)

    return path


def _getMacOSNotSignableDirectoryPart(filename):
    result = []

    for part in os.path.dirname(filename).split("/"):
        result.append(part)
        if "." in part:
            return "/".join(result)

    return None


def _relocateMacOSAppBundleDirectories(dist_dir, data_file_paths):
    app_path = getNormalizedPathJoin(dist_dir, "..", "..")
    frameworks_dir = getNormalizedPathJoin(dist_dir, "..", "Frameworks")
    resources_dir = getNormalizedPathJoin(dist_dir, "..", "Resources")

    translations = OrderedSet()
    symlinks = OrderedSet()

    for data_file_path in sorted(data_file_paths, key=len):
        data_file_path = _translateMacOSCodeSigningPath(data_file_path, translations)

        inside_path = relpath(data_file_path, start=app_path)

        if not inside_path.startswith("Contents/MacOS"):
            continue

        not_signable_part = _getMacOSNotSignableDirectoryPart(inside_path)
        if not_signable_part is None:
            continue

        filename = not_signable_part[len("Contents/MacOS/") :]
        not_signable_path = getNormalizedPathJoin(app_path, not_signable_part)
        if filename.endswith(".framework"):
            relocated_path = getNormalizedPathJoin(frameworks_dir, filename)
            symlink_target = getNormalizedPathJoin("..", "Frameworks", filename)
        else:
            relocated_path = getNormalizedPathJoin(resources_dir, filename)
            symlink_target = getNormalizedPathJoin("..", "Resources", filename)

        if relocated_path in symlinks:
            continue

        makePath(os.path.dirname(relocated_path))
        os.rename(not_signable_path, relocated_path)

        for _i in range(filename.count("/")):
            symlink_target = getNormalizedPathJoin("..", symlink_target)

        os.symlink(symlink_target, not_signable_path)

        symlinks.add(relocated_path)
        translations.add((not_signable_path, relocated_path))

    return translations, normalizeMacOSFrameworkBundleLayouts(
        frameworks_dir=frameworks_dir
    )


def _getMacOSCodeSigningPaths(
    dist_dir,
    data_file_paths,
    translations,
    framework_paths,
    main_standalone_entry_point,
    copy_standalone_entry_points,
):
    filenames_to_sign = OrderedSet()

    for filename in [
        getNormalizedPathJoin(dist_dir, standalone_entry_point.dest_path)
        for standalone_entry_point in [main_standalone_entry_point]
        + copy_standalone_entry_points
    ] + data_file_paths:
        filename = _translateMacOSCodeSigningPath(filename, translations)

        if not os.path.exists(filename):
            continue

        if framework_paths and isFilenameBelowPath(
            path=framework_paths, filename=filename
        ):
            continue

        if "/_CodeSignature/" in filename:
            continue

        filenames_to_sign.add(filename)

    for framework_path in sorted(framework_paths, key=len, reverse=True):
        if os.path.exists(framework_path):
            filenames_to_sign.add(framework_path)

    return filenames_to_sign


_excluded_system_dlls = set()


def _reduceToPythonPath(used_dll_paths):
    """Remove DLLs outside of Python installation and program directories.

    DLLs found in the MSVC Redist folder are kept regardless.
    """

    kept_used_dll_paths = OrderedSet()
    removed_dll_paths = OrderedSet()

    for dll_filename in used_dll_paths:
        if classifyDllPath(dll_filename) in ("inside", "vc_redist"):
            kept_used_dll_paths.add(dll_filename)
        else:
            if dll_filename not in _excluded_system_dlls:
                _excluded_system_dlls.add(dll_filename)
                inclusion_logger.debug("Not including system DLL '%s'" % dll_filename)

            removed_dll_paths.add(dll_filename)

    return kept_used_dll_paths, removed_dll_paths


_removed_dll_usages = {}


def getRemovedUsedDllsInfo():
    return _removed_dll_usages.items()


def getRemovedUsedDllPaths(standalone_entry_point):
    removed_dll_info = _removed_dll_usages.get(standalone_entry_point)

    if removed_dll_info is None:
        return ()
    else:
        _reason, removed_dll_paths = removed_dll_info
        return removed_dll_paths


def _detectUsedDLLs(standalone_entry_point, source_dir):
    # TODO: We are handling a bunch of cases here, but also some special cases,
    # that should live elsewhere.
    # pylint: disable=too-many-branches,too-many-locals

    if standalone_entry_point.module_name is not None:
        # For Linux Pythons, there can be DLLs to pick up from the system.
        if (
            not isWin32Windows()
            and not isMacOS()
            and isStandardLibraryPath(standalone_entry_point.source_path)
        ):
            allow_outside_dependencies = True
        else:
            allow_outside_dependencies = decideAllowOutsideDependencies(
                standalone_entry_point.module_name
            )
    else:
        allow_outside_dependencies = False

    binary_filename = standalone_entry_point.source_path
    try:
        used_dll_paths = _detectBinaryDLLs(
            is_main_executable=standalone_entry_point.kind == "executable",
            source_dir=source_dir,
            original_filename=standalone_entry_point.source_path,
            binary_filename=binary_filename,
            package_name=standalone_entry_point.package_name,
            use_path=allow_outside_dependencies,
            use_cache=not shallNotUseDependsExeCachedResults(),
            update_cache=not shallNotStoreDependsExeCachedResults(),
        )
    except NuitkaForbiddenDLLEncounter:
        inclusion_logger.info(
            "Not including due to forbidden DLL '%s'." % binary_filename
        )
    except (RuntimeError, Exception) as e:
        inclusion_logger.warning(
            """\
Error, cannot detect used DLLs for DLL '%s' in package '%s' due to: %s"""
            % (binary_filename, standalone_entry_point.package_name, str(e))
        )

        raise
    else:
        # Plugins generally decide if they allow dependencies from the outside
        # based on the package name.

        if standalone_entry_point.module_name is not None and used_dll_paths:
            module_name, _module_filename, _kind, finding = locateModule(
                standalone_entry_point.module_name, parent_package=None, level=0
            )

            # Make sure we are not surprised here.
            assert module_name == standalone_entry_point.module_name, (
                module_name,
                "!=",
                standalone_entry_point.module_name,
            )
            assert finding == "absolute", standalone_entry_point.module_name

            if not allow_outside_dependencies:
                used_dll_paths, removed_dll_paths = _reduceToPythonPath(
                    used_dll_paths=used_dll_paths
                )

                if removed_dll_paths:
                    _removed_dll_usages[standalone_entry_point] = (
                        "no outside dependencies allowed for '%s'"
                        % standalone_entry_point.module_name,
                        removed_dll_paths,
                    )

        # Lets be sure of this
        assert type(used_dll_paths) is OrderedSet, type(used_dll_paths)

        # Allow plugins can prevent inclusion, this may discard things from
        # used_dlls through its return value.
        removed_dlls = removeDllDependencies(
            dll_filename=binary_filename, dll_filenames=OrderedSet(used_dll_paths)
        )
        used_dll_paths = used_dll_paths - removed_dlls

        for used_dll_path in used_dll_paths:
            # Ignore frameworks dependencies on macOS, we don't add those automatically.
            if isMacOS() and getIncludedFrameworkDistPathFromSourcePath(used_dll_path):
                continue

            extension_standalone_entry_point = getIncludedExtensionModule(used_dll_path)
            if extension_standalone_entry_point is not None:
                # Sometimes an extension module is used like a DLL, make sure to
                # remove it as a DLL then, there is no value in keeping those. Need
                # to keep it's destination path from that extension module then.
                dest_path = extension_standalone_entry_point.dest_path
            elif (
                standalone_entry_point.package_name is not None
                and standalone_entry_point.package_name.hasOneOfNamespaces(
                    "openvino",
                    "av",
                )
            ):
                # These packages load DLLs from a directory that they discover
                # at runtime, so an already included DLL must not be duplicated
                # elsewhere, where it could be found instead and break loading.
                # spell-checker: ignore openvino

                existing_entry_point = getStandaloneEntryPointForSourceFileAnyPackage(
                    source_path=used_dll_path,
                )

                if existing_entry_point is not None:
                    dest_path = existing_entry_point.dest_path
                elif areInSamePaths(binary_filename, used_dll_path):
                    # TODO: If used by a DLL from the same folder, put it there,
                    # otherwise top level, but for now this is limited to a few cases
                    # where required that way (openvino) or known to be good only (av),
                    # because it broke other things.
                    dest_path = getNormalizedPathJoin(
                        os.path.dirname(standalone_entry_point.dest_path),
                        os.path.basename(used_dll_path),
                    )
                else:
                    dest_path = os.path.basename(used_dll_path)
            else:
                existing_entry_point = getStandaloneEntryPointForSourceFile(
                    source_path=used_dll_path,
                    package_name=standalone_entry_point.package_name,
                )

                if existing_entry_point is None:
                    dest_path = os.path.basename(used_dll_path)
                else:
                    dest_path = existing_entry_point.dest_path

            dll_entry_point = makeDllEntryPoint(
                logger=inclusion_logger,
                source_path=used_dll_path,
                dest_path=dest_path,
                module_name=standalone_entry_point.module_name,
                package_name=standalone_entry_point.package_name,
                reason="Used by '%s'" % standalone_entry_point.dest_path,
            )

            addIncludedEntryPoint(dll_entry_point)


def detectUsedDLLs(standalone_entry_points, source_dir):
    with withProgressBar(
        stage="Detecting used DLLs",
        unit="DLL",
        total=len(standalone_entry_points),
    ):
        for standalone_entry_point in standalone_entry_points:
            reportProgressBar(standalone_entry_point.dest_path)

            _detectUsedDLLs(
                standalone_entry_point=standalone_entry_point, source_dir=source_dir
            )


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
