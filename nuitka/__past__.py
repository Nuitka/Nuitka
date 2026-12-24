#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""
Module like __future__ for things that are changed between Python2 and Python3.

These are here to provide compatible fall-backs. This is required to run the
same code easily with both CPython2 and CPython3. Sometimes, we do not care
about the actual types, or API, but would rather just check for something to
be a "in (str, unicode)" rather than making useless version checks.

"""

import pkgutil
import re
import sys
import time
from hashlib import md5 as _md5

# pylint: disable=invalid-name,self-assigning-variable

if str is bytes:
    import __builtin__ as builtins  # Python2 code, pylint: disable=import-error
else:
    import builtins

# Work around for CPython 3.x renaming "long" to "int".
if str is bytes:
    long = long  # Python2 code, pylint: disable=undefined-variable
else:
    long = int

# Work around for CPython 3.x renaming "unicode" to "str".
if str is bytes:
    unicode = unicode  # Python2 code, pylint: disable=undefined-variable
else:
    unicode = str


if str is bytes:

    def iterItems(d):
        return d.iteritems()

else:

    def iterItems(d):
        return d.items()


if str is not bytes:
    raw_input = input
    xrange = range
    basestring = str
else:
    raw_input = raw_input
    xrange = xrange
    basestring = basestring


if str is bytes:
    from cStringIO import (  # Python2 code, pylint: disable=import-error
        StringIO,
    )
else:
    from io import StringIO

if str is bytes:
    BytesIO = StringIO
else:
    from io import BytesIO

try:
    from functools import total_ordering
except ImportError:
    # Lame replacement for functools.total_ordering, which does not exist on
    # Python2.6, this requires "<" and "=" and adds all other operations.
    def total_ordering(cls):
        cls.__ne__ = lambda self, other: not self == other
        cls.__le__ = lambda self, other: self == other or self < other
        cls.__gt__ = lambda self, other: self != other and not self < other
        cls.__ge__ = lambda self, other: self == other and not self < other

        return cls


if str is bytes:
    # Python2 only code, pylint: disable=I0021,deprecated-class,no-name-in-module
    from collections import Iterable, MutableSet
else:
    from collections.abc import Iterable, MutableSet

if str is bytes:
    intern = intern  # Python2 code, pylint: disable=undefined-variable
else:
    intern = sys.intern

if str is bytes:
    unichr = unichr  # Python2 code, pylint: disable=undefined-variable
else:
    unichr = chr

if str is bytes:
    to_byte = chr
    from_byte = ord
else:

    def to_byte(value):
        assert type(value) is int and 0 <= value < 256, value
        return bytes((value,))

    def from_byte(value):
        assert type(value) is bytes and len(value) == 1, value
        return value[0]


try:
    from typing import GenericAlias
except ImportError:
    GenericAlias = None

try:
    from types import UnionType
except ImportError:
    UnionType = None

try:
    frozendict = frozendict  # pylint: disable=I0021,redefined-builtin
except NameError:
    frozendict = None

try:
    sentinel = sentinel  # pylint: disable=I0021,redefined-builtin
except NameError:
    sentinel = None


if str is bytes:
    try:
        import subprocess32 as subprocess
    except ImportError:
        import subprocess
else:
    import subprocess

# Just to make this not Windows-specific.
WindowsError = OSError  # pylint: disable=I0021,redefined-builtin

# Make it available for Python2 as well
PermissionError = (  # pylint: disable=redefined-builtin
    PermissionError if str is not bytes else OSError
)

# Make it available for Python2 as well
FileNotFoundError = (  # pylint: disable=redefined-builtin
    FileNotFoundError if str is not bytes else (OSError, IOError)
)

if not hasattr(pkgutil, "ModuleInfo"):
    # Python3.5 or lower do not return namedtuple, but it's nicer to read code with it.
    # spell-checker: ignore ispkg
    from collections import namedtuple

    ModuleInfo = namedtuple("ModuleInfo", "module_finder name ispkg")

    def iter_modules(path=None, prefix=""):
        for item in pkgutil.iter_modules(path, prefix):
            yield ModuleInfo(*item)

else:
    iter_modules = pkgutil.iter_modules


if sys.version_info >= (2, 7):
    re_sub = re.sub
else:

    def re_sub(pattern, repl, string, count=0, flags=0):
        """re.sub wrapper with flags keyword for Python 2.6.

        Python 2.6 re.sub does not accept a flags argument.
        This helper compiles when flags are given.
        """

        if flags:
            # If pattern is already compiled, use its sub method with updated flags
            # otherwise compile string pattern with flags.
            if hasattr(pattern, "sub"):
                # Compiled pattern: re-compile with combined flags if possible.
                try:
                    combined_flags = pattern.flags | flags
                except AttributeError:
                    combined_flags = flags

                pattern = re.compile(pattern.pattern, combined_flags)

                return pattern.sub(repl, string, count=count)

            return re.compile(pattern, flags).sub(repl, string, count=count)

        return re.sub(pattern, repl, string, count=count)


try:
    ExceptionGroup = ExceptionGroup  # pylint: disable=I0021,redefined-builtin
except NameError:
    ExceptionGroup = None

try:
    BaseExceptionGroup = BaseExceptionGroup  # pylint: disable=I0021,redefined-builtin
except NameError:
    BaseExceptionGroup = None

try:
    BrokenPipeError = BrokenPipeError  # pylint: disable=I0021,redefined-builtin
except NameError:
    BrokenPipeError = OSError

try:
    _md5()
except ValueError:
    # On FIPS compliant systems, checks might be enabled that require
    # this parameter to be set, spell-checker: ignore FIPS
    def md5(value=b""):
        return _md5(value, usedforsecurity=False)

else:
    md5 = _md5


try:
    perf_counter = time.perf_counter
except AttributeError:
    # Python2 didn't have it yet.
    perf_counter = time.time

try:
    process_time = time.process_time
except AttributeError:
    # Python 2 lacked time.process_time; time.clock is process CPU time on non-Windows.
    if sys.platform != "win32":
        process_time = time.clock  # pylint: disable=I0021,no-member
    else:
        process_time = time.time


try:
    import imp  # Before Python3.12 only, pylint: disable=I0021,import-error

    imp.get_suffixes  # Just to test the attribute, pylint: disable=pointless-statement
except (AttributeError, ImportError):
    import _imp as imp

try:
    import selectors  # pylint: disable=unused-import
except ImportError:
    selectors = None

try:
    import fcntl  # pylint: disable=unused-import
except ImportError:
    fcntl = None

# For PyLint to be happy.
assert long
assert unicode
assert StringIO
assert BytesIO
assert type(xrange) is type, xrange
assert total_ordering
assert intern
assert builtins
assert Iterable
assert MutableSet
assert subprocess
assert GenericAlias or intern
assert UnionType or intern
assert frozendict or intern
assert sentinel or intern
assert FileNotFoundError
assert imp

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
