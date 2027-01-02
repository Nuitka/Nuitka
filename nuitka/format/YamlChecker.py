#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Check and update Yaml checksum if possible."""

import os

from nuitka.utils.FileOperations import (
    getFileContents,
    isFilenameBelowPath,
    putTextFileContents,
)
from nuitka.utils.ModuleNames import checkModuleName
from nuitka.utils.Yaml import (
    PackageConfigYaml,
    checkSectionValues,
    getYamlDataHash,
    getYamllintPackage,
    parsePackageConfigItems,
    parsePackageYaml,
    validateSchema,
)

from .FileFormatting import cleanupWindowsNewlines


def _isUserPackageConfig(filename):
    # The formatter may be checking a temporary copy; classify the original name.
    return not isFilenameBelowPath(
        path=os.path.join(os.path.dirname(__file__), "..", "plugins"),
        filename=filename,
    )


def checkSchema(logger, document, effective_filename, assume_yes_for_downloads):
    """Check the schema of the Nuitka package configuration YAML file.

    Args:
        logger: logger to use
        document: original path of the YAML file
        effective_filename: filename to use for errors (user provided name)
        assume_yes_for_downloads: if tools should be downloaded automatically
    """
    yaml_data = parsePackageConfigItems(
        logger=logger,
        name=effective_filename or document,
        file_data=getFileContents(document, mode="rb"),
        allow_override=_isUserPackageConfig(effective_filename or document),
    )

    validateSchema(
        logger=logger,
        name=effective_filename or document,
        data=yaml_data,
        assume_yes_for_downloads=assume_yes_for_downloads,
        reject_message="Checking YAML schema requires 'jsonschema'.",
    )


module_allow_list = ("mozilla-ca",)


def _checkYamlModuleName(logger, module_name):
    """Check if the module name is valid.

    Args:
        logger: logger to use
        module_name: module name to check

    Returns:
        bool: True if valid, False otherwise
    """
    if module_name in module_allow_list:
        return True

    result = True

    if module_name == "" or not checkModuleName(module_name):
        logger.info(
            "Config for module '%s' is for an invalid module name." % module_name
        )
        result = False
    elif "-" in module_name:
        logger.info(
            "Config for module '%s' is using a package name rather than a module name."
            % module_name
        )
        result = False

    return result


def _checkValues(logger, filename, effective_filename):
    """Check validness of values in the Nuitka package configuration YAML file.

    Mainly checks the module names and sections within the configuration.

    Args:
        logger: logger to use
        filename: path to the YAML file
        effective_filename: filename to use for errors
    """
    yaml = PackageConfigYaml(
        logger=logger,
        name=effective_filename,
        file_data=getFileContents(filename, mode="rb"),
        assume_yes_for_downloads=False,
        check_checksums=False,
        lazy=False,
        allow_override=_isUserPackageConfig(effective_filename or filename),
    )

    result = True
    for module_name, config in yaml.items():
        if not _checkYamlModuleName(logger, module_name):
            result = False

        for section, section_config in config.items():
            if not checkSectionValues(
                logger, effective_filename, module_name, section, section_config
            ):
                result = False

    if not result:
        return logger.sysexit(
            "Error, coded checks for '%s' are not clean." % effective_filename
        )


def checkYamllint(logger, document, effective_filename):
    """Run yamllint on the file.

    Args:
        logger: logger to use
        document: path to the YAML file
        effective_filename: filename to use for errors
    """
    yamllint = getYamllintPackage(
        logger=logger,
        assume_yes_for_downloads=True,
        reject_message="Checking YAML requires 'yamllint'.",
    )

    try:
        yamllint.cli.run(["--strict", document])
    except SystemExit as e:
        lint_result = e.code

        if lint_result != 0:
            return logger.sysexit(
                "Error, '%s' is not lint clean yaml." % effective_filename
            )
    else:
        return logger.sysexit(
            "Error, yamllint didn't raise expected SystemExit exception for '%s'."
            % effective_filename
        )


def checkOrUpdateChecksum(filename, update, logger):
    """Check or update module checksums.

    Args:
        filename: path to the YAML file
        update: bool - if the checksums should be updated in the file
        logger: logger to use
    """
    yaml_file_text = getFileContents(filename, encoding="utf8")

    yaml_data = parsePackageYaml(
        logger=logger,
        package_name=None,
        filename=filename,
        assume_yes_for_downloads=False,
        check_checksums=False,
        lazy=False,
    )

    lines = []

    for line in yaml_file_text.splitlines():
        if line.startswith("- module-name:"):
            parts = line.split(":", 2)
            try:
                module_name = parts[1]
                module_name = module_name.split("#", 2)[0]
                module_name = module_name.strip()
                module_name = module_name.strip("'\"")
            except IndexError:
                return logger.sysexit("Malformed line: %s" % line)

            yaml_module_data = yaml_data.data.get(module_name)
            try:
                checksum = getYamlDataHash(yaml_module_data)
            except BaseException as e:  # pylint: disable=broad-exception-caught
                return logger.sysexit(
                    "Problem hashing module %s data %s gives %s"
                    % (module_name, yaml_module_data, e)
                )

            line = "- module-name: '%s' # checksum: %s" % (module_name, checksum)

        lines.append(line)

    if update:
        new_text = "\n".join(lines) + "\n"
        if yaml_file_text != new_text:
            putTextFileContents(filename, lines, encoding="utf8")
            cleanupWindowsNewlines(filename, filename)


def checkYamlSchema(
    logger,
    filename,
    effective_filename,
    update,
    assume_yes_for_downloads,
):
    """Check the YAML schema and values, and update checksums.

    This is the main entry point for YAML checking of package configs.

    Args:
        logger: logger to use
        filename: current path to the YAML file
        effective_filename: name to use for reports (e.g. repo path)
        update: if checksums should be updated in the file
        assume_yes_for_downloads: if tools should be downloaded automatically
    """
    checkSchema(
        logger,
        filename,
        effective_filename=effective_filename,
        assume_yes_for_downloads=assume_yes_for_downloads,
    )
    _checkValues(logger, filename, effective_filename=effective_filename)
    checkOrUpdateChecksum(filename=filename, update=update, logger=logger)
    checkYamllint(logger, filename, effective_filename=effective_filename)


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
