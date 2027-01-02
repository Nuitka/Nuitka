#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nuitka yaml utility functions.

The package configuration files are read with our own reader for the part of
YAML they use, which works with Python2.6 or higher, and parses the entry of
a module only when it is used. Other YAML files are read with PyYAML, from the
private pip space if it is not installed.

Also we put loading for specific packages in here and a few helpers to work
with these config files.
"""

# Otherwise "Yaml" and "yaml" collide on case insensitive setups
from __future__ import absolute_import

import ast
import os
import pkgutil
import re
from posixpath import normpath

from nuitka.__past__ import re_sub, unicode
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.options.Options import getMainModuleName, getUserProvidedYamlFiles
from nuitka.package_config.PackageConfigParser import (
    PackageConfigError,
    parsePackageConfigEntry,
    readPackageConfigEntries,
)
from nuitka.PythonVersions import python_version
from nuitka.Tracing import general

from .FileOperations import getFileContents
from .Hashing import HashCRC32
from .ModuleNames import checkAbsoluteModuleName, checkModuleName
from .PrivatePipSpace import getPrivatePackage, getRequiredVersion

# Pseudo module name for configuration that applies to the main module being
# compiled. It is merged into the configuration of the actual main module.
_main_module_config_name = "<main>"


def _isParsable(value):
    """Check if a value is parsable python code."""
    try:
        ast.parse(value)
    except (SyntaxError, IndentationError):
        return False
    else:
        return True


def _isNormalizedPosixPath(path):
    """Check if a path is a normalized POSIX path."""
    if "\\" in path:
        return False

    return path == normpath(path)


def _checkNotEmptyString(logger, filename, module_name, section, k, value):
    """Check if a string value is not empty and log error if it is."""
    if value == "":
        logger.info(
            """\
%s: %s config value of %s %s cannot be empty.""" % (filename, module_name, section, k),
            keep_format=True,
        )
        return False

    return True


def _checkParsable(logger, filename, module_name, section, k, value):
    """Check if a value is parsable python code and log error if not."""
    if not _checkNotEmptyString(logger, filename, module_name, section, k, value):
        return False

    if not _isParsable(value):
        logger.info(
            """\
%s: %s config value of '%s' '%s' contains invalid syntax in value '%s'"""
            % (filename, module_name, section, k, value),
            keep_format=True,
        )
        return False

    return True


def _checkRegexp(logger, filename, module_name, section, k, regexp, replacement):
    """Check if a regexp value is valid and log error if not."""
    if not _checkNotEmptyString(logger, filename, module_name, section, k, regexp):
        return False

    try:
        _unused = re_sub(regexp, replacement, "", flags=re.DOTALL)
    except re.error as e:
        logger.info(
            """\
%s: %s config value of '%s' '%s' contains invalid regexp \
syntax in value '%s' leading to error '%s'"""
            % (filename, module_name, section, regexp, replacement, e),
            keep_format=True,
        )
        return False

    return True


def _checkNormalizedPosixPath(logger, filename, module_name, section, k, value):
    """Check if a value is a normalized POSIX path and log error if not."""
    if not _isNormalizedPosixPath(value):
        logger.info(
            """\
%s: module '%s' config value of '%s' '%s' should be normalized posix \
path, with '/' style slashes not '%s'.""" % (filename, module_name, section, k, value),
            keep_format=True,
        )
        return False

    return True


def _checkRelativePosixPath(logger, filename, module_name, section, k, value):
    """Check if a value is a relative POSIX path and log error if not."""
    if not _checkNormalizedPosixPath(logger, filename, module_name, section, k, value):
        return False

    if value.startswith("/"):
        logger.info(
            """\
%s: module '%s' config value of '%s' '%s' should be a relative posix \
path, not an absolute path, not '%s'.""" % (filename, module_name, section, k, value),
            keep_format=True,
        )
        return False

    if ".." in value.split("/"):
        logger.info(
            """\
%s: module '%s' config value of '%s' '%s' should be a relative posix \
path, without '..' paths, not '%s'.""" % (filename, module_name, section, k, value),
            keep_format=True,
        )
        return False

    if ":" in value:
        logger.info(
            """\
%s: module '%s' config value of '%s' '%s' should be a relative posix \
path, without drive letters, not '%s'.""" % (filename, module_name, section, k, value),
            keep_format=True,
        )
        return False

    return True


def checkSectionValues(logger, filename, module_name, section, value):
    """Check values of the YAML file."""
    # many checks of course, pylint: disable=too-many-branches,too-many-statements

    result = True

    if type(value) in (dict, OrderedDict):
        for k, v in value.items():
            if k == "description" and v != v.strip():
                logger.info(
                    """\
%s: %s config value of %s %s should not contain trailing or leading spaces"""
                    % (filename, module_name, section, k),
                    keep_format=True,
                )
                result = False

            if k in ("when", "append_result") and not _checkParsable(
                logger, filename, module_name, section, k, v
            ):
                result = False

            if k in ("replacements", "global_replacements"):
                for m, d in v.items():
                    if not _checkNotEmptyString(
                        logger, filename, module_name, section, k, m
                    ) or not _checkParsable(
                        logger, filename, module_name, section, k, d
                    ):
                        result = False

            if k in ("replacements_re", "global_replacements_re"):
                for m, d in v.items():
                    if not _checkRegexp(
                        logger, filename, module_name, section, k, m, d
                    ):
                        result = False

            if k == "replacements_plain":
                for m, d in v.items():
                    if not _checkNotEmptyString(
                        logger, filename, module_name, section, k, m
                    ):
                        result = False

            if k == "dest_path" and not _checkNormalizedPosixPath(
                logger, filename, module_name, section, k, v
            ):
                result = False

            if k == "relative_path" and not _checkRelativePosixPath(
                logger, filename, module_name, section, k, v
            ):
                result = False

            if k == "relative_to":
                if not checkModuleName(v):
                    logger.info(
                        """\
%s: module '%s' config value of '%s' '%s' should be a valid module name, not '%s'."""
                        % (filename, module_name, section, k, v),
                        keep_format=True,
                    )
                    result = False
                elif v == module_name:
                    logger.info(
                        """\
%s: module '%s' config value of '%s' '%s' should not be the module name itself, s that's the default, not '%s'."""
                        % (filename, module_name, section, k, v),
                        keep_format=True,
                    )
                    result = False

            if k in ("dirs", "raw_dirs", "empty_dirs"):
                for e in v:
                    if not _checkNormalizedPosixPath(
                        logger, filename, module_name, section, k, e
                    ):
                        result = False

            if k == "parameters":
                for item in v:
                    if "values" in item and not _checkParsable(
                        logger, filename, module_name, section, k, item["values"]
                    ):
                        result = False

            if k == "no-auto-follow":
                for m, d in v.items():
                    if d == "":
                        logger.info(
                            """\
%s: %s config value of %s %s should not use empty value for %s, use 'ignore' \
if you want no message.""" % (filename, module_name, section, k, m),
                            keep_format=True,
                        )
                        result = False

            if k == "limit-auto-follow":
                for item in v:
                    if not _checkNotEmptyString(
                        logger, filename, module_name, section, k, item
                    ):
                        result = False

            if k == "lazy-imports":
                if type(v) not in (list, tuple):
                    logger.info(
                        """\
%s: %s config value of %s %s must be a list of module names, not %r."""
                        % (filename, module_name, section, k, v),
                        keep_format=True,
                    )
                    result = False
                else:
                    for item in v:
                        if not checkAbsoluteModuleName(item):
                            logger.info(
                                """\
%s: %s config value of %s %s contains invalid module name %r."""
                                % (filename, module_name, section, k, item),
                                keep_format=True,
                            )
                            result = False

            if k == "declarations":
                for m, d in v.items():
                    if not _checkNotEmptyString(
                        logger, filename, module_name, section, k, m
                    ):
                        result = False

                    if not _checkParsable(logger, filename, module_name, section, k, d):
                        result = False

            if k == "append_plain" and not _checkParsable(
                logger, filename, module_name, section, k, v
            ):
                result = False

            if k == "setup_code":
                if type(v) is list:
                    if not _checkParsable(
                        logger, filename, module_name, section, k, "\n".join(v)
                    ):
                        result = False
                elif not _checkParsable(logger, filename, module_name, section, k, v):
                    result = False

            if k == "environment":
                for m, d in v.items():
                    if not _checkParsable(logger, filename, module_name, section, k, d):
                        result = False

            if not checkSectionValues(logger, filename, module_name, section, v):
                result = False
    elif type(value) in (list, tuple):
        for item in value:
            if not checkSectionValues(logger, filename, module_name, section, item):
                result = False

    return result


def getJsonschemaPackage(logger, assume_yes_for_downloads, reject_message):
    """Get jsonschema package from private pip space or globally."""
    return getPrivatePackage(
        logger=logger,
        package_name="jsonschema",
        module_name="jsonschema",
        package_version=getRequiredVersion(logger, "jsonschema"),
        submodule_names=("validators",),
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message=reject_message,
    )


def getRuamelYamlPackage(logger, assume_yes_for_downloads):
    """Get ruamel.yaml package from private pip space or globally."""
    return getPrivatePackage(
        logger=logger,
        package_name="ruamel.yaml",
        module_name="ruamel.yaml",
        package_version=getRequiredVersion(logger, "ruamel.yaml"),
        submodule_names=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Autoformat YAML needs ruamel.yaml.",
    )


def getYamllintPackage(logger, assume_yes_for_downloads, reject_message):
    """Get yamllint package from private pip space or globally."""
    return getPrivatePackage(
        logger=logger,
        package_name="yamllint",
        module_name="yamllint",
        package_version=getRequiredVersion(logger, "yamllint"),
        submodule_names=("cli",),
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message=reject_message,
    )


def getDeepDiffPackage(logger, assume_yes_for_downloads):
    """Get deepdiff package from private pip space or globally."""
    return getPrivatePackage(
        logger=logger,
        package_name="deepdiff",
        module_name="deepdiff",
        package_version=getRequiredVersion(logger, "deepdiff"),
        submodule_names=("diff",),
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Autoformat YAML needs deepdiff.",
    )


def _hasMatchingChecksum(entry, module_config):
    """Check the checksum given on the module name line of an entry."""
    return (
        entry.checksum is not None and getYamlDataHash(module_config) == entry.checksum
    )


def validateSchema(logger, name, data, assume_yes_for_downloads, reject_message):
    jsonschema = getJsonschemaPackage(
        logger,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message=reject_message,
    )

    if jsonschema is None:
        logger.warning(
            "Cannot validate schema due to lack of usable 'jsonschema' package."
        )
        return

    schema_filename = getYamlPackageConfigurationSchemaFilename()

    if not os.path.exists(schema_filename):
        return logger.sysexit("Cannot validate schema due to missing schema file.")

    import json

    schema = json.loads(getFileContents(schema_filename))

    validator = jsonschema.validators.Draft202012Validator(schema=schema)

    error_messages = []

    for error in validator.iter_errors(instance=data):
        try:
            module_name = repr(data[error.path[0]]["module-name"])
        except Exception:  # pylint: disable=broad-except
            module_name = "some"

        error_messages.append("For %s module: %s" % (module_name, error.message))

    if error_messages:
        return logger.sysexit(
            "Error, invalid package configuration in '%s':\n%s"
            % (name, "\n".join(error_messages))
        )


def _parseIncludeConfigPath(logger, module_name, config_path):
    """Parse an 'include-config' path of the form 'module-name/section-name'."""
    if type(config_path) not in (str, unicode):
        return logger.sysexit(
            """\
Error, 'include-config' path of module '%s' must be a string, not '%s'."""
            % (module_name, config_path)
        )

    path_module_name, _sep, path_section_name = config_path.partition("/")

    if not path_module_name or not path_section_name or "/" in path_section_name:
        return logger.sysexit(
            """\
Error, 'include-config' path '%s' of module '%s' must have the form 'module-name/section-name'."""
            % (config_path, module_name)
        )

    return path_module_name, path_section_name


def _parseIncludeConfigEntry(logger, module_name, include):
    """Parse an 'include-config' entry, a path string or a description dict."""
    if type(include) in (str, unicode):
        return include, None, {}, None

    if type(include) not in (dict, OrderedDict):
        return logger.sysexit(
            """\
Error, 'include-config' entries of module '%s' must be strings or dicts, not '%s'."""
            % (module_name, include)
        )

    return _parseIncludeConfigDictEntry(
        logger=logger, module_name=module_name, include=include
    )


def _checkIncludeConfigKeys(logger, module_name, include):
    """Check the keys of an 'include-config' entry description dict."""
    invalid_keys = sorted(
        key for key in include if key not in ("from", "to", "key-map", "when")
    )

    if invalid_keys:
        return logger.sysexit(
            """\
Error, unknown 'include-config' key(s) '%s' of module '%s'."""
            % (", ".join(invalid_keys), module_name)
        )

    if "from" not in include:
        return logger.sysexit(
            """\
Error, 'include-config' entry of module '%s' is missing the 'from' key.""" % module_name
        )

    return True


def _parseIncludeConfigDictEntry(logger, module_name, include):
    """Parse an 'include-config' entry given as a description dict."""
    if not _checkIncludeConfigKeys(
        logger=logger, module_name=module_name, include=include
    ):
        return None

    result_to = include.get("to")

    if result_to is not None and (
        type(result_to) not in (str, unicode) or not result_to
    ):
        return logger.sysexit(
            """\
Error, 'include-config' key 'to' of module '%s' must be a non-empty string, not '%s'."""
            % (module_name, result_to)
        )

    result_key_map = include.get("key-map", {})

    if type(result_key_map) not in (dict, OrderedDict):
        return logger.sysexit(
            """\
Error, 'include-config' key 'key-map' of module '%s' must be a dict, not '%s'."""
            % (module_name, result_key_map)
        )

    for key_map_key, key_map_value in result_key_map.items():
        if (
            type(key_map_key) not in (str, unicode)
            or type(key_map_value) not in (str, unicode)
            or not key_map_key
            or not key_map_value
        ):
            return logger.sysexit(
                """\
Error, 'include-config' key 'key-map' of module '%s' must map non-empty strings to non-empty strings, not '%s' to '%s'."""
                % (module_name, key_map_key, key_map_value)
            )

    result_when = include.get("when")

    if result_when is not None and type(result_when) not in (str, unicode):
        return logger.sysexit(
            """\
Error, 'include-config' key 'when' of module '%s' must be a string, not '%s'."""
            % (module_name, result_when)
        )

    return include["from"], result_to, result_key_map, result_when


def _getPackageConfigErrorMessage(name, error):
    return "Error, malformed package configuration '%s' line %d: %s" % (
        name,
        error.line_number,
        error.reason,
    )


def _readModuleEntries(logger, name, file_data):
    try:
        return readPackageConfigEntries(file_data)
    except PackageConfigError as e:
        return logger.sysexit(_getPackageConfigErrorMessage(name=name, error=e))


def _parseModuleEntry(logger, name, entry, allow_override):
    """Parse a module entry.

    Returns:
        tuple of the entry as read, and the module config without its name
    """
    try:
        item = parsePackageConfigEntry(entry)
    except PackageConfigError as e:
        return logger.sysexit(_getPackageConfigErrorMessage(name=name, error=e))

    if "override" in item and not allow_override:
        return logger.sysexit(
            "Error, 'override' for module '%s' in '%s' is only supported in user package configuration files."
            % (entry.module_name, name)
        )

    # Do not replicate module name in data.
    module_config = item.copy()
    del module_config["module-name"]

    return item, module_config


class _UnparsedModuleConfig(object):
    """Module entry of a lazily read file, parsed on first use."""

    __slots__ = (
        "logger",
        "name",
        "entry",
        "assume_yes_for_downloads",
        "check_checksums",
        "allow_override",
    )

    def __init__(
        self,
        logger,
        name,
        entry,
        assume_yes_for_downloads,
        check_checksums,
        allow_override,
    ):
        self.logger = logger
        self.name = name
        self.entry = entry
        self.assume_yes_for_downloads = assume_yes_for_downloads
        self.check_checksums = check_checksums
        self.allow_override = allow_override

    def parse(self):
        item, module_config = _parseModuleEntry(
            logger=self.logger,
            name=self.name,
            entry=self.entry,
            allow_override=self.allow_override,
        )

        if self.check_checksums and not _hasMatchingChecksum(self.entry, module_config):
            self.logger.info(
                "Detected module '%s' with mismatching checksum in '%s'."
                % (self.entry.module_name, self.name)
            )

            validateSchema(
                logger=self.logger,
                name=self.name,
                data=[item],
                assume_yes_for_downloads=self.assume_yes_for_downloads,
                reject_message=None,
            )

        return module_config


class PackageConfigYaml(object):
    __slots__ = (
        "name",
        "data",
        "logger",
        "checked_sections",
        "entry_priorities",
        "include_priorities",
    )

    def __init__(
        self,
        logger,
        name,
        file_data,
        assume_yes_for_downloads,
        check_checksums,
        lazy,
        allow_override,
    ):
        """Read a package configuration file.

        Args:
            check_checksums: Report entries whose checksum does not match, and
                validate them with the schema.
            lazy: Parse an entry only when its module config is used, and check
                its checksum then. Otherwise everything is parsed and checked now.
            allow_override: Permit the user-only replacement directive.
        """
        self.logger = logger
        self.name = name
        self.entry_priorities = {}
        self.include_priorities = {}

        assert type(file_data) is bytes

        entries = _readModuleEntries(logger=logger, name=name, file_data=file_data)

        if not entries:
            logger.sysexit("""\
Error, empty (or malformed?) user package configuration '%s' used.""" % name)

        self._init(logger, entries)

        if lazy:
            for entry in entries:
                self.data[entry.module_name] = _UnparsedModuleConfig(
                    logger=logger,
                    name=name,
                    entry=entry,
                    assume_yes_for_downloads=assume_yes_for_downloads,
                    check_checksums=check_checksums,
                    allow_override=allow_override,
                )
        else:
            self._parseEntries(
                entries=entries,
                assume_yes_for_downloads=assume_yes_for_downloads,
                check_checksums=check_checksums,
                allow_override=allow_override,
            )

    def _init(self, logger, entries):
        self.data = OrderedDict()
        self.checked_sections = set()

        module_names = set()

        for entry in entries:
            module_name = entry.module_name

            if not module_name:
                return logger.sysexit(
                    "Error, invalid config in '%s' looks like an empty module name was given."
                    % (self.name)
                )

            if "/" in module_name:
                return logger.sysexit(
                    "Error, invalid module name in '%s' looks like a file path '%s'."
                    % (self.name, module_name)
                )

            if not checkModuleName(module_name):
                return logger.sysexit(
                    "Error, invalid module name in '%s' not valid '%s'."
                    % (self.name, module_name)
                )

            if module_name in module_names:
                return logger.sysexit(
                    "Duplicate module name '%s' encountered." % module_name
                )

            module_names.add(module_name)

    def _parseEntries(
        self, entries, assume_yes_for_downloads, check_checksums, allow_override
    ):
        items = []
        bad_checksum_modules = []

        for entry in entries:
            item, module_config = _parseModuleEntry(
                logger=self.logger,
                name=self.name,
                entry=entry,
                allow_override=allow_override,
            )

            items.append(item)
            self.data[entry.module_name] = module_config

            if check_checksums and not _hasMatchingChecksum(entry, module_config):
                bad_checksum_modules.append(entry.module_name)

        if bad_checksum_modules:
            self.logger.info(
                "Detected %d module(s) with mismatching checksum in '%s': %s"
                % (len(bad_checksum_modules), self.name, ",".join(bad_checksum_modules))
            )

            validateSchema(
                logger=self.logger,
                name=self.name,
                data=items,
                assume_yes_for_downloads=assume_yes_for_downloads,
                reject_message=None,
            )

    def __repr__(self):
        return "<PackageConfigYaml %s>" % self.name

    def getModuleConfig(self, module_name):
        """Config of a module or None, its 'include-config' not resolved."""
        module_config = self.data.get(module_name)

        if type(module_config) is _UnparsedModuleConfig:
            module_config = module_config.parse()
            self.data[module_name] = module_config

        return module_config

    def _getResolvedModuleConfig(self, module_name):
        module_config = self.getModuleConfig(module_name)

        if module_config is not None and "include-config" in module_config:
            self._resolveModuleIncludes(module_name=module_name, resolution_chain=())

        return module_config

    def _applyMainModuleConfig(self):
        """Merge the '<main>' configuration into the actual main module config."""
        main_config = self._getResolvedModuleConfig(_main_module_config_name)

        if main_config is None:
            return

        main_module_name = getMainModuleName()

        if main_module_name is None or main_module_name == _main_module_config_name:
            return

        # The entries the main module includes itself come before those of
        # '<main>'.
        self._getResolvedModuleConfig(main_module_name)
        main_module_config = self.data.setdefault(main_module_name, OrderedDict())

        for section, section_config in main_config.items():
            if type(section_config) is not list:
                return self.logger.sysexit(
                    """\
Error, '<main>' configuration section '%s' must be list shaped to be applied to the main module."""
                    % section
                )

            destination_config = main_module_config.setdefault(section, [])

            if type(destination_config) is not list:
                return self.logger.sysexit(
                    """\
Error, '<main>' configuration section '%s' cannot be applied to non-list section of the main module."""
                    % section
                )

            for main_entry in section_config:
                if type(main_entry) in (dict, OrderedDict):
                    source_entry = main_entry
                    main_entry = OrderedDict(main_entry)
                    self._copyEntryPriority(source_entry, main_entry, 0)

                destination_config.append(main_entry)

    def _resolveModuleIncludes(self, module_name, resolution_chain):
        module_config = self.getModuleConfig(module_name)

        if module_config is None:
            return self.logger.sysexit(
                "Error, 'include-config' references unknown module '%s'." % module_name
            )

        include_config = module_config.get("include-config")

        if not include_config:
            module_config.pop("include-config", None)
            return

        if type(include_config) in (str, unicode):
            include_priorities = (
                self._getIncludePriority(module_name, include_config),
            )
            include_config = (include_config,)
        else:
            include_priorities = tuple(
                self._getIncludePriority(module_name, include)
                for include in include_config
            )

        module_config.pop("include-config")

        for include, include_priority in zip(include_config, include_priorities):
            self._resolveModuleInclude(
                module_name=module_name,
                module_config=module_config,
                include=include,
                include_priority=include_priority,
                resolution_chain=resolution_chain,
            )

    def _getIncludePriority(self, module_name, include):
        return self.include_priorities.get((module_name, repr(include)), 0)

    def _resolveModuleInclude(
        self, module_name, module_config, include, include_priority, resolution_chain
    ):
        from_path, to_section, key_map, include_when = _parseIncludeConfigEntry(
            logger=self.logger, module_name=module_name, include=include
        )

        target_module_name, target_section = _parseIncludeConfigPath(
            logger=self.logger, module_name=module_name, config_path=from_path
        )

        target_section_config = self._getIncludedConfig(
            module_name=module_name,
            target_module_name=target_module_name,
            target_section=target_section,
            resolution_chain=resolution_chain,
        )

        destination_config = self._getIncludeDestination(
            module_name=module_name,
            module_config=module_config,
            target_section=target_section,
            to_section=to_section,
        )

        self._copyIncludedConfig(
            module_name=module_name,
            destination_config=destination_config,
            target_section_config=target_section_config,
            include_priority=include_priority,
            key_map=key_map,
            include_when=include_when,
        )

    def _getIncludedConfig(
        self, module_name, target_module_name, target_section, resolution_chain
    ):
        if target_module_name == module_name or target_module_name in resolution_chain:
            return self.logger.sysexit(
                """\
Error, 'include-config' cycle detected with module '%s' including module '%s'."""
                % (module_name, target_module_name)
            )

        if target_section == "include-config":
            return self.logger.sysexit(
                """\
Error, 'include-config' of module '%s' cannot include the 'include-config' of module '%s'."""
                % (module_name, target_module_name)
            )

        if target_module_name not in self.data:
            return self.logger.sysexit(
                """\
Error, 'include-config' of module '%s' references unknown module '%s'."""
                % (module_name, target_module_name)
            )

        # Resolve what the included module itself includes first.
        self._resolveModuleIncludes(
            module_name=target_module_name,
            resolution_chain=resolution_chain + (module_name,),
        )

        target_section_config = self.getModuleConfig(target_module_name).get(
            target_section
        )

        if target_section_config is None:
            return self.logger.sysexit(
                """\
Error, 'include-config' of module '%s' references missing section '%s' of module '%s'."""
                % (module_name, target_section, target_module_name)
            )

        if type(target_section_config) is not list:
            return self.logger.sysexit(
                """\
Error, 'include-config' of module '%s' can only include list shaped sections, but section '%s' of module '%s' is not."""
                % (module_name, target_section, target_module_name)
            )

        return target_section_config

    def _getIncludeDestination(
        self, module_name, module_config, target_section, to_section
    ):
        if to_section is None:
            destination_section = target_section
        elif to_section == "include-config":
            return self.logger.sysexit(
                """\
Error, 'include-config' of module '%s' cannot include into the 'include-config' section."""
                % module_name
            )
        else:
            destination_section = to_section

        destination_config = module_config.setdefault(destination_section, [])

        if type(destination_config) is not list:
            return self.logger.sysexit(
                """\
Error, 'include-config' of module '%s' cannot include into non-list section '%s'."""
                % (module_name, destination_section)
            )

        return destination_config

    def _copyIncludedConfig(
        self,
        module_name,
        destination_config,
        target_section_config,
        include_priority,
        key_map,
        include_when,
    ):
        for target_entry in target_section_config:
            if type(target_entry) in (dict, OrderedDict):
                source_entry = target_entry
                target_entry = OrderedDict(target_entry)
                self._copyEntryPriority(source_entry, target_entry, include_priority)

                self._mapIncludedEntry(
                    target_entry=target_entry,
                    key_map=key_map,
                    include_when=include_when,
                )
            elif include_when is not None or key_map:
                return self.logger.sysexit(
                    """\
Error, 'include-config' of module '%s' cannot use 'when' or 'key-map' with non-dict entry '%s'."""
                    % (module_name, target_entry)
                )

            destination_config.append(target_entry)

    @staticmethod
    def _mapIncludedEntry(target_entry, key_map, include_when):
        for key_map_key, key_map_value in key_map.items():
            if key_map_key in target_entry:
                target_entry[key_map_value] = target_entry.pop(key_map_key)

        if include_when is not None:
            entry_when = target_entry.get("when")

            if entry_when is None:
                target_entry["when"] = include_when
            else:
                target_entry["when"] = "(%s) and (%s)" % (include_when, entry_when)

    def get(self, name, section):
        """Return a configs for that section."""
        result = self._getResolvedModuleConfig(name)

        if result is not None:
            result = result.get(section, ())
        else:
            result = ()

        if section in (
            "variables",
            "constants",
        ) and type(
            result
        ) in (dict, OrderedDict):
            result = (result,)

        if type(result) is list:
            result = tuple(result)

        # Ensure result is a tuple; otherwise exit with an error
        if not isinstance(result, tuple):
            return self.logger.sysexit(
                "Error, unexpected result type %s for %s module %s section %s."
                % (type(result), self.name, name, section)
            )

        if result and (name, section) not in self.checked_sections:
            checkSectionValues(self.logger, self.name, name, section, result)
            self.checked_sections.add((name, section))

        return result

    def keys(self):
        return self.data.keys()

    def items(self):
        for module_name in list(self.data):
            self.getModuleConfig(module_name)

        return self.data.items()

    @staticmethod
    def _asSectionEntryList(entries):
        if type(entries) in (dict, OrderedDict):
            return [entries]
        if type(entries) is list:
            return list(entries)
        return None

    def _mergeConfigSection(self, module_name, existing, new_entries, section):
        if not new_entries:
            return

        existing_entries = existing.get(section, None)

        if existing_entries is None:
            existing[section] = (
                list(new_entries) if type(new_entries) is list else new_entries
            )
            return

        if section in ("variables", "constants"):
            existing_list = self._asSectionEntryList(existing_entries)
            new_list = self._asSectionEntryList(new_entries)

            if existing_list is not None and new_list is not None:
                existing[section] = existing_list + new_list
                return
        elif type(existing_entries) is list and type(new_entries) is list:
            existing[section] = existing_entries + new_entries
            return

        self.logger.sysexit(
            """\
Error, duplicate config for module name '%s' section '%s' with mismatching type encountered in '%s'."""
            % (module_name, section, self.name)
        )

    def _discardModuleConfig(self, module_name):
        previous = self.data.pop(module_name, None)

        if previous is not None and type(previous) is not _UnparsedModuleConfig:
            for section, entries in previous.items():
                self.checked_sections.discard((module_name, section))

                if type(entries) is list:
                    for entry in entries:
                        if type(entry) in (dict, OrderedDict):
                            self.entry_priorities.pop(id(entry), None)

        for key in tuple(self.include_priorities):
            if key[0] == module_name:
                del self.include_priorities[key]

    def update(self, other, source_priority):
        # Merging of configurations is done for all sections, so that an entry
        # can be extended by another configuration file, e.g. the standard one
        # by a user file, rather than requiring the sections to be disjoint.
        for key in list(other.keys()):
            if (
                key not in self.data
                and not source_priority
                and type(other.data[key]) is _UnparsedModuleConfig
                and not other.data[key].allow_override
            ):
                self.data[key] = other.data[key]
                continue

            value = other.getModuleConfig(key)

            if "override" in value:
                if source_priority < _config_priority_user:
                    return self.logger.sysexit(
                        "Error, 'override' for module '%s' in '%s' is only supported in user package configuration files."
                        % (key, other.name)
                    )

                # User configurations can replace the whole module entry, including
                # include-config, rather than trying to infer which inherited rules to remove.
                value = OrderedDict(value)

                if value.pop("override") == "yes" and key in self.data:
                    self.logger.info(
                        "User package configuration '%s' replaces existing configuration for module '%s'."
                        % (other.name, key)
                    )
                    self._discardModuleConfig(key)

            if key in self.data:
                existing = OrderedDict(self.getModuleConfig(key))
                self.data[key] = existing

                for section, new_entries in value.items():
                    self.checked_sections.discard((key, section))
                    self._markEntryPriorities(
                        module_name=key,
                        section=section,
                        entries=new_entries,
                        source_priority=source_priority,
                    )
                    self._mergeConfigSection(
                        module_name=key,
                        existing=existing,
                        new_entries=new_entries,
                        section=section,
                    )
            else:
                for section, section_entries in value.items():
                    self._markEntryPriorities(
                        module_name=key,
                        section=section,
                        entries=section_entries,
                        source_priority=source_priority,
                    )

                self.data[key] = OrderedDict(
                    (
                        section,
                        (
                            list(section_entries)
                            if type(section_entries) is list
                            else section_entries
                        ),
                    )
                    for section, section_entries in value.items()
                )

    def _markEntryPriorities(self, module_name, section, entries, source_priority):
        if not source_priority or section in ("variables", "constants"):
            return

        if section == "include-config":
            if type(entries) in (str, unicode):
                entries = (entries,)
            elif type(entries) is not list:
                return

            for entry in entries:
                self.include_priorities[(module_name, repr(entry))] = source_priority

            return

        if type(entries) is not list:
            return

        for entry in entries:
            if type(entry) in (dict, OrderedDict):
                self.entry_priorities[id(entry)] = source_priority

    def _copyEntryPriority(self, source_entry, target_entry, include_priority):
        priority = max(self.getEntryPriority(source_entry), include_priority)

        if priority:
            self.entry_priorities[id(target_entry)] = priority
        else:
            self.entry_priorities.pop(id(target_entry), None)

    def getEntryPriority(self, entry):
        return self.entry_priorities.get(id(entry), 0)

    @classmethod
    def getYamlPackageConfiguration(
        cls, logger, assume_yes_for_downloads, check_checksums
    ):
        """Get Nuitka package configuration. Merged from multiple sources."""
        # Singleton, pylint: disable=global-statement
        global _package_config

        if logger is None:
            logger = general

        if _package_config is None:
            _package_config = parsePackageYaml(
                logger=logger,
                package_name="nuitka.plugins.standard",
                filename="standard.nuitka-package.config.yml",
                assume_yes_for_downloads=assume_yes_for_downloads,
                check_checksums=check_checksums,
                lazy=True,
            )

            _package_config.update(
                parsePackageYaml(
                    logger=logger,
                    package_name="nuitka.plugins.standard",
                    filename="stdlib.nuitka-package.config.yml",
                    assume_yes_for_downloads=assume_yes_for_downloads,
                    check_checksums=check_checksums,
                    lazy=True,
                ),
                source_priority=_config_priority_standard,
            )

            if python_version < 0x300:
                _package_config.update(
                    parsePackageYaml(
                        logger=logger,
                        package_name="nuitka.plugins.standard",
                        filename="stdlib2.nuitka-package.config.yml",
                        assume_yes_for_downloads=assume_yes_for_downloads,
                        check_checksums=check_checksums,
                        lazy=True,
                    ),
                    source_priority=_config_priority_standard,
                )
            else:
                _package_config.update(
                    parsePackageYaml(
                        logger=logger,
                        package_name="nuitka.plugins.standard",
                        filename="stdlib3.nuitka-package.config.yml",
                        assume_yes_for_downloads=assume_yes_for_downloads,
                        check_checksums=check_checksums,
                        lazy=True,
                    ),
                    source_priority=_config_priority_standard,
                )

            try:
                _package_config.update(
                    parsePackageYaml(
                        logger=logger,
                        package_name="nuitka.plugins.commercial",
                        filename="commercial.nuitka-package.config.yml",
                        assume_yes_for_downloads=assume_yes_for_downloads,
                        check_checksums=check_checksums,
                        lazy=True,
                    ),
                    source_priority=_config_priority_standard,
                )
            except IOError:
                # No commercial configuration found.
                pass

            # User or plugin provided filenames, but we want PRs though, and will nag
            # about it somewhat.
            for user_priority, user_yaml_filename in enumerate(
                getUserProvidedYamlFiles(), _config_priority_user
            ):
                _package_config.update(
                    PackageConfigYaml(
                        logger=logger,
                        name=user_yaml_filename,
                        file_data=getFileContents(user_yaml_filename, mode="rb"),
                        assume_yes_for_downloads=assume_yes_for_downloads,
                        check_checksums=check_checksums,
                        lazy=False,
                        allow_override=True,
                    ),
                    source_priority=user_priority,
                )

            cls._applyMainModuleConfig(_package_config)

        return _package_config


def getYamlPackage(logger, assume_yes_for_downloads):
    """Get PyYAML package from private pip space or globally."""
    return getPrivatePackage(
        logger=logger,
        package_name="pyyaml",
        module_name="yaml",
        package_version=getRequiredVersion(logger, "pyyaml"),
        submodule_names=None,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Reading general YAML files needs PyYAML.",
    )


_ordered_loader = None


def _getYamlLoader(yaml):
    """Get the YAML loader to use for parsing.

    Args:
        yaml: The YAML package to use.

    Returns:
        The loader class to use with 'yaml.load'.
    """
    # Singleton, pylint: disable=global-statement
    global _ordered_loader

    if _ordered_loader is None:
        # Prefer the "libyaml" based loader when available (built with
        # the C extension), it tokenizes in C and is several times
        # faster, while using the same Python constructor and resolver.
        # PyYAML installed without it has no C loader, in which case we
        # fall back to the pure Python one.
        safe_loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

        # Make sure dictionaries are ordered even before 3.6 in the result. We
        # use them for hashing in caching keys.
        class OrderedLoader(safe_loader):
            pass

        def construct_mapping(loader, node):
            loader.flatten_mapping(node)

            return OrderedDict(loader.construct_pairs(node))

        OrderedLoader.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping
        )

        _ordered_loader = OrderedLoader

    return _ordered_loader


def parseYaml(logger, data, assume_yes_for_downloads, error_message):
    """Parse general YAML with PyYAML, not for package configuration."""
    yaml = getYamlPackage(
        logger=logger, assume_yes_for_downloads=assume_yes_for_downloads
    )

    if yaml is None:
        return logger.sysexit("Error, cannot read YAML without the PyYAML package.")

    result = yaml.load(data, _getYamlLoader(yaml))

    if not result:
        return logger.sysexit(error_message)

    return result


def parsePackageConfigItems(logger, name, file_data, allow_override):
    """Parse all entries of a package configuration file.

    Returns:
        list of entries in file order, as PyYAML would have produced them
    """
    entries = _readModuleEntries(logger=logger, name=name, file_data=file_data)

    if not entries:
        return logger.sysexit(
            "Error, empty (or malformed?) package configuration '%s'." % name
        )

    return [
        _parseModuleEntry(
            logger=logger, name=name, entry=entry, allow_override=allow_override
        )[0]
        for entry in entries
    ]


_yaml_cache = {}


def getYamlDataHash(data):
    result = HashCRC32()
    result.updateFromValues(data)

    return result.asHexDigest()


def parsePackageYaml(
    logger, package_name, filename, assume_yes_for_downloads, check_checksums, lazy
):
    key = package_name, filename, assume_yes_for_downloads, check_checksums, lazy

    if key not in _yaml_cache:
        if package_name is None:
            file_data = getFileContents(filename, mode="rb")
        else:
            file_data = pkgutil.get_data(package_name, filename)

        if file_data is None:
            raise IOError("Cannot find %s.%s" % (package_name, filename))

        _yaml_cache[key] = PackageConfigYaml(
            logger=logger,
            name=filename,
            file_data=file_data,
            assume_yes_for_downloads=assume_yes_for_downloads,
            check_checksums=check_checksums,
            lazy=lazy,
            allow_override=package_name is None,
        )

    return _yaml_cache[key]


_package_config = None

_config_priority_standard = 0
_config_priority_user = 1


def getYamlPackageConfiguration(logger, assume_yes_for_downloads, check_checksums):
    """Get Nuitka package configuration. Merged from multiple sources."""
    return PackageConfigYaml.getYamlPackageConfiguration(
        logger=logger,
        assume_yes_for_downloads=assume_yes_for_downloads,
        check_checksums=check_checksums,
    )


def getYamlPackageConfigurationSchemaFilename():
    """Get the filename of the schema for Nuitka package configuration."""
    return os.path.join(
        os.path.dirname(__file__),
        "..",
        "package_config",
        "nuitka-package-config-schema.json",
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
