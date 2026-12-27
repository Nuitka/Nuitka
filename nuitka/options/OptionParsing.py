#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Command line options of Nuitka.

These provide only the optparse options to use, and the mechanic to actually
do it, but updating and checking module "nuitka.Options" values is not in
the scope, to make sure it can be used without.

Note: This is using "optparse", because "argparse" is only Python 2.7 and
higher, and we still support Python 2.6 due to the RHELs still being used,
and despite the long deprecation, it's in every later release, and actually
pretty good.
"""

import os
import re
import sys
from string import Formatter

from nuitka.PythonFlavors import getPythonFlavorName
from nuitka.PythonVersions import (
    displayRecommendedVersion,
    isPythonIdentifier,
    isPythonWithGil,
    python_version_full_str,
    python_version_str,
)
from nuitka.utils.FileOperations import (
    getFileContentByLine,
    getUserInputNormalizedPath,
    stripFileContentsBOM,
)
from nuitka.utils.InlineCopies import importFromInlineCopy
from nuitka.utils.Utils import (
    getArchitecture,
    getLinuxDistribution,
    getOS,
    getWindowsRelease,
    isLinux,
    isMacOS,
    isWin32OrPosixWindows,
    isWin32Windows,
)
from nuitka.Version import getCommercialVersion, getNuitkaVersion

from .CommandLineOptionsTools import (
    SUPPRESS_HELP,
    getArgumentsBeforeDoubleDash,
    getOptionIndex,
    hasOption,
    makeOptionsParser,
)
from .Experimental import setExperimental


def _getSysArgv():
    # During early startup on Python2, "sys.argv" may not exist yet.
    return getattr(sys, "argv", ["__main__.py"])


def _getNuitkaBinaryName():
    argv = _getSysArgv()

    result = os.path.basename(argv[0])

    if result == "__main__.py":
        result = "%s -m nuitka" % os.path.basename(sys.executable)

    return result


# Indicator if we were called as "nuitka-run" in which case we assume some
# other defaults and work a bit different with parameters.
_nuitka_binary_name = _getNuitkaBinaryName()
is_nuitka_run = _nuitka_binary_name.lower().endswith("-run")

if not is_nuitka_run:
    usage_template = (
        "usage: %s [--mode=compilation_mode] [--run] [options] main_module.py"
    )
else:
    usage_template = "usage: %s [--mode=compilation_mode] [options] main_module.py"


def _handleHelpModes():
    result = False
    argv = _getSysArgv()

    for count, arg in enumerate(argv[1:], start=1):
        if arg == "--":
            break
        if arg in ("--help-all", "--help-plugin", "--help-plugins"):
            result = True
            argv[count] = "--help"
            break
    return result


plugin_help_mode = _handleHelpModes()


if not plugin_help_mode:
    usage_template += """\n
    Note: For general plugin help (they often have their own
    command line options too), consider the output of
    '--help-plugins'."""

parser = makeOptionsParser(usage=usage_template % _nuitka_binary_name, epilog=None)

parser.add_option(
    "--version",
    dest="version",
    action="store_true",
    default=False,
    require_compiling=False,
    help="""\
Show version information and important details for bug reports, then exit. Defaults to off.""",
)

parser.add_option(
    "--recommended-python-version",
    action="store",
    type="choice",
    choices=("supported", "commercial", "working"),
    dest="recommended_python_version_kind",
    default=None,
    require_compiling=False,
    github_action=False,
    help=SUPPRESS_HELP,
)

parser.add_option(
    "--module",
    action="store_true",
    dest="module_mode",
    default=False,
    github_action=False,
    help=SUPPRESS_HELP,
)

parser.add_option(
    "--mode",
    action="store",
    dest="compilation_mode",
    metavar="COMPILATION_MODE",
    choices=(
        "app",
        "app-dist",
        "onefile",
        "standalone",
        "accelerated",
        "module",
        "package",
        "dll",
    ),
    default=None,
    github_action_default="app",
    help="""\
Mode in which to compile. "accelerated" runs in your Python
installation and depends on it. "standalone" creates a folder
with an executable contained to run it. "onefile" creates a
single self extracting executable to deploy. "app" is "onefile"
except on macOS where it creates an app bundle. "app-dist" is
"standalone" except on macOS where it creates an app bundle.
"module" makes an extension module from a single module and
"package" compiles a whole package into an extension module.
"dll" creates a folder with a shared library contained to load
and run from a host program.
Default is 'accelerated'.""",
)

parser.add_option(
    "--standalone",
    action="store_true",
    dest="is_standalone",
    default=False,
    github_action=False,
    help=SUPPRESS_HELP,
)

parser.add_option(
    "--onefile",
    action="store_true",
    dest="is_onefile",
    default=False,
    github_action=False,
    help=SUPPRESS_HELP,
)

parser.add_option(
    "--python-flag",
    action="append_comma",
    dest="python_flags",
    metavar="FLAG",
    default=[],
    help="""\
Python flags to use. Default is what you are using to run Nuitka, this
enforces a specific mode. These are options that also exist to standard
Python executable. Currently supported: "-S" (alias "no_site"),
"static_hashes" (do not use hash randomization), "no_warnings" (do not
give Python run time warnings), "no_unraisable" (do not give Python
unraisable exception output), "-O" (alias "no_asserts"), "no_docstrings"
(do not use doc strings), "-u" (alias "unbuffered"), "isolated" (do not
load outside code), "-P" (alias "safe_path", do not used current directory
in module search) and "-m" (package mode, compile as "package.__main__").
Default empty.""",
)

parser.add_option(
    "--python-debug",
    action="store_true",
    dest="python_debug",
    default=None,
    help="""\
Use debug version or not. Default uses what you are using to run Nuitka, most
likely a non-debug version. Only for debugging and testing purposes.""",
)

parser.add_option(
    "--python-for-scons",
    action="store",
    dest="python_scons",
    metavar="PATH",
    default=None,
    github_action=False,
    help="""\
When compiling with Python 3.4 provide the path of a
Python binary to use for Scons. Otherwise Nuitka can
use what you run Nuitka with, or find Python installation,
e.g. from Windows registry. On Windows, a Python 3.5 or
higher is needed. On non-Windows, a Python 2.6 or 2.7
will do as well.""",
)

parser.add_option(
    "--main",
    "--script-name",
    action="append",
    dest="mains",
    metavar="PATH",
    default=[],
    help="""\
If specified once, this takes the place of the
positional argument, i.e. the filename to compile.
When given multiple times, it enables "multidist"
(see User Manual) it allows you to create binaries
that depending on file name or invocation name.
""",
)

# If specified, this takes the place of a "--main" argument, i.e. a
# filename to compile. The value is "binary_name=module:function" and results in
# generated main program that imports the module and calls the function.
# Default empty.
parser.add_option(
    "--main-entry-point",
    action="append",
    dest="main_entry_points",
    metavar="ENTRY_POINT",
    default=[],
    help=SUPPRESS_HELP,
    github_action=False,
)

parser.add_option(
    "--project",
    action="store_true",
    dest="is_project_mode",
    default=False,
    help="""\
Compile the project in the current directory by extracting configuration
from it. Default is not to use it.""",
)

parser.add_option(
    "--project-requires",
    action="append",
    dest="project_requires",
    default=[],
    github_action=False,
    help=SUPPRESS_HELP,
)

parser.add_option(
    "--project-name",
    action="store",
    dest="project_name",
    default=None,
    help=SUPPRESS_HELP,
)


def getBuildConfigurationOptions(logger):
    # This is a case driven by returns.
    # pylint: disable=too-many-return-statements

    # The project is parsed by the in-container Nuitka, where the project
    # requirements are available. Parsing here would forward conflicting
    # project options such as '--main-entry-point' alongside '--project'.
    if hasOption(sys.argv[1:], "--container=") or not hasOption(
        sys.argv[1:], "--project"
    ):
        return []

    # Auto-detection of Poetry, we want to support that without the user saying so,
    # but only if --project is given.
    if os.path.exists("pyproject.toml"):
        from nuitka.utils.Toml import loadToml

        pyproject_data = loadToml("pyproject.toml")

        if pyproject_data is not None:
            tool_data = pyproject_data.get("tool", {})

            # Check if it is a Poetry project
            if "poetry" in tool_data:
                from .Poetry import getPoetryBuildConfiguration

                return getPoetryBuildConfiguration(
                    logger=logger, pyproject_data=pyproject_data
                )

            build_system_data = pyproject_data.get("build-system", {})
            build_backend = build_system_data.get("build-backend", "")

            # Check if it is a "setuptools" project
            if build_backend in (
                "",
                "setuptools.build_meta",
                "nuitka.distutils.Build",
            ):
                from .BuildPackage import getBuildBackendConfiguration

                return getBuildBackendConfiguration(
                    logger=logger, pyproject_data=pyproject_data
                )

            if build_backend == "uv_build":
                from .UvBuild import getUvBuildConfiguration

                return getUvBuildConfiguration(
                    logger=logger, pyproject_data=pyproject_data
                )

            return logger.sysexit(
                "Error, unrecognized build-backend '%s' in 'pyproject.toml'."
                % build_backend
            )

    # Check if it is old-style "setuptools".
    if os.path.exists("setup.py") or os.path.exists("setup.cfg"):
        from .BuildPackage import getBuildBackendConfiguration

        return getBuildBackendConfiguration(logger=logger, pyproject_data={})

    return logger.sysexit(
        "Error, '--project' requires a 'pyproject.toml', 'setup.py', or 'setup.cfg' file."
    )


# Option for use with GitHub action workflow, where options are read
# from the environment variable with the input values given there.
parser.add_option(
    "--github-workflow-options",
    action="store_true",
    dest="github_workflow_options",
    default=False,
    github_action=False,
    help=SUPPRESS_HELP,  # For use in GitHub Action only.
)

include_group = parser.add_option_group(
    "Control the inclusion of modules and packages in result",
    link="include-section",
)

include_group.add_option(
    "--include-package",
    action="append_shell_pattern",
    dest="include_packages",
    metavar="PACKAGE",
    default=[],
    help="""\
Include a whole package. Give as a Python namespace, e.g. "some_package.sub_package"
and Nuitka will then find it and include it and all the modules found below that
disk location in the binary or extension module it creates, and make it available
for import by the code. To avoid unwanted sub packages, e.g. tests you can e.g. do
this "--nofollow-import-to=*.tests". Default empty.""",
)

include_group.add_option(
    "--include-module",
    action="append_shell_pattern",
    dest="include_modules",
    metavar="MODULE",
    default=[],
    help="""\
Include a single module. Give as a Python namespace, e.g. "some_package.some_module"
and Nuitka will then find it and include it in the binary or extension module
it creates, and make it available for import by the code. Default empty.""",
)

include_group.add_option(
    "--include-plugin-directory",
    action="append_shell_pattern",
    dest="include_extra",
    metavar="DIRECTORY",
    default=[],
    help="""\
Include also the code found in that directory, considering as if
they are each given as a main file. Overrides all other inclusion
options. You ought to prefer other inclusion options, that go by
names, rather than filenames, those find things through being in
"sys.path". This option is for very special use cases only. Can
be given multiple times. Default empty.""",
)

include_group.add_option(
    "--include-plugin-files",
    action="append_shell_pattern",
    dest="include_extra_files",
    metavar="PATTERN",
    default=[],
    help="""\
Include into files matching the PATTERN. Overrides all other follow options.
Can be given multiple times. Default empty.""",
)

include_group.add_option(
    "--prefer-source-code",
    action="store_true",
    dest="prefer_source_code",
    default=None,
    help=SUPPRESS_HELP,
)
include_group.add_option(
    "--no-prefer-source-code",
    action="store_false",
    dest="prefer_source_code",
    default=None,
    help=SUPPRESS_HELP,
)

include_group.add_option(
    "--recompile-extension-modules",
    action="append",
    dest="recompile_extension_modules",
    metavar="PATTERN",
    default=[],
    help="""\
Recompile extension module matching the PATTERN from source. Overrides all other
decision logic except where Nuitka Package Configuration specifies "never" which
we do for cases where it is known to not work. Can be given multiple times.
Default empty.""",
)


del include_group


follow_group = parser.add_option_group("Control the following into imported modules")

follow_group.add_option(
    "--follow-imports",
    action="store_true",
    dest="follow_all",
    default=None,
    help="""\
Descend into all imported modules. Defaults to on in standalone mode, otherwise off.""",
)

follow_group.add_option(
    "--follow-import-to",
    action="append_shell_pattern",
    dest="follow_modules",
    metavar="MODULE_PATTERN",
    default=[],
    help="""\
Follow to that module if used, or if a package, to the whole package. Can be given
multiple times. Default empty.""",
)

follow_group.add_option(
    "--nofollow-import-to",
    action="append_shell_pattern",
    dest="follow_not_modules",
    metavar="MODULE_PATTERN",
    default=[],
    help="""\
Do not follow to that module name even if used, or if a package name, to the
whole package in any case, overrides all other options. This can also contain
patterns, e.g. "*.tests". Can be given multiple times. Default empty.""",
)

follow_group.add_option(
    "--nofollow-imports",
    action="store_false",
    dest="follow_all",
    default=None,
    help="""\
Do not descend into any imported modules at all, overrides all other inclusion
options and not usable for standalone mode. Defaults to off.""",
)

follow_group.add_option(
    "--follow-stdlib",
    action="store_true",
    dest="follow_stdlib",
    default=False,
    help="""\
Also descend into imported modules from standard library. This will increase
the compilation time by a lot and is also not well tested at this time and
sometimes won't work. Defaults to off.""",
)

del follow_group

onefile_group = parser.add_option_group("Onefile options")

onefile_group.add_option(
    "--onefile-tempdir-spec",
    action="store",
    dest="onefile_tempdir_spec",
    metavar="ONEFILE_TEMPDIR_SPEC",
    default=None,
    help="""\
Use this as a folder to unpack to in onefile mode. Defaults to
'{TEMP}/onefile_{PID}_{TIME_US}_{RANDOM}', i.e. user temporary
directory and being non-static it's removed. Use e.g. a string
like '{CACHE_DIR}/{COMPANY}/{PRODUCT}/{VERSION}' which is a good
static cache path, this will then not be removed.""",
)

onefile_group.add_option(
    "--onefile-cache-mode",
    action="store",
    dest="onefile_cached_mode",
    metavar="MODE",
    choices=("auto", "cached", "temporary"),
    default="auto",
    help="""\
This mode is inferred from your use of the spec. If it contains
runtime dependent paths, "auto" resolves to "temporary" which
will make sure to remove the unpacked binaries after execution,
and cached will not remove it and see to reuse its contents
during next execution for faster startup times. Using it also
changes the default tempdir spec to be in the cache directory.
""",
)


onefile_group.add_option(
    "--onefile-child-grace-time",
    action="store",
    dest="onefile_child_grace_time",
    metavar="GRACE_TIME_MS",
    default=None,
    help="""\
When stopping the child, e.g. due to CTRL-C or shutdown, etc. the
Python code gets a "KeyboardInterrupt", that it may handle e.g. to
flush data. This is the amount of time in ms, before the child is
killed in a hard way. The special value 'infinity' disables this
timeout. Unit is ms, and default 5000.""",
)

onefile_group.add_option(
    "--onefile-no-compression",
    action="store_true",
    dest="onefile_no_compression",
    default=False,
    help="""\
When creating the onefile, disable compression of the payload. This is
mostly for debug purposes, or to save time. Default is off.""",
)

onefile_group.add_option(
    "--onefile-as-archive",
    action="store_true",
    dest="onefile_as_archive",
    default=False,
    help=SUPPRESS_HELP,
)

onefile_group.add_option(
    "--onefile-no-dll",
    action="store_true",
    dest="onefile_no_dll",
    default=False,
    help="""\
When creating the onefile, some platforms (Windows currently, if not
using a cached location) default to using DLL rather than an executable
for the Python code. This makes it use an executable in the unpacked
files as well. Default is off.""",
)

onefile_group.add_option(
    "--onefile-resource-mode",
    dest="onefile_resource_mode",
    metavar="MODE",
    default=None,
    environment_variable_name="NUITKA_ONEFILE_RESOURCE_MODE",
    help=SUPPRESS_HELP,
)

del onefile_group

data_group = parser.add_option_group("Data files")

data_group.add_option(
    "--include-package-data",
    action="append_shell_pattern",
    dest="package_data",
    metavar="PACKAGE",
    default=[],
    help="""\
Include data files for the given package name. DLLs and extension modules
are not data files and never included like this. Can use patterns the
filenames as indicated below. Data files of packages are not included
by default, but package configuration can do it.
This will only include non-DLL, non-extension modules, i.e. actual data
files. After a ":" optionally a filename pattern can be given as
well, selecting only matching files. Examples:
"--include-package-data=package_name" (all files)
"--include-package-data=package_name:*.txt" (only certain type)
"--include-package-data=package_name:some_filename.dat (concrete file)
Default empty.""",
)

data_group.add_option(
    "--include-data-files",
    "--include-data-file",
    action="append",
    dest="data_files",
    metavar="PATH_SPEC",
    default=[],
    help="""\
Include data files by filenames in the distribution. There are many
allowed forms. With '--include-data-files=/path/to/file/*.txt=folder_name/some.txt' it
will copy a single file and complain if it's multiple. With
'--include-data-files=/path/to/files/*.txt=folder_name/' it will put
all matching files into that folder. For recursive copy there is a
form with 3 values that '--include-data-files=/path/to/scan=folder_name/=**/*.txt'
that will preserve directory structure. Default empty.""",
)

data_group.add_option(
    "--include-data-dir",
    action="append",
    dest="data_dirs",
    metavar="DIRECTORY",
    default=[],
    help="""\
Include data files from complete directory in the distribution. This is
recursive. Check '--include-data-files' with patterns if you want non-recursive
inclusion. An example would be '--include-data-dir=/path/some_dir=data/some_dir'
for plain copy, of the whole directory. All non-code files are copied, if you
want to use '--noinclude-data-files' option to remove them. Default empty.""",
)

data_group.add_option(
    "--noinclude-data-files",
    action="append",
    dest="data_files_inhibited",
    metavar="PATTERN",
    default=[],
    help="""\
Do not include data files matching the filename pattern given. This is against
the target filename, not source paths. So to ignore a file pattern from package
data for 'package_name' should be matched as 'package_name/*.txt'. Or for the
whole directory simply use 'package_name'. Default empty.""",
)

data_group.add_option(
    "--include-data-files-external",
    "--include-onefile-external-data",
    action="append",
    dest="data_files_external",
    metavar="PATTERN",
    default=[],
    help="""\
Include the specified data file patterns outside of the onefile binary,
rather than on the inside. First files have to be specified as included
with other `--include-*data*` options, and then this refers to target
paths inside the distribution that are then put external to it.
Default empty.""",
)

data_group.add_option(
    "--list-package-data",
    action="store",
    dest="list_package_data",
    metavar="PACKAGE",
    default="",
    require_compiling=False,
    help="""\
Output the data files found for a given package name. Default not done.""",
)

data_group.add_option(
    "--include-raw-dir",
    action="append",
    dest="raw_dirs",
    metavar="DIRECTORY",
    default=[],
    help="""\
Include raw directories completely in the distribution. This is
recursive. Check '--include-data-dir' to use the sane option.
Default empty.""",
)


del data_group

metadata_group = parser.add_option_group("Metadata support")

metadata_group.add_option(
    "--include-distribution-metadata",
    action="append_shell_pattern",
    dest="include_distribution_metadata",
    metavar="DISTRIBUTION",
    default=[],
    help="""\
Include metadata information for the given distribution name. Some packages
check metadata for presence, version, entry points, etc. and without this
option given, it only works when it's recognized at compile time which is
not always happening. This of course only makes sense for packages that are
included in the compilation. Default empty.""",
)

metadata_group.add_option(
    "--list-distribution-metadata",
    action="store_true",
    dest="list_distribution_metadata",
    default=False,
    require_compiling=False,
    help="""\
Output the list of distributions and their details for all packages. Default not done.""",
)


del metadata_group

dll_group = parser.add_option_group("DLL files")

dll_group.add_option(
    "--noinclude-dlls",
    action="append",
    dest="dll_files_inhibited",
    metavar="PATTERN",
    default=[],
    help="""\
Do not include DLL files matching the filename pattern given. This is against
the target filename, not source paths. So ignore a DLL 'someDLL' contained in
the package 'package_name' it should be matched as 'package_name/someDLL.*'.
Default empty.""",
)

dll_group.add_option(
    "--include-windows-runtime-dlls",
    action="store",
    dest="include_windows_runtime_dlls",
    metavar="CHOICE",
    choices=("auto", "yes", "no"),
    default="auto",
    help="""\
Include the Windows C runtime DLLs in the distribution. For onefile, this also
enables static linking of the bootstrap binary. Defaults to 'auto', which
includes them if found.""",
)


dll_group.add_option(
    "--list-package-dlls",
    action="store",
    dest="list_package_dlls",
    metavar="PACKAGE",
    default="",
    require_compiling=False,
    help="""\
Output the DLLs found for a given package name. Default not done.""",
)

dll_group.add_option(
    "--list-package-exe",
    action="store",
    dest="list_package_exe",
    metavar="PACKAGE",
    default="",
    require_compiling=False,
    help="""\
Output the EXEs found for a given package name. Default not done.""",
)


del dll_group

warnings_group = parser.add_option_group("Control the warnings to be given by Nuitka")


warnings_group.add_option(
    "--warn-implicit-exceptions",
    action="store_true",
    dest="warn_implicit_exceptions",
    default=False,
    help="""\
Enable warnings for implicit exceptions detected at compile time.""",
)

warnings_group.add_option(
    "--warn-unusual-code",
    action="store_true",
    dest="warn_unusual_code",
    default=False,
    help="""\
Enable warnings for unusual code detected at compile time.""",
)

warnings_group.add_option(
    "--assume-yes-for-downloads",
    action="store_true",
    dest="assume_yes_for_downloads",
    default=False,
    github_action_default=True,
    help="""\
Allow Nuitka to download external code if necessary, e.g. dependency
walker, ccache, and even gcc on Windows. To disable, redirect input
from nul device, e.g. "</dev/null" or "<NUL:". Default is to prompt.""",
)

warnings_group.add_option(
    "--allow-download-checksum-mismatch",
    action="store_true",
    dest="allow_download_checksum_mismatch",
    default=False,
    help="""\
Allow newly downloaded tools to be used even when their SHA256 checksum does
not match the expected value. This disables an integrity check and should
only be used when the changed download is trusted. Default is to reject it.""",
)


warnings_group.add_option(
    "--update-check",
    action="store",
    type="choice",
    choices=("never", "force", "error", "warning", "info"),
    dest="update_check",
    metavar="MODE",
    default="warning",
    environment_variable_name="NUITKA_UPDATE_CHECK",
    help="""\
Control checking for newer Nuitka releases. Use "never" to disable it,
"force" to bypass the cache once, "error" to make outdated versions abort,
"warning" (default) to warn, or "info" to merely inform. This can also be
controlled with the environment variable 'NUITKA_UPDATE_CHECK'.""",
)


warnings_group.add_option(
    "--nowarn-mnemonic",
    action="append_shell_pattern",
    dest="nowarn_mnemonics",
    metavar="MNEMONIC",
    default=[],
    help="""\
Disable warning for a given mnemonic. These are given to make sure you are aware of
certain topics, and typically point to the Nuitka website. The mnemonic is the part
of the URL at the end, without the HTML suffix. Can be given multiple times and
accepts shell pattern. Default empty.""",
)

del warnings_group


execute_group = parser.add_option_group("Immediate execution after compilation")

execute_group.add_option(
    "--run",
    action="store_true",
    dest="immediate_execution",
    default=is_nuitka_run,
    help="""\
Execute immediately the created binary (or import the compiled module).
Defaults to %s.""" % ("on" if is_nuitka_run else "off"),
)

execute_group.add_option(
    "--debugger",
    "--gdb",
    action="store_true",
    dest="debugger",
    default=None,
    help="""\
Execute inside a debugger, e.g. "gdb" or "lldb" to automatically get a stack trace. The
debugger is automatically chosen unless specified by name with the 'NUITKA_DEBUGGER_CHOICE'
environment variable or the '--debugger-choice' flag. Defaults to off.""",
)

execute_group.add_option(
    "--debugger-choice",
    dest="debugger_choice",
    metavar="DEBUGGER",
    default=None,
    help="""\
Choose the debugger to use.""",
)

del execute_group


container_group = parser.add_option_group("Container options")

container_group.add_option(
    "--container",
    action="store",
    dest="container",
    metavar="CONTAINER_NAME",
    default=None,
    help="""\
Run the compilation inside the named container, building or updating the container if necessary.
The name selects the container file, e.g. "CentOS8". Container files can be provided by plugins.
Only an alternative command is run if '--container-command' is given. Defaults to off.""",
)

container_group.add_option(
    "--list-containers",
    action="store_true",
    dest="list_containers",
    default=False,
    require_compiling=False,
    github_action=False,
    help="List the names of available containers and exit.",
)

container_group.add_option(
    "--container-command",
    action="store",
    dest="container_command",
    metavar="COMMAND",
    default=None,
    require_compiling=False,
    help="""\
Command to execute inside the container selected with '--container' instead of compiling the
program. Defaults to compiling the program inside the container.""",
)

container_group.add_option(
    "--container-requirements",
    action="append",
    dest="container_requirements",
    metavar="REQUIREMENTS",
    default=[],
    help="""\
Install requirements with pip inside the container before compiling. Can be given multiple
times, e.g. "lxml" or "-r requirements.txt". This enables network access for the container
run. Defaults to nothing.""",
)

container_group.add_option(
    "--container-wheels-dir",
    action="store",
    dest="container_wheels_dir",
    metavar="DIRECTORY",
    default=None,
    help="""\
Directory with wheel files to install with pip inside the container before compiling, e.g. for
packages that cannot be built there. The directory is mounted at "/Nuitka-wheels". This enables
network access for the container run. Defaults to nothing.""",
)

container_group.add_option(
    "--container-python-version",
    action="store",
    dest="container_python_version",
    metavar="VERSION",
    default=None,
    help="""\
Python version to build inside the container, e.g. "3.12.3". Defaults to the version running
Nuitka. Use "container" to keep the container's Python.""",
)

container_group.add_option(
    "--container-no-build",
    action="store_true",
    dest="container_no_build",
    default=False,
    help="""\
Do not update the container before using it, use it as it is. Defaults to off.""",
)

container_group.add_option(
    "--container-podman-path",
    action="store",
    dest="container_podman_path",
    metavar="PODMAN_PATH",
    default=None,
    help="""\
Podman binary in case you do not have it in "PATH". Defaults to automatic detection.""",
)

container_group.add_option(
    "--container-podman-verbose",
    action="store_true",
    dest="container_podman_verbose",
    default=False,
    help="""\
Do not use podman quietly, giving more messages during the container build. Defaults to off.""",
)

container_group.add_option(
    "--container-shared-path",
    action="append",
    dest="container_shared_paths",
    metavar="PATH_SPEC",
    default=[],
    help="""\
Path to share with the container, use "--container-shared-path=src=dst" format for directory
names. Can be given multiple times. Defaults to nothing.""",
)

container_group.add_option(
    "--container-network",
    action="store_true",
    dest="container_network",
    default=False,
    help="""\
Allow the container run to use the network. Defaults to off.""",
)

container_group.add_option(
    "--container-isolated",
    action="store_true",
    dest="container_isolated",
    default=None,
    help="""\
Do not provide host access of any kind to the container run. Defaults to on for containers
whose name contains "isolated" and off otherwise.""",
)

container_group.add_option(
    "--container-no-isolated",
    action="store_false",
    dest="container_isolated",
    default=None,
    help="""\
Provide host access even if the container name suggests otherwise. Defaults to off.""",
)

container_group.add_option(
    "--container-privileged",
    action="store_true",
    dest="container_privileged",
    default=False,
    help="""\
Allow the container run to create device nodes, e.g. for pbuilder, making the container
insecure. Defaults to off.""",
)

del container_group


compilation_group = parser.add_option_group("Compilation choices")

compilation_group.add_option(
    "--user-package-configuration-file",
    action="append",
    dest="user_yaml_files",
    default=[],
    metavar="YAML_FILENAME",
    help="""\
User provided Yaml file with package configuration. You can include DLLs,
remove bloat, add hidden dependencies. Check the Nuitka Package Configuration
Manual for a complete description of the format to use. Can be given
multiple times. Defaults to empty.""",
)

compilation_group.add_option(
    "--full-compat",
    action="store_false",
    dest="improved",
    default=True,
    help="""\
Enforce absolute compatibility with CPython. Do not even allow minor
deviations from CPython behavior, e.g. not having better tracebacks
or exception messages which are not really incompatible, but only
different or worse. This is intended for tests only and should *not*
be used.""",
)

compilation_group.add_option(
    "--file-reference-choice",
    action="store",
    dest="file_reference_mode",
    metavar="FILE_MODE",
    choices=("original", "runtime", "frozen"),
    default=None,
    help="""\
Select what value "__file__" is going to be. With "runtime" (default for
standalone binary mode and module mode), the created binaries and modules,
use the location of themselves to deduct the value of "__file__". Included
packages pretend to be in directories below that location. This allows you
to include data files in deployments. If you merely seek acceleration, it's
better for you to use the "original" value, where the source files location
will be used. With "frozen" a notation "<frozen module_name>" is used. For
compatibility reasons, the "__file__" value will always have ".py" suffix
independent of what it really is.""",
)

compilation_group.add_option(
    "--module-name-choice",
    action="store",
    dest="module_name_mode",
    metavar="MODULE_NAME_MODE",
    choices=("original", "runtime"),
    default=None,
    help="""\
Select what value "__name__" and "__package__" are going to be. With "runtime"
(default for module mode), the created module uses the parent package to
deduce the value of "__package__", to be fully compatible. The value "original"
(default for other modes) allows for more static optimization to happen, but
is incompatible for modules that normally can be loaded into any package.""",
)

compilation_group.add_option(
    "--module-force-namespace",
    action="store",
    dest="module_force_namespace",
    metavar="NAMESPACE",
    default=None,
    help="""\
Require this compiled module to be loaded below the given namespace. An empty
namespace means the module can only be loaded at top level, a non-empty value
means it can only be loaded as a submodule of that package. This makes
"__name__" and "__package__" compile time constants. Only valid in module mode.""",
)


del compilation_group

output_group = parser.add_option_group("Output choices")

output_group.add_option(
    "--output-filename",
    "-o",
    action="store",
    dest="output_filename",
    metavar="FILENAME",
    default=None,
    help="""\
Specify how the executable should be named. For extension modules there is no
choice and using it will be an error. For onefile mode this may include path
information that needs to exist though. For standalone mode it can only be
a name, and controls how the binary is named inside the dist folder. Defaults
to '%s' on this platform.
""" % ("<program_name>" + (".exe" if isWin32OrPosixWindows() else ".bin")),
)

output_group.add_option(
    "--output-folder-name",
    action="store",
    dest="output_folder_name",
    metavar="FOLDER_NAME",
    default=None,
    help="""\
Specify the name of the distribution folder (for standalone mode) or
app bundle folder name (for macOS app mode). Defaults to the base filename
of the main module, will add a '.dist' or '.app' suffix.""",
)

output_group.add_option(
    "--output-dir",
    action="store",
    dest="output_dir",
    metavar="DIRECTORY",
    default="",
    help="""\
Specify where intermediate and final output files should be put. The DIRECTORY
will be populated with build folder, dist folder, binaries, etc.
Defaults to current directory.
""",
)

output_group.add_option(
    "--remove-output",
    action="store_true",
    dest="remove_build",
    default=False,
    help="""\
Removes the build directory after producing the module or exe file.
Defaults to off.""",
)

output_group.add_option(
    "--no-pyi-file",
    action="store_false",
    dest="pyi_file",
    default=True,
    help="""\
Do not create a '.pyi' file for extension modules created by Nuitka. This is
used to detect implicit imports.
Defaults to off.""",
)

output_group.add_option(
    "--no-pyi-stubs",
    action="store_false",
    dest="pyi_stubs",
    default=True,
    help="""\
Do not use stubgen when creating a '.pyi' file for extension modules
created by Nuitka. They expose your API, but stubgen may cause issues.
Defaults to off.""",
)

output_group.add_option(
    "--dll-header-language",
    action="append_comma",
    dest="dll_header_languages",
    metavar="LANGUAGE_LIST",
    default=[],
    help="""\
Comma separated list of host binding languages to generate alongside
'--mode=dll' builds. Supported values are "c" (C/C++ '.h' header, also
usable from Zig '@cImport'), "rust" ('.rs' module), and "none".
Defaults to "c".""",
)


del output_group

deployment_group = parser.add_option_group("Deployment control")

deployment_group.add_option(
    "--deployment",
    action="store_true",
    dest="is_deployment",
    default=False,
    help="""\
Disable code aimed at making finding compatibility issues easier. This
will e.g. prevent execution with "-c" argument, which is often used by
code that attempts run a module, and causes a program to start itself
over and over potentially. Disable once you deploy to end users, for
finding typical issues, this is very helpful during development. Default
off.""",
)

deployment_group.add_option(
    "--no-deployment-flag",
    action="append",
    dest="no_deployment_flags",
    metavar="FLAG",
    default=[],
    help="""\
Keep deployment mode, but disable selectively parts of it. Errors from
deployment mode will output these identifiers. Default empty.""",
)

environment_group = parser.add_option_group("Environment control")

environment_group.add_option(
    "--force-runtime-environment-variable",
    action="append",
    dest="forced_runtime_env_variables",
    metavar="VARIABLE_SPEC",
    default=[],
    help="""\
Force an environment variables to a given value. Default empty.""",
)

del environment_group

debug_group = parser.add_option_group("Debug features")

debug_group.add_option(
    "--debug",
    action="store_true",
    dest="debug",
    default=False,
    help="""\
Executing all self checks possible to find errors in Nuitka, do not use for
production. Defaults to off.""",
)

debug_group.add_option(
    "--debug-self-forking",
    action="store_true",
    dest="debug_self_forking",
    default=False,
    help="""\
For fork bombs, debug what Nuitka does when it encounters a relaunch of itself.
Defaults to off.""",
)

debug_group.add_option(
    "--debug-address-sanitizer",
    action="store_true",
    dest="debug_address_sanitizer",
    default=False,
    help="""\
Compile and link with AddressSanitizer instrumentation, if the C compiler
supports it. Known to work with GCC and Clang. This implies keeping debug
information. Leak detection is disabled by default for the compiled program,
since Python and third party libraries intend to leak a lot, but it can be
enabled with "ASAN_OPTIONS=detect_leaks=1" if wanted. Defaults to off.""",
)

debug_group.add_option(
    "--debug-thread-sanitizer",
    action="store_true",
    dest="debug_thread_sanitizer",
    default=False,
    help="""\
Compile and link with ThreadSanitizer instrumentation, if the C compiler
supports it. Known to work with GCC and Clang on Linux and macOS, but not
available on Windows. This implies keeping debug information. For compiled
extension modules the host program must preload the ThreadSanitizer runtime,
e.g. using the "LD_PRELOAD" environment variable on Linux, or
"DYLD_INSERT_LIBRARIES" on macOS. Defaults to off.""",
)

debug_group.add_option(
    "--no-debug-immortal-assumptions",
    action="store_false",
    dest="debug_immortal",
    default=None,
    help="""\
Disable check normally done with "--debug". With Python3.12+ do not check known
immortal object assumptions. Some C libraries corrupt them. Defaults to check
being made if "--debug" is on.""",
)

debug_group.add_option(
    "--debug-immortal-assumptions",
    action="store_true",
    dest="debug_immortal",
    default=None,
    help=SUPPRESS_HELP,
)

debug_group.add_option(
    "--no-debug-c-warnings",
    action="store_false",
    dest="debug_c_warnings",
    default=None,
    help="""\
Disable check normally done with "--debug". The C compilation may produce
warnings, which it often does for some packages without these being issues,
esp. for unused values.""",
)

debug_group.add_option(
    "--debug-c-warnings",
    action="store_true",
    dest="debug_c_warnings",
    default=None,
    help=SUPPRESS_HELP,
)

debug_group.add_option(
    "--unstripped",
    "--unstriped",
    action="store_true",
    dest="unstripped",
    default=False,
    help="""\
Keep debug info in the resulting object file for better debugger interaction.
Defaults to off.""",
)

debug_group.add_option(
    "--debug-profile-runtime",
    action="store_true",
    dest="debug_profile_runtime",
    default=False,
    github_action=False,
    help="""\
Enable vmprof based profiling of time spent. Not working currently. Defaults to off.""",
)

debug_group.add_option(
    "--trace-execution",
    action="store_true",
    dest="trace_execution",
    default=False,
    help="""\
Traced execution output, output the line of code before executing it.
Defaults to off.""",
)

debug_group.add_option(
    "--xml",
    action="store",
    dest="xml_output",
    metavar="XML_FILENAME",
    default=None,
    help="Write the internal program structure, result of optimization in XML form to given filename.",
)

debug_group.add_option(
    "--experimental",
    action="append",
    dest="experimental",
    metavar="FLAG",
    default=[],
    help="""\
Use features declared as 'experimental'. May have no effect if no experimental
features are present in the code. Uses secret tags (check source) per
experimented feature.""",
)

debug_group.add_option(
    "--explain-imports",
    action="store_true",
    dest="explain_imports",
    default=False,
    help=SUPPRESS_HELP,
)

debug_group.add_option(
    "--low-memory",
    action="store_true",
    dest="low_memory",
    default=False,
    help="""\
Attempt to use less memory, by forking less C compilation jobs and using
options that use less memory. For use on embedded machines. Use this in
case of out of memory problems. Defaults to off.""",
)

debug_group.add_option(
    "--create-environment-from-report",
    action="store",
    dest="create_environment_from_report",
    metavar="DIRECTORY",
    default="",
    require_compiling=False,
    help="""\
Create a new virtualenv in that non-existing path from the report file given with
e.g. '--report=compilation-report.xml'. Default not done.""",
)

debug_group.add_option(
    "--generate-c-only",
    action="store_true",
    dest="generate_c_only",
    default=False,
    github_action=False,
    help="""\
Generate only C source code, and do not compile it to binary or module. This
is for debugging and code coverage analysis that doesn't waste CPU. Defaults to
off. Do not think you can use this directly.""",
)


del debug_group


development_group = parser.add_option_group("Nuitka Development features")


development_group.add_option(
    "--devel-missing-code-helpers",
    action="store_true",
    dest="report_missing_code_helpers",
    default=False,
    help="""\
Report warnings for code helpers for types that were attempted, but don't
exist. This helps to identify opportunities for improving optimization of
generated code from type knowledge not used. Default False.""",
)

development_group.add_option(
    "--devel-missing-trust",
    action="store_true",
    dest="report_missing_trust",
    default=False,
    help="""\
Report warnings for imports that could be trusted, but currently are not. This
is to identify opportunities for improving handling of hard modules, where this
sometimes could allow more static optimization. Default False.""",
)

development_group.add_option(
    "--devel-recompile-c-only",
    action="store_true",
    dest="recompile_c_only",
    default=False,
    github_action=False,
    help="""\
This is not incremental compilation, but for Nuitka development only. Takes
existing files and simply compiles them as C again after doing the Python
steps. Allows compiling edited C files for manual debugging changes to the
generated source. Allows us to add printing, check and print values, but it
is now what users would want. Depends on compiling Python source to
determine which files it should look at.""",
)

development_group.add_option(
    "--devel-internal-graph",
    action="store_true",
    dest="internal_graph",
    default=False,
    github_action=False,
    help="""\
Create graph of optimization process internals, do not use for whole programs, but only
for small test cases. Defaults to off.""",
)

development_group.add_option(
    "--devel-generate-python-internal-offsets",
    action="store_true",
    dest="generate_python_internal_offsets",
    default=False,
    require_compiling=False,
    github_action=False,
    help=SUPPRESS_HELP,
)

development_group.add_option(
    "--devel-profile-compilation",
    action="store_true",
    dest="devel_profile_compilation",
    default=False,
    github_action=False,
    help="""\
Enable cProfile based profiling of time spent during compilation. Defaults to off.""",
)

development_group.add_option(
    "--devel-performance-counts",
    action="store_true",
    dest="devel_performance_counts",
    default=False,
    github_action=False,
    help="""\
Enable this to produce a fatal error if performance counters cannot be \
used, but are attempted to be used.""",
)

development_group.add_option(
    "--devel-generate-readable-code",
    action="store_true",
    dest="devel_generate_readable_code",
    default=False,
    github_action=False,
    help="""\
Produce C code that is readable (clang-format). Defaults to off.""",
)

development_group.add_option(
    "--devel-data-composer-verbose",
    action="store_true",
    dest="data_composer_verbose",
    default=False,
    github_action=False,
    help="""\
Enable verbose mode for the data composer. Defaults to off.""",
)

development_group.add_option(
    "--devel-no-bytecode-to-compiled-fallback",
    action="store_true",
    dest="devel_no_bytecode_to_compiled_fallback",
    default=False,
    github_action=False,
    help="""\
Forbid fallback from bytecode backed annotation functions, such as '__annotate__' \
and PEP 749 'evaluate_*', to compiled code when source regeneration fails. \
Instead abort compilation with an error. Defaults to off.""",
)

development_group.add_option(
    "--devel-pgo-warn-unknown",
    action="store_true",
    dest="devel_pgo_warn_unknown",
    default=False,
    github_action=False,
    help="""\
Report PGO values that are not usable when reading a PGO file, and values that \
cannot be captured at runtime. Defaults to off.""",
)

development_group.add_option(
    "--devel-remote-debug",
    action="store_true",
    dest="devel_remote_debug",
    default=False,
    github_action=False,
    help="""\
Keep the Python 3.14 remote debugging interface enabled. Defaults to off.""",
)

development_group.add_option(
    "--devel-show-slow-paths",
    action="store_true",
    dest="devel_show_slow_paths",
    default=False,
    github_action=False,
    help="""\
Report runtime slow paths taken during execution. Defaults to off.""",
)

del development_group

# This is for testing framework, "coverage.py" hates to loose the process. And
# we can use it to make sure it's not done unknowingly.
parser.add_option(
    "--must-not-re-execute",
    action="store_false",
    dest="allow_reexecute",
    default=True,
    github_action=False,
    help=SUPPRESS_HELP,
)

# Not sure where to put this yet, intended to helps me edit code faster, will
# make it public if it becomes useful.
parser.add_option(
    "--edit-module-code",
    action="store",
    dest="edit_module_code",
    default=None,
    require_compiling=False,
    help=SUPPRESS_HELP,
)


c_compiler_group = parser.add_option_group("Backend C compiler choice")

c_compiler_group.add_option(
    "--clang",
    action="store_true",
    dest="clang",
    default=False,
    help="""\
Enforce the use of clang. On Windows this requires a working Visual
Studio version to piggy back on. Defaults to off.""",
)

c_compiler_group.add_option(
    "--mingw64",
    action="store_true",
    dest="mingw64",
    default=None,
    help="""\
Enforce the use of MinGW64 on Windows. Defaults to off unless MSYS2 with MinGW Python is used.""",
)

c_compiler_group.add_option(
    "--zig",
    dest="zig",
    action="store_true",
    default=False,
    help="""\
Enforce usage of Zig on for C compilation. Defaults to off.""",
)

c_compiler_group.add_option(
    "--msvc",
    action="store",
    dest="msvc_version",
    metavar="VERSION",
    default=None,
    help="""\
Enforce the use of specific MSVC version on Windows. Allowed values
are e.g. "14.3" (MSVC 2022) and other MSVC version numbers, specify
"list" for a list of installed compilers, or use "latest".

Defaults to latest MSVC being used if installed, otherwise MinGW64
is used.""",
)

c_compiler_group.add_option(
    "--jobs",
    "-j",
    action="store",
    dest="jobs",
    metavar="N",
    default=None,
    help="""\
Specify the allowed number of parallel C compiler jobs. Negative values
are system CPU minus the given value. Defaults to the full system CPU
count unless low memory mode is activated, then it defaults to 1.""",
)

c_compiler_group.add_option(
    "--reproducible",
    action="store",
    dest="reproducible",
    metavar="CHOICE",
    default="auto",
    choices=("yes", "no", "auto"),
    help="""\
Enable reproducible builds. Allowed values are "yes", "no", and "auto"
(where it's "no" on Windows and "yes" otherwise). Defaults to "auto".""",
)

c_compiler_group.add_option(
    "--lto",
    action="store",
    dest="lto",
    metavar="CHOICE",
    default="auto",
    choices=("yes", "no", "auto"),
    help="""\
Use link time optimizations (MSVC, gcc, clang). Allowed values are
"yes", "no", and "auto" (when it's known to work). Defaults to
"auto".""",
)

c_compiler_group.add_option(
    "--resource-mode",
    dest="resource_mode",
    metavar="MODE",
    default=None,
    environment_variable_name="NUITKA_RESOURCE_MODE",
    help=SUPPRESS_HELP,
)

c_compiler_group.add_option(
    "--static-libpython",
    action="store",
    dest="static_libpython",
    metavar="CHOICE",
    default="auto",
    choices=("yes", "no", "auto"),
    help="""\
Use static link library of Python. Allowed values are "yes", "no",
and "auto" (when it's known to work). Defaults to "auto".""",
)

c_compiler_group.add_option(
    "--cf-protection",
    action="store",
    dest="cf_protection",
    metavar="PROTECTION_MODE",
    default="auto",
    choices=("auto", "full", "branch", "return", "none", "check"),
    help="""\
Select control-flow protection mode for the backend C compiler. Default "auto"
uses the compiler default. Refer to gcc documentation for "-fcf-protection"
for the modes; on Windows with MSVC/ClangCL, "branch" enables Control Flow
Guard, "return" enables CET Shadow Stack, and "full" enables both.""",
)

c_compiler_group.add_option(
    "--target-arch",
    action="store",
    dest="c_target_arch",
    metavar="MARCH",
    default=None,
    help="""\
What minimum CPU instruction set to compile for. This is NOT about
cross-compilation (which requires Python of that architecture). It
controls the baseline ISA level for the backend C compiler via
'-march'. When not given, gcc and clang use their default (already
portable), and zig defaults to the baseline ISA for the target
architecture ("baseline") to produce portable binaries. Set to an
explicit value like "x86-64-v3" to require a higher ISA level. Check
compiler docs for allowed values. If you choose wrong, build errors
will occur.""",
)

del c_compiler_group

caching_group = parser.add_option_group("Cache Control")

_cache_names = ("all", "ccache", "bytecode")

if isWin32Windows():
    _cache_names += ("dll-dependencies",)

caching_group.add_option(
    "--disable-cache",
    action="append",
    dest="disabled_caches",
    metavar="CACHE_NAME",
    choices=_cache_names,
    default=[],
    help="""\
Disable selected caches, specify "all" for all cached. Currently allowed
values are: %s. can be given multiple times or with comma separated values.
Default none.""" % (",".join('"%s"' % cache_name for cache_name in _cache_names)),
)

caching_group.add_option(
    "--clean-cache",
    action="append",
    dest="clean_caches",
    metavar="CACHE_NAME",
    choices=_cache_names,
    default=[],
    require_compiling=False,
    help="""\
Clean the given caches before executing, specify "all" for all cached. Currently
allowed values are: %s. can be given multiple times or with comma separated
values. Default none."""
    % (",".join('"%s"' % cache_name for cache_name in _cache_names)),
)

caching_group.add_option(
    "--disable-bytecode-cache",
    action="store_true",
    dest="disable_bytecode_cache",
    default=False,
    help=SUPPRESS_HELP,
)

caching_group.add_option(
    "--disable-ccache",
    action="store_true",
    dest="disable_ccache",
    default=False,
    help=SUPPRESS_HELP,
)

caching_group.add_option(
    "--disable-dll-dependency-cache",
    action="store_true",
    dest="disable_dll_dependency_cache",
    default=False,
    help=SUPPRESS_HELP,
)

if isWin32Windows():
    caching_group.add_option(
        "--force-dll-dependency-cache-update",
        action="store_true",
        dest="update_dependency_cache",
        default=False,
        help="""\
For an update of the dependency walker cache. Will result in much longer times
to create the distribution folder, but might be used in case the cache is suspect
to cause errors or known to need an update.
""",
    )


del caching_group

pgo_group = parser.add_option_group("PGO compilation choices")

pgo_group.add_option(
    "--pgo-c",
    action="store_true",
    dest="is_c_pgo",
    default=False,
    help="""\
Enables C level profile guided optimization (PGO), by executing a dedicated build first
for a profiling run, and then using the result to feedback into the C compilation.
Note: This is experimental.
Defaults to off.""",
)

pgo_group.add_option(
    "--pgo-python",
    action="store_true",
    dest="is_python_pgo",
    default=False,
    help=SUPPRESS_HELP,  # Not yet ready
)

pgo_group.add_option(
    "--pgo-python-input",
    action="store",
    dest="python_pgo_input",
    default=None,
    help=SUPPRESS_HELP,  # Not yet ready
)

pgo_group.add_option(
    "--pgo-json",
    action="store",
    dest="python_pgo_json",
    metavar="FILENAME",
    default=None,
    help="""\
Write the PGO input file contents to the given JSON file while reading it, for \
debugging and testing of the PGO data. Defaults to off.""",
)

pgo_group.add_option(
    "--pgo-python-policy-unused-module",
    action="store",
    dest="python_pgo_policy_unused_module",
    choices=("include", "exclude", "bytecode"),
    default="include",
    help=SUPPRESS_HELP,  # Not yet ready
)

pgo_group.add_option(
    "--pgo-python-error-exit",
    action="store",
    dest="python_pgo_error_exit",
    metavar="CHOICE",
    choices=("yes", "no"),
    default="no",
    help="""\
Control how non-zero exit codes of the PGO profiling run are handled. The default
'no' tolerates no error exits and aborts compilation on a non-zero exit code, but
that can be disabled with 'yes'.""",
)

pgo_group.add_option(
    "--pgo-args",
    action="store",
    dest="pgo_args",
    metavar="ARGS",
    default="",
    help="""\
Arguments to be passed in case of profile guided optimization. These are passed to the special
built executable during the PGO profiling run. Default empty.""",
)

pgo_group.add_option(
    "--pgo-executable",
    action="store",
    dest="pgo_executable",
    metavar="PATH",
    default=None,
    help="""\
Command to execute when collecting profile information. Use this only, if you need to
launch it through a script that prepares it to run. Default use created program.""",
)


del pgo_group


tracing_group = parser.add_option_group("Tracing features")

tracing_group.add_option(
    "--report",
    action="store",
    dest="compilation_report_filename",
    metavar="REPORT_FILENAME",
    default=None,
    help="""\
Report module, data files, compilation, plugin, etc. details in an XML output file. This
is also super useful for issue reporting. These reports can e.g. be used to re-create
the environment easily using it with '--create-environment-from-report', but contain a
lot of information. Default is off.""",
)

tracing_group.add_option(
    "--report-diffable",
    action="store_true",
    dest="compilation_report_diffable",
    default=False,
    help="""\
Report data in diffable form, i.e. no timing or memory usage values that vary from run
to run. Default is off.""",
)

tracing_group.add_option(
    "--report-user-provided",
    action="append",
    dest="compilation_report_user_data",
    metavar="KEY_VALUE",
    default=[],
    help="""\
Report data from you. This can be given multiple times and be
anything in 'key=value' form, where key should be an identifier, e.g. use
'--report-user-provided=pipenv-lock-hash=64a5e4' to track some input values.
Default is empty.""",
)


tracing_group.add_option(
    "--report-template",
    action="append",
    dest="compilation_report_templates",
    metavar="TEMPLATE_SPEC",
    default=[],
    help="""\
Report via template. Provide template and output filename 'template.rst.j2:output.rst'. For
built-in templates, check the User Manual for what these are. Can be given multiple times.
Default is empty.""",
)


tracing_group.add_option(
    "--quiet",
    action="store_true",
    dest="quiet",
    default=False,
    help="""\
Disable all information outputs, but show warnings.
Defaults to off.""",
)

tracing_group.add_option(
    "--show-scons",
    action="store_true",
    dest="show_scons",
    default=False,
    help="""\
Run the C building backend Scons with verbose information, showing the executed commands,
detected compilers. Defaults to off.""",
)

tracing_group.add_option(
    "--progress-bar",
    action="store",
    dest="progress_bar",
    choices=("auto", "barflow", "tqdm", "rich", "none"),
    metavar="PROGRESS_BAR_MODE",
    default="auto",
    github_action=False,
    help="""\
Select the progress bar mode. The 'auto' selects 'tqdm' if available,
otherwise 'rich'. The values 'barflow', 'tqdm' and 'rich' force a
specific library. Use 'none' to disable progress bars. Defaults to
'auto'.""",
)

tracing_group.add_option(
    "--no-progressbar",
    "--no-progress-bar",
    action="store_true",
    dest="no_progress_bar",
    default=False,
    github_action=False,
    help=SUPPRESS_HELP,
)

tracing_group.add_option(
    "--show-progress",
    action="store_true",
    dest="show_progress",
    default=False,
    github_action=False,
    help="""Obsolete: Provide progress information and statistics.
Disables normal progress bar. Defaults to off.""",
)

tracing_group.add_option(
    "--show-memory",
    action="store_true",
    dest="show_memory",
    default=False,
    help="""Provide memory information and statistics.
Defaults to off.""",
)

tracing_group.add_option(
    "--show-modules",
    action="store_true",
    dest="show_inclusion",
    default=False,
    github_action=False,
    help="""\
Provide information for included modules and DLLs
Obsolete: You should use '--report' file instead. Defaults to off.""",
)

tracing_group.add_option(
    "--show-plugin-usage",
    action="store_true",
    dest="show_plugin_usage",
    github_action=False,
    default=False,
    help="""Provide information on plugin usage. Defaults to off.""",
)

tracing_group.add_option(
    "--show-modules-output",
    action="store",
    dest="show_inclusion_output",
    metavar="PATH",
    default=None,
    github_action=False,
    help="""\
Where to output '--show-modules', should be a filename. Default is standard output.""",
)

tracing_group.add_option(
    "--verbose",
    action="store_true",
    dest="verbose",
    default=False,
    github_action=False,
    help="""\
Output details of actions taken, esp. in optimizations. Can become a lot.
Defaults to off.""",
)

tracing_group.add_option(
    "--verbose-output",
    action="store",
    dest="verbose_output",
    metavar="PATH",
    default=None,
    github_action=False,
    help="""\
Where to output from '--verbose', should be a filename. Default is standard output.""",
)

del tracing_group


os_group = parser.add_option_group("General OS controls")

os_group.add_option(
    "--force-stdout-spec",
    "--windows-force-stdout-spec",
    action="store",
    dest="force_stdout_spec",
    metavar="FORCE_STDOUT_SPEC",
    default=None,
    help="""\
Force standard output of the program to go to this location. Useful for programs with
disabled console and programs using the Windows Services Plugin of Nuitka commercial.
Defaults to not active, use e.g. '{PROGRAM_BASE}.out.txt', i.e. file near your program,
check User Manual for full list of available values.""",
)

os_group.add_option(
    "--force-stderr-spec",
    "--windows-force-stderr-spec",
    action="store",
    dest="force_stderr_spec",
    metavar="FORCE_STDERR_SPEC",
    default=None,
    help="""\
Force standard error of the program to go to this location. Useful for programs with
disabled console and programs using the Windows Services Plugin of Nuitka commercial.
Defaults to not active, use e.g. '{PROGRAM_BASE}.err.txt', i.e. file near your program,
check User Manual for full list of available values.""",
)

del os_group


windows_group = parser.add_option_group("Windows specific controls")

windows_group.add_option(
    "--windows-console-mode",
    action="store",
    dest="console_mode",
    choices=("force", "disable", "attach", "hide"),
    metavar="WINDOWS_CONSOLE_MODE",
    default=None,
    help="""\
Select console mode to use. Default mode is 'force' and creates a
console window unless the program was started from one. With 'disable'
it doesn't create or use a console at all. With 'attach' an existing
console will be used for outputs. With 'hide' a newly spawned console
will be hidden and an already existing console will behave like
'force'. Default is 'force'.""",
)

windows_group.add_option(
    "--windows-icon-from-ico",
    action="append",
    dest="windows_icon_path",
    metavar="ICON_PATH",
    default=[],
    help="""\
Add executable icon. Can be given multiple times for different resolutions
or files with multiple icons inside. In the later case, you may also suffix
with #<n> where n is an integer index starting from 1, specifying a specific
icon to be included, and all others to be ignored.""",
)

windows_group.add_option(
    "--windows-icon-from-exe",
    action="store",
    dest="icon_exe_path",
    metavar="ICON_EXE_PATH",
    default=None,
    help="Copy executable icons from this existing executable (Windows only).",
)

windows_group.add_option(
    "--onefile-windows-splash-screen-image",
    action="store",
    dest="splash_screen_image",
    metavar="FILENAME",
    default=None,
    help="""\
When compiling for Windows and onefile, show this while loading the application. Defaults to off.
Setting the environment variable 'NUITKA_SPLASH_SCREEN' to "0" or "off" hides the splash screen at
runtime, e.g. for automated tests.""",
)

windows_group.add_option(
    "--windows-uac-admin",
    action="store_true",
    dest="windows_uac_admin",
    default=False,
    help="Request Windows User Control, to grant admin rights on execution. (Windows only). Defaults to off.",
)

windows_group.add_option(
    "--windows-uac-uiaccess",  # spell-checker: ignore uiaccess
    action="store_true",
    dest="windows_uac_uiaccess",
    default=False,
    help="""\
Request Windows User Control, to enforce running from a few folders only, remote
desktop access. (Windows only). Defaults to off.""",
)

windows_group.add_option(
    "--disable-console",
    "--macos-disable-console",
    "--windows-disable-console",
    action="store_true",
    dest="disable_console",
    default=None,
    help=SUPPRESS_HELP,
)

windows_group.add_option(
    "--enable-console",
    action="store_false",
    dest="disable_console",
    default=None,
    help=SUPPRESS_HELP,
)

windows_group.add_option(
    "--windows-dependency-tool",
    action="store",
    dest="dependency_tool",
    default=None,
    help=SUPPRESS_HELP,
)


del windows_group


macos_group = parser.add_option_group("macOS specific controls")

macos_group.add_option(
    "--macos-create-app-bundle",
    action="store_true",
    dest="macos_create_bundle",
    default=None,
    github_action=False,
    help="""\
When compiling for macOS, create a bundle rather than a plain binary
application. This is the only way to unlock the disabling of console,
get high DPI graphics, etc. and implies standalone mode. Defaults to
off.""",
)

macos_group.add_option(
    "--macos-app-console-mode",
    action="store",
    dest="macos_app_console_mode",
    choices=("force", "disable"),
    metavar="MACOS_APP_CONSOLE_MODE",
    default=None,
    help="""\
Select console mode to use. Default mode is 'disable' and creates no
console window. With 'force' it will create a console window when
launched from Finder. Default is 'disable'.""",
)

macos_group.add_option(
    "--macos-target-arch",
    action="store",
    dest="macos_target_arch",
    choices=("arm64", "x86_64"),
    metavar="MACOS_TARGET_ARCH",
    default=None,
    help="""\
What architecture is this supposed to run on. Default and limit
is what the running Python allows for. Default is "native" which is
the architecture the Python is run with.""",
)

macos_group.add_option(
    "--macos-app-icon",
    action="append",
    dest="macos_icon_path",
    metavar="ICON_PATH",
    default=[],
    help="Add icon for the application bundle to use. Can be given only one time. Defaults to Python icon if available.",
)

macos_group.add_option(
    "--macos-signed-app-name",
    action="store",
    dest="macos_signed_app_name",
    metavar="MACOS_SIGNED_APP_NAME",
    default=None,
    help="""\
Name of the application to use for macOS signing. Follow "com.YourCompany.AppName"
naming results for best results, as these have to be globally unique, and will
potentially grant protected API accesses.""",
)

macos_group.add_option(
    "--macos-app-name",
    action="store",
    dest="macos_app_name",
    metavar="MACOS_APP_NAME",
    default=None,
    help="""\
Name of the product to use in macOS bundle information. Defaults to base
filename of the binary.""",
)

macos_group.add_option(
    "--macos-app-mode",
    action="store",
    dest="macos_app_mode",
    metavar="APP_MODE",
    choices=("gui", "background", "ui-element"),
    default=None,
    help="""\
Mode of application for the application bundle. When launching a Window, and appearing
in the dock is desired, default value "gui" is a good fit. Without a Window ever, the
application is a "background" application. For UI elements that get to display later,
"ui-element" is in-between. The application will not appear in the dock, but get full
access to desktop when it does open a Window later.""",
)

macos_group.add_option(
    "--macos-prohibit-multiple-instances",
    action="store_true",
    dest="macos_prohibit_multiple_instances",
    default=False,
    help="""\
For application bundles, set the flag "LSMultipleInstancesProhibited" to prevent
launching multiple instances of the application. Default is off.""",
)

macos_group.add_option(
    "--macos-sign-identity",
    action="store",
    dest="macos_sign_identity",
    metavar="IDENTITY",
    default=None,
    help="""\
When signing on macOS, by default an ad-hoc identify will be used, but with this
option your get to specify another identity to use. The signing of code is now
mandatory on macOS and cannot be disabled. Use "auto" to detect your only identity
installed. Default "ad-hoc" if not given.""",
)

macos_group.add_option(
    "--macos-sign-notarization",
    action="store_true",
    dest="macos_sign_notarization",
    default=None,
    help="""\
When signing for notarization, using a proper TeamID identity from Apple, use
the required runtime signing option, such that it can be accepted.""",
)


macos_group.add_option(
    "--macos-app-version",
    action="store",
    dest="macos_app_version",
    metavar="MACOS_APP_VERSION",
    default=None,
    help="""\
Product version to use in macOS bundle information. Defaults to "1.0" if
not given.""",
)

macos_group.add_option(
    "--macos-app-macos-min-version",
    action="store",
    dest="macos_app_macos_min_version",
    metavar="MACOS_APP_MACOS_MIN_VERSION",
    default=None,
    help="""\
Minimum macOS version required by the application. Defaults to the
version detected from the Python binary used.""",
)

macos_group.add_option(
    "--macos-app-category-type",
    action="store",
    dest="macos_app_category_type",
    metavar="MACOS_APP_CATEGORY_TYPE",
    default=None,
    help="""\
App Store category type for the application, e.g.
public.app-category.utilities.""",
)

macos_group.add_option(
    "--macos-app-protected-resource",
    action="append",
    dest="macos_protected_resources",
    metavar="RESOURCE_SPEC",
    default=[],
    help="""\
Request an entitlement for access to a macOS protected resources, e.g.
"NSMicrophoneUsageDescription:Microphone access for recording audio."
requests access to the microphone and provides an informative text for
the user, why that is needed. Before the colon, is an OS identifier for
an access right, then the informative text. Legal values can be found on
https://developer.apple.com/documentation/bundleresources/information_property_list/protected_resources
and the option can be specified multiple times. Default empty.""",
)

macos_group.add_option(
    "--macos-sign-keyring-filename",
    action="store",
    dest="macos_sign_keyring_filename",
    metavar="CERTIFICATE_FILENAME",
    default=None,
    help="""\
Path to the certificate file to be used for macOS code signing.
This is used in conjunction with '--macos-sign-identity'. Default empty.""",
)

macos_group.add_option(
    "--macos-sign-keyring-password",
    action="store",
    dest="macos_sign_keyring_password",
    metavar="CERTIFICATE_PASSWORD",
    default=None,
    help="""\
Password for the certificate file provided via
'--macos-sign-keyring-filename'. Default empty.""",
)

del macos_group


linux_group = parser.add_option_group("Linux specific controls")

linux_group.add_option(
    "--linux-app-icon",
    "--linux-icon",
    "--linux-onefile-icon",
    action="append",
    dest="linux_icon_path",
    metavar="ICON_PATH",
    default=[],
    help="""\
Add executable icon for the Linux desktop file to use. Can be given
only one time. Defaults to Python icon if available. Note that the
desktop file references the icon by name only, it will not display
unless the icon file is also installed into the system icon paths,
e.g. '/usr/share/icons/hicolor/' or '~/.local/share/icons/'.""",
)

linux_group.add_option(
    "--linux-app-console-mode",
    action="store",
    dest="linux_app_console_mode",
    choices=("force", "disable"),
    metavar="LINUX_APP_CONSOLE_MODE",
    default=None,
    help="""\
Select console mode to use with the Linux desktop file. Default mode
is 'disable' and the 'Terminal' entry makes it launch without a
terminal. With 'force' a terminal is opened when launched from the
desktop environment. Default is 'disable'.""",
)

linux_group.add_option(
    "--linux-app-license",
    action="store",
    dest="linux_app_license",
    metavar="LINUX_APP_LICENSE",
    default=None,
    help="""\
SPDX license expression of the application used in the AppStream
metainfo file created on Linux, e.g. 'Apache-2.0'. Defaults
to 'Proprietary'.""",
)

del linux_group

version_group = parser.add_option_group("Binary Version Information")

version_group.add_option(
    "--company-name",
    "--windows-company-name",
    action="store",
    dest="company_name",
    metavar="COMPANY_NAME",
    default=None,
    help="Name of the company to use in version information. Defaults to unused.",
)

version_group.add_option(
    "--product-name",
    "--windows-product-name",
    action="store",
    dest="product_name",
    metavar="PRODUCT_NAME",
    default=None,
    help="""\
Name of the product to use in version information. Defaults to base filename of the binary.""",
)

version_group.add_option(
    "--file-version",
    "--windows-file-version",
    action="store",
    dest="file_version",
    metavar="FILE_VERSION",
    default=None,
    help="""\
File version to use in version information. Must be a sequence of up to 4
numbers, e.g. 1.0 or 1.0.0.0, no more digits are allowed, no strings are
allowed. Defaults to unused.""",
)

version_group.add_option(
    "--product-version",
    "--windows-product-version",
    action="store",
    dest="product_version",
    metavar="PRODUCT_VERSION",
    default=None,
    help="""\
Product version to use in version information. Same rules as for file version.
Defaults to unused.""",
)

version_group.add_option(
    "--file-description",
    "--windows-file-description",
    action="store",
    dest="file_description",
    metavar="FILE_DESCRIPTION",
    default=None,
    help="""\
Description of the file used in version information. On Windows, it is mandatory and
defaults to the binary filename. On Linux app mode, it is used as the summary of the
AppStream metadata. Defaults to unused.""",
)

version_group.add_option(
    "--copyright",
    action="store",
    dest="legal_copyright",
    metavar="COPYRIGHT_TEXT",
    default=None,
    help="""\
Copyright used in version information. Windows/macOS only at this time. Defaults to not present.""",
)

version_group.add_option(
    "--trademarks",
    action="store",
    dest="legal_trademarks",
    metavar="TRADEMARK_TEXT",
    default=None,
    help="""\
Trademark used in version information. Windows/macOS only at this time. Defaults to not present.""",
)


del version_group

installer_group = parser.add_option_group("Installer controls")

installer_group.add_option(
    "--macos-create-installer",
    "--macos-app-create-dmg",
    action="store_true",
    dest="macos_create_dmg",
    default=False,
    help="""\
When compiling for macOS, create a DMG file for the application bundle.
Defaults to off.""",
)

installer_group.add_option(
    "--macos-installer-output",
    action="store",
    dest="macos_installer_output_filename",
    default=None,
    metavar="INSTALLER_OUTPUT_FILENAME",
    help="""\
Filename of the DMG file to create. Defaults to the app bundle name with a \
".dmg" suffix next to the application bundle.""",
)

installer_group.add_option(
    "--windows-create-installer",
    action="store_true",
    dest="windows_create_installer",
    default=False,
    help="""\
Create a Windows installer (NSIS) for the compiled standalone or onefile \
result. If not given, no installer is created.""",
)

installer_group.add_option(
    "--windows-nsis-path",
    action="store",
    dest="windows_installer_nsis_path",
    default=None,
    metavar="INSTALLER_TOOL_PATH",
    help="""\
The installer backend tool to use, or the directory it lives in. By default \
it is searched in 'PATH', and then a cached download of the official \
upstream release is used.""",
)

installer_group.add_option(
    "--windows-installer-output",
    action="store",
    dest="windows_installer_output_filename",
    default=None,
    metavar="INSTALLER_OUTPUT_FILENAME",
    help="""\
Filename of the installer executable to create. Defaults to the program or \
dist folder name with a "-setup.exe" suffix in the output directory.""",
)

installer_group.add_option(
    "--windows-installer-install-dir",
    action="store",
    dest="windows_installer_install_dir",
    default=None,
    metavar="INSTALLER_INSTALL_DIR",
    help="""\
Default installation directory presented to the end user, backend specific \
values like "$PROGRAMFILES64\\ProductName" are allowed. Defaults to a \
standard location derived from the product name and install mode.""",
)

installer_group.add_option(
    "--windows-installer-shortcuts",
    action="store",
    dest="windows_installer_shortcuts",
    default=None,
    multi_choices=("desktop", "start-menu"),
    metavar="INSTALLER_SHORTCUTS",
    help="""\
Comma separated list of shortcuts the installer offers, allowed values are \
"desktop" and "start-menu". Default is no shortcuts.""",
)

installer_group.add_option(
    "--windows-installer-license-file",
    action="store",
    dest="windows_installer_license_filename",
    default=None,
    metavar="INSTALLER_LICENSE_FILENAME",
    help="""\
License text file the installer shall present during installation. Default \
is to have no license page.""",
)

installer_group.add_option(
    "--windows-installer-no-user-change-install-dir",
    action="store_true",
    dest="windows_installer_no_user_change_install_dir",
    default=False,
    help="""\
Do not allow the end user to override the default installation directory. \
Default is to allow it.""",
)

installer_group.add_option(
    "--windows-installer-mode",
    action="store",
    dest="windows_installer_mode",
    default="multiuser",
    choices=("multiuser", "user", "machine"),
    metavar="INSTALLER_MODE",
    help="""\
Installation scope. "multiuser" lets the end user choose between per-user \
and all-users (default), "user" forces a per-user install with no UAC \
prompt, "machine" forces an all-users install requiring admin elevation.""",
)

installer_group.add_option(
    "--linux-create-installer",
    action="store_true",
    dest="linux_create_installer",
    default=False,
    help="""\
Create a Linux AppImage installer for the compiled standalone or onefile \
result. If not given, no installer is created.""",
)

installer_group.add_option(
    "--linux-installer-appimagetool-path",
    action="store",
    dest="linux_installer_appimagetool_path",
    default=None,
    metavar="INSTALLER_TOOL_PATH",
    help="""\
The appimagetool binary to use or the directory it lives in. By default \
it is searched in 'PATH', and then a cached download of the official \
upstream release is used.""",
)

installer_group.add_option(
    "--linux-installer-output",
    action="store",
    dest="linux_installer_output_filename",
    default=None,
    metavar="INSTALLER_OUTPUT_FILENAME",
    help="""\
Filename of the AppImage to create. Defaults to the dist folder name with \
an architecture suffix and '.AppImage' extension in the output directory.""",
)

del installer_group

plugin_group = parser.add_option_group("Plugin control")

plugin_group.add_option(
    "--enable-plugins",
    "--plugin-enable",
    action="append_comma",
    dest="plugins_enabled",
    metavar="PLUGIN_NAME",
    default=[],
    help="""\
Enabled plugins. Must be plug-in names. Use '--plugin-list' to query the
full list and exit. Default empty.""",
)

plugin_group.add_option(
    "--disable-plugins",
    "--plugin-disable",
    action="append_comma",
    dest="plugins_disabled",
    metavar="PLUGIN_NAME",
    default=[],
    github_action=True,
    help="""\
Disabled plugins. Must be plug-in names. Use '--plugin-list' to query the
full list and exit. Most standard plugins are not a good idea to disable.
Default empty.""",
)

plugin_group.add_option(
    "--user-plugin",
    action="append",
    dest="user_plugins",
    metavar="PATH",
    default=[],
    help="The file name of user plugin. Can be given multiple times. Default empty.",
)

plugin_group.add_option(
    "--plugin-list",
    action="store_true",
    dest="plugin_list",
    default=False,
    require_compiling=False,
    github_action=False,
    help="""\
Show list of all available plugins and exit. Defaults to off.""",
)

plugin_group.add_option(
    "--plugin-no-detection",
    action="store_false",
    dest="detect_missing_plugins",
    default=True,
    help="""\
Plugins can detect if they might be used, and the you can disable the warning
via "--disable-plugin=plugin-that-warned", or you can use this option to disable
the mechanism entirely, which also speeds up compilation slightly of course as
this detection code is run in vain once you are certain of which plugins to
use. Defaults to off.""",
)

plugin_group.add_option(
    "--module-parameter",
    action="append",
    dest="module_parameters",
    metavar="KEY_VALUE",
    default=[],
    help="""\
Provide a module parameter. You are asked by some packages
to provide extra decisions. Format is currently
--module-parameter=module.name-option-name=value
Default empty.""",
)

plugin_group.add_option(
    "--show-source-changes",
    action="append",
    dest="show_source_changes",
    metavar="PATTERN",
    default=[],
    github_action=False,
    help="""\
Show source changes to original Python file content before compilation. Mostly
intended for developing plugins and Nuitka package configuration. Use e.g.
'--show-source-changes=numpy' to see all changes below a given namespace. This
accepts patterns, so use '*' to see everything which can get a lot.
Default empty.""",
)

del plugin_group

target_group = parser.add_option_group("Cross compilation")


target_group.add_option(
    "--target",
    action="store",
    dest="target_desc",
    metavar="TARGET_DESC",
    default="native",
    help="""\
Cross compilation target. Highly experimental and in development, not
supposed to work yet. The default is 'native'; the cross targets
are 'wasm32-wasi' and 'i686-w64-mingw32'.""",
)

target_group.add_option(
    "--wasi-python-prefix",
    action="store",
    dest="wasi_python_prefix",
    metavar="DIRECTORY",
    default=None,
    help="""\
Directory of a WASI CPython installation to use with '--target=wasm32-wasi'.
When not given, Nuitka downloads and caches a matching prebuilt WASI Python.
Default empty.""",
)

target_group.add_option(
    "--win32-python-exe",
    action="store",
    dest="win32_python_exe",
    metavar="PATH",
    default=None,
    help="""\
Path of the 32-bit Windows Python executable to use with
'--target=i686-w64-mingw32'. Nuitka starts it to determine the target Python
prefix and library paths. Default empty.""",
)

target_group.add_option(
    "--wasi-sdk-path",
    action="store",
    dest="wasi_sdk_path",
    metavar="DIRECTORY",
    default=None,
    help="""\
Directory of a WASI SDK installation to use with '--target=wasm32-wasi'.
When not given, Nuitka downloads and caches WASI SDK 20.
Default empty.""",
)

del target_group


def _considerPluginOptions(logger):
    # Cyclic dependency on plugins during parsing of command line.
    from nuitka.plugins.Plugins import (
        addPluginCommandLineOptions,
        addStandardPluginCommandLineOptions,
        addUserPluginCommandLineOptions,
    )

    addStandardPluginCommandLineOptions(
        parser=parser, plugin_help_mode=plugin_help_mode
    )

    for arg in getArgumentsBeforeDoubleDash(sys.argv[1:]):
        if arg.startswith(
            ("--enable-plugin=", "--enable-plugins=", "--plugin-enable=")
        ):
            plugin_names = arg.split("=", 1)[1]
            if "=" in plugin_names:
                return logger.sysexit("""\
Error, plugin options format changed. Use '--enable-plugin=%s --help' \
to know new options.""" % plugin_names.split("=", 1)[0])

            addPluginCommandLineOptions(
                parser=parser,
                plugin_names=plugin_names.split(","),
                plugin_help_mode=plugin_help_mode,
            )

        if arg.startswith("--user-plugin="):
            plugin_name = arg[14:]
            if "=" in plugin_name:
                return logger.sysexit("""\
Error, plugin options format changed. Use '--user-plugin=%s --help'
to know new options.""" % plugin_name.split("=", 1)[0])

            addUserPluginCommandLineOptions(
                parser=parser, filename=getUserInputNormalizedPath(plugin_name)
            )


run_time_variable_names = (
    "TEMP",
    "PID",
    "TIME",
    "TIME_US",
    "RANDOM",
    "PROGRAM",
    "PROGRAM_BASE",
    "PROGRAM_DIR",
    "CACHE_DIR",
    "COMPANY",
    "PRODUCT",
    "VERSION",
    "FILE_VERSION",
    "PRODUCT_VERSION",
    "HOME",
    "NONE",
    "NULL",
)


class _RetainingFormatter(Formatter):
    def get_value(self, key, args, kwargs):
        if isinstance(key, str):
            try:
                return kwargs[key]
            except KeyError:
                return "{%s}" % key
        else:
            return Formatter.get_value(self, key, args, kwargs)


def _expandProjectArg(arg, filename_arg, for_eval, custom_values):
    def wrap(value):
        if for_eval:
            return repr(value)
        else:
            return value

    values = {
        "OS": wrap(getOS()),
        "Arch": wrap(getArchitecture()),
        "Flavor": wrap(getPythonFlavorName()),
        "Version": getNuitkaVersion(),
        "PYTHON_VERSION": wrap(python_version_str),
        "PYTHON_VERSION_FULL": wrap(python_version_full_str),
        "Commercial": wrap(getCommercialVersion()),
        "MAIN_DIRECTORY": wrap(os.path.dirname(filename_arg) or "."),
        "GIL": isPythonWithGil(),
    }

    if isLinux():
        dist_info = getLinuxDistribution()
    else:
        dist_info = "N/A", "N/A", "0"

    values["Linux_Distribution_Name"] = dist_info[0]
    values["Linux_Distribution_Base"] = dist_info[1] or dist_info[0]
    values["Linux_Distribution_Version"] = dist_info[2]

    if isWin32OrPosixWindows():
        values["WindowsRelease"] = getWindowsRelease()

    if custom_values:
        for k, v in custom_values.items():
            values[k] = wrap(v)

    values.update(
        (run_time_variable_name, "{%s}" % run_time_variable_name)
        for run_time_variable_name in run_time_variable_names
    )

    arg = _RetainingFormatter().format(arg, **values)

    return arg


def _checkValidProjectOption(logger, option):
    if option == "--container" or option.startswith(("--container=", "--container-")):
        return logger.sysexit("""\
Error, option '%s' must be given on the command line, not in project configuration.\
""" % option)


def getNuitkaProjectOptions(logger, filename_arg, module_mode):
    """Extract the Nuitka project options.

    Note: This is used by Nuitka project and test tools as well.
    """

    # Complex stuff, pylint: disable=too-many-branches,too-many-locals,too-many-statements

    # The returns are not real, but make exception raises explicit to bytecode and pylint.
    # pylint: disable=too-many-return-statements

    filename_arg = getUserInputNormalizedPath(filename_arg)

    if os.path.isdir(filename_arg):
        filename_dir = filename_arg

        if module_mode:
            filename_arg = os.path.join(filename_dir, "__init__.py")
        else:
            filename_arg = os.path.join(filename_dir, "__main__.py")

            if not os.path.isfile(filename_arg):
                filename_arg = os.path.join(filename_dir, "__init__.py")

    # The file specified may not exist, let the later parts of Nuitka handle this.
    try:
        # TODO: Use the Python source file encoding here, including its BOM handling.
        contents_by_line = getFileContentByLine(filename_arg, "rb")
    except (OSError, IOError):
        return []

    if contents_by_line:
        contents_by_line[0], _bom = stripFileContentsBOM(contents_by_line[0])

    def sysexit(count, message):
        return logger.sysexit("%s:%d %s" % (filename_arg, count + 1, message))

    execute_block = True
    expect_block = False

    cond_level = -1

    result = []
    custom_values = {}

    for line_number, line in enumerate(contents_by_line):
        match = re.match(b"^\\s*#(\\s*)nuitka-project(.*?):(.*)", line)

        if match:
            level, command, arg = match.groups()
            level = len(level)
            arg = arg.strip()

            if str is not bytes:
                command = command.decode("utf8")
                arg = arg.decode("utf8")

            # Check every option line, active or not.
            if command == "":
                _checkValidProjectOption(logger=logger, option=arg)

            # Check for empty conditional blocks.
            if expect_block and level <= cond_level:
                return sysexit(
                    line_number,
                    "Error, 'nuitka-project-if|else' is expected to be followed by block start.",
                )

            expect_block = False

            if level == cond_level and command == "-else":
                execute_block = not execute_block
            elif level <= cond_level:
                execute_block = True

            if level > cond_level and not execute_block:
                continue

            if command == "-if":
                if not arg.endswith(":"):
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-if' needs to start a block with a colon at line end.",
                    )

                arg = arg[:-1].strip()

                expanded = _expandProjectArg(
                    arg=arg,
                    filename_arg=filename_arg,
                    for_eval=True,
                    custom_values=custom_values,
                )

                # We allow the user to run any code.
                # pylint: disable-next=eval-used
                r = eval(expanded)

                # Likely mistakes, e.g. with "in" tests.
                if r is not True and r is not False:
                    sys.exit(
                        "Error, 'nuitka-project-if' condition %r (expanded to %r) does not yield boolean result %r"
                        % (arg, expanded, r)
                    )

                execute_block = r
                expect_block = True
                cond_level = level
            elif command == "-else":
                if arg:
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-else' cannot have argument.",
                    )

                if cond_level != level:
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-else' not currently allowed after nested nuitka-project-if.",
                    )

                expect_block = True
                cond_level = level
            elif command == "-set":
                if "=" not in arg:
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-set' requires the format 'KEY = expression'.",
                    )

                key, val_expr = arg.split("=", 1)
                key = key.strip()
                val_expr = val_expr.strip()

                if not isPythonIdentifier(key):
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-set' key '%s' is not a valid Python identifier."
                        % key,
                    )

                if key in run_time_variable_names:
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-set' cannot overwrite reserved runtime variable '%s'. "
                        "Reserved names are: %s."
                        % (key, ", ".join(run_time_variable_names)),
                    )

                expanded = _expandProjectArg(
                    arg=val_expr,
                    filename_arg=filename_arg,
                    for_eval=True,
                    custom_values=custom_values,
                )

                try:
                    # We allow the user to run any code.
                    # pylint: disable-next=eval-used
                    r = eval(expanded)
                except Exception as e:  # pylint: disable=broad-exception-caught
                    return sysexit(
                        line_number,
                        "Error, 'nuitka-project-set' expression %r (expanded to %r) failed to evaluate: %s"
                        % (val_expr, expanded, e),
                    )

                # Likely mistakes, e.g. evaluating to a module object, class, or
                # not type. We enforce that the returned value is a basic
                # primitive type. TODO: That's actually a valid concern that
                # should have a test too.
                if not isinstance(r, (str, int, float, bool)):
                    return sysexit(
                        line_number,
                        """\
Error, 'nuitka-project-set' expression %r (expanded to %r) \
yielded unsupported type '%s' (value: %r). Expected string, number, or boolean."""
                        % (val_expr, expanded, type(r).__name__, r),
                    )

                custom_values[key] = r
            elif command == "":
                arg = re.sub(r"""^([\w-]*=)(['"])(.*)\2$""", r"\1\3", arg)

                if not arg:
                    continue

                result.append(
                    _expandProjectArg(
                        arg=arg,
                        filename_arg=filename_arg,
                        for_eval=False,
                        custom_values=custom_values,
                    )
                )
            else:
                assert False, (command, line)

    return result


def _considerGithubWorkflowOptions(phase):
    github_option_index = getOptionIndex(sys.argv[1:], "--github-workflow-options")

    if github_option_index is None:
        return

    # Account for the program name.
    github_option_index += 1

    import json

    early_names = (
        "main",
        "script-name",
        "enable-plugin",
        "enable-plugins",
        "disable-plugin",
        "disable-plugins",
        "user-plugin",
    )

    def filterByName(key):
        # Not for Nuitka at all.
        if key in (
            "nuitka-version",
            "working-directory",
            "access-token",
            "disable-cache",
        ):
            return False

        # Ignore platform specific options.
        if key.startswith("macos-") and not isMacOS():
            return False
        if (key.startswith("windows-") or key == "mingw64") and not isWin32Windows():
            return False
        if key.startswith("linux-") and not isLinux():
            return False

        if phase == "early":
            return key in early_names
        else:
            return key not in early_names

    options_added = []

    for key, value in json.loads(os.environ["NUITKA_WORKFLOW_INPUTS"]).items():
        if not value:
            continue

        if not filterByName(key):
            continue

        option_name = "--%s" % key

        if parser.isBooleanOption(option_name):
            if value == "false":
                continue

            options_added.append(option_name)
        elif parser.isListOption(option_name):
            options_added.extend(
                [
                    "%s=%s" % (option_name, value_line)
                    for value_line in value.split("\n")
                    if value_line.strip()
                ]
            )
        else:
            # Boolean disabled options from inactive plugins that default to off.
            if value == "false":
                continue

            options_added.append("%s=%s" % (option_name, value))

    sys.argv = (
        sys.argv[: github_option_index + (1 if phase == "early" else 0)]
        + options_added
        + sys.argv[github_option_index + 1 :]
    )


def _extractMainArguments(args):
    mains = []
    main_entry_points = []

    expect_main = False
    expect_main_entry_point = False

    for arg in args:
        if expect_main:
            mains.append(arg)
            expect_main = False
            continue

        if expect_main_entry_point:
            main_entry_points.append(arg)
            expect_main_entry_point = False
            continue

        if arg in ("--main", "--script-name"):
            expect_main = True
        elif arg == "--main-entry-point":
            expect_main_entry_point = True
        elif arg.startswith(("--main=", "--script-name=")):
            mains.append(arg.split("=", 1)[1])
        elif arg.startswith("--main-entry-point="):
            main_entry_points.append(arg.split("=", 1)[1])

    return mains, main_entry_points


def parseOptions(logger):
    # Pretty complex code, having a small options parser and many details as
    # well as integrating with plugins and run modes.
    # pylint: disable=too-many-branches

    # First, isolate the first non-option arguments.
    extra_args = []

    # Workaround for issue with help2man.
    if os.getenv("NUITKA_MANPAGE_GEN") and hasOption(sys.argv[1:], "--version"):
        sys.argv[1:] = ["--version"]

    if is_nuitka_run:
        count = 0

        for count, arg in enumerate(sys.argv):
            if count == 0:
                continue

            if arg[0] != "-":
                break

            # Treat "--" as a terminator.
            if arg == "--":
                count += 1
                break

        if count > 0:
            extra_args = sys.argv[count + 1 :]
            sys.argv = sys.argv[0 : count + 1]

    filename_args = []
    module_mode = False

    # Options may be coming from GitHub workflow configuration as well.
    _considerGithubWorkflowOptions(phase="early")

    build_configuration_options = getBuildConfigurationOptions(logger)

    for option in build_configuration_options:
        _checkValidProjectOption(logger=logger, option=option)

    project_mains, project_main_entry_points = _extractMainArguments(
        build_configuration_options
    )

    sys.argv = [sys.argv[0]] + build_configuration_options + sys.argv[1:]

    if not hasOption(sys.argv[1:], "--project"):
        for arg in getArgumentsBeforeDoubleDash(sys.argv[1:]):
            if arg.startswith(("--main=", "--script-name=")):
                filename_args.append(arg.split("=", 1)[1])

            if arg in ("--module", "--mode=module", "--mode=package"):
                module_mode = True

            if arg[0] != "-":
                filename_args.append(arg)
                break

    # With --container, project options are parsed by the in-container Nuitka,
    # so conditions use the container OS and Python rather than the host ones.
    if not hasOption(sys.argv[1:], "--container="):
        for filename in filename_args:
            sys.argv = (
                [sys.argv[0]]
                + getNuitkaProjectOptions(logger, filename, module_mode)
                + sys.argv[1:]
            )

    # Next, lets activate plugins early, so they can inject more options to the parser.
    _considerPluginOptions(logger)

    # Options may be coming from GitHub workflow configuration as well.
    _considerGithubWorkflowOptions(phase="late")

    if os.getenv("OPTPARSE_AUTO_COMPLETE"):
        # spell-checker: ignore optcomplete
        opt_complete = importFromInlineCopy("optcomplete", must_exist=False)
        if opt_complete is not None:
            opt_complete.autocomplete(parser)

    sys.argv = (
        [sys.argv[0]]
        + parser.addEnvironmentVariableDefaultOptions(sys.argv[1:])
        + sys.argv[1:]
    )

    options, positional_args = parser.parse_args()

    # Make sure the list of given options is present even if none were given.
    options.ensure_value("given_options", [])

    setExperimental(options.experimental)

    # In container project mode, project extraction is deferred to the
    # in-container Nuitka, so the project entry points are not known here yet.
    project_entry_points_deferred = (
        options.is_project_mode and options.container is not None
    )

    if (
        not positional_args
        and not options.mains
        and not options.main_entry_points
        and not parser.hasNonCompilingAction(options)
        and not project_entry_points_deferred
    ):
        parser.print_help()

        return logger.sysexit("""\
Error, need filename argument with python module, package directory or main
program.""")

    if options.is_project_mode and (
        positional_args
        or sorted(options.mains) != sorted(project_mains)
        or sorted(options.main_entry_points) != sorted(project_main_entry_points)
    ):
        parser.print_help()

        return logger.sysexit("""\
Error, with '--project' do not provide '--main', '--main-entry-point', \
or a positional main program. The entry points need to come from the project \
configuration.""")

    if not options.immediate_execution and len(positional_args) > 1:
        parser.print_help()

        return logger.sysexit("""\
Error, specify only one positional argument unless "--run" is specified to
pass them to the compiled program execution.""")

    return is_nuitka_run, options, positional_args, extra_args


def runSpecialCommandsFromOptions(options):
    if options.container is not None:
        from nuitka.tools.podman.ContainerCommand import runNuitkaInContainer

        runNuitkaInContainer(
            container_name=options.container,
            container_command=options.container_command,
        )

    if options.recommended_python_version_kind is not None:
        displayRecommendedVersion(options.recommended_python_version_kind)
        sys.exit(0)

    if options.plugin_list:
        from nuitka.plugins.Plugins import listPlugins

        listPlugins()
        sys.exit(0)

    if options.list_package_dlls:
        from nuitka.tools.scanning.DisplayPackageDLLs import displayDLLs

        displayDLLs(options.list_package_dlls)
        sys.exit(0)

    if options.list_package_exe:
        from nuitka.tools.scanning.DisplayPackageDLLs import displayEXEs

        displayEXEs(options.list_package_exe)
        sys.exit(0)

    if options.list_package_data:
        from nuitka.tools.scanning.DisplayPackageData import displayPackageData

        displayPackageData(options.list_package_data)
        sys.exit(0)

    if options.list_distribution_metadata:
        from nuitka.tools.scanning.DisplayDistributions import (
            displayDistributions,
        )

        displayDistributions()
        sys.exit(0)

    if options.edit_module_code:
        from nuitka.tools.general.find_module.FindModuleCode import (
            editModuleCode,
        )

        editModuleCode(options.edit_module_code)
        sys.exit(0)

    if options.create_environment_from_report:
        from nuitka.tools.environments.CreateEnvironment import (
            createEnvironmentFromReport,
        )

        createEnvironmentFromReport(
            environment_folder=getUserInputNormalizedPath(
                options.create_environment_from_report
            ),
            report_filename=(
                getUserInputNormalizedPath(options.compilation_report_filename)
                if options.compilation_report_filename is not None
                else None
            ),
        )
        sys.exit(0)

    if options.generate_python_internal_offsets:
        from nuitka.tools.general.generate_header.GenerateHeader import (
            generateHeader,
        )

        generateHeader()
        sys.exit(0)

    if options.list_containers:
        from nuitka.plugins.Plugins import activatePlugins
        from nuitka.tools.podman.Container import getAvailableContainerNames

        activatePlugins()

        for container_name in getAvailableContainerNames():
            print(container_name)

        sys.exit(0)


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
