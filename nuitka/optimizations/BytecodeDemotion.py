#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Demotion of compiled modules to bytecode modules."""

import marshal

from nuitka.BytecodeCaching import writeImportedModulesNamesToCache
from nuitka.Bytecodes import compileSourceToBytecode
from nuitka.freezer.ImportDetection import detectEarlyImports
from nuitka.importing.ImportCache import (
    isImportedModuleByName,
    replaceImportedModule,
)
from nuitka.ModuleRegistry import replaceRootModule
from nuitka.nodes.ModuleNodes import makeUncompiledPythonModule
from nuitka.options.Options import isShowProgress, isStandaloneMode
from nuitka.plugins.Hooks import (
    decideAssertions,
    decideBytecodeCache,
    decideBytecodeColumnNumbers,
    decideBytecodeLineNumbers,
    decideDocStrings,
    onFrozenModuleBytecode,
)
from nuitka.plugins.Plugins import (
    isFakeModule,
    isTriggerModule,
    replaceFakeModule,
    replaceTriggerModule,
)
from nuitka.PythonVersions import python_version
from nuitka.Tracing import inclusion_logger
from nuitka.utils.FileOperations import getNormalizedPath


def demoteSourceCodeToBytecode(
    module_name,
    source_code,
    filename,
    source_filename,
    is_package,
    remove_doc_strings,
    remove_line_numbers,
):
    """Compile source code to marshalled bytecode.

    Args:
        module_name: Name of the module being demoted.
        source_code: Python source code text to compile.
        filename: Runtime filename embedded in the compiled code object
            outside standalone mode.
        source_filename: Compile-time source filename passed to AST hooks.
        is_package: Whether the module is a package.
        remove_doc_strings: Whether to strip docstrings from the AST.
        remove_line_numbers: Whether to normalize line numbers to 1; also
            removes PEP 657 column spans on Python 3.11+.
    """

    if isStandaloneMode():
        filename = module_name.asPath() + ".py"

    bytecode = compileSourceToBytecode(
        module_name=module_name,
        source_code=source_code,
        filename=filename,
        source_filename=source_filename,
        is_package=is_package,
        remove_doc_strings=remove_doc_strings,
        remove_asserts=not decideAssertions(module_name),
        remove_line_numbers=remove_line_numbers,
        remove_column_numbers=(
            remove_line_numbers
            or (
                python_version >= 0x3B0 and not decideBytecodeColumnNumbers(module_name)
            )
        ),
    )

    bytecode = onFrozenModuleBytecode(
        module_name=module_name, is_package=is_package, bytecode=bytecode
    )

    return marshal.dumps(bytecode)


def demoteCompiledModuleToBytecode(module):

    full_name = module.getFullName()
    filename = module.getCompileTimeFilename()

    if isShowProgress():
        inclusion_logger.info(
            "Demoting module '%s' to bytecode from '%s'."
            % (full_name.asString(), filename)
        )

    source_code = module.getSourceCode()

    bytecode = demoteSourceCodeToBytecode(
        module_name=full_name,
        source_code=source_code,
        filename=module.getRunTimeFilename(),
        source_filename=filename,
        is_package=module.isCompiledPythonPackage(),
        remove_doc_strings=not decideDocStrings(module),
        remove_line_numbers=not decideBytecodeLineNumbers(module),
    )

    uncompiled_module = makeUncompiledPythonModule(
        module_name=full_name,
        reason=module.reason,
        filename=getNormalizedPath(filename),
        bytecode=bytecode,
        is_package=module.isCompiledPythonPackage(),
        technical=full_name in detectEarlyImports(),
    )

    used_modules = module.getUsedModules()
    uncompiled_module.setUsedModules(used_modules)

    distribution_names = module.getUsedDistributions()
    uncompiled_module.setUsedDistributions(distribution_names)

    if module.isInternalModule():
        uncompiled_module.markAsInternalModule()

    module.finalize()

    if isImportedModuleByName(full_name):
        replaceImportedModule(old=module, new=uncompiled_module)
    replaceRootModule(old=module, new=uncompiled_module)

    if isTriggerModule(module):
        replaceTriggerModule(old=module, new=uncompiled_module)

    if isFakeModule(module):
        replaceFakeModule(old=module, new=uncompiled_module)

    if decideBytecodeCache(module_name=full_name) is not False:
        writeImportedModulesNamesToCache(
            module_name=full_name,
            source_code=source_code,
            used_modules=used_modules,
            distribution_names=distribution_names,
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
