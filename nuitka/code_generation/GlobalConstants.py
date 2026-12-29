#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Global constant values."""

from nuitka.__past__ import long
from nuitka.options.Options import isDeploymentMode, shallMakeModule
from nuitka.plugins.Hooks import getExtraConstantDefaultPopulation
from nuitka.PythonVersions import python_version
from nuitka.targets.Targets import isWin32Target

# spell-checker: ignore fromlist


def getConstantDefaultPopulation():
    """Return values for non-trivial constants.

    Constants that have a direct name (e.g. 'Py_True') are trivial; these are
    for things that must be constructed through code.
    """

    # pylint: disable=too-many-branches,too-many-statements

    # Note: Can't work with set here, because we need to put in some values that
    # cannot be hashed.

    result = [
        # Basic values that the helper code uses all the time.
        (),
        {},
        0,
        1,
        -1,
        # Some math operations shortcut to these
        0.0,
        -0.0,
        1.0,
        -1.0,
        long(0),
        "",
        # For Python3 empty bytes, no effect for Python2, same as "", used for
        # code objects.
        b"",
        # Name of module code objects, shared by all of them.
        "<module>",
        # Name of generator expression code objects, shared by all of them.
        "<genexpr>",
        # Python mechanics, used in various helpers.
        "__module__",
        "__class__",
        "__name__",
        "__package__",
        "__bases__",
        "__metaclass__",
        "__abstractmethods__",
        "__closure__",
        "__instancecheck__",
        "__subclasscheck__",
        "__dict__",
        "__doc__",
        "__file__",
        "__path__",
        "__enter__",
        "__exit__",
        "__builtins__",
        "__all__",
        "__init__",
        "__cmp__",
        "__iter__",
        "__getitem__",
        "__length_hint__",
        "__loader__",
        # Nuitka specific
        "__compiled__",
        "__nuitka__",
        "__uncompiled__",
        # Environment variable handling in helper code.
        "environ",
        # Patched module name.
        "inspect",
        # Names of built-ins used in helper code.
        "compile",
        "eval",
        "exec",
        "range",
        "open",
        "super",
        "sum",
        "format",
        "__import__",
        "bytearray",
        "staticmethod",
        "classmethod",
        "keys",
        "get",
        "pop",
        "join",
        "print",
        # Arguments of __import__ built-in used in helper code.
        "name",
        "globals",
        "locals",
        "vars",
        "dir",
        "fromlist",
        "level",
        "closure",
        # Meta path based loader.
        "read",
        "rb",
        "r",
        "w",
        "b",
        "lower",
        "loader",
        "reload",
        # File handling
        "/",
        "\\",
        "path",
        "basename",
        "dirname",
        "abspath",
        "isabs",
        "normpath",
        "exists",
        "isdir",
        "isfile",
        "listdir",
        "stat",
        "lstat",
        "close",
    ]

    # Pickling of instance methods.
    if python_version < 0x300:
        result += ("__newobj__",)
    else:
        result += ("getattr",)

    if python_version >= 0x300:
        result += ("__cached__",)

    if python_version >= 0x300:
        # For Python3 print
        result += ("end", "file")

        result.append("bytes")

        # Module lock handling of direct imports.
        result += ("acquire", "release")

    # For the pkgutil.iter_modules replacement helper.
    result += ("ModuleInfo", "get_importer", "iter_importer_modules")

    # For the importlib.metadata.entry_points replacement helper.
    if python_version >= 0x3A0:
        result += (
            "_normalized_name",
            "entry_points",
            "find_distributions",
            "DistributionFinder",
            "Context",
            "SelectableGroups",
            "load",
            "EntryPoints",
            "select",
        )

    # For meta path based loader, iter_modules and Python3 "__name__" to
    # "__package__" parsing
    result.append(".")

    # For star imports checking private symbols
    result.append("_")
    if python_version < 0x300:
        result.append("_")

    if python_version >= 0x300:
        result.append("__loader__")
        result.append("__annotations__")

        # YIELD_FROM uses this
        result.append("send")

    if python_version >= 0x300:
        result += (
            # YIELD_FROM uses this
            "throw",
        )

    if python_version < 0x300:
        # For patching Python2 internal class type
        result += ("__getattr__", "__setattr__", "__delattr__")

        # For setting Python2 "sys" attributes for current exception
        result += ("exc_type", "exc_value", "exc_traceback")

    if python_version < 0x300:
        result.append("xrange")

    if not shallMakeModule():
        # The "site" module is referenced in inspect patching.
        result.append("site")

    # Built-in original values
    if not shallMakeModule():
        result += ("type", "len", "range", "repr", "int", "iter")

        if python_version < 0x300:
            result.append("long")

    if python_version >= 0x300:
        # Work with the __spec__ module attribute.
        result += ("__spec__", "_initializing", "parent", "find_spec")

    if python_version >= 0x350:
        # Patching the types module.
        result.append("types")

        # Converting module names
        result.append("ascii")
        result.append("punycode")

        # Removing the "__await__" attribute added to the compiled generator
        # type by its "am_await" slot.
        result.append("__await__")

    if not shallMakeModule():
        result.append("__main__")

    if shallMakeModule():
        result.append("loader")

    if python_version >= 0x360:
        result.append("__classcell__")
        result.append("__fspath__")

    # Resource reader files interface, including for backport
    if python_version >= 0x390:
        result.append("as_file")
        result.append("register")

    if python_version >= 0x370:
        result.append("__class_getitem__")

    if python_version >= 0x370:
        # Reconfiguring stdout
        result.append("reconfigure")
        result.append("encoding")
        result.append("line_buffering")

    if python_version >= 0x3A0:
        result.append("__match_args__")
        result.append("__args__")

    if python_version >= 0x3B0:
        result.append("__aenter__")
        result.append("__aexit__")

        # Exception group "split" and "derive" methods, and metadata of it.
        result.append("derive")
        result.append("split")
        result.append("__notes__")

        if python_version >= 0x3C0:
            result.append("Unpack")

    if python_version >= 0x3D0:
        # Register the frame locals proxy with the "Mapping" abstract base class.
        result.append("Mapping")

    if python_version >= 0x3E0:
        # For exception complaint using __qualname__.
        result.append("__qualname__")

    if 0x3C0 <= python_version < 0x3F0:
        result.append("getasyncgenstate")

    if python_version >= 0x3C0:
        for prefix in (
            ("GEN", "CORO", "AGEN") if python_version >= 0x3F0 else ("AGEN",)
        ):
            for state in ("CREATED", "RUNNING", "SUSPENDED", "CLOSED"):
                result.append("%s_%s" % (prefix, state))

    if isWin32Target():
        result.append("fileno")

    if not isDeploymentMode():
        result.append("args")

    for value in getExtraConstantDefaultPopulation():
        if value not in result:
            result.append(value)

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
