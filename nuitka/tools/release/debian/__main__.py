#!/usr/bin/env python

"""Debian/Ubuntu package release."""

import os
import shutil
import sys
import time

from nuitka.options.CommandLineOptionsTools import makeOptionsParser
from nuitka.tools.release.DebianPackage import (
    checkChangeLog,
    cleanupTarfileForDebian,
    copySourceForDebianBuild,
    fixupPermissionsCopy,
    runPy2dsc,
    shallNotIncludeInlineCopy,
)
from nuitka.tools.release.Release import (
    checkBranchName,
    cleanupSourceDistributionState,
    getBranchCategory,
    syncTime,
)
from nuitka.Tracing import my_print, tools_logger
from nuitka.utils.Execution import (
    callProcess,
    check_call,
    executeProcess,
    withEnvironmentVarOverridden,
)
from nuitka.utils.FileOperations import (
    deleteFile,
    getFileContents,
    getFileList,
    listDir,
    putTextFileContents,
    resolveShellPatternToFilenames,
    withDirectoryChange,
)
from nuitka.utils.Utils import decoratorRetries
from nuitka.Version import getNuitkaVersion


def parseArgs():
    parser = makeOptionsParser(usage=None, epilog=None)

    parser.add_option(
        "--no-pbuilder-update",
        action="store_false",
        dest="update_pbuilder",
        default=True,
        help="""\
Update the pbuilder chroot before building. Default %default.""",
    )

    parser.add_option(
        "--check",
        action="store_true",
        dest="check",
        default=False,
        help="""\
Check only, if the package builds, do not upload. Default %default.""",
    )

    parser.add_option(
        "--src",
        action="store",
        dest="src",
        default="/src",
        help="""\
Where the package source resides. Default %default.""",
    )

    options, positional_args = parser.parse_args()

    assert len(positional_args) == 1, positional_args
    codename = positional_args[0]

    return options, codename


def _isTransientNetworkFailure(log_filename):
    """Check if a pbuilder log file shows a failed package download.

    Notes:
        Only fatal apt download errors of the package fetching phase are
        considered. Recovered failures stay in the log as 'Err:' lines, and
        anything after 'I: Building the package' is build or test output,
        where repeating the build is not desirable.

    Args:
        log_filename: File that received the pbuilder output.

    Returns:
        bool: True if a transient package download error was logged.
    """

    if not os.path.exists(log_filename):
        return False

    log_contents = getFileContents(log_filename, "rb")

    build_phase_position = log_contents.find(b"I: Building the package")

    if build_phase_position != -1:
        log_contents = log_contents[:build_phase_position]

    transient_download_reasons = (
        b"Connection failed",
        b"Connection refused",
        b"Connection timed out",
        b"Connection reset by peer",
        b"Could not connect",
        b"Could not resolve",
        b"Temporary failure resolving",
        b"Network is unreachable",
        b"Read error",
        b"Service Unavailable",
        b"Bad Gateway",
        b"Gateway Timeout",
        b"Internal Server Error",
        b"Too Many Requests",
    )

    return any(
        b"E: Failed to fetch " in line
        and any(reason in line for reason in transient_download_reasons)
        for line in log_contents.splitlines()
    )


def _executePbuilderCommand(command, log_filename):
    """Execute a pbuilder command, retrying transient network failures.

    Notes:
        pbuilder keeps downloaded package archives in its apt cache across
        attempts, so a retry only downloads what is still missing.

    Args:
        command: Command sequence to execute.
        log_filename: File that pbuilder logs its output to.
    """

    attempts = 3
    retry_delay = 60

    attempt = 1

    while True:
        deleteFile(log_filename, must_exist=False)

        exit_code = callProcess(command)

        if exit_code == 0:
            return

        if not _isTransientNetworkFailure(log_filename):
            return tools_logger.sysexit(
                "The pbuilder command failed, see the output above for the reason.",
                exit_code=exit_code,
            )

        if attempt == attempts:
            return tools_logger.sysexit(
                """\
The pbuilder command failed in %d attempts, the package mirror seems to be unavailable."""
                % attempts,
                exit_code=exit_code,
            )

        tools_logger.warning(
            """\
The pbuilder command failed in attempt %d of %d, retrying in %d seconds."""
            % (attempt, attempts, retry_delay)
        )

        time.sleep(retry_delay)
        attempt += 1


class _DebianRepositoryUploadError(Exception):
    """Failure while uploading a Debian repository."""


@decoratorRetries(
    logger=tools_logger,
    purpose="upload the Debian repository",
    consequence="the repository could not be uploaded",
    attempts=10,
    sleep_time=30,
    exception_type=_DebianRepositoryUploadError,
)
def _uploadDebianRepository(command):
    """Upload a Debian repository, retrying failed attempts."""
    result = executeProcess(command, stdout=None)

    if result.exit_code != 0:
        raise _DebianRepositoryUploadError(
            "rsync exit code %d: %s"
            % (result.exit_code, result.stderr.decode("utf8", "backslashreplace"))
        )


def main():
    # Complex stuff, pylint: disable=too-many-statements

    # Make sure error messages are in English.
    os.environ["LC_ALL"] = "C"

    # The WSL clock can be skewed, which breaks builds and package repository
    # signatures, so update it before starting.
    syncTime()

    options, codename = parseArgs()

    nuitka_version = getNuitkaVersion()

    branch_name = checkBranchName()

    category = getBranchCategory(branch_name)

    if category == "stable":
        if nuitka_version.count(".") == 1:
            assert checkChangeLog("New upstream release.")
        else:
            assert checkChangeLog("New upstream hotfix release.")
    else:
        assert checkChangeLog("New upstream pre-release.")

    # Clean the stage for the debian package. The name "deb_dist" is what "py2dsc"
    # uses for its output later on.
    shutil.rmtree("dist", ignore_errors=True)
    shutil.rmtree("build", ignore_errors=True)

    copySourceForDebianBuild(source_path=options.src)

    cleanupSourceDistributionState()

    # Build the source distribution as per our setup, however that's not going
    # to be good enough for Debian packages. We may want to avoid inline copies
    # being added to sdist for the Debian that do not need it.
    # spell-checker: ignore gztar
    with withEnvironmentVarOverridden(
        "NUITKA_NO_INLINE_COPY",
        "1" if shallNotIncludeInlineCopy(codename) else "0",
    ):
        tools_logger.info("Creating dist archive.", style="blue")
        check_call([sys.executable, "setup.py", "sdist", "--formats=gztar"])

        with withDirectoryChange("dist"):
            # Provide a re-packed tar.gz for the Debian package as input.

            # Create it as a "+ds" file, removing:
            # - the benchmarks (too many sources, not useful to end users, potential license
            #   issues)
            # - the inline copy of scons (not wanted for Debian)

            for _fullname, filename in listDir("."):
                if filename.endswith(".tar.gz"):
                    new_name = filename[:-7] + "+ds.tar.gz"

                    cleanupTarfileForDebian(
                        codename=codename, filename=filename, new_name=new_name
                    )

                    tools_logger.info("Running py2dsc.", style="blue")

                    entry = runPy2dsc(filename, new_name)

                    break
            else:
                assert False

        # Copy gnupg folder, to control the permissions.
        fixupPermissionsCopy(source_path="/root/.gnupg", dest_path="/root/.gnupg2")
        os.environ["GNUPGHOME"] = "/root/.gnupg2"

        # Copy ssh folder to control permissions.
        fixupPermissionsCopy(source_path="/root/.ssh2", dest_path="/root/.ssh")

        with withDirectoryChange(os.path.join("dist", "deb_dist", entry)):
            for filename in getFileList("debian", ignore_filenames=("rules",)):
                os.chmod(filename, int("644", 8))

            # Build the debian package, but disable the running of tests, will be done later
            # in the pbuilder test steps, pass inline copy setting on, and make sure that
            # the signing works, gpg-agent otherwise refuses to start.
            check_call(
                [
                    "debuild",
                    "--set-envvar=DEB_BUILD_OPTIONS=nocheck",
                    "--set-envvar=NUITKA_NO_INLINE_COPY=%s"
                    % os.environ["NUITKA_NO_INLINE_COPY"],
                    "--set-envvar=GNUPGHOME=%s" % os.environ["GNUPGHOME"],
                ]
            )

    # Check with pylint in pedantic mode and don't proceed if there were any
    # warnings given. Nuitka is lintian clean and shall remain that way. For
    # hotfix releases, i.e. "stable" builds, we skip this test though.
    if category == "stable":
        my_print("Skipped lintian checks for stable releases.", style="blue")
    else:
        # TODO: Do the lintian checks inside the pbuilder, we do not build
        # the package locally anymore, or with a builder that focusses on
        # that with e.g. the develop branch as a target on a regular basis.
        my_print("Skipped lintian checks for now.", style="blue")
        # assert os.system("lintian --pedantic --allow-root dist/deb_dist/*.changes") == 0

    # Move the created debian package files out.
    assert os.system("cp dist/deb_dist/*.deb dist/") == 0

    # Build inside the pbuilder chroot, and output to dedicated directory.
    shutil.rmtree("package", ignore_errors=True)
    os.makedirs("package")

    # Now update the pbuilder, spell-checker: ignore basetgz

    basetgz_filename = "/pbuilder/%s.tgz" % codename

    if options.update_pbuilder:
        update_log_filename = os.path.join(
            "/var/tmp", "pbuilder-%s-update.log" % codename
        )

        _executePbuilderCommand(
            [
                "sudo",
                "/usr/sbin/pbuilder",
                "--update",
                "--basetgz",
                basetgz_filename,
                "--hookdir",
                "debian/pbuilder-hookdir",
                "--logfile",
                update_log_filename,
            ],
            log_filename=update_log_filename,
        )

    (dsc_filename,) = resolveShellPatternToFilenames("dist/deb_dist/*.dsc")

    # Execute the package build in the pbuilder with tests.
    # spell-checker: ignore buildresult,debemail,hookdir
    pbuilder_log_filename = os.path.join("/var/tmp", "pbuilder-%s.log" % codename)

    command = (
        "sudo",
        "/usr/sbin/pbuilder",
        "--build",
        "--basetgz",
        basetgz_filename,
        "--hookdir",
        "debian/pbuilder-hookdir",
        "--debemail",
        "Kay Hayen <kay.hayen@gmail.com>",
        "--buildresult",
        "package",
        "--logfile",
        pbuilder_log_filename,
        dsc_filename,
    )

    _executePbuilderCommand(command, log_filename=pbuilder_log_filename)

    # Cleanup the build directory, not needed anymore.
    shutil.rmtree("build", ignore_errors=True)

    # Now build the repository.
    my_print("Building repository ...", style="blue")

    os.chdir("package")

    os.makedirs("repo")
    os.chdir("repo")

    os.makedirs("conf")

    # spell-checker: ignore armel armhf
    putTextFileContents(
        "conf/distributions",
        contents="""\
Origin: Nuitka
Label: Nuitka
Codename: %(codename)s
Architectures: i386 amd64 armel armhf powerpc
Components: main
Description: Apt repository for project Nuitka %(codename)s
SignWith: D96ADCA1377F1CEB6B5103F11BFC33752912B99C
""" % {"codename": codename},
    )

    # spell-checker: ignore includedeb reprepro
    command = ["reprepro", "includedeb", codename]
    command.extend(resolveShellPatternToFilenames("../*.deb"))

    check_call(command, shell=False)

    if options.check:
        tools_logger.sysexit("Finished check.", exit_code=0)

    my_print("Uploading ...", style="blue")

    # Update the repository on the web site. The deploy account is restricted
    # to rsync, and --mkpath creates the first-build repository directory.
    _uploadDebianRepository(
        (
            "rsync",
            "-avz",
            "--delete",
            "--mkpath",
            "--chmod=D755,F644",
            "dists",
            "pool",
            "deploy@ssh.nuitka.net:/var/www/deb/%s/%s/" % (category, codename),
        )
    )

    my_print("Finished.", style="blue")
