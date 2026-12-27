#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Standard plug-in to tell Nuitka about implicit imports.

When C extension modules import other modules, we cannot see this and need to
be told that. This encodes the knowledge we have for various modules. Feel free
to add to this and submit patches to make it more complete.
"""

import fnmatch
import os

from nuitka.__past__ import iter_modules, unicode
from nuitka.importing.Importing import locateModule
from nuitka.importing.Recursion import decideRecursion
from nuitka.options.Experimental import isExperimental
from nuitka.options.Options import isStandaloneMode
from nuitka.plugins.YamlPluginBase import NuitkaYamlPluginBase
from nuitka.utils.Distributions import (
    getDistributionFiles,
    getDistributionRequirements,
    getDistributionsFromModuleName,
)
from nuitka.utils.FileOperations import doesFileContainBytes
from nuitka.utils.Importing import getExtensionModuleSuffixes
from nuitka.utils.ModuleNames import ModuleName, checkModuleName
from nuitka.utils.Utils import isMacOS, isWin32Windows


class NuitkaPluginImplicitImports(NuitkaYamlPluginBase):
    plugin_name = "implicit-imports"
    plugin_desc = (
        "Provide implicit imports of package as per package configuration files."
    )
    plugin_category = "core"

    def __init__(self):
        NuitkaYamlPluginBase.__init__(self)

        self.lazy_loader_usages = {}

    @staticmethod
    def isAlwaysEnabled():
        return True

    def _resolveModulePattern(self, pattern):
        parts = pattern.split(".")

        current = None

        for count, part in enumerate(parts):
            if not part:
                self.sysexit(
                    "Error, invalid pattern with empty parts used '%s'." % pattern
                )

            # TODO: Checking for shell pattern should be done in more places and shared code.
            if "?" in part or "*" in part or "[" in part:
                if current is None:
                    self.sysexit(
                        "Error, cannot use pattern for first part '%s'." % pattern
                    )

                module_filename = self.locateModule(
                    module_name=ModuleName(current),
                )

                if module_filename is not None:
                    for sub_module in iter_modules([module_filename]):
                        if not fnmatch.fnmatch(sub_module.name, part):
                            continue

                        if count == len(parts) - 1:
                            yield current.getChildNamed(sub_module.name)
                        else:
                            child_name = current.getChildNamed(
                                sub_module.name
                            ).asString()

                            for value in self._resolveModulePattern(
                                child_name + "." + ".".join(parts[count + 1 :])
                            ):
                                yield value

                return
            else:
                if current is None:
                    current = ModuleName(part)
                else:
                    current = current.getChildNamed(part)

        yield current

    def _resolveImplicitImportsConfig(self, full_name, dependency):
        if "(" in dependency:
            value = self.evaluateExpression(
                config_module_name=full_name,
                module_name=full_name,
                expression=dependency,
                config_name="depends value",
                extra_context=None,
                single_value=False,
            )

            if type(value) in (str, unicode):
                value = (value,)

            for v in value:
                if "*" in v or "?" in v:
                    for resolved in self._resolveModulePattern(v):
                        yield resolved
                else:
                    yield ModuleName(v)
        elif "*" in dependency or "?" in dependency:
            for resolved in self._resolveModulePattern(dependency):
                yield resolved
        else:
            yield dependency

    def _handleImplicitImportsConfig(self, module, config):
        full_name = module.getFullName()

        for dependency in config.get("depends", ()):
            if dependency.startswith("."):
                if (
                    module.isUncompiledPythonPackage()
                    or module.isCompiledPythonPackage()
                ):
                    dependency = full_name.getChildNamed(dependency[1:]).asString()
                elif full_name.getPackageName() is None:
                    # Not a package, potentially a naming conflict, when
                    # compiling with "--mode=module" something that matches a
                    # PyPI name.
                    continue
                else:
                    dependency = full_name.getSiblingNamed(dependency[1:]).asString()

            for value in self._resolveImplicitImportsConfig(
                full_name=full_name,
                dependency=dependency,
            ):
                yield value

    def _getImportsByFullname(self, module, full_name):
        """Provides names of modules to imported implicitly."""
        # Many variables, branches, due to the many cases, pylint: disable=too-many-branches,too-many-statements

        # Checking for config, but also allowing fall through.
        for entry in self.config.get(full_name, section="implicit-imports"):
            if entry.get("depends") and self.evaluateCondition(
                full_name=full_name, condition=entry.get("when", "True")
            ):
                for dependency in self._handleImplicitImportsConfig(
                    config=entry, module=module
                ):
                    yield dependency, """\
According to 'implicit-imports' configuration."""

        # Support for both pycryotodome (module name Crypto) and pycyptodomex
        # (module name Cryptodome),
        # spell-checker: ignore Cryptodome,pycryotodome,pycyptodomex
        if full_name.hasOneOfNamespaces("Crypto", "Cryptodome"):
            crypto_module_name = full_name.getTopLevelPackageName()

            if full_name == crypto_module_name + ".Cipher._mode_ofb":
                yield crypto_module_name + ".Cipher._raw_ofb"

            elif full_name == crypto_module_name + ".Cipher.CAST":
                yield crypto_module_name + ".Cipher._raw_cast"

            elif full_name == crypto_module_name + ".Cipher.DES3":
                yield crypto_module_name + ".Cipher._raw_des3"

            elif full_name == crypto_module_name + ".Cipher.DES":
                yield crypto_module_name + ".Cipher._raw_des"

            elif full_name == crypto_module_name + ".Cipher._mode_ecb":
                yield crypto_module_name + ".Cipher._raw_ecb"

            elif full_name == crypto_module_name + ".Cipher.AES":
                # spell-checker: ignore aesni,cpuid
                yield crypto_module_name + ".Cipher._raw_aes"
                yield crypto_module_name + ".Cipher._raw_aesni"
                yield crypto_module_name + ".Util._cpuid"

            elif full_name == crypto_module_name + ".Cipher._mode_cfb":
                yield crypto_module_name + ".Cipher._raw_cfb"

            elif full_name == crypto_module_name + ".Cipher.ARC2":
                yield crypto_module_name + ".Cipher._raw_arc2"

            elif full_name == crypto_module_name + ".Cipher._mode_ocb":
                yield crypto_module_name + ".Cipher._raw_ocb"

            elif full_name == crypto_module_name + ".Cipher._EKSBlowfish":
                # spell-checker: ignore eksblowfish
                yield crypto_module_name + ".Cipher._raw_eksblowfish"

            elif full_name == crypto_module_name + ".Cipher.Blowfish":
                yield crypto_module_name + ".Cipher._raw_blowfish"

            elif full_name == crypto_module_name + ".Cipher._mode_ctr":
                yield crypto_module_name + ".Cipher._raw_ctr"

            elif full_name == crypto_module_name + ".Cipher._mode_cbc":
                yield crypto_module_name + ".Cipher._raw_cbc"

            elif full_name == crypto_module_name + ".Util.strxor":
                # spell-checker: ignore strxor
                yield crypto_module_name + ".Util._strxor"

            elif full_name == crypto_module_name + ".Util._cpu_features":
                yield crypto_module_name + ".Util._cpuid_c"

            elif full_name == crypto_module_name + ".Hash.BLAKE2s":
                yield crypto_module_name + ".Hash._BLAKE2s"

            elif full_name == crypto_module_name + ".Hash.BLAKE2b":
                yield crypto_module_name + ".Hash._BLAKE2b"

            elif full_name == crypto_module_name + ".Hash.SHA1":
                yield crypto_module_name + ".Hash._SHA1"

            elif full_name == crypto_module_name + ".Hash.SHA224":
                yield crypto_module_name + ".Hash._SHA224"

            elif full_name == crypto_module_name + ".Hash.SHA256":
                yield crypto_module_name + ".Hash._SHA256"

            elif full_name == crypto_module_name + ".Hash.SHA384":
                yield crypto_module_name + ".Hash._SHA384"

            elif full_name == crypto_module_name + ".Hash.SHA512":
                yield crypto_module_name + ".Hash._SHA512"

            elif full_name == crypto_module_name + ".Hash.MD2":
                yield crypto_module_name + ".Hash._MD2"

            elif full_name == crypto_module_name + ".Hash.MD4":
                yield crypto_module_name + ".Hash._MD4"

            elif full_name == crypto_module_name + ".Hash.MD5":
                yield crypto_module_name + ".Hash._MD5"

            elif full_name == crypto_module_name + ".Hash.keccak":
                # spell-checker: ignore keccak
                yield crypto_module_name + ".Hash._keccak"

            elif full_name == crypto_module_name + ".Hash.RIPEMD160":
                # spell-checker: ignore RIPEMD
                yield crypto_module_name + ".Hash._RIPEMD160"

            elif full_name == crypto_module_name + ".Hash.Poly1305":
                yield crypto_module_name + ".Hash._poly1305"

            elif full_name == crypto_module_name + ".Protocol.KDF":
                yield crypto_module_name + ".Cipher._Salsa20"
                yield crypto_module_name + ".Protocol._scrypt"

            elif full_name == crypto_module_name + ".Cipher._mode_gcm":
                # spell-checker: ignore clmul,ghash
                yield crypto_module_name + ".Hash._ghash_clmul"
                yield crypto_module_name + ".Hash._ghash_portable"
                yield crypto_module_name + ".Util._galois"

            elif full_name == crypto_module_name + ".Cipher.Salsa20":
                yield crypto_module_name + ".Cipher._Salsa20"

            elif full_name == crypto_module_name + ".Cipher.ChaCha20":
                # spell-checker: ignore chacha
                yield crypto_module_name + ".Cipher._chacha20"

            elif full_name == crypto_module_name + ".PublicKey.ECC":
                yield crypto_module_name + ".PublicKey._ec_ws"
                yield crypto_module_name + ".PublicKey._ed25519"
                yield crypto_module_name + ".PublicKey._ed448"

            elif full_name == crypto_module_name + ".Cipher.ARC4":
                yield crypto_module_name + ".Cipher._ARC4"

            elif full_name == crypto_module_name + ".Cipher.PKCS1_v1_5":
                # spell-checker: ignore pkcs
                yield crypto_module_name + ".Cipher._pkcs1_decode"

            elif full_name == crypto_module_name + ".Cipher.PKCS1_OAEP":
                # spell-checker: ignore oaep
                yield crypto_module_name + ".Cipher._pkcs1_decode"

            elif full_name == crypto_module_name + ".Math._IntegerCustom":
                # spell-checker: ignore modexp
                yield crypto_module_name + ".Math._modexp"

        # spell-checker: ignore pynput,xorg
        elif full_name in ("pynput.keyboard", "pynput.mouse"):
            if isMacOS():
                yield full_name.getChildNamed("_darwin")
            elif isWin32Windows():
                yield full_name.getChildNamed("_win32")
            else:
                yield full_name.getChildNamed("_xorg")

    def getImplicitImports(self, module):
        full_name = module.getFullName()

        # TODO: This code absolutely doesn't belong here.
        # Read the .pyi file, and provide as implicit dependency.
        if module.isPythonExtensionModule():
            for used_module_name in module.getPyIModuleImportedNames():
                yield used_module_name

            # Find mypyc dependencies, spell-checker: ignore mypyc
            for module_name in self._getMypycImplicitImports(full_name):
                yield module_name

            # cffi-generated extension modules need _cffi_backend at runtime
            if full_name != "_cffi_backend":
                for module_name in self._checkForCffiBackend(module):
                    yield module_name

        if full_name == "flet":
            for target_name in self._getFletLazyImports():
                yield target_name, "Flet public lazy export."

        if full_name == "pkg_resources.extern":
            # TODO: A package specific lookup of compile time "pkg_resources.extern" could
            # be done here, but this might be simpler to hardcode for now. Once we have
            # the infrastructure to ask a module that after optimization, we should do
            # that instead, as it will not use a separate process. spell-checker: ignore jaraco
            for part in (
                "packaging",
                "pyparsing",
                "appdirs",
                "jaraco",
                "importlib_resources",
                "more_itertools",
                "six",
                "platformdirs",
            ):
                yield "pkg_resources._vendor." + part

        for item in self._getImportsByFullname(module=module, full_name=full_name):
            yield item

    @staticmethod
    def _checkForCffiBackend(module):
        # spell-checker: ignore cffi
        """Check if an extension module needs '_cffi_backend'.

        cffi-generated extension modules import '_cffi_backend' at the
        C level via PyImport_ImportModule. We first check if the module's
        distribution depends on 'cffi', and only then confirm by scanning
        the binary for the '_cffi_backend' string.
        """

        full_name = module.getFullName()

        for distribution in getDistributionsFromModuleName(full_name):
            for req_name, _req_spec in getDistributionRequirements(distribution):
                if req_name == "cffi":
                    # Distribution depends on cffi, now confirm the
                    # specific extension module actually references it.
                    if doesFileContainBytes(module.getFilename(), b"_cffi_backend"):
                        yield "_cffi_backend"

                    break

    @staticmethod
    def _getMypycImplicitImports(full_name):
        # Find mypyc dependencies, spell-checker: ignore mypyc
        for distribution in getDistributionsFromModuleName(full_name):
            for filename in getDistributionFiles(distribution):
                for suffix in sorted(
                    getExtensionModuleSuffixes(), key=lambda _suffix: -len(_suffix)
                ):
                    if filename.endswith(suffix):
                        extension_module_path = filename[: -len(suffix)]

                        if not extension_module_path.endswith("__mypyc"):
                            break

                        module_name = ModuleName(
                            extension_module_path.replace("/", ".")
                        )

                        # Protect against buggy packages and avoid
                        # self-reference.
                        if checkModuleName(module_name) and module_name != full_name:
                            yield module_name

                        break

    def _getPackageExtraScanPaths(self, package_dir, config):
        if os.path.isdir(package_dir):
            for config_package_dir in config.get("package-dirs", ()):
                yield os.path.normpath(
                    os.path.join(package_dir, "..", config_package_dir)
                )

        for config_package_name in config.get("package-paths", ()):
            module_filename = self.locateModule(config_package_name)

            if module_filename is not None:
                if os.path.isfile(module_filename):
                    yield os.path.dirname(module_filename)
                else:
                    yield module_filename

    def getPackageExtraScanPaths(self, package_name, package_dir):
        for entry in self.config.get(package_name, section="import-hacks"):
            if (
                (os.path.isdir(package_dir) and entry.get("package-dirs"))
                or entry.get("package-paths")
            ) and self.evaluateCondition(
                full_name=package_name, condition=entry.get("when", "True")
            ):
                for item in self._getPackageExtraScanPaths(
                    package_dir=package_dir, config=entry
                ):
                    yield item

    def getModuleSysPathAdditions(self, module_name):
        module_filename = None

        for config_item in self.getYamlConfigItemSet(
            module_name=module_name,
            section="import-hacks",
            item_name="global-sys-path",
            decide_relevant=None,
            recursive=False,
        ):
            if module_filename is None:
                module_filename = self.locateModule(module_name)

                if os.path.isfile(module_filename):
                    module_filename = os.path.dirname(module_filename)

            candidate = os.path.abspath(
                os.path.join(module_filename, config_item.value)
            )

            if os.path.isdir(candidate):
                yield candidate

    def _getFletLazyImports(self):
        # Query the actual public API mapping in the usual plugin subprocess.
        # Do not replace Flet's __getattr__ or bypass its runtime cache.
        info = self.queryRuntimeInformationMultiple(
            info_name="flet_lazy_loader",
            setup_codes="import flet",
            values=(("exports", 'vars(flet).get("_LAZY")'),),
        )

        if info is None or info.exports is None:
            return ()

        targets = set()
        locations = {}

        for attribute_name, target_name in info.exports.items():
            target_name = ModuleName(target_name)

            if target_name not in locations:
                locations[target_name] = self.locateModule(target_name)

            target_filename = locations[target_name]
            if target_filename is None:
                continue

            targets.add(target_name)

            # The resolver falls back to importing a child of the target when
            # the attribute is a module (e.g. flet.alignment).
            if os.path.isdir(target_filename):
                child_name = target_name.getChildNamed(attribute_name)
                if self.locateModule(child_name) is not None:
                    targets.add(child_name)

        return tuple(sorted(targets))

    def onModuleSourceCode(self, module_name, source_filename, source_code):
        # TODO: Move the ones that would be possible to yaml config, or a
        # separate plugin for lazy loaders.
        # pylint: disable=too-many-branches,too-many-locals,too-many-statements

        if module_name == "site":
            if isStandaloneMode():
                if source_code.startswith(("def ", "class ")):
                    source_code = "\n" + source_code

                source_code = """\
import os
__file__ = os.path.join(
    globals().get("__uncompiled__", globals().get("__compiled__")).python_runtime_dir,
    "site.py",
);%s""" % source_code

            # Debian stretch site.py
            source_code = source_code.replace(
                "PREFIXES = [sys.prefix, sys.exec_prefix]", "PREFIXES = []"
            )

        # Source code should use lazy_loader, this may not be good enough
        # for all things yet.
        attach_call_replacements = (
            (
                "lazy.attach_stub(__name__, __file__)",
                "lazy.attach('%(module_name)s', %(submodules)s, %(attrs)s)",
            ),
        )

        for attach_call, attach_call_replacement in attach_call_replacements:
            if attach_call in source_code:
                result = self._handleLazyLoad(
                    module_name=module_name,
                    source_filename=source_filename,
                )

                # Inline the values, to avoid the data files.
                if result is not None:
                    replacement = attach_call_replacement % {
                        "module_name": module_name.asString(),
                        "submodules": tuple(
                            sub_module_name.asString() for sub_module_name in result[0]
                        ),
                        "attrs": dict(
                            (
                                sub_module_name.getChildNameFromPackage(
                                    module_name
                                ).asString(),
                                module_attributes,
                            )
                            for (sub_module_name, module_attributes) in sorted(
                                result[1].items()
                            )
                        ),
                    }

                    source_code = source_code.replace(attach_call, replacement)

        # Special handling for huggingface that uses the source code variant
        # of lazy module. spell-checker: ignore huggingface,submod
        if module_name == "huggingface_hub" and (
            "_attach(__name__, submodules=[], submod_attrs=_SUBMOD_ATTRS)"
            in source_code
        ):
            huggingface_hub_lazy_loader_info = self.queryRuntimeInformationSingle(
                setup_codes="import huggingface_hub",
                value="huggingface_hub._SUBMOD_ATTRS",
                info_name="huggingface_hub_lazy_loader",
            )

            self._addLazyLoader(
                module_name,
                submodules=(),
                submodule_attrs=dict(
                    ("." + submodule_name, attributes)
                    for (
                        submodule_name,
                        attributes,
                    ) in huggingface_hub_lazy_loader_info.items()
                ),
            )

        # Special handling for huggingface that uses a class based lazy
        # module for the utils. spell-checker: ignore huggingface,submod
        if (
            module_name == "huggingface_hub.utils"
            and "class _LazyUtilsModule(types.ModuleType):" in source_code
        ):
            huggingface_hub_utils_lazy_loader_info = self.queryRuntimeInformationSingle(
                setup_codes="import huggingface_hub.utils",
                value="huggingface_hub.utils._SUBMOD_ATTRS",
                info_name="huggingface_hub_utils_lazy_loader",
            )

            self._addLazyLoader(
                module_name,
                submodules=(),
                submodule_attrs=dict(
                    (
                        (
                            submodule_name
                            if submodule_name.startswith("huggingface_hub.")
                            else "." + submodule_name
                        ),
                        attributes,
                    )
                    for (
                        submodule_name,
                        attributes,
                    ) in huggingface_hub_utils_lazy_loader_info.items()
                ),
            )

        # Pydantic has its own lazy loading, spell-checker: ignore pydantic
        if module_name == "pydantic" and "def __getattr__(" in source_code:
            pydantic_info = self.queryRuntimeInformationSingle(
                setup_codes="import pydantic",
                value="pydantic._dynamic_imports",
                info_name="pydantic_lazy_loader",
            )

            pydantic_lazy_loader_info = {}
            pydantic_lazy_submodules = []

            for key, value in pydantic_info.items():
                # Older pydantic had only a string for the attribute.
                if type(value) is tuple:
                    # Special case, __module__ means it's a sub-module
                    if value == ("pydantic", "__module__"):
                        pydantic_lazy_submodules.append(key)
                        continue

                    # Otherwise it's a long winded way of specifying a module name.
                    value = "".join(value).rstrip(".")

                if value not in pydantic_lazy_loader_info:
                    pydantic_lazy_loader_info[value] = []
                pydantic_lazy_loader_info[value].append(key)

            self._addLazyLoader(
                module_name=module_name,
                submodules=pydantic_lazy_submodules,
                submodule_attrs=pydantic_lazy_loader_info,
            )

        # Scipy has its own lazy loading, spell-checker: ignore scipy
        if module_name == "scipy" and "def __getattr__(" in source_code:
            scipy_info = self.queryRuntimeInformationSingle(
                setup_codes="import scipy",
                value="scipy.submodules",
                info_name="scipy_lazy_loader",
            )

            self._addLazyLoader(
                module_name=module_name,
                submodules=scipy_info,
                submodule_attrs={},
            )

        # Toga has lazy loading in some versions.
        if module_name == "toga" and "def __getattr__(" in source_code:
            toga_info = self.queryRuntimeInformationSingle(
                setup_codes="import toga",
                value="toga.toga_core_imports",
                info_name="toga_lazy_loader",
            )

            toga_submodule_attrs = {}

            for attribute_name, sub_module_name in toga_info.items():
                if sub_module_name not in toga_submodule_attrs:
                    toga_submodule_attrs[sub_module_name] = []
                toga_submodule_attrs[sub_module_name].append(attribute_name)

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs=toga_submodule_attrs,
            )

            source_code = source_code.replace("= lazy_load()", " = %r" % toga_info)

        # Textual has its own lazy loading for widgets.
        if module_name == "textual.widgets" and "def __getattr__(" in source_code:
            textual_info = self.queryRuntimeInformationSingle(
                setup_codes="""\
import textual.widgets
from textual.case import camel_to_snake
""",
                value="""\
tuple(
    (widget_name, "._" + camel_to_snake(widget_name))
    for widget_name in textual.widgets.__all__
)""",
                info_name="textual_widgets_lazy_loader",
            )

            textual_submodule_attrs = {}

            for widget_name, sub_module_name in textual_info:
                if sub_module_name not in textual_submodule_attrs:
                    textual_submodule_attrs[sub_module_name] = []
                textual_submodule_attrs[sub_module_name].append(widget_name)

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs=textual_submodule_attrs,
            )

        # spell-checker: ignore vllm
        if module_name == "vllm" and "def __getattr__(" in source_code:
            vllm_info = self.queryRuntimeInformationSingle(
                setup_codes="import vllm",
                value="vllm.MODULE_ATTRS",
                info_name="vllm_lazy_loader",
            )

            vllm_submodule_attrs = {}

            for attribute_name, attribute_desc in vllm_info.items():
                assert ":" in attribute_desc, attribute_desc
                sub_module_name, _sub_attribute_name = attribute_desc.split(":")

                if sub_module_name not in vllm_submodule_attrs:
                    vllm_submodule_attrs[sub_module_name] = []
                vllm_submodule_attrs[sub_module_name].append(attribute_name)

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs=vllm_submodule_attrs,
            )

        # Filelock has its own lazy loading, spell-checker: ignore filelock
        if module_name == "filelock" and "_LAZY_ATTRIBUTES" in source_code:
            filelock_lazy_loader_info = self.queryRuntimeInformationSingle(
                setup_codes="import filelock",
                value="filelock._LAZY_ATTRIBUTES",
                info_name="filelock_lazy_loader",
            )

            filelock_submodule_attrs = {}

            for attribute_name, sub_module_name in filelock_lazy_loader_info.items():
                # The "asyncio" attribute is the module itself, and
                # "AsyncFileLock" resolves to a class named after the lock
                # implementation, so neither can use the attribute factory.
                if attribute_name in ("asyncio", "AsyncFileLock"):
                    continue

                filelock_submodule_attrs.setdefault(sub_module_name, []).append(
                    attribute_name
                )

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs=filelock_submodule_attrs,
            )

        if module_name == "filelock._soft" and "_EXPORTS" in source_code:
            filelock_soft_lazy_loader_info = self.queryRuntimeInformationSingle(
                setup_codes="import filelock._soft",
                value="dict(filelock._soft._EXPORTS)",
                info_name="filelock_soft_lazy_loader",
            )

            filelock_soft_submodule_attrs = {}

            for (
                attribute_name,
                sub_module_name,
            ) in filelock_soft_lazy_loader_info.items():
                filelock_soft_submodule_attrs.setdefault(sub_module_name, []).append(
                    attribute_name
                )

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs=filelock_soft_submodule_attrs,
            )

        if (
            module_name == "filelock._soft._read_write"
            and "def __getattr__(" in source_code
        ):
            filelock_read_write_lazy_loader_info = self.queryRuntimeInformationSingle(
                setup_codes="import filelock._soft._read_write",
                value="tuple(name for name in filelock._soft._read_write.__all__ if name.startswith('Async'))",
                info_name="filelock_soft_read_write_lazy_loader",
            )

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs={"._async": filelock_read_write_lazy_loader_info},
            )

        if module_name == "filelock._sqlite" and "def __getattr__(" in source_code:
            filelock_sqlite_lazy_loader_info = self.queryRuntimeInformationSingle(
                setup_codes="import filelock._sqlite",
                value="tuple(name for name in filelock._sqlite.__all__ if name.startswith('Async'))",
                info_name="filelock_sqlite_lazy_loader",
            )

            self._addLazyLoader(
                module_name=module_name,
                submodules=(),
                submodule_attrs={"._async": filelock_sqlite_lazy_loader_info},
            )

        return source_code

    def _addLazyLoader(self, module_name, submodules, submodule_attrs):
        """Add lazy loader information for a module.

        Args:
            module_name: name of the module to work on
            submodules: list of attributes that are known submodules
            submodule_attrs: dict of module name to list of attributes

        Notes:
            It converts to modules names on the fly. If in submodule_attr
            the module name starts with a "." then it's relative to the
            module_name value.

        """

        submodules = tuple(ModuleName(submodule) for submodule in submodules)

        submodule_attrs = dict(
            (
                (
                    module_name.getChildNamed(submodule[1:])
                    if submodule.startswith(".")
                    else ModuleName(submodule)
                ),
                tuple(attribute_names),
            )
            for (submodule, attribute_names) in sorted(submodule_attrs.items())
        )

        self.lazy_loader_usages[module_name] = (
            submodules,
            submodule_attrs,
        )

    def _handleLazyLoad(self, module_name, source_filename):
        pyi_filename = source_filename + "i"

        if os.path.exists(pyi_filename):
            try:
                import lazy_loader
            except ImportError:
                pass
            else:
                captured = {}

                def captureAttach(_package_name, submodules=None, submod_attrs=None):
                    captured["submodules"] = submodules or ()
                    captured["submod_attrs"] = submod_attrs or {}

                    return None, None, ()

                original_attach = lazy_loader.attach
                lazy_loader.attach = captureAttach

                try:
                    lazy_loader.attach_stub(
                        package_name=module_name.asString(),
                        filename=pyi_filename,
                    )
                finally:
                    lazy_loader.attach = original_attach

                if "submodules" not in captured:
                    return None

                self._addLazyLoader(
                    module_name=module_name,
                    submodules=captured["submodules"],
                    submodule_attrs=dict(
                        ("." + submodule_name, attributes)
                        for (
                            submodule_name,
                            attributes,
                        ) in captured["submod_attrs"].items()
                    ),
                )

                return self.lazy_loader_usages[module_name]

    def createPreModuleLoadCode(self, module):
        full_name = module.getFullName()

        for config_item in self.getYamlConfigItem(
            module_name=full_name,
            section="implicit-imports",
            item_name="pre-import-code",
            decide_relevant=bool,
            recursive=False,
        ):
            code = "\n".join(config_item.value)

            # TODO: Add a description to the Yaml file.
            yield code, """\
According to Yaml 'pre-import-code' configuration."""

        for config_item in self.getYamlConfigItemItems(
            module_name=full_name,
            section="import-hacks",
            item_name="force-environment-variables",
            decide_relevant=None,
            recursive=False,
        ):
            code = """\
import os
os.environ['%(environment_variable_name)s'] = "%(environment_variable_value)s"
""" % {
                "environment_variable_name": config_item.key,
                "environment_variable_value": config_item.value,
            }
            yield code, """\
According to Yaml 'force-environment-variables' configuration."""

        for config_item in self.getYamlConfigItemItems(
            module_name=full_name,
            section="import-hacks",
            item_name="overridden-environment-variables",
            decide_relevant=None,
            recursive=False,
        ):
            code = """\
import os
if os.getenv("%(environment_variable_name)s") is not None:
    os.environ["%(environment_variable_name)s" + "_OLD"] = os.getenv("%(environment_variable_name)s")
os.environ['%(environment_variable_name)s'] = "%(environment_variable_value)s"
""" % {
                "environment_variable_name": config_item.key,
                "environment_variable_value": config_item.value,
            }
            yield code, """\
According to Yaml 'overridden-environment-variables' configuration."""

    def createPostModuleLoadCode(self, module):
        full_name = module.getFullName()

        for config_item in self.getYamlConfigItem(
            module_name=full_name,
            section="implicit-imports",
            item_name="post-import-code",
            decide_relevant=bool,
            recursive=False,
        ):
            code = "\n".join(config_item.value)

            # TODO: Add a description to the Yaml file.
            yield code, """\
According to Yaml 'post-import-code' configuration."""

        for config_item in self.getYamlConfigItemItems(
            module_name=full_name,
            section="import-hacks",
            item_name="overridden-environment-variables",
            decide_relevant=None,
            recursive=False,
        ):
            code = """\
import os
if os.getenv("%(environment_variable_name)s" + "_OLD") is None:
    del os.environ["%(environment_variable_name)s"]
else:
    os.environ["%(environment_variable_name)s"] = os.environ["%(environment_variable_name)s" + "_OLD"]
    del os.environ["%(environment_variable_name)s" + "_OLD"]
""" % {"environment_variable_name": config_item.key}

            yield code, """\
According to Yaml 'overridden-environment-variables' configuration."""

    unworthy_namespaces = (
        "setuptools",  # Not performance relevant.
        "distutils",  # Not performance relevant.
        "wheel",  # Not performance relevant.
        "pkg_resources",  # Not performance relevant.
        "pycparser",  # Not performance relevant.
        #        "cffi",  # Not performance relevant.
        "numpy.distutils",  # Largely unused, and a lot of modules.
        "numpy.f2py",  # Mostly unused, only numpy.distutils import it.
        "numpy.testing",  # Useless.
        "dns",  # Not performance relevant.
        "nose",  # Not performance relevant.
        "coverage",  # Not performance relevant.
        "docutils",  # Not performance relevant.
        "pytest",  # Not performance relevant.
        "_pytest",  # Not performance relevant.
        "unittest",  # Not performance relevant.
        "pexpect",  # Not performance relevant.
        "Cython",  # Mostly unused, and a lot of modules.
        "cython",
        "pyximport",  # spell-checker: ignore pyximport
        "IPython",  # Mostly unused, and a lot of modules.
        "wx._core",  # Too large generated code
        "pyVmomi.ServerObjects",  # Too large generated code
        "pyglet.gl",  # Too large generated code, spell-checker: ignore pyglet
        "telethon.tl.types",  # Not performance relevant and slow C compile
        "importlib_metadata",  # Not performance relevant and slow C compile
        "comtypes.gen",  # Not performance relevant and slow C compile
        "win32com.gen_py",  # Not performance relevant and slow C compile
        "phonenumbers.geodata",  # Not performance relevant and slow C compile
        "site",  # Not performance relevant and problems with .pth files
        "packaging",  # Not performance relevant.
        "appdirs",  # Not performance relevant.
        "dropbox.team_log",  # Too large generated code
        "asyncua.ua.object_ids",  # Too large generated code spell-checker: ignore asyncua,uaerrors
        "asyncua.ua.uaerrors._auto",  # Too large generated code
        "asyncua.server.standard_address_space.standard_address_space_services",  # Too large generated code
        "opcua.ua.object_ids",  # Too large generated code spell-checker: ignore opcua
        "opcua.ua.uaerrors._auto",  # Too large generated code
        "opcua.server.server.standard_address_space",
        "azure.mgmt.network",  # Too large generated code spell-checker: ignore mgmt
        "azure.mgmt.compute",  # Too large generated code
        "transformers.utils.dummy_pt_objects",  # Not performance relevant.
        "transformers.utils.dummy_flax_objects",  # Not performance relevant.
        "transformers.utils.dummy_tf_objects",  # Not performance relevant.
        "tensorflow.lite.python.schema_py_generated",  # Not performance relevant.
        "rich",  #  Not performance relevant and memory leaking due to empty compiled cell leaks
        "altair.vegalite.v5.schema",  # Not performance relevant. spell-checker: ignore vegalite
        "azure",  # Not performance relevant.
        "networkx",  # Needs solutions for bytecode requiring decorators.
    )

    unworthy_modulename_patterns = (
        "tensorflow.*test",  # Not performance relevant.
        "tensorflow.**.test_util",  # Not performance relevant.
        "google.protobuf.*_pb2",  #  Too large generated code
        "sqlfluff.dialects.*",  #  Too large generated code
        "sqlalchemy.dialects.oracle.dictionary",  #  Too large generated code
        "faiss.swigfaiss*",  #  Too large generated code (SWIG), spell-checker: ignore swigfaiss
    )

    def decideCompilation(self, module_name):
        if module_name.hasOneOfNamespaces(
            self.unworthy_namespaces
        ) and not isExperimental("no-unworthy"):
            return "bytecode"

        is_match, _reason = module_name.matchesToShellPatterns(
            self.unworthy_modulename_patterns
        )

        if is_match and not isExperimental("no-unworthy"):
            return "bytecode"

    def onModuleUsageLookAhead(
        self, module_name, module_filename, module_kind, get_module_source
    ):
        # Getting the source code will also trigger our modification
        # and potentially tell us if any lazy loading applies.
        if get_module_source() is None:
            return

        if module_name in self.lazy_loader_usages:
            from nuitka.HardImportRegistry import (
                addModuleAttributeFactory,
                addModuleDynamicHard,
                addModuleTrust,
                trust_module,
                trust_node,
            )

            addModuleDynamicHard(module_name)

            sub_module_names, sub_module_attr = self.lazy_loader_usages[module_name]

            for sub_module_name in sub_module_names:
                addModuleTrust(module_name, sub_module_name, trust_module)

                sub_module_name = module_name.getChildNamed(sub_module_name)
                addModuleDynamicHard(sub_module_name)

                _lookAhead(using_module_name=module_name, module_name=sub_module_name)

            for (
                sub_module_name,
                attribute_names,
            ) in sub_module_attr.items():
                addModuleDynamicHard(sub_module_name)

                _lookAhead(using_module_name=module_name, module_name=sub_module_name)

                for attribute_name in attribute_names:
                    addModuleTrust(module_name, attribute_name, trust_node)
                    addModuleAttributeFactory(
                        module_name,
                        attribute_name,
                        makeExpressionImportModuleNameHardExistsAfterImportFactory(
                            sub_module_name=sub_module_name,
                            attribute_name=attribute_name,
                        ),
                    )


def makeExpressionImportModuleNameHardExistsAfterImportFactory(
    sub_module_name,
    attribute_name,
):
    from nuitka.HardImportRegistry import trust_node_factory
    from nuitka.nodes.ImportHardNodes import (
        ExpressionImportModuleNameHardExists,
    )

    key = (sub_module_name, attribute_name)
    if key in trust_node_factory:
        return lambda source_ref: trust_node_factory[key](source_ref=source_ref)

    return lambda source_ref: ExpressionImportModuleNameHardExists(
        module_name=sub_module_name,
        import_name=attribute_name,
        module_guaranteed=False,
        source_ref=source_ref,
    )


def _lookAhead(using_module_name, module_name):
    (
        _module_name,
        package_filename,
        package_module_kind,
        finding,
    ) = locateModule(
        module_name=module_name,
        parent_package=None,
        level=0,
    )

    assert module_name == _module_name

    if finding != "not-found":
        decideRecursion(
            using_module_name=using_module_name,
            module_filename=package_filename,
            module_name=module_name,
            module_kind=package_module_kind,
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
