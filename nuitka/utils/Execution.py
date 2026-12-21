#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Program execution related stuff.

Basically a layer for os, subprocess, shutil to come together. It can find
binaries (needed for exec) and run them capturing outputs.
"""

import errno
import os
import select
import shlex
import sys
import threading
from contextlib import contextmanager

from nuitka.__past__ import iterItems, selectors, subprocess
from nuitka.containers.Namedtuples import makeNamedtupleClass
from nuitka.Tracing import general

from .FileOperations import (
    getExternalUsePath,
    getFilesystemEncodedSize,
    hasFilenameExtension,
)
from .Utils import (
    getArchCommandPrefix,
    isMacOS,
    isPosixWindows,
    isWin32OrPosixWindows,
    isWin32Windows,
)

if str is bytes:
    # Python2 code, pylint: disable=I0021,import-error
    from pipes import quote as _shellQuote
else:
    from shlex import quote as _shellQuote


# Cache, so we avoid repeated command lookups.
_executable_command_cache = {}

# We emulate and use APIs of stdlib and use special commands
# spell-checker: ignore creationflags,debuginfod,memcheck,popenargs,preexec_fn,setsid


def _getExecutablePath(filename, search_path):
    # Append ".exe" suffix on Windows if not already present; on POSIX Windows
    # check both with and without ".exe" to also find extensionless scripts.
    if isWin32OrPosixWindows() and not filename.lower().endswith(
        (".exe", ".cmd", ".bat")
    ):
        if isPosixWindows():
            filenames = (filename + ".exe", filename)
        else:
            filenames = (filename + ".exe",)
    else:
        filenames = (filename,)

    # Now check in each path element, much like the shell will.
    path_elements = search_path.split(os.pathsep)

    for path_element in path_elements:
        path_element = path_element.strip('"')
        path_element = os.path.expanduser(path_element)

        is_file = os.path.isfile(path_element)

        for candidate_filename in filenames:
            candidate = None

            if is_file:
                if os.path.normcase(os.path.basename(path_element)) == os.path.normcase(
                    candidate_filename
                ):
                    candidate = path_element
            else:
                full = os.path.join(path_element, candidate_filename)

                if os.path.exists(full):
                    candidate = full

            if candidate is not None and os.access(candidate, os.X_OK):
                return candidate


def getExecutablePath(filename, extra_dir=None):
    """Find an execute in PATH environment."""

    # Search in PATH environment.
    search_path = os.getenv("PATH", "")

    if extra_dir is not None:
        search_path = extra_dir + os.pathsep + search_path

    key = (filename, search_path)
    if key not in _executable_command_cache:
        _executable_command_cache[key] = _getExecutablePath(filename, search_path)

    return _executable_command_cache[key]


def isExecutableCommand(command):
    return getExecutablePath(command) is not None


def quoteForShell(value):
    """Quote a value for use in a shell command line.

    Args:
        value: (str) value to quote

    Returns:
        str, quoted value
    """
    return _shellQuote(value)


class NuitkaCalledProcessError(subprocess.CalledProcessError):
    def __init__(self, exit_code, cmd, output, stderr):
        subprocess.CalledProcessError.__init__(self, exit_code, cmd)

        # Python2 doesn't have this otherwise, but needs it.
        self.stderr = stderr
        self.output = output
        self.cmd = cmd
        self.returncode = exit_code

    def __str__(self):
        result = subprocess.CalledProcessError.__str__(self)

        if self.output:
            result += " Output was %r." % self.output.strip()

        if self.stderr:
            result += " Error was %r." % self.stderr.strip()

        return result


def check_output(*popenargs, **kwargs):
    """Call a process and check result code.

    This is for Python 2.6 compatibility, which doesn't have that in its
    standard library.

    Note: We use same name as in Python stdlib, violating our rules to
    make it more recognizable what this does.
    """
    logger = kwargs.pop("logger", None)

    popenargs = (_getToolCommand(popenargs[0]),) + popenargs[1:]

    if logger is not None:
        logger.info("Executing command '%s'." % (popenargs[0],), keep_format=True)

    if "stdout" in kwargs:
        raise ValueError("stdout argument not allowed, it will be overridden.")

    if "stderr" not in kwargs:
        kwargs["stderr"] = subprocess.PIPE

    if "env" in kwargs:
        _checkEnvironment(kwargs["env"])

    process = subprocess.Popen(*popenargs, stdout=subprocess.PIPE, **kwargs)

    output, stderr = process.communicate()
    exit_code = process.poll()

    if exit_code:
        cmd = kwargs.get("args")
        if cmd is None:
            cmd = popenargs[0]

        raise NuitkaCalledProcessError(exit_code, cmd, output=output, stderr=stderr)

    return output


def check_call(*popenargs, **kwargs):
    """Call a process and check result code.

    Note: This catches the error, and makes it nicer, and an error
    exit. So this is for tooling only.

    Note: We use same name as in Python stdlib, violating our rules to
    make it more recognizable what this does.
    """
    logger = kwargs.pop("logger", None)

    popenargs = (_getToolCommand(popenargs[0]),) + popenargs[1:]

    if logger is not None:
        logger.info("Executing command '%s'." % (popenargs[0],), keep_format=True)

    try:
        if "env" in kwargs:
            _checkEnvironment(kwargs["env"])

        subprocess.check_call(*popenargs, **kwargs)
    except OSError:
        return general.sysexit(
            "Error, failed to execute '%s'. Is it installed?" % (popenargs[0],)
        )


def callProcess(*popenargs, **kwargs):
    """Call a process and return result code."""
    logger = kwargs.pop("logger", None)

    popenargs = (_getToolCommand(popenargs[0]),) + popenargs[1:]

    if logger is not None:
        logger.info("Executing command '%s'." % (popenargs[0],), keep_format=True)

    if "env" in kwargs:
        _checkEnvironment(kwargs["env"])

    return subprocess.call(*popenargs, **kwargs)


def callExecProcess(args, shell, logger):
    """Do exec in a portable way preserving exit code.

    On Windows, unfortunately there is no real exec, so we have to spawn
    a new process instead and return via 'os._exit'.
    """
    # We better flush these, "os.execl" won't do it anymore.
    sys.stdout.flush()
    sys.stderr.flush()

    # On Windows "os.execl" does not work properly
    if os.name == "nt":
        args = list(args)
        del args[1]

        if not os.path.dirname(args[0]) and os.path.isfile(args[0]):
            args[0] = ".\\" + args[0]

        args = expandProcessCallForWindows(command=args, shell=shell)

        try:
            # The context manager for Popen is not available on all Python
            # versions, so we do it manually.
            process = subprocess.Popen(args=args, shell=shell)
            process.communicate()
            # No point in cleaning up, just exit the hard way.
            try:
                os._exit(process.returncode)
            except OverflowError:
                # Seems negative values go wrong otherwise,
                # see https://bugs.python.org/issue28474
                os._exit(process.returncode - 2**32)
        except KeyboardInterrupt:
            # There was a more relevant stack trace already, so abort this
            # right here.
            os._exit(2)
        except OSError as e:
            logger.error("Error, executing: %s" % e)
            os._exit(2)

    else:
        os.execl(*args)


def executeCompiledBinary(args, shell, logger):
    """Run a compiled binary and return its exit code."""
    args = list(args)

    if os.name == "nt":
        if not os.path.dirname(args[0]) and os.path.isfile(args[0]):
            args[0] = ".\\" + args[0]

        args = expandProcessCallForWindows(command=args, shell=shell)

    # Build an explicit environment that strips Nuitka variables which may
    # confuse compiled binaries inheriting the parent environment, except
    # those explicitly set for the binary's use.
    env = {}
    for key, value in os.environ.items():
        if not key.startswith("NUITKA_") or key == "NUITKA_PGO_OUTPUT":
            env[key] = value

    try:
        # The context manager for Popen is not available on all Python
        # versions, so we do it manually.
        process = subprocess.Popen(args=args, shell=shell, env=env)
        process.communicate()
        return process.returncode
    except KeyboardInterrupt:
        # There was a more relevant stack trace already, so abort this
        # right here.
        return 2
    except OSError as e:
        logger.warning("Error, executing: %s" % e)
        return 2


def callProcessChunked(command, chunks, **kwargs):
    """Call a process with arguments chunked to avoid Windows command line limits."""

    # Chunking to avoid command line length limit on Windows.
    # Windows limit is 32767 characters. We stay safely below.
    MAX_CMD_LEN = 20000

    chunk = []
    current_len = sum(len(arg) + 1 for arg in command)

    result = 0

    for filename in chunks:
        arg_len = len(filename) + 1

        if current_len + arg_len > MAX_CMD_LEN:
            chunk_result = callProcess(command + chunk, **kwargs)
            if chunk_result != 0:
                result = chunk_result

            chunk = []
            current_len = sum(len(arg) + 1 for arg in command)

        chunk.append(filename)
        current_len += arg_len

    if chunk:
        chunk_result = callProcess(command + chunk, **kwargs)
        if chunk_result != 0:
            result = chunk_result

    return result


def getEnvironmentPathAdded(env_var_name, *paths, **kw):
    """Get environment variable path value with additional paths.

    Args:
        env_var_name: str with the name of the environment variable, e.g. "PATH".
        paths: Paths to add to the environment variable value.

    Kwargs:
        prefix: bool, when True the paths are prepended, otherwise appended.

    Returns:
        None if no paths are given, otherwise the resulting value.
    """

    # Workaround star args with keyword args on older Python
    prefix = kw.pop("prefix", False)
    assert not kw, kw

    assert os.path.sep not in env_var_name

    paths = [path for path in paths if path]

    if not paths:
        return None

    path = os.pathsep.join(paths)

    if str is not bytes and type(path) is bytes:
        path = path.decode("utf8")

    old_path = os.environ.get(env_var_name)

    if not old_path:
        return path
    elif prefix:
        return path + os.pathsep + old_path
    else:
        return old_path + os.pathsep + path


def getEnvironmentWithPathAdded(env_var_name, *paths, **kw):
    """Get a copy of the environment with paths added to an environment variable.

    Notes:
        This is for passing to child processes instead of modifying the
        environment of the current process.

    Args:
        env_var_name: Name of the environment variable, e.g. 'LD_LIBRARY_PATH'.
        *paths: Paths to add to the variable, empty ones are ignored.

    Kwargs:
        prefix: If True, the paths are added at the front, otherwise at the end.

    Returns:
        A copy of the current environment with the paths added.
    """
    env = dict(os.environ)

    new_path = getEnvironmentPathAdded(env_var_name, *paths, **kw)

    if new_path is not None:
        env[env_var_name] = new_path

    return env


@contextmanager
def withEnvironmentVarOverridden(env_var_name, value):
    """Change an environment and restore it after context."""

    if env_var_name in os.environ:
        old_value = os.environ[env_var_name]
    else:
        old_value = None

    if value is not None:
        os.environ[env_var_name] = value
    elif old_value is not None:
        del os.environ[env_var_name]

    yield

    if old_value is None:
        if value is not None:
            del os.environ[env_var_name]
    else:
        os.environ[env_var_name] = old_value


@contextmanager
def withEnvironmentVarsOverridden(mapping):
    """Change multiple environment variables and restore them after context."""

    if mapping is None:
        mapping = {}

    old_values = {}

    for env_var_name, value in mapping.items():
        if env_var_name in os.environ:
            old_values[env_var_name] = os.environ[env_var_name]
        else:
            old_values[env_var_name] = None

        if value is not None:
            os.environ[env_var_name] = value
        elif old_values[env_var_name] is not None:
            del os.environ[env_var_name]

    yield

    for env_var_name, value in mapping.items():
        if old_values[env_var_name] is None:
            if value is not None:
                del os.environ[env_var_name]
        else:
            os.environ[env_var_name] = old_values[env_var_name]


def wrapCommandForDebuggerForExec(command, debugger):
    """Wrap a command for system debugger to call 'os.execl'.

    Args:
        command: (iterable of str) args for call to be debugged
        debugger: debugger name ('gdb', 'lldb', 'valgrind-memcheck', None) or custom command
    Returns:
        args tuple with executable path, argv[0] name, and debugger arguments prepended
    """

    # The path needs to be absolute for some debuggers to work e.g. valgrind
    modified_command = list(command)
    modified_command[0] = os.path.abspath(command[0])
    command = tuple(modified_command)

    gdb_path = getExecutablePath("gdb")
    lldb_path = getExecutablePath("lldb")
    valgrind_path = getExecutablePath("valgrind")

    if debugger not in ("gdb", "lldb", "valgrind-memcheck", None):
        # We don't know how to do anything special for this debugger -- just
        # hope that the user set it up correctly.
        debugger_command_parts = shlex.split(debugger)

        debugger_name = debugger_command_parts[0]
        rest = tuple(debugger_command_parts[1:])

        debugger_path = getExecutablePath(debugger_name)
        if debugger_path is None:
            return general.sysexit(
                "Error, the selected debugger '%s' was not found in path."
                % debugger_name
            )
        return (debugger_path, debugger) + rest + command

    if gdb_path is None and lldb_path is None and valgrind_path is None:
        return general.sysexit(
            "Error, no 'gdb', 'lldb', or 'valgrind' binary found in path."
        )

    if gdb_path is not None and debugger not in ("lldb", "valgrind-memcheck"):
        args = (
            gdb_path,
            "gdb",
            "-q",
            "-ex=set pagination off",
            "-ex=set debuginfod enabled off",
            "-ex=run",
            "-ex=where",
            "-ex=quit",
            "--args",
        ) + command
    elif lldb_path is not None and debugger not in ("gdb", "valgrind-memcheck"):
        args = (
            lldb_path,
            "lldb",
            "--script-language",
            "none",
            "-o",
            "run",
            "-o",
            "bt",
            "-o",
            "quit",
            "--",
        ) + command
    elif valgrind_path is not None and debugger not in ("gdb", "lldb"):
        args = (
            valgrind_path,
            "valgrind",
            "--tool=memcheck",
            "--num-callers=25",
            #            "--leak-check=full",
        ) + command
    else:
        return general.sysexit(
            "Error, the selected debugger '%s' was not found in path." % debugger
        )

    # Some debuggers need to be run in their architecture, e.g. the "lldb"
    # shim of newer Xcode "CommandLineTools" cannot be used from a translated
    # process at all, and must be started with "arch -arm64" instead.
    arch_prefix = getToolArchPrefix(args[0])

    if arch_prefix:
        # The "exec" style command contains an exec only "argv[0]" entry of
        # the debugger, but the "arch" tool provides that itself, so it must
        # be dropped, which also makes the subprocess style work, as that
        # discards the second entry, which is the "arch" name then.
        args = (arch_prefix[0], "arch") + tuple(arch_prefix[1:]) + (args[0],) + args[2:]

    return args


def wrapCommandForDebuggerForSubprocess(command, debugger):
    """Wrap a command for system debugger with 'subprocess'.

    Args:
        command: (iterable of str) args for call to be debugged
        debugger: debugger name ('gdb', 'lldb', 'valgrind-memcheck', None) or custom command
    Returns:
        args tuple suitable for 'subprocess' (without the 'os.execl'-only 'argv[0]' entry)
    """

    args = wrapCommandForDebuggerForExec(command=command, debugger=debugger)

    # Discard exec only argument.
    args = args[0:1] + args[2:]

    return args


@contextmanager
def getNullOutput():
    with open(os.devnull, "wb") as r:
        yield r


@contextmanager
def getNullInput():
    with open(os.devnull, "rb") as r:
        yield r


def filterOutputByLine(output, filter_func):
    """For use by stderr filters of executeToolChecked."""
    error_lines = [
        line for line in output.splitlines() if line and not filter_func(line)
    ]

    # When all output was filtered as benign, the exit code is to be ignored,
    # but when there was no output at all, then nothing was filtered, and a
    # silent failure must not be ignored.
    if output.strip() and not error_lines:
        return 0, b""

    return None, b"\n".join(error_lines)


# These macOS tools of the Xcode "CommandLineTools" are only available as
# ARM64 binaries in newer versions and need to be run natively, even when
# Nuitka or the tests are run by a translated x86_64 process, where they
# would otherwise fail to load their libraries. This includes "git", which
# is a shim that loads the ARM64 only "libxcrun" library.
_macos_native_arch_tools = (
    "git",
    "install_name_tool",
    "lldb",
    "lipo",
    "nm",
    "otool",
    "strip",
    "xcrun",
)


def getToolArchPrefix(tool):
    """Get command prefix to run a tool in the architecture it needs.

    Args:
        tool: The tool name or path that is to be run.

    Returns:
        Tuple of values to prepend to the tool invocation, empty tuple in
        case no prefix is needed.

    Notes:
        Some macOS tools only exist as ARM64 binaries in newer Xcode
        "CommandLineTools" and cannot be loaded by a translated x86_64
        process at all.
    """
    if isMacOS() and os.path.basename(tool) in _macos_native_arch_tools:
        return getArchCommandPrefix()
    else:
        return ()


def _getToolCommand(command):
    """Add architecture prefix to a command if necessary.

    Args:
        command: Command sequence as passed to a process execution.

    Returns:
        Command sequence, possibly with an architecture prefix added.
    """
    if type(command) in (list, tuple):
        arch_prefix = getToolArchPrefix(command[0])

        if arch_prefix:
            return type(command)(arch_prefix) + command

    return command


def splitCommandArguments(command, arguments):
    """Split arguments into batches that fit on a command line with command.

    Args:
        command: The fixed part of the command line.
        arguments: The arguments to distribute over the batches, in order.

    Returns:
        List of argument lists, each fitting together with command.
    """
    try:
        arg_max = os.sysconf("SC_ARG_MAX")
    except (AttributeError, ValueError, OSError):
        arg_max = 262144

    def getArgumentByteSize(value):
        if isWin32Windows():
            return len(value)

        # POSIX uses encoded bytes, not the character count used on Win32.
        return getFilesystemEncodedSize(value)

    # The environment counts against the limit too, and leave some slack.
    budget = arg_max - sum(
        getArgumentByteSize(k) + getArgumentByteSize(v) + 2
        for k, v in os.environ.items()
    )
    budget = max(budget // 2, 32768) - sum(
        getArgumentByteSize(part) + 1 for part in command
    )

    batches = []
    batch = []
    size = 0
    for argument in arguments:
        argument_size = getArgumentByteSize(argument) + 1
        if batch and size + argument_size > budget:
            batches.append(batch)
            batch = []
            size = 0
        batch.append(argument)
        size += argument_size

    if batch or not batches:
        batches.append(batch)

    return batches


def executeToolChecked(
    logger,
    command,
    absence_message,
    stderr_filter=None,
    optional=False,
    decoding=False,
    context=None,
    stderr_is_fatal=True,
):
    """Execute external tool, checking for success and no error outputs, returning result."""

    # We are doing many returns, because for logger.sysexit() we need to
    # return from the function, for proper pylint support.
    # pylint: disable=too-many-locals,too-many-return-statements

    command = list(command)
    tool = command[0]

    if not isExecutableCommand(tool):
        if optional:
            logger.warning(absence_message)
            return "" if decoding else b""
        else:
            return logger.sysexit(absence_message)

    # Allow to avoid repeated scans in PATH for the tool.
    command[0] = getExecutablePath(tool)

    # Some tools need to be run in their architecture to be able to work
    # at all, even if Nuitka is running translated.
    command = list(getToolArchPrefix(tool)) + command

    if None in command:
        return logger.sysexit(
            "Error, call to '%s' failed due to 'None' value: %s index %d."
            % (tool, command, command.index(None))
        )

    try:
        with withEnvironmentVarOverridden("LC_ALL", "C"):
            with getNullInput() as null_input:
                process = subprocess.Popen(
                    command,
                    stdin=null_input,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    shell=False,
                )

        stdout, stderr = process.communicate()
        result = process.poll()
    except OSError as e:
        if e.errno != errno.E2BIG:
            raise

        return logger.sysexit(
            "Error, call to '%s' failed, command line was too long: %r"
            % (tool, command)
        )

    if stderr_filter is not None:
        new_result, stderr = stderr_filter(stderr, **(context or {}))

        if new_result is not None:
            result = new_result

    if result != 0:
        return logger.sysexit(
            "Error, call to '%s' failed: %s -> %s." % (tool, command, stderr)
        )
    elif stderr_is_fatal and stderr:
        return logger.sysexit(
            "Error, call to '%s' gave warnings: %s -> %s." % (tool, command, stderr)
        )

    if decoding:
        stdout = stdout.decode("utf8")

    return stdout


def executeToolBatchChecked(
    logger,
    command,
    batch_arguments,
    absence_message,
    stderr_filter=None,
    optional=False,
    context=None,
    stderr_is_fatal=True,
):
    """Execute external tool with its arguments split into command line batches.

    Notes:
        This does not return the tool output.

    Args:
        batch_arguments: Arguments to distribute over the executions.
    """
    for batch in splitCommandArguments(command, batch_arguments):
        executeToolChecked(
            logger=logger,
            command=command + batch,
            absence_message=absence_message,
            stderr_filter=stderr_filter,
            optional=optional,
            context=context,
            stderr_is_fatal=stderr_is_fatal,
        )


def _checkEnvironment(env):
    if not env:
        return

    # Make sure environment contains no None values
    for key, value in iterItems(env):
        if key is None:
            # This is probably not possible, but just in case.
            raise RuntimeError("Environment variable key cannot be None.")
        if value is None:
            raise RuntimeError("Environment variable '%s' value is None." % key)

        if not isinstance(key, str) or not isinstance(value, str):
            general.warning(
                "Illegal environment variable %r: %r (types %s, %s)"
                % (key, value, type(key), type(value))
            )

            # Dump the whole thing.
            general.warning("Environment was: %r" % env)

            raise TypeError(
                "Environment variable %r has wrong type %s"
                % (key, type(key) if not isinstance(key, str) else type(value))
            )


def expandProcessCallForWindows(command, shell):
    """Wrap a Windows batch command for 'subprocess.Popen' via 'cmd.exe'."""
    # spell-checker: ignore COMSPEC
    if (
        not shell
        and isWin32Windows()
        and type(command) in (list, tuple)
        and hasFilenameExtension(command[0], (".cmd", ".bat"))
    ):
        batch_filename = command[0]
        assert '"' not in batch_filename, batch_filename

        # CPython 3.12+ sets 'NoDefaultCurrentDirectoryInExePath=1' on Windows,
        # preventing 'cmd.exe' from resolving a bare batch filename in the
        # current directory without an explicit path prefix.
        if not os.path.dirname(batch_filename) and os.path.isfile(batch_filename):
            batch_filename = ".\\" + batch_filename

        batch_command = '"%s"' % batch_filename
        if len(command) > 1:
            batch_command += " " + subprocess.list2cmdline(command[1:])

        # 'cmd.exe /c' strips quotes around the batch path when arguments are
        # also quoted or the path contains parentheses unless '/s' and an outer
        # quote pair are used; returning a string prevents 'subprocess.Popen'
        # from escaping those outer quotes as '\"'.
        comspec = os.getenv("COMSPEC") or "cmd.exe"
        return '%s /d /s /c "%s"' % (
            subprocess.list2cmdline([comspec]),
            batch_command,
        )

    return command


def createProcess(
    command,
    env=None,
    stdin=False,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    shell=False,
    external_cwd=False,
    new_group=False,
):
    assert command

    if not env:
        env = os.environ
    _checkEnvironment(env)

    command = expandProcessCallForWindows(command=command, shell=shell)

    kw_args = {}
    if new_group:
        if isWin32Windows():
            kw_args["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kw_args["preexec_fn"] = os.setsid

    with getNullInput() as null_input:
        process = subprocess.Popen(
            command,
            # Note: Empty string should also be allowed for stdin, therefore check
            # for default "False" and "None" precisely.
            stdin=subprocess.PIPE if stdin not in (False, None) else null_input,
            stdout=stdout,
            stderr=stderr,
            shell=shell,
            # On Windows, closing file descriptions is not working with capturing outputs.
            close_fds=not isWin32Windows(),
            env=env,
            # For tools that want short paths to work.
            cwd=getExternalUsePath(os.getcwd()) if external_cwd else None,
            **kw_args
        )

    return process


ExecuteProcessResult = makeNamedtupleClass(
    "ExecuteProcessResult",
    (
        "exit_code",
        "stdout",
        "stderr",
        "rusage",
    ),
)

ProcessResourceUsage = None


def makeProcessResourceUsage(raw_rusage):
    # Cannot prepare this globally, since it may not exist.
    # pylint: disable=global-statement

    global ProcessResourceUsage
    if ProcessResourceUsage is None:
        # Extracting the fields name from the first repr, we encounter is not
        # award winning style code, but I didn't find a way that is not hard
        # coding the names.
        fields = tuple(
            value.strip().split("=")[0]
            for value in str(raw_rusage).split("(", 1)[-1].rsplit(")", 1)[0].split(",")
        )

        ProcessResourceUsage = makeNamedtupleClass("ProcessResourceUsage", fields)

    return ProcessResourceUsage(*raw_rusage)


def executeProcess(
    command,
    env=None,
    stdin=False,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    shell=False,
    external_cwd=False,
    rusage=False,
    timeout=None,
    logger=None,
):
    command = _getToolCommand(command)

    process = Process(
        command=command,
        env=env,
        stdin=stdin,
        stdout=stdout,
        stderr=stderr,
        shell=shell,
        external_cwd=external_cwd,
        rusage=rusage,
        timeout=timeout,
        logger=logger,
    )

    return process.communicate()


class Process(object):
    def __init__(
        self,
        command,
        env=None,
        stdin=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
        external_cwd=False,
        rusage=False,
        timeout=None,
        logger=None,
    ):
        self.stdin = stdin
        self.timeout = timeout
        self.rusage = rusage

        # The rusage based communication does not support a timeout, and we do
        # not use that combination anywhere, so make sure it stays that way.
        assert not rusage or timeout is None

        # Set when the process is stopped, so the reading thread can give up
        # on pipes still held open by the process family.
        self.stop_requested = threading.Event()

        # When running.
        self.process = None

        if logger is not None:
            logger.info("Executing command '%s'." % " ".join(command), keep_format=True)

        self.process = createProcess(
            command=command,
            env=env,
            stdin=self.stdin,
            stdout=stdout,
            stderr=stderr,
            shell=shell,
            external_cwd=external_cwd,
        )

    def communicate(self):
        if self.stdin is True:
            process_input = None
        elif self.stdin is not False:
            process_input = self.stdin
        else:
            process_input = None

        # Apply timeout if possible.
        kw_args = {}
        if (
            self.timeout is not None
            and "timeout" in subprocess.Popen.communicate.__code__.co_varnames
        ):
            kw_args["timeout"] = self.timeout

        # TODO: May introduce a namedtuple for the return value.
        if self.rusage:
            stdout, stderr, exit_code, rusage = _communicateWithRusage(
                proc=self.process,
                process_input=process_input,
                stop_requested=self.stop_requested,
            )
        else:
            try:
                stdout, stderr = self.process.communicate(
                    input=process_input, **kw_args
                )
            except subprocess.TimeoutExpired as e:
                if hasattr(self.process, "kill"):
                    self.process.kill()
                else:
                    self.process.terminate()

                # Only give the killed process a short grace period to hand
                # over its output, grandchildren may hold the pipes open, and
                # we must not block on them for long or even forever.
                # The 'timeout' argument is guaranteed to be supported here,
                # since 'TimeoutExpired' only exists along with it.
                try:
                    stdout, stderr = self.process.communicate(timeout=10.0)
                except subprocess.TimeoutExpired:
                    # Even after being killed, the process family did not
                    # release the pipes in time. Report without output rather
                    # than block indefinitely.
                    stdout, stderr = b"", b""

                e.output = stdout
                e.stdout = stdout
                e.stderr = stderr
                raise

            exit_code = self.process.wait()
            rusage = None

        return ExecuteProcessResult(
            exit_code=exit_code, stdout=stdout, stderr=stderr, rusage=rusage
        )

    def stop(self):
        if self.process is not None:
            # Do not wait for the process family to release inherited pipe
            # handles, the reading thread must give up on them instead.
            self.stop_requested.set()

            if isWin32Windows():
                # Only on Windows, the reading thread cannot be woken up, and
                # a killed process may leave compiler children behind that
                # keep the pipes open, so kill the whole process tree.
                try:
                    with getNullOutput() as null_file:
                        subprocess.call(
                            ("taskkill", "/F", "/T", "/PID", str(self.process.pid)),
                            stdout=null_file,
                            stderr=null_file,
                        )
                except OSError:
                    pass

            if self.process.poll() is None:
                try:
                    if hasattr(self.process, "kill"):
                        self.process.kill()
                    else:
                        self.process.terminate()
                except OSError:
                    # 'taskkill' may have killed it in the meantime, and older
                    # Python versions do not ignore that error.
                    pass

            self.process.wait()


def _communicateWithRusage(proc, process_input, stop_requested):
    """
    A correct implementation of communicate() that also returns resource usage.
    This version uses the high-level 'selectors' module for robust I/O handling.
    """

    # Complex code to replace communicate of Python,
    # pylint: disable=too-many-branches,too-many-locals,too-many-statements

    if not hasattr(os, "wait4"):
        stdout, stderr = proc.communicate(input=process_input)
        exit_code = proc.wait()
        rusage = None
    elif selectors is None:
        if process_input is None:
            process_input = b""

        stdout_chunks = []
        stderr_chunks = []

        read_fds = []
        chunk_lists = {}
        file_objects = {}

        if proc.stdout:
            stdout_fd = proc.stdout.fileno()
            read_fds.append(stdout_fd)
            chunk_lists[stdout_fd] = stdout_chunks
            file_objects[stdout_fd] = proc.stdout

        if proc.stderr:
            stderr_fd = proc.stderr.fileno()
            read_fds.append(stderr_fd)
            chunk_lists[stderr_fd] = stderr_chunks
            file_objects[stderr_fd] = proc.stderr

        write_fds = []
        stdin_file = None

        if proc.stdin:
            if process_input:
                stdin_file = proc.stdin
                write_fds.append(proc.stdin.fileno())
            else:
                proc.stdin.close()

        input_offset = 0

        while read_fds or write_fds:
            try:
                ready_to_read, ready_to_write, _unused = select.select(
                    read_fds,  # rlist
                    write_fds,  # wlist
                    (),  # xlist
                    1.0,  # timeout
                )
            except (select.error, OSError) as e:
                if e.args and e.args[0] == errno.EINTR:  # spell-checker: ignore EINTR
                    continue

                raise

            if not ready_to_read and not ready_to_write and stop_requested.is_set():
                # Closing the pipes also ends writes of grandchildren that
                # would otherwise keep them open indefinitely.
                for file_object in file_objects.values():
                    file_object.close()

                if stdin_file is not None:
                    stdin_file.close()

                break

            for fd in ready_to_read:
                chunk = os.read(fd, 8192)

                if not chunk:
                    read_fds.remove(fd)
                    file_objects[fd].close()
                else:
                    chunk_lists[fd].append(chunk)

            for fd in ready_to_write:
                chunk = process_input[input_offset : input_offset + 8192]
                bytes_written = os.write(fd, chunk)
                input_offset += bytes_written

                if input_offset >= len(process_input):
                    write_fds.remove(fd)
                    stdin_file.close()

        try:
            _pid, status, raw_rusage = os.wait4(proc.pid, 0)

            if os.WIFSIGNALED(status):
                exit_code = -os.WTERMSIG(status)
            else:
                exit_code = os.WEXITSTATUS(status)

            rusage = makeProcessResourceUsage(raw_rusage)
        except OSError as e:
            if e.errno == errno.ECHILD:
                exit_code = proc.wait()
                rusage = None
            else:
                raise

        proc.returncode = exit_code

        stdout = b"".join(stdout_chunks)
        stderr = b"".join(stderr_chunks)
    else:
        # Use the best selector available for the current OS
        with selectors.DefaultSelector() as selector:
            # Register stdout and stderr for reading
            if proc.stdout:
                selector.register(proc.stdout, selectors.EVENT_READ)
            if proc.stderr:
                selector.register(proc.stderr, selectors.EVENT_READ)

            input_offset = 0
            if process_input is None:
                process_input = b""

            if proc.stdin:
                if process_input:
                    selector.register(proc.stdin, selectors.EVENT_WRITE)
                else:
                    proc.stdin.close()

            stdout_chunks = []
            stderr_chunks = []

            # The loop runs as long as there are file descriptors registered.
            # This is the correct way to check if we're done.
            while selector.get_map():
                # Wait for any of the registered file descriptors to be ready
                ready_events = selector.select(timeout=1.0)

                if not ready_events and stop_requested.is_set():
                    # Closing the pipes also ends writes of grandchildren that
                    # would otherwise keep them open indefinitely.
                    for key in list(selector.get_map().values()):
                        selector.unregister(key.fileobj)
                        key.fileobj.close()

                    break

                for key, mask in ready_events:
                    if mask & selectors.EVENT_READ:
                        # key.fileobj is the original file object (e.g., proc.stdout)
                        chunk = key.fileobj.read1(8192)

                        if not chunk:
                            # If we read empty bytes, the pipe has closed.
                            # Unregister it so the loop can terminate.
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                        elif key.fileobj is proc.stdout:
                            stdout_chunks.append(chunk)
                        else:  # key.fileobj is proc.stderr
                            stderr_chunks.append(chunk)
                    if mask & selectors.EVENT_WRITE:
                        chunk = process_input[input_offset : input_offset + 8192]
                        bytes_written = os.write(key.fileobj.fileno(), chunk)
                        input_offset += bytes_written

                        if input_offset >= len(process_input):
                            # All input written, close and unregister stdin.
                            selector.unregister(key.fileobj)
                            key.fileobj.close()

        # All I/O is done. Now, wait for the process and get the resource usage,
        # spell-checker: ignore ECHILD,WEXITSTATUS
        try:
            _pid, status, raw_rusage = os.wait4(proc.pid, 0)

            if os.WIFSIGNALED(status):
                exit_code = -os.WTERMSIG(status)
            else:
                exit_code = os.WEXITSTATUS(status)

            rusage = makeProcessResourceUsage(raw_rusage)
        except OSError as e:
            # The ECHILD means the process is already reaped, which can happen with SCons
            # due to races in error cases.
            if e.errno == errno.ECHILD:
                exit_code = proc.wait()
                rusage = None
            else:
                raise

        # Set the returncode on the original object for consistency
        proc.returncode = exit_code

        stdout = b"".join(stdout_chunks)
        stderr = b"".join(stderr_chunks)

    return stdout, stderr, exit_code, rusage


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
