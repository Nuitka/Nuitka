#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


# pylint: disable=missing-module-docstring,protected-access,used-before-assignment


# Nuitka will optimize this away, but VS code will warn about them otherwise.
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    compiled_function_tables = {}

try:
    import cloudpickle
except ImportError:
    pass
else:

    def _create_compiled_function(module_name, func_values):
        if module_name not in compiled_function_tables:
            __import__(module_name)
            if module_name in ("__main__", "__mp_main__") and sys.modules[
                module_name
            ] is sys.modules.get("__parents_main__"):
                module_name = "__parents_main__"
                function_index = func_values[0]
                if type(function_index) is tuple:
                    func_values = (function_index[1],) + func_values[1:]
                elif function_index >= 0:
                    raise TypeError(
                        "Missing compiled function key for spawned main module."
                    )

        return compiled_function_tables[module_name][1](*func_values)

    # The helper is defined in an internal trigger module that is not in
    # "sys.modules", but pickle needs to find it by reference, so publish it in
    # the visible "cloudpickle" module instead.
    cloudpickle._create_compiled_function = _create_compiled_function
    _create_compiled_function.__module__ = cloudpickle.__name__

    orig_dynamic_function_reduce = (
        cloudpickle.cloudpickle.Pickler._dynamic_function_reduce
    )

    def _dynamic_function_reduce(self, func):
        if type(func).__name__ != "compiled_function":
            return orig_dynamic_function_reduce(self, func)

        try:
            module_name = func.__module__
        except AttributeError:
            return orig_dynamic_function_reduce(self, func)
        else:
            if (
                module_name in ("__main__", "__mp_main__")
                and module_name not in compiled_function_tables
            ):
                module_name = func.__globals__["__name__"]

            if module_name not in compiled_function_tables:
                return orig_dynamic_function_reduce(self, func)

            return (
                _create_compiled_function,
                (
                    module_name,
                    compiled_function_tables[module_name][0](func),
                ),
            )

    cloudpickle.cloudpickle.Pickler._dynamic_function_reduce = _dynamic_function_reduce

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
