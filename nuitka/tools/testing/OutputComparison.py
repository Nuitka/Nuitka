#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tools to compare outputs of compiled and not compiled programs.

There is a couple of replacements to be done for compiled programs to
make the diff meaningful. The compiled type representations are just
an example.

"""

import os
import re
import sys

from nuitka.Tracing import canUseColor, my_print, wrapWithStyles
from nuitka.utils.Diffs import getUnifiedDiff
from nuitka.utils.FileOperations import getWindowsLongPathName
from nuitka.utils.Utils import isWin32Windows

# spell-checker:disable
ran_tests_re = re.compile(r"^(Ran \d+ tests? in )\-?\d+\.\d+s$")
instance_re = re.compile(r"at (?:0x)?[0-9a-fA-F]+(;?\s|\>)")
instance_re_truncated = re.compile(r"\[[0-9]+ chars\][0-9a-fA-F]+")
thread_re = re.compile(r"[Tt]hread 0x[0-9a-fA-F]+")
compiled_types_re = re.compile(
    r"compiled_(module|function|generator|method|frame|coroutine|async_generator|cell|FrameLocalsProxy)(?!\.h)"
)
module_repr_re = re.compile(r"(\<module '.*?' from ').*?('\>)")

global_name_error_re = re.compile(r"global (name ')(.*?)(' is not defined)")
non_ascii_error_rt = re.compile(r"(SyntaxError: Non-ASCII character.*? on line) \d+")
python_win_lib_re = re.compile(r"[a-zA-Z]:\\\\?[Pp]ython(.*?\\\\?)[Ll]ib")
local_port_re = re.compile(r"(127\.0\.0\.1):\d{2,5}")

traceback_re = re.compile(r'(F|f)ile "(.*?)", line (\?|\d+)')
import_name_error_re = re.compile(
    r"""(cannot import name '\w+' from '.*?' )\((.*?)\)"""
)
warning_message_filename_re = re.compile(r"(filename : ')([A-Za-z]:\\.*?)(')")
warning_message_truncation_re = re.compile(r"\[\d+ chars\]")
tempfile_posix_re = re.compile(r"/tmp/tmp[a-z0-9_]*")
tempfile_win_re = re.compile(r"([Tt]emp)[\\/]+[^'\\/]*")
test_tmp_re = re.compile(r"(%40|@)test_\d+_tmp")

logging_info_re = re.compile(r"^Nuitka(-\w+)?:([-\w]+:)? ")
logging_warning_re = re.compile(r"^Nuitka.*?:WARNING")

gcc_in_function_re = re.compile(r".*: In function '.*':$")
gcc_var_tracking_size_limit_message = """\
variable tracking size limit exceeded with -fvar-tracking-assignments, retrying without"""

# GCC LTO uses make for parallel linking, and with clock skew in the
# environment, it emits these warnings that are not relevant to the
# comparison..
make_clock_skew_file_re = re.compile(
    r"^make(\[\d+\])?: [Ww]arning: File '.*' has modification time .* in the future$"
)
make_clock_skew_summary_re = re.compile(
    r"^make(\[\d+\])?: [Ww]arning: +Clock skew detected\. +"
    r"Your build may be incomplete\.$"
)

# Python3.11 style traceback carets are not done by Nuitka (yet?)
syntax_error_caret_re = re.compile(r"^\s*~*\^*~*$")

timing_re = re.compile(r"in [0-9]+.[0-9][0-9](s| seconds)")

took_ms_re = re.compile(r"took \d+ ms")

did_you_mean_re = re.compile(r"\. Did you mean:? '.*?'\?")
site_initialization_re = re.compile(
    r"\. Site initialization is disabled, .*?environment\?"
)
# spell-checker:enable


def _getNormalizedFilename(path):
    path = os.path.realpath(os.path.abspath(path))

    if isWin32Windows():
        # Before Python 3.8, 'os.path.realpath' on Windows does not expand 8.3
        # short file names.
        try:
            long_path = getWindowsLongPathName(path)
        except OSError:
            pass
        else:
            if type(path) is bytes:
                long_path = long_path.encode("utf8")

            path = long_path

    return path


def traceback_re_callback(match):
    # spell-checker: disable-next-line
    return r'%sile "%s", line %s' % (
        match.group(1),
        _getNormalizedFilename(match.group(2)),
        match.group(3),
    )


def import_name_error_re_callback(match):
    return r"%s( >> %s)" % (
        match.group(1),
        _getNormalizedFilename(match.group(2)),
    )


def warning_message_filename_re_callback(match):
    # 'WarningMessage' reprs escape backslashes in the filename.
    path = match.group(2).replace("\\\\", "\\")

    return "%s%s%s" % (
        match.group(1),
        _getNormalizedFilename(path).replace("\\", "\\\\"),
        match.group(3),
    )


def splitOutputLines(output):
    lines = output.split(b"\n")

    result = []

    for line in lines:
        if type(line) is not str:
            try:
                line = line.decode("utf-8" if os.name != "nt" else "cp850")
            except UnicodeDecodeError:
                line = repr(line)

        if line.endswith("\r"):
            line = line[:-1]

        result.append(line)

    return result


def _normalizeTracebackSourceLine(line):
    stripped_line = line.lstrip()

    if not stripped_line or syntax_error_caret_re.match(stripped_line):
        return line

    return "    " + stripped_line


def makeDiffable(output, ignore_warnings, syntax_errors):
    # Take any arbitrary test output from CPython and make it work against
    # Nuitka's output. For example, some tracebacks would take a lot of work
    # to implement for little benefit, so they're omitted with this function.
    # Of course many cases to deal with,
    # pylint: disable=too-many-branches,too-many-statements

    result = []

    # Fix import "readline" because output sometimes starts with "\x1b[?1034h"
    m = re.match(b"\\x1b\\[[^h]+h", output)
    if m:
        output = output[len(m.group()) :]

    lines = splitOutputLines(output)
    if syntax_errors:
        for line in lines:
            if line.startswith("SyntaxError:"):
                lines = [line]
                break

    skip_gcc_source_context = False

    for index, line in enumerate(lines):
        if skip_gcc_source_context:
            skip_gcc_source_context = False

            if line.startswith(" "):
                continue

        if line.startswith("REFCOUNTS") and "[" in line:
            first_value = line[line.find("[") + 1 : line.find(",")]
            last_value = line[line.rfind(" ") + 1 : line.rfind("]")]
            line = line.replace(first_value, "xxxxx").replace(last_value, "xxxxx")

        if line.startswith("[") and line.endswith("refs]"):
            continue

        if ignore_warnings and logging_warning_re.match(line):
            continue

        if gcc_var_tracking_size_limit_message in line:
            if result and gcc_in_function_re.match(result[-1]):
                result.pop()

            skip_gcc_source_context = True
            continue

        # Infos are always ignored.
        if logging_info_re.match(line):
            continue

        if line.startswith("Nuitka-Inclusion:WARNING: Cannot follow import to module"):
            continue
        if line.startswith("Nuitka:WARNING: Cannot detect Linux distribution"):
            continue
        if line.startswith(
            "Nuitka-Options:WARNING: You did not specify to follow or include"
        ):
            continue
        if line.startswith("Nuitka-Options:WARNING: Using system 'patchelf' version"):
            continue
        if line.startswith("Nuitka:WARNING: Using very slow fallback for ordered sets"):
            continue
        if line.startswith("Nuitka:WARNING: On Windows, support for input/output"):
            continue
        if line.startswith("Nuitka:WARNING:     Complex topic"):
            continue
        if line.startswith("Nuitka:WARNING:") and "matching checksum" in line:
            continue

        # TODO: Maybe we need Nuitka-Prompt as a logger used there?
        if (
            line.startswith(
                (
                    "Nuitka depends on '",
                    "Nuitka will make use of ccache",
                    "Fully automatic, cached.",
                )
            )
            or "Is it OK to download" in line
        ):
            continue

        if syntax_error_caret_re.match(line):
            # Nuitka does not produce PEP 657 caret lines in traceback output.
            # Drop them from CPython's side to match.
            continue

        line = instance_re.sub(r"at 0xxxxxxxxx\1", line)
        line = instance_re_truncated.sub(r"[x chars]xxxx", line)
        line = thread_re.sub(r"Thread 0xXXXXXXXX", line)
        line = compiled_types_re.sub(r"\1", line)
        line = global_name_error_re.sub(r"\1\2\3", line)

        line = module_repr_re.sub(r"\1xxxxx\2", line)

        # Frozen modules of 3.11, _imp._frozen_module_names
        # spell-checker: ignore sitebuiltins
        for module_name in (
            "zipimport",
            "abc",
            "codecs",
            "io",
            "_collections_abc",
            "_sitebuiltins",
            "genericpath",
            "ntpath",
            "posixpath",
            "os.path",
            "os",
            "site",
            "stat",
        ):
            line = line.replace(
                "<module '%s' (frozen)>" % module_name,
                "<module '%s' from 'xxxxx'>" % module_name,
            )

        line = non_ascii_error_rt.sub(r"\1 xxxx", line)
        line = timing_re.sub(r"in x.xx seconds", line)
        line = took_ms_re.sub(r"took xx ms", line)

        # Windows has a different "os.path", update according to it.
        line = line.replace("ntpath", "posixpath")

        # This URL is updated, and Nuitka outputs the new one, but we test
        # against versions that don't have that.
        line = line.replace(
            "http://www.python.org/peps/pep-0263.html",
            "http://python.org/dev/peps/pep-0263/",
        )

        # spell-checker: disable-next-line
        line = ran_tests_re.sub(r"\1x.xxxs", line)

        line = traceback_re.sub(traceback_re_callback, line)

        line = import_name_error_re.sub(import_name_error_re_callback, line)

        if "WarningMessage" in line:
            line = warning_message_filename_re.sub(
                warning_message_filename_re_callback, line
            )

            # The truncation count of "unittest" reprs varies with the length
            # of the file paths they contain, e.g. short paths that Nuitka
            # binaries report on Windows.
            line = warning_message_truncation_re.sub("[xxxxx chars]", line)

        # spell-checker: disable-next-line
        line = tempfile_posix_re.sub(r"/tmp/tmpxxxxxxx", line)

        # Temp files on Windows have random names in error messages too.
        line = tempfile_win_re.sub(r"\1\\xxxxx", line)

        # Test support temp names contain the process ID.
        line = test_tmp_re.sub(r"\1test_xxxxx_tmp", line)

        line = did_you_mean_re.sub("", line)

        # CPython 3.15 adds a hint to import errors when site initialization is
        # disabled. Nuitka's subinterpreters inherit that state from Nuitka's
        # own startup, where site import is delayed, so it is not meaningful.
        line = site_initialization_re.sub("", line)

        # This is a bug potentially, occurs only for CPython when re-directed,
        # we are going to ignore the issue as Nuitka is fine.
        if line == """\
Exception RuntimeError: 'maximum recursion depth \
exceeded while calling a Python object' in \
<type 'exceptions.AttributeError'> ignored""":
            continue

        # TODO: Harmonize exception ignored in function or method.
        if re.match("Exception ignored in:.*__del__", line):
            continue

        # This is also a bug potentially, but only visible under
        # CPython
        line = python_win_lib_re.sub(r"C:\\Python\1Lib", line)

        # Port numbers can be random, lets ignore them
        line = local_port_re.sub(r"\1:xxxxx", line)

        # This is a bug with clang potentially, can't find out why it says that.
        if line == "/usr/bin/ld: warning: .init_array section has zero size":
            continue

        # This occurs if 32bit libs exist on a 64bit system.
        if re.match(".*ld: skipping incompatible .* when searching for .*", line):
            continue

        # This is for NetBSD and OpenBSD, which seems to build "libpython" so
        # that it gives such warnings.
        if "() possibly used unsafely" in line or "() is almost always misused" in line:
            continue

        # This is for CentOS5, where the linker says this, and it's hard to
        # disable
        if "skipping incompatible /usr/lib/libpython2.6.so" in line:
            continue

        # This is for self compiled Python with default options, gives this
        # harmless option for every time we link to "libpython".
        # spell-checker: ignore tempnam,tmpnam
        if (
            "is dangerous, better use `mkstemp'" in line
            or "In function `posix_tempnam'" in line
            or "In function `posix_tmpnam'" in line
        ):
            continue

        # Ignore spurious clcache warning.
        if "clcache: persistent json file" in line or "clcache: manifest file" in line:
            continue

        # Ignore clock skew warnings of make used by GCC LTO linking.
        if make_clock_skew_file_re.match(line) or make_clock_skew_summary_re.match(
            line
        ):
            continue

        # Some tests do malloc too large things on purpose
        if "WARNING: AddressSanitizer failed to allocate" in line:
            continue

        # Ignore manual error message of CPython 3.11 that is different from the generic one for super
        line = line.replace(
            "super() argument 1 must be a type, not NoneType",
            "super() argument 1 must be type, not None",
        )
        line = line.replace(
            "super() argument 1 must be a type", "super() argument 1 must be type"
        )

        # Ignore logger message on macOS that will have timestamps and program name
        # that differ without forcing logger config to avoid it.
        if "XType: Using static font registry" in line:
            continue

        # Ignore macOS system log noise emitted by GUI backends such as
        # matplotlib. This contains timestamp, process name, and ids that are
        # expected to differ between CPython and compiled binaries.
        # spell-checker: ignore NSXPC
        if (
            "NSXPCSharedListener endpointForReply:withListenerName:replyErrorCode"
            in line
            and "ClientCallsAuxiliary" in line
            and "Connection interrupted" in line
        ):
            continue

        if re.search(r"Gtk-WARNING.*cannot open display", line):
            continue

        # Ensure that there's only a single line for each file in the traceback
        if 'File "' in line:
            end_index = None

            # Nuitka: The C-API traceback_print produces blank lines between
            # frames that CPython does not. Strip them from both sides.
            while index + 1 < len(lines) and lines[index + 1] == "":
                lines.pop(index + 1)

            if index + 1 < len(lines):
                next_line = lines[index + 1]

                if next_line.startswith("  "):
                    lines[index + 1] = _normalizeTracebackSourceLine(next_line)

                while index + 2 < len(lines) and lines[index + 2] == "":
                    lines.pop(index + 2)

            for next_index, next_line in enumerate(lines[index + 1 :]):
                # TODO: Deduplicate this code.
                if type(next_line) is not str:
                    try:
                        next_line = next_line.decode(
                            "utf-8" if os.name != "nt" else "cp850"
                        )
                    except UnicodeDecodeError:
                        next_line = repr(next_line)

                # If there's no indent, then we're no longer in a traceback.
                if ('File "' in next_line) or (not next_line.startswith("  ")):
                    end_index = next_index - 1
                    break

            if end_index is not None:
                for _ in range(end_index):
                    lines.pop(index + 2)

        result.append(line)

    return result


def colorizeDiff(lines):
    for line in lines:
        if line.startswith(("+++", "---")):
            yield wrapWithStyles(line, ("yellow", "bold"))
        elif line.startswith("+"):
            yield wrapWithStyles(line, ("green",))
        elif line.startswith("-"):
            yield wrapWithStyles(line, ("red",))
        elif line.startswith("@@"):
            yield wrapWithStyles(line, ("blue", "bold"))
        else:
            yield line


def compareOutput(
    kind,
    out_cpython,
    out_nuitka,
    ignore_warnings,
    syntax_errors,
    trace_result=True,
    no_diffable=False,
    compiled_only_exclusive_lines=(),
    uncompiled_only_exclusive_lines=(),
):
    # Many cases to deal with, pylint: disable=too-many-branches,too-many-locals
    if no_diffable:
        old_lines = splitOutputLines(out_cpython)
        new_lines = splitOutputLines(out_nuitka)
    else:
        old_lines = makeDiffable(out_cpython, ignore_warnings, syntax_errors)
        new_lines = makeDiffable(out_nuitka, ignore_warnings, syntax_errors)

    exclusive_line_failures = 0

    if compiled_only_exclusive_lines:
        for expected in compiled_only_exclusive_lines:
            if expected not in new_lines:
                if trace_result:
                    my_print(
                        "Error: Expected compiled-only line %r not found in Nuitka output."
                        % expected,
                    )
                exclusive_line_failures += 1

        new_lines = [
            line for line in new_lines if line not in compiled_only_exclusive_lines
        ]

    if uncompiled_only_exclusive_lines:
        for expected in uncompiled_only_exclusive_lines:
            if expected not in old_lines:
                if trace_result:
                    my_print(
                        "Error: Expected uncompiled-only line %r not found in CPython output."
                        % expected,
                    )
                exclusive_line_failures += 1

        old_lines = [
            line for line in old_lines if line not in uncompiled_only_exclusive_lines
        ]

    diff = getUnifiedDiff(
        old_lines=old_lines,
        new_lines=new_lines,
        old_filename="%s (%s)" % (os.environ["PYTHON"], kind),
        new_filename="%s (%s)" % ("nuitka", kind),
        num_lines=3,
        lineterm="",  # spell-checker: ignore lineterm
    )

    if canUseColor(sys.stdout):
        diff = colorizeDiff(diff)

    result = list(diff)

    if result:
        if trace_result:
            for line in result:
                my_print(line)

        return 1
    elif exclusive_line_failures:
        return 1
    else:
        return 0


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
