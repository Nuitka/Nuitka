#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nuitka distutils integration."""

import distutils.command.build  # pylint: disable=I0021,import-error,no-name-in-module
import distutils.command.install  # pylint: disable=I0021,import-error,no-name-in-module
import os
import sys

import wheel.bdist_wheel  # pylint: disable=I0021,import-error,no-name-in-module

from nuitka.containers.OrderedSets import OrderedSet
from nuitka.importing.Importing import (
    addMainScriptDirectory,
    decideModuleSourceRef,
    flushImportCache,
    locateModule,
)
from nuitka.options.BuildPackageCommon import convertNuitkaOption
from nuitka.options.CommandLineOptionsTools import splitShellPattern
from nuitka.plugins.Plugins import setupHooks
from nuitka.reports.CompilationReportReader import (
    getEmbeddedDataFilenames,
    parseCompilationReport,
)
from nuitka.Tracing import wheel_logger
from nuitka.utils.Execution import check_call, getEnvironmentWithPathAdded
from nuitka.utils.FileOperations import (
    deleteFile,
    getFileList,
    getNormalizedAbsolutePath,
    getNormalizedPathJoin,
    getUserInputNormalizedPath,
    listDir,
    renameFile,
)
from nuitka.utils.Importing import hasPackageDirFilename
from nuitka.utils.Json import writeJsonToFile, writeJsonToFilename
from nuitka.utils.ModuleNames import ModuleName
from nuitka.utils.Toml import loadToml
from nuitka.utils.Utils import getArchitecture, isMacOS


def setupNuitkaDistutilsCommands(dist, keyword, value):
    # If the user project setup.py includes the key "build_with_nuitka=True" all
    # build operations (build, bdist_wheel, install etc) will run via Nuitka.
    # pylint: disable=unused-argument
    # spell-checker: ignore cmdclass

    if not value:
        return

    dist.cmdclass = dist.cmdclass or {}  # Ensure is a dict
    dist.cmdclass["build"] = build
    dist.cmdclass["install"] = install
    dist.cmdclass["bdist_wheel"] = bdist_nuitka


# Class name enforced by distutils, must match the command name.
# Required by distutils, used as command name, pylint: disable=invalid-name
class build(distutils.command.build.build):
    # pylint: disable=attribute-defined-outside-init
    def run(self):
        # Plugins are considered during location of modules, so we need that
        # setup done.
        setupHooks()

        wheel_logger.info("Specified packages: %s." % self.distribution.packages)
        wheel_logger.info("Specified modules: %s." % self.distribution.py_modules)

        self.compile_packages = self.distribution.packages or []
        self.py_modules = self.distribution.py_modules or []

        # Determine impact from entry points, might have to add modules from
        # there.
        self.script_module_names = OrderedSet()
        if self.distribution.entry_points is not None:
            for group, script_specs in self.distribution.entry_points.items():
                for script_spec in script_specs:
                    # Catch all the things.
                    try:
                        script_module_name = (
                            script_spec.split("=", 1)[1].strip().split(":")[0]
                        )
                    except Exception as e:  # pylint: disable=broad-exception-caught
                        wheel_logger.warning(
                            "Problem parsing '%s' script specification in '%s' due to %s"
                            % (script_spec, group, e)
                        )

                    self.script_module_names.add(ModuleName(script_module_name))

        if not self.compile_packages and not self.py_modules:
            return wheel_logger.sysexit(
                "No modules or packages specified, aborting. Did you provide packages in 'setup.cfg' or 'setup.py'?"
            )

        # Allow to dump what we found, so it can be used for other purposes.
        dump_filename = os.getenv("NUITKA_DUMP_BUILD_CONFIG")
        if dump_filename:
            if dump_filename != "-":
                dump_filename = getUserInputNormalizedPath(dump_filename)

            self._dumpBuildConfiguration(dump_filename)
            return

        # Python2 does not allow super on this old style class, so hard code the
        # name.
        distutils.command.build.build.run(self)

        self._build(getNormalizedAbsolutePath(self.build_lib))

    def _dumpBuildConfiguration(self, dump_filename):
        # pylint: disable=too-many-branches,too-many-locals
        # We need to search in the build directory preferably, because that is where
        # the modification of sources happens.
        project_dir = os.getenv("NUITKA_PROJECT_DIR")
        if project_dir:
            project_dir = getUserInputNormalizedPath(project_dir)
        else:
            project_dir = os.getcwd()

        if self.distribution.package_dir and "" in self.distribution.package_dir:
            main_package_dir = getNormalizedPathJoin(
                project_dir,
                getUserInputNormalizedPath(self.distribution.package_dir.get("")),
            )
        else:
            main_package_dir = project_dir

        addMainScriptDirectory(main_package_dir)

        nuitka_command = []

        package_name_names = []

        for is_package, module_name in self._findBuildTasks(
            build_lib=None, nofollow_patterns=()
        ):
            if is_package:
                nuitka_command.append("--include-package=%s" % module_name.asString())
                package_name_names.append(module_name.asString())
            else:
                nuitka_command.append("--include-module=%s" % module_name.asString())

        if self.distribution.entry_points:
            for script_spec in self.distribution.entry_points.get(
                "console_scripts", []
            ):
                nuitka_command.append("--main-entry-point=%s" % script_spec)

        if self.distribution.scripts:
            for script in self.distribution.scripts:
                nuitka_command.append(
                    "--main=%s"
                    % getNormalizedPathJoin(
                        project_dir, getUserInputNormalizedPath(script)
                    )
                )

        if self.distribution.package_data:
            for package_name, patterns in self.distribution.package_data.items():
                # These apply to all packages.
                if package_name in ("", "*"):
                    for package_name in package_name_names:
                        for pattern in patterns:
                            nuitka_command.append(
                                "--include-package-data=%s:%s"
                                % (
                                    package_name,
                                    pattern,
                                )
                            )
                else:
                    for pattern in patterns:
                        nuitka_command.append(
                            "--include-package-data=%s:%s" % (package_name, pattern)
                        )

        if self.distribution.data_files:
            for dest_dir, src_files in self.distribution.data_files:
                for src_file in src_files:
                    src_file = getUserInputNormalizedPath(src_file)

                    # Make source absolute if it isn't
                    if not os.path.isabs(src_file):
                        src_file_abs = getNormalizedPathJoin(project_dir, src_file)
                    else:
                        src_file_abs = src_file

                    # Destination is relative to the output directory structure
                    target = os.path.join(dest_dir, os.path.basename(src_file))
                    nuitka_command.append(
                        "--include-data-file=%s=%s" % (src_file_abs, target)
                    )

        nuitka_command.append("--output-folder-name=%s" % self.distribution.get_name())

        if self.distribution.install_requires:
            for req in self.distribution.install_requires:
                nuitka_command.append("--project-requires=%s" % req)

        result = {
            "package_dir": self.distribution.package_dir,
            "arguments": nuitka_command,
            "project_name": self.distribution.get_name(),
        }

        if dump_filename == "-":
            writeJsonToFile(sys.stdout, result, indent=4)
        else:
            writeJsonToFilename(dump_filename, result)

        sys.exit(0)

    @staticmethod
    def _splitWheelNamespacePackages(build_lib, py_packages, py_modules):
        regular_packages = []
        namespace_packages = []
        modules = set(py_modules)

        for package_name in py_packages:
            package_dir = getNormalizedPathJoin(build_lib, package_name.asPath())

            if not os.path.isdir(package_dir):
                wheel_logger.info(
                    "Skipping '%s' because build_py copied no files for it."
                    % package_name
                )
                continue

            if hasPackageDirFilename(package_dir):
                regular_packages.append(package_name)
            else:
                # PEP 420 permits independently distributed portions in the same namespace.
                namespace_packages.append(package_name)
                for filename, basename in listDir(package_dir):
                    if basename.endswith(".py") and os.path.isfile(filename):
                        modules.add(package_name.getChildNamed(basename[:-3]))

        return regular_packages, sorted(modules), namespace_packages

    def _filterWheelNamespaceTasks(
        self, build_lib, py_packages, py_modules, nofollow_patterns
    ):
        py_packages, py_modules, namespace_packages = self._splitWheelNamespacePackages(
            build_lib=build_lib, py_packages=py_packages, py_modules=py_modules
        )

        def skipNamespaceTask(module_name):
            return (
                module_name.hasOneOfNamespaces(namespace_packages)
                and module_name.matchesToShellPatterns(nofollow_patterns).is_match
            )

        py_packages = [p for p in py_packages if not skipNamespaceTask(p)]
        py_modules = [m for m in py_modules if not skipNamespaceTask(m)]

        return py_packages, py_modules

    def _findBuildTasks2(self, build_lib, nofollow_patterns):
        """Return (is_package, module_name) tasks without overlapping roots."""

        builds = []

        # Namespace packages can use / rather than dots.
        py_packages = [
            ModuleName(m.replace("/", ".")) for m in sorted(set(self.compile_packages))
        ]
        py_modules = [ModuleName(m) for m in sorted(set(self.py_modules))]

        for script_module_name in self.script_module_names:
            script_module_filename = locateModule(
                module_name=script_module_name, parent_package=None, level=0
            )[1]

            if script_module_filename is None:
                return wheel_logger.sysexit(
                    "Error, failed to locate script containing module '%s'"
                    % script_module_name
                )

            # Decide package or module.
            (
                _main_added,
                is_package,
                _is_namespace,
                _source_ref,
                _source_filename,
            ) = decideModuleSourceRef(
                filename=script_module_filename,
                module_name=script_module_name,
                is_main=False,
                is_fake=False,
                logger=wheel_logger,
            )

            if is_package:
                py_packages.append(script_module_name)
            else:
                py_modules.append(script_module_name)

        if build_lib is not None:
            py_packages, py_modules = self._filterWheelNamespaceTasks(
                build_lib=build_lib,
                py_packages=py_packages,
                py_modules=py_modules,
                nofollow_patterns=nofollow_patterns,
            )

        # Plain modules if they are not in packages to build.
        builds.extend(
            (False, current_module)
            for current_module in py_modules
            if not current_module.hasOneOfNamespaces(py_packages)
        )

        while py_packages:
            current_package = min(py_packages)

            py_packages = [
                p for p in py_packages if not p.hasNamespace(current_package)
            ]
            builds.append((True, current_package))

        return builds

    def _findBuildTasks(self, build_lib, nofollow_patterns):
        builds = self._findBuildTasks2(
            build_lib=build_lib, nofollow_patterns=nofollow_patterns
        )
        result = []

        for _is_package, module_name_orig in builds:
            _module_name, main_filename, module_kind, finding = locateModule(
                module_name=module_name_orig,
                parent_package=None,
                level=0,
            )

            if os.path.isdir(main_filename):
                if not getFileList(main_filename, only_suffixes=(".py",)):
                    wheel_logger.info(
                        "Skipping '%s' from Nuitka compilation due to containing no Python code."
                        % module_name_orig
                    )
                    continue

            # Handle extension modules already compiled. They are either to be replaced, or
            # they are included as they are, because there is no source, then the task can
            # be skipped.
            if module_kind == "extension":
                main_filename_away = main_filename + ".away"
                renameFile(main_filename, main_filename_away)

                flushImportCache()

                _module_name, main_filename, module_kind, finding = locateModule(
                    module_name=module_name_orig,
                    parent_package=None,
                    level=0,
                )

                if finding != "not-found":
                    deleteFile(main_filename_away, must_exist=True)
                else:
                    renameFile(main_filename_away, main_filename)
                    continue

            result.append((_is_package, module_name_orig))

        return result

    @staticmethod
    def _parseOptionsEntry(option, value):
        if option == "build_with_nuitka":
            return

        if type(value) is tuple and len(value) == 2 and value[0] == "setup.py":
            value = value[1]

        for result in convertNuitkaOption(option, value):
            yield result

    def _getWheelOptions(self):
        options = []

        toml_filename = os.getenv("NUITKA_TOML_FILE")
        if toml_filename:
            toml_filename = getUserInputNormalizedPath(toml_filename)

            toml_options = loadToml(toml_filename)

            for option, value in toml_options.get("nuitka", {}).items():
                options.extend(self._parseOptionsEntry(option, value))

            for option, value in toml_options.get("tool", {}).get("nuitka", {}).items():
                options.extend(self._parseOptionsEntry(option, value))

        if "nuitka" in self.distribution.command_options:
            for option, value in self.distribution.command_options["nuitka"].items():
                options.extend(self._parseOptionsEntry(option, value))

        return options

    def _getWheelBuildOptions(self):
        wheel_options = self._getWheelOptions()
        nofollow_patterns = ["*.tests"]
        macos_target_arch = None

        for option in wheel_options:
            if option.startswith("--nofollow-import-to="):
                nofollow_patterns.extend(splitShellPattern(option.split("=", 1)[1]))
            elif option.startswith("--macos-target-arch="):
                macos_target_arch = option.split("=", 1)[1]

        if (
            isMacOS()
            and macos_target_arch is not None
            and macos_target_arch != getArchitecture()
        ):
            return wheel_logger.sysexit(
                "Cannot cross compile macOS wheels; use Python running with architecture '%s'."
                % macos_target_arch
            )

        return wheel_options, nofollow_patterns

    @staticmethod
    def _getWheelModuleOptions(wheel_options, module_name, package_name):
        """Return compiler options and report filename with cleanup flag."""
        options = list(wheel_options)
        force_namespace_option = "--module-force-namespace=%s" % (
            package_name.asString() if package_name is not None else ""
        )

        for option in options:
            if option.startswith(("--standalone", "--onefile", "--mode=")):
                return wheel_logger.sysexit(
                    "Cannot specify mode in options when building wheels."
                )

            if (
                option.startswith("--module-force-namespace")
                and option != force_namespace_option
            ):
                return wheel_logger.sysexit(
                    "Wheel module '%s' requires '%s', conflicting with '%s'."
                    % (module_name, force_namespace_option, option)
                )

        if force_namespace_option not in options:
            options.append(force_namespace_option)

        report_filename = None
        for option in options:
            if option.startswith("--report="):
                report_filename = getUserInputNormalizedPath(option.split("=", 1)[1])

        if report_filename is None:
            options.append("--report=compilation-report.xml")
            report_filename = "compilation-report.xml"
            delete_report = True
        else:
            delete_report = False

        return options, (report_filename, delete_report)

    def _buildWheelModule(self, build_task, build_lib, main_package_dir, wheel_options):
        is_package, module_name = build_task

        # Nuitka wants the main package by filename, probably we should stop
        # needing that.
        module_name, main_filename, _module_kind, finding = locateModule(
            module_name=module_name,
            parent_package=None,
            level=0,
        )

        package_name = module_name.getPackageName()

        assert finding == "absolute", finding

        if package_name is not None:
            output_dir = os.path.join(build_lib, package_name.asPath())
        else:
            output_dir = build_lib

        options, report_info = self._getWheelModuleOptions(
            wheel_options=wheel_options,
            module_name=module_name,
            package_name=package_name,
        )

        command = [
            sys.executable,
            "-m",
            "nuitka",
            "--mode=%s" % ("package" if is_package else "module"),
            "--enable-plugin=pylint-warnings",
            "--output-dir=%s" % output_dir,
            "--nofollow-import-to=*.tests",
            "--nowarn-mnemonic=compiled-package-hidden-by-package",
            "--remove-output",
            # Note: For when we are debugging module mode of Nuitka, not for general use.
            # "--debug",
            # "--trace",
            # "--python-flag=-v"
        ]
        command.extend(options)
        del options

        command.append(main_filename)

        wheel_logger.info(
            "Building: '%s' with command '%s'" % (module_name.asString(), command)
        )

        check_call(
            command,
            cwd=build_lib,
            env=getEnvironmentWithPathAdded(
                "PYTHONPATH", main_package_dir, prefix=True
            ),
        )

        wheel_logger.info(
            "Finished compilation of '%s'." % module_name.asString(), style="green"
        )

        return report_info

    @staticmethod
    def _cleanupWheelBuildFiles(build_lib, embedded_data_files):
        for filename in getFileList(
            build_lib, only_suffixes=(".py", ".pyw", ".pyc", ".pyo")
        ):
            deleteFile(filename, must_exist=True)

        for filename in embedded_data_files:
            deleteFile(filename, must_exist=True)

    def _build(self, build_lib):
        old_dir = os.getcwd()

        os.chdir(build_lib)

        if self.distribution.package_dir and "" in self.distribution.package_dir:
            main_package_dir = getNormalizedPathJoin(
                build_lib,
                getUserInputNormalizedPath(self.distribution.package_dir.get("")),
            )
        else:
            main_package_dir = getNormalizedAbsolutePath(build_lib)

        addMainScriptDirectory(main_package_dir)

        embedded_data_files = set()
        wheel_options, nofollow_patterns = self._getWheelBuildOptions()

        for build_task in self._findBuildTasks(
            build_lib=build_lib, nofollow_patterns=nofollow_patterns
        ):
            report_filename, delete_report = self._buildWheelModule(
                build_task=build_task,
                build_lib=build_lib,
                main_package_dir=main_package_dir,
                wheel_options=wheel_options,
            )

            report = parseCompilationReport(report_filename)

            embedded_data_files.update(getEmbeddedDataFilenames(report))

            if delete_report:
                deleteFile(report_filename, must_exist=True)

        self.build_lib = build_lib

        self._cleanupWheelBuildFiles(
            build_lib=build_lib, embedded_data_files=embedded_data_files
        )

        os.chdir(old_dir)


# Required by distutils, used as command name, pylint: disable=invalid-name
class install(distutils.command.install.install):
    # False alarm on Python 3.11, needed on Python 3.12+ where distutils is no
    # longer stdlib, pylint: disable=I0021,attribute-defined-outside-init
    def finalize_options(self):
        distutils.command.install.install.finalize_options(self)
        # Ensure the "purelib" folder is not used
        # spell-checker: ignore platlib,purelib
        self.install_lib = self.install_platlib


# Required by distutils, used as command name, pylint: disable=invalid-name
class bdist_nuitka(wheel.bdist_wheel.bdist_wheel):
    def initialize_options(self):
        # Register the command class overrides above
        dist = self.distribution
        dist.cmdclass = dist.cmdclass or {}  # Ensure is a dict
        dist.cmdclass["build"] = build
        dist.cmdclass["install"] = install

        wheel.bdist_wheel.bdist_wheel.initialize_options(self)

    # pylint: disable=attribute-defined-outside-init
    def finalize_options(self):
        wheel.bdist_wheel.bdist_wheel.finalize_options(self)
        # Force module to use correct platform in name
        self.root_is_pure = False

    def get_tag(self):
        impl_tag, abi_tag, plat_tag = wheel.bdist_wheel.bdist_wheel.get_tag(self)

        # The interpreter may be universal even when the compiled wheel has
        # only one architecture. Keep wheel's minimum macOS version intact.
        if (
            isMacOS()
            and not self.plat_name_supplied
            and plat_tag.startswith("macosx_")
            and plat_tag.endswith("_universal2")
        ):
            plat_tag = plat_tag.rsplit("_", 1)[0] + "_" + getArchitecture()

        return impl_tag, abi_tag, plat_tag

    # virtual method name, spell-checker: ignore wheelfile
    def write_wheelfile(self, wheelfile_base, generator=None):
        if generator is None:
            from nuitka.Version import getNuitkaVersion

            generator = "Nuitka (%s)" % getNuitkaVersion()

        wheel.bdist_wheel.bdist_wheel.write_wheelfile(
            self, wheelfile_base=wheelfile_base, generator=generator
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
