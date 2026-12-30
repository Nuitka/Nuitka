#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""This module gets setup by the plugins and provides hooks for use in Nuitka.

It does not contain much of any business logic, but only functions that will
be calling members "nuitka.plugins.Plugins" that is updated.

"""

Plugins = None


def onModuleSourceCode(module_name, source_filename, source_code):
    return Plugins.onModuleSourceCode(
        module_name=module_name,
        source_filename=source_filename,
        source_code=source_code,
    )


def onFrozenModuleAst(module_name, source_filename, is_package, tree):
    Plugins.onFrozenModuleAst(
        module_name=module_name,
        source_filename=source_filename,
        is_package=is_package,
        tree=tree,
    )


def onFrozenModuleBytecode(module_name, is_package, bytecode):
    return Plugins.onFrozenModuleBytecode(
        module_name=module_name, is_package=is_package, bytecode=bytecode
    )


def onBeforeCodeParsing():
    """Called before code parsing starts."""
    return Plugins.onBeforeCodeParsing()


def onModuleInitialSet():
    """Called after the initial module set is complete."""
    return Plugins.onModuleInitialSet()


def considerIncompleteModuleSet():
    """The module set is incomplete, giving plugins a chance to add more."""
    Plugins.considerIncompleteModuleSet()


def onModuleCompleteSet():
    """Called after the final module set is complete."""
    return Plugins.onModuleCompleteSet()


def getBuildDefinitions():
    """Called when Scons build definitions are collected."""
    return Plugins.getBuildDefinitions()


def onCompilationStartChecks():
    """Called before compilation starts, for checks."""
    return Plugins.onCompilationStartChecks()


def considerExtraDlls(module):
    """Called to add extra DLLs for a module."""
    return Plugins.considerExtraDlls(module=module)


def onStandaloneDistributionFinished(dist_dir, standalone_binary):
    """Called after the standalone distribution folder is prepared."""
    return Plugins.onStandaloneDistributionFinished(
        dist_dir=dist_dir, standalone_binary=standalone_binary
    )


def onPostProcessingResources(result_filename, onefile):
    """Called when post-processing attached resources to the binary."""
    return Plugins.onPostProcessingResources(
        result_filename=result_filename, onefile=onefile
    )


def getContainerNamesAvailable():
    """Get container names offered by active plugins."""
    return Plugins.getContainerNamesAvailable()


def getContainerFileContents(container_name):
    """Get the plugin-provided contents for a selected container."""
    return Plugins.getContainerFileContents(container_name=container_name)


def onContainerSelection(container_name):
    """Notify plugins about the selected container."""
    return Plugins.onContainerSelection(container_name=container_name)


def onFinalResult(filename):
    """Called after the final result has been created."""
    return Plugins.onFinalResult(filename=filename)


def onInstallerOutput(filename):
    """Called after an installer has been created."""
    return Plugins.onInstallerOutput(filename=filename)


def getPluginsCacheContributionValues(module_name):
    """Let plugins provide values that need to be taken into account for caching."""

    return Plugins.getPluginsCacheContributionValues(module_name=module_name)


def writeExtraCodeFiles(onefile):
    return Plugins.writeExtraCodeFiles(onefile=onefile)


def getModuleIncludes(context):
    return Plugins.getModuleIncludes(context=context)


def onGeneratedSourceCode(source_dir, onefile):
    return Plugins.onGeneratedSourceCode(source_dir=source_dir, onefile=onefile)


def onMetaPathLoaderEntryTemplate(module, template_args):
    """Let plugins modify meta path loader entry template arguments."""
    Plugins.onMetaPathLoaderEntryTemplate(module=module, template_args=template_args)


def getPreprocessorSymbols(onefile):
    """Let plugins provide C defines to be used in compilation.

    Notes:
        The plugins can each contribute, but are hopefully using
        a namespace for their defines.

    Returns:
        OrderedDict(), where None value indicates no define value,
        i.e. "-Dkey=value" vs. "-Dkey"
    """
    return Plugins.getPreprocessorSymbols(onefile=onefile)


def getExtraIncludeDirectories():
    """Return tuple of extra C include directories from active plugins."""
    return Plugins.getExtraIncludeDirectories()


def getExtraLinkDirectories():
    """Return tuple of extra linker search directories from active plugins."""
    return Plugins.getExtraLinkDirectories()


def getExtraLinkLibraries():
    """Return tuple of extra libraries to link against from active plugins."""
    return Plugins.getExtraLinkLibraries()


def decideCompilation(module_name):
    """Return plugin compilation mode decision ('compiled', 'bytecode', or None)."""

    return Plugins.decideCompilation(module_name=module_name)


def decideBytecodeCache(module_name):
    """Return whether plugins allow bytecode caching for a module."""

    return Plugins.decideBytecodeCache(module_name=module_name)


def registerDecisionCompilation(plugin_name, module_name, decision):
    """Register a static compilation mode decision for a plugin."""
    return Plugins.registerDecisionCompilation(
        plugin_name=plugin_name, module_name=module_name, decision=decision
    )


def decideRecompileExtensionModules(module_name):
    """Return '(bool or None, reason)' decision on recompiling an extension module from source."""
    return Plugins.decideRecompileExtensionModules(module_name=module_name)


def decideAnnotations(module_name):
    return Plugins.decideAnnotations(module_name=module_name)


def decideAssertions(module_name):
    return Plugins.decideAssertions(module_name=module_name)


def decideBytecodeLineNumbers(module):
    return Plugins.decideBytecodeLineNumbers(module=module)


def decideBytecodeColumnNumbers(module_name):
    return Plugins.decideBytecodeColumnNumbers(module_name=module_name)


def decideNeedsFrameLocalsProxy(module_name, code_qualname):
    return Plugins.decideNeedsFrameLocalsProxy(
        module_name=module_name, code_qualname=code_qualname
    )


def decideDocStrings(module):
    return Plugins.decideDocStrings(module=module)


def decideDocStringsForModuleName(module_name):
    return Plugins.decideDocStringsForModuleName(module_name=module_name)


def onClassBodyParsing(provider, class_name, node):
    return Plugins.onClassBodyParsing(
        provider=provider, class_name=class_name, node=node
    )


def getVariableConstantValue(module_name, variable_name):
    """Let plugins provide compile-time constant values for module-level variables.

    Returns:
        The constant value from the first plugin that returns non-None,
        or None if no plugin provides a value.
    """
    return Plugins.getVariableConstantValue(
        module_name=module_name, variable_name=variable_name
    )


def getLazyImportTargets(module_name):
    return Plugins.getLazyImportTargets(module_name=module_name)


def onFunctionBodyParsing(provider, function_name, body):
    return Plugins.onFunctionBodyParsing(
        provider=provider, function_name=function_name, body=body
    )


def onModuleEncounter(using_module_name, module_name, module_filename, module_kind):
    return Plugins.onModuleEncounter(
        using_module_name=using_module_name,
        module_name=module_name,
        module_filename=module_filename,
        module_kind=module_kind,
    )


def onModuleRecursion(
    module_name, module_filename, module_kind, using_module_name, source_ref, reason
):
    return Plugins.onModuleRecursion(
        module_name=module_name,
        module_filename=module_filename,
        module_kind=module_kind,
        using_module_name=using_module_name,
        source_ref=source_ref,
        reason=reason,
    )


def onModuleUsageLookAhead(module_name, module_filename, module_kind):
    return Plugins.onModuleUsageLookAhead(
        module_name=module_name,
        module_filename=module_filename,
        module_kind=module_kind,
    )


def onModuleDiscovered(module):
    return Plugins.onModuleDiscovered(module=module)


def getModuleSysPathAdditions(module_name):
    """Provide a list of directories, that should be considered in 'PYTHONPATH' when this module is used.

    Args:
        module_name: name of a package or module
    Returns:
        iterable of paths
    """

    return Plugins.getModuleSysPathAdditions(module_name=module_name)


def considerImplicitImports(module):
    """Add plugin-provided implicit imports and trigger/fake dependencies for 'module'."""
    return Plugins.considerImplicitImports(module=module)


def createVirtualModule(module_name):
    """Let plugins provide a virtual module for a missing module name.

    Returns:
        tuple of '(FakeModuleDescription, plugin)', or None.
    """
    return Plugins.createVirtualModule(module_name=module_name)


def suppressUnknownImportWarning(importing, source_ref, module_name):
    """Return True if any active plugin suppresses the unknown-import warning."""
    return Plugins.suppressUnknownImportWarning(
        importing=importing, source_ref=source_ref, module_name=module_name
    )


def considerDataFiles(module):
    return Plugins.considerDataFiles(module=module)


def onDataFileTags(included_datafile):
    return Plugins.onDataFileTags(included_datafile=included_datafile)


def onDllTags(included_entry_point):
    return Plugins.onDllTags(included_entry_point=included_entry_point)


def deriveModuleConstantsBlobName(data_filename):
    return Plugins.deriveModuleConstantsBlobName(data_filename=data_filename)


def getExtraConstantDefaultPopulation():
    return Plugins.getExtraConstantDefaultPopulation()


def encodeDataComposerName(name):
    return Plugins.encodeDataComposerName(name=name)


def onDataComposerRun():
    return Plugins.onDataComposerRun()


def onDataComposerResult(blob_filenames):
    return Plugins.onDataComposerResult(blob_filenames=blob_filenames)


def getModuleSpecificDllPaths(module_name):
    """Provide a list of directories, where DLLs should be searched for this package (or module).

    Args:
        module_name: name of a package or module, for which the DLL path addition applies.

    """
    return Plugins.getModuleSpecificDllPaths(module_name=module_name)


def isAcceptableMissingDLL(package_name, filename):
    return Plugins.isAcceptableMissingDLL(package_name=package_name, filename=filename)


def decideAllowOutsideDependencies(module_name):
    return Plugins.decideAllowOutsideDependencies(module_name=module_name)


def removeDllDependencies(dll_filename, dll_filenames):
    """Create list of removable shared libraries by scanning through the plugins.

    Args:
        dll_filename: shared library filename
        dll_filenames: list of shared library filenames
    Returns:
        list of removable files
    """
    return Plugins.removeDllDependencies(
        dll_filename=dll_filename, dll_filenames=dll_filenames
    )


def onCopiedDLLs(dist_dir, standalone_entry_points):
    """Lets the plugins modify entry points on disk."""
    return Plugins.onCopiedDLLs(
        dist_dir=dist_dir, standalone_entry_points=standalone_entry_points
    )


def onOnefileFinished(filename):
    """Let plugins post-process the onefile executable in onefile mode"""
    return Plugins.onOnefileFinished(filename=filename)


def onBootstrapBinary(filename):
    """Let plugins add to bootstrap binary in some way"""
    return Plugins.onBootstrapBinary(filename=filename)


def getPackageExtraScanPaths(package_name, package_dir):
    return Plugins.getPackageExtraScanPaths(
        package_name=package_name, package_dir=package_dir
    )


def getJITDecoratorRegistrations():
    """Return JIT decorator handling registrations.

    Returns:
        dict of decorator name to tuple of (mode, callback, plugin) tuples
    """
    return Plugins.getJITDecoratorRegistrations()


def redactCommandLineArg(arg):
    """Redact the value of sensitive command line options."""
    return Plugins.redactCommandLineArg(arg)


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
