#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


# nuitka-project: --mode=standalone

import html.parser
import importlib
import importlib.util
import math
import sys
import types

import some_module


def cloneModule(module_name):
    module_spec = importlib.util.find_spec(module_name)
    module = importlib.util.module_from_spec(module_spec)
    assert module_spec.loader.exec_module(module) is None
    return module


# An explicit loader execution must not publish the supplied module, regardless
# of whether the canonical module is already imported.
module_name = "html.parser"
previous_module = sys.modules.get(module_name)
initial_spec = importlib.util.find_spec(module_name)
failed_namespace = types.SimpleNamespace(__name__=module_name, __builtins__={})
try:
    initial_spec.loader.exec_module(failed_namespace)
except (ImportError, NameError):
    pass
else:
    raise AssertionError("Expected failure while executing the clone")
assert sys.modules.get(module_name) is previous_module

first_clone = cloneModule(module_name)
assert sys.modules.get(module_name) is previous_module


original_module = html.parser
assert first_clone is not original_module
assert first_clone.HTMLParser is not original_module.HTMLParser
assert first_clone.__file__ == original_module.__file__

module_spec = importlib.util.find_spec(module_name)
loader = module_spec.loader
assert module_spec.has_location
second_clone = cloneModule(module_name)

assert sys.modules[module_name] is original_module
assert importlib.import_module(module_name) is original_module
assert second_clone.HTMLParser is not original_module.HTMLParser
assert second_clone.HTMLParser.__init__.__globals__ is second_clone.__dict__
assert original_module.HTMLParser.__init__.__globals__ is original_module.__dict__

second_clone.starttagopen = None
assert original_module.starttagopen is not None
assert loader.get_filename(module_name) == original_module.__file__
assert loader.get_filename() == original_module.__file__
assert loader.get_filename(None) == original_module.__file__

# Bound default filenames must also work outside the bytecode path.
compiled_loader = some_module.__loader__
compiled_filename = compiled_loader.get_filename(some_module.__name__)
assert compiled_loader.get_filename() == compiled_filename
assert compiled_loader.get_filename(None) == compiled_filename

if hasattr(math.__loader__, "get_filename"):
    extension_filename = math.__loader__.get_filename(math.__name__)
    assert math.__loader__.get_filename() == extension_filename
    assert math.__loader__.get_filename(None) == extension_filename
assert isinstance(loader.get_code(module_name), types.CodeType)
assert original_module.__loader__ is module_spec.loader
assert first_clone.__loader__ is first_clone.__spec__.loader
assert second_clone.__loader__ is second_clone.__spec__.loader

# Like source loaders, execution accepts ordinary objects with a module name
# and a dictionary, and rejects non-dictionary namespaces without crashing.
namespace = types.SimpleNamespace(__name__=module_name)
assert loader.exec_module(namespace) is None
assert namespace.HTMLParser is not original_module.HTMLParser
assert sys.modules[module_name] is original_module

registered_namespace = types.SimpleNamespace(__name__=module_name)
try:
    sys.modules[module_name] = registered_namespace
    assert loader.exec_module(registered_namespace) is None
    assert registered_namespace.HTMLParser is not original_module.HTMLParser
    assert sys.modules[module_name] is registered_namespace
finally:
    sys.modules[module_name] = original_module


class InvalidNamespace(object):
    pass


InvalidNamespace.__name__ = module_name
try:
    loader.exec_module(InvalidNamespace)
except TypeError:
    pass
else:
    raise AssertionError("Loader accepted a non-dictionary namespace")

try:
    some_module.__loader__.exec_module(second_clone)
except ImportError:
    pass
else:
    raise AssertionError("Unrelated bound loader accepted an embedded module")

try:
    loader.exec_module(types.ModuleType("unrelated_missing_module"))
except ImportError:
    pass
else:
    raise AssertionError("Loader accepted an unrelated module")

assert loader.exec_module(original_module) is None
assert sys.modules[module_name] is original_module

if "__compiled__" in globals():
    assert type(loader).__name__ != "SourceFileLoader"
    assert loader.get_source(module_name) is None

for loader_method in (loader.get_code, loader.get_filename, loader.get_source):
    try:
        loader_method("unrelated_missing_module")
    except ImportError:
        pass
    else:
        raise AssertionError("Loader accepted an unrelated module name")

failed_namespace = types.SimpleNamespace(__name__=module_name, __builtins__={})
try:
    loader.exec_module(failed_namespace)
except (ImportError, NameError):
    pass
else:
    raise AssertionError("Expected failure while executing the clone")
assert sys.modules[module_name] is original_module

assert importlib.reload(original_module) is original_module
assert sys.modules[module_name] is original_module

print("Independent module execution OK")

#     Python test originally created or extracted from other peoples work. The
#     parts from me are licensed as below. It is at least Free Software where
#     it's copied from other people. In these cases, that will normally be
#     indicated.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
