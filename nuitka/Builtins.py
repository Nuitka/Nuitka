#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Built-ins module. Information about built-ins of the running Python."""

import sys
from types import BuiltinFunctionType, FunctionType, GeneratorType, ModuleType

from nuitka.__past__ import GenericAlias, UnionType, builtins
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.PythonVersions import python_version


def _getBuiltinExceptionNames():
    def isExceptionName(builtin_name):
        return builtin_name.endswith(("Error", "Exception")) or builtin_name in (
            "StopIteration",
            "GeneratorExit",
            "SystemExit",
            "NotImplemented",
            "KeyboardInterrupt",
            "StopAsyncIteration",
        )

    exceptions = OrderedDict()

    # Hide Python3 changes for built-in exception names
    if python_version < 0x300:
        import exceptions as builtin_exceptions  # python2 code, pylint: disable=import-error

        for key in sorted(dir(builtin_exceptions)):
            name = str(key)

            if isExceptionName(name):
                exceptions[name] = getattr(builtin_exceptions, key)

        for key in sorted(dir(builtins)):
            name = str(key)

            if isExceptionName(name):
                exceptions[name] = getattr(builtins, key)
    else:
        for key in sorted(dir(builtins)):
            if isExceptionName(key):
                exceptions[key] = getattr(builtins, key)

    return list(exceptions.keys()), exceptions


builtin_exception_names, builtin_exception_values = _getBuiltinExceptionNames()
builtin_exception_values_list = tuple(builtin_exception_values.values())


# Whether calling the builtin with arbitrary positional arguments can raise
# an exception other than an allocation failure. NotImplemented is included
# because the builtin exception name inventory also contains this sentinel.
builtin_exception_constructor_raises = {
    "ArithmeticError": False,
    "AssertionError": False,
    "AttributeError": False,
    "BaseException": False,
    "BlockingIOError": True,
    "BrokenPipeError": True,
    "BufferError": False,
    "ChildProcessError": True,
    "ConnectionAbortedError": True,
    "ConnectionError": True,
    "ConnectionRefusedError": True,
    "ConnectionResetError": True,
    "EOFError": False,
    "EnvironmentError": True,
    "Exception": False,
    "FileExistsError": True,
    "FileNotFoundError": True,
    "FloatingPointError": False,
    "GeneratorExit": False,
    "IOError": True,
    "ImportCycleError": False,
    "ImportError": False,
    "IndentationError": True,
    "IndexError": False,
    "InterruptedError": True,
    "IsADirectoryError": True,
    "KeyError": False,
    "KeyboardInterrupt": False,
    "LookupError": False,
    "MemoryError": False,
    "ModuleNotFoundError": False,
    "NameError": False,
    "NotADirectoryError": True,
    "NotImplemented": True,
    "NotImplementedError": False,
    "OSError": True,
    "OverflowError": False,
    "PermissionError": True,
    "ProcessLookupError": True,
    "PythonFinalizationError": False,
    "RecursionError": False,
    "ReferenceError": False,
    "RuntimeError": False,
    "StandardError": False,
    "StopAsyncIteration": False,
    "StopIteration": False,
    "SyntaxError": True,
    "SystemError": False,
    "SystemExit": False,
    "TabError": True,
    "TimeoutError": True,
    "TypeError": False,
    "UnboundLocalError": False,
    "UnicodeDecodeError": True,
    "UnicodeEncodeError": True,
    "UnicodeError": False,
    "UnicodeTranslateError": True,
    "VMSError": True,
    "ValueError": False,
    "WindowsError": True,
    "ZeroDivisionError": False,
    "_IncompleteInputError": True,
}

# New builtin exception names must be classified explicitly; older Python
# versions naturally expose only a subset of the names.
assert not set(builtin_exception_names).difference(
    builtin_exception_constructor_raises
), set(builtin_exception_names).difference(builtin_exception_constructor_raises)


# Just to make sure it's covering these cases correctly.
assert "TypeError" in builtin_exception_names
assert "ValueError" in builtin_exception_names
assert "StopIteration" in builtin_exception_names
assert "GeneratorExit" in builtin_exception_names
assert "AssertionError" in builtin_exception_names
assert "BaseException" in builtin_exception_names
assert "Exception" in builtin_exception_names
assert "NotImplemented" in builtin_exception_names

assert "StopAsyncIteration" in builtin_exception_names or python_version < 0x350


def getBuiltinExceptionIdentifier(exception_name):
    """Get the C identifier of a built-in exception name.

    Notes:
        Usually that is the name prefixed with "PyExc_", but some built-in
        exceptions have a C name that differs from their name.

    Args:
        exception_name: Name of the built-in exception.

    Returns:
        C identifier of the built-in exception.
    """
    assert "PyExc" not in exception_name, exception_name

    if exception_name == "NotImplemented":
        return "Py_NotImplemented"

    # The builtin name has a leading underscore, but the C name does not.
    if exception_name == "_IncompleteInputError":
        return "PyExc_IncompleteInputError"

    return "PyExc_%s" % exception_name


def _getBuiltinNames():
    names = [str(x) for x in dir(builtins)]
    names.sort()

    for builtin_exception_name in builtin_exception_names:
        if builtin_exception_name in names:
            names.remove(builtin_exception_name)

    names.remove("__doc__")
    names.remove("__name__")
    names.remove("__package__")

    if "__loader__" in names:
        names.remove("__loader__")

    if "__spec__" in names:
        names.remove("__spec__")

    warnings = []

    for builtin_name in names:
        if builtin_name.endswith("Warning"):
            warnings.append(builtin_name)

    for builtin_name in warnings:
        names.remove(builtin_name)

    return names, warnings


builtin_names, builtin_warnings = _getBuiltinNames()
builtin_named_values = dict((getattr(builtins, x), x) for x in builtin_names)
builtin_named_values_list = tuple(builtin_named_values)

assert type in builtin_named_values

assert "__import__" in builtin_names
assert "int" in builtin_names
assert "type" in builtin_names

assert "__doc__" not in builtin_names
assert "sys" not in builtin_names

builtin_all_names = builtin_names + builtin_exception_names + builtin_warnings


def getBuiltinTypeNames():
    result = []

    for builtin_name in builtin_names:
        if isinstance(getattr(builtins, builtin_name), type):
            result.append(builtin_name)

    return tuple(sorted(result))


builtin_type_names = getBuiltinTypeNames()


def _getAnonBuiltins():
    # We use the order when encoding in the constants blob. Therefore it is imported
    # to not reorder these values, the C side uses the absolute indexes.
    anon_names = OrderedDict()
    anon_codes = OrderedDict()

    # Strangely these are not in Python3 types module
    anon_names["NoneType"] = type(None)
    anon_codes["NoneType"] = "Py_TYPE(Py_None)"

    anon_names["ellipsis"] = type(Ellipsis)  # see above
    anon_codes["ellipsis"] = "&PyEllipsis_Type"

    anon_names["NotImplementedType"] = type(NotImplemented)
    anon_codes["NotImplementedType"] = "Py_TYPE(Py_NotImplemented)"

    anon_names["function"] = FunctionType
    anon_codes["function"] = "&PyFunction_Type"

    anon_names["generator"] = GeneratorType
    anon_codes["generator"] = "&PyGenerator_Type"

    anon_names["builtin_function_or_method"] = BuiltinFunctionType
    anon_codes["builtin_function_or_method"] = "&PyCFunction_Type"

    # Can't really have it until we have __nuitka__
    # "compiled_function"          : BuiltinFunctionType,
    # "compiled_generator"         : GeneratorType, # see above
    # anon_codes["compiled_function"] =  "&Nuitka_Function_Type"
    # anon_codes["compiled_generator"] =  "&Nuitka_Generator_Type"

    anon_names["code"] = type(_getAnonBuiltins.__code__)
    anon_codes["code"] = "&PyCode_Type"

    anon_names["module"] = ModuleType
    anon_codes["module"] = "&PyModule_Type"

    if python_version < 0x300:
        # There are only there for Python2,
        # pylint: disable=I0021,no-name-in-module
        from types import ClassType, InstanceType, MethodType

        # We can to be sure of the type here, so use open without encoding, pylint: disable=unspecified-encoding
        with open(sys.executable) as any_file:
            anon_names["file"] = type(any_file)
        anon_codes["file"] = "&PyFile_Type"

        anon_names["classobj"] = ClassType
        anon_codes["classobj"] = "&PyClass_Type"

        anon_names["instance"] = InstanceType
        anon_codes["instance"] = "&PyInstance_Type"

        anon_names["instancemethod"] = MethodType
        anon_codes["instancemethod"] = "&PyMethod_Type"

    if python_version >= 0x270:
        anon_names["version_info"] = type(sys.version_info)
        anon_codes["version_info"] = 'Py_TYPE(Nuitka_SysGetObject("version_info"))'

    if python_version >= 0x390:
        assert GenericAlias is not None

        anon_names["GenericAlias"] = GenericAlias
        anon_codes["GenericAlias"] = "&Py_GenericAliasType"

    if UnionType is not None:
        # 3.10 only code, pylint: disable=I0021,unsupported-binary-operation

        # Note: The name changed in Python3.14 to "Union", before it was UnionType.
        union_name = UnionType.__name__

        anon_names[union_name] = type(int | str)
        anon_codes[union_name] = "Nuitka_PyUnion_Type"

    return anon_names, anon_codes


builtin_anon_names, builtin_anon_codes = _getAnonBuiltins()
builtin_anon_values = OrderedDict((b, a) for a, b in builtin_anon_names.items())

# For being able to check if it's not hashable, we need something not using
# a hash.
builtin_anon_value_list = tuple(builtin_anon_values)

_exception_size_cache = {}


def _getExceptionObjectSize(exception_type):
    if exception_type not in _exception_size_cache:
        # spell-checker: ignore getsizeof
        _exception_size_cache[exception_type] = sys.getsizeof(exception_type())

    return _exception_size_cache[exception_type]


_base_exception_size = _getExceptionObjectSize(BaseException)


def isBaseExceptionSimpleExtension(exception_type):
    def checkBases(exc_type):
        for base_exception_type in exc_type.__bases__:
            if base_exception_type is BaseException:
                return True

            if checkBases(base_exception_type):
                return True

        return False

    return (
        checkBases(exception_type)
        and _getExceptionObjectSize(exception_type) == _base_exception_size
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
