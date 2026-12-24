#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""User plugin running parser checks while the test program compiles."""

import glob
import os

from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.package_config.PackageConfigParser import (
    PackageConfigError,
    parsePackageConfigEntry,
    readPackageConfigEntries,
)
from nuitka.plugins.PluginBase import NuitkaPluginBase
from nuitka.Tracing import general
from nuitka.utils import Yaml as yaml_module
from nuitka.utils.FileOperations import getFileContents
from nuitka.utils.Yaml import (
    PackageConfigYaml,
    getYamlDataHash,
    parsePackageConfigItems,
)


def _parseEntry(text):
    entries = readPackageConfigEntries(text.encode("utf8"))

    assert len(entries) == 1, entries

    return parsePackageConfigEntry(entries[0])


def _assertPackageConfigError(text, line_number, reason):
    try:
        entries = readPackageConfigEntries(text.encode("utf8"))

        for entry in entries:
            parsePackageConfigEntry(entry)
    except PackageConfigError as e:
        assert e.line_number == line_number, (e.line_number, e.reason)
        assert reason in e.reason, (reason, e.reason)
    else:
        raise AssertionError("Expected package configuration error for %r." % text)


def _assertSameYamlData(actual, expected, path):
    assert type(actual) is type(expected), "%s: expected type %s, got %s" % (
        path,
        type(expected).__name__,
        type(actual).__name__,
    )

    if type(expected) is OrderedDict:
        # The key order is significant, including for configuration checksums.
        # Also distinguish differently typed keys that compare equal (True and 1).
        actual_keys = [(type(key), key) for key in actual]
        expected_keys = [(type(key), key) for key in expected]

        assert actual_keys == expected_keys, "%s: expected mapping keys %r, got %r" % (
            path,
            expected_keys,
            actual_keys,
        )

        for key, expected_value in expected.items():
            _assertSameYamlData(actual[key], expected_value, "%s[%r]" % (path, key))

    elif type(expected) in (list, tuple):
        assert len(actual) == len(
            expected
        ), "%s: expected %d sequence items, got %d" % (path, len(expected), len(actual))

        for index, (value, expected_value) in enumerate(zip(actual, expected)):
            _assertSameYamlData(value, expected_value, "%s[%d]" % (path, index))

    else:
        assert actual == expected, "%s: expected %r, got %r" % (path, expected, actual)


def _runPyYamlParityChecks():
    try:
        import yaml
    except ImportError:
        general.info(
            "Skipping package configuration parity check: PyYAML is not installed."
        )
        return

    # Use the old Nuitka loader, including ordered mappings, but never download
    # PyYAML just to run this test.
    loader = yaml_module._getYamlLoader(yaml)  # pylint: disable=protected-access

    test_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.normpath(os.path.join(test_dir, "..", "..", ".."))

    filenames = glob.glob(
        os.path.join(
            root, "nuitka", "plugins", "standard", "*.nuitka-package.config.yml"
        )
    )
    assert filenames, "Standard package configuration files not found."

    for pattern in (
        "nuitka/plugins/commercial/*.nuitka-package.config.yml",
        "misc/*.nuitka-package.config.yml",
        "tests/plugins/*/*.nuitka-package.config.yml",
        "tests/programs/*/*.nuitka-package.config.yml",
    ):
        filenames.extend(glob.glob(os.path.join(root, pattern)))

    # This fixture is deliberately not auto-formatted and has a different suffix.
    filenames.append(os.path.join(test_dir, "test_case_reader_forms.yml"))

    for filename in sorted(filenames):
        file_data = getFileContents(filename, mode="rb")
        actual = parsePackageConfigItems(
            logger=general, name=filename, file_data=file_data
        )
        expected = yaml.load(file_data, Loader=loader)

        _assertSameYamlData(actual, expected, filename)


def _runParserChecks():
    result = _parseEntry("- module-name: 'm'\n  anti-bloat:\n    - description: ._\n")

    assert result["anti-bloat"][0]["description"] == "._", result

    for escape in (r"\U00110000", r"\UFFFFFFFF", r"\uD800", r"\uDFFF"):
        _assertPackageConfigError(
            "- module-name: 'm'\n  anti-bloat:\n    - description: \"%s\"\n" % escape,
            3,
            "invalid Unicode code point",
        )

    result = _parseEntry(
        "- module-name: 'm'\n  anti-bloat:\n"
        '    - description: "\\x41\\u00e4\\U0001f600"\n'
    )

    assert (
        result["anti-bloat"][0]["description"].encode("utf8")
        == b"A\xc3\xa4\xf0\x9f\x98\x80"
    ), result

    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: |#comment\n"
        "        text\n",
        3,
        "expected a comment or the end of the line after '|'",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat: [value]\n", 2, "flow style"
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat: &value text\n", 2, "anchors"
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat: !tag text\n", 2, "tags"
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: >\n        text\n",
        3,
        "folded strings",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: \"first\n"
        '      second"\n',
        3,
        "same line",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: yes\n",
        3,
        "would not be a string",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: 12\n",
        3,
        "would not be a string",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: ~\n",
        3,
        "would not be a string",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: 2020-01-02\n",
        3,
        "would not be a string",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description: a\n"
        "      description: b\n",
        4,
        "duplicate key",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n\tanti-bloat: 'x'\n", 2, "tab characters"
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - description:\n",
        3,
        "missing value",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  unknown-key: 'x'\n", 2, "unknown key"
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat: 'x'\n", 2, "must be a list"
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  anti-bloat:\n    - annotations: 'maybe'\n",
        3,
        "must be one of",
    )
    _assertPackageConfigError(
        "- module-name: 'm'\n  include-config: 'included/anti-bloat'\n",
        2,
        "must be a list",
    )

    lazy_config = PackageConfigYaml(
        logger=general,
        name="lazy-test",
        file_data=(
            b"- module-name: 'bad'\n  anti-bloat: 'not a list'\n"
            b"- module-name: 'good'\n  anti-bloat:\n"
            b"    - description: 'lazy'\n"
        ),
        assume_yes_for_downloads=False,
        check_checksums=False,
        lazy=True,
    )

    assert type(lazy_config.data["bad"]).__name__ == "_UnparsedModuleConfig"
    assert type(lazy_config.data["good"]).__name__ == "_UnparsedModuleConfig"

    good_config = lazy_config.getModuleConfig("good")

    assert good_config["anti-bloat"][0]["description"] == "lazy", good_config
    assert not hasattr(lazy_config.data["good"], "parse")

    include_config = PackageConfigYaml(
        logger=general,
        name="include-test",
        file_data=(
            b"- module-name: 'included'\n  anti-bloat:\n"
            b"    - description: 'included value'\n"
            b"- module-name: 'including'\n  include-config:\n"
            b"    - 'included/anti-bloat'\n"
        ),
        assume_yes_for_downloads=False,
        check_checksums=False,
        lazy=True,
    )

    result = include_config.get("including", "anti-bloat")

    assert result[0]["description"] == "included value", result

    good_item = _parseEntry(
        "- module-name: 'good'\n  anti-bloat:\n    - description: 'good config'\n"
    )
    good_config = good_item.copy()
    del good_config["module-name"]
    good_checksum = getYamlDataHash(good_config)

    validation_calls = []
    original_validate_schema = yaml_module.validateSchema

    class RecordingLogger(object):
        def info(self, message):
            pass

        def sysexit(self, message, **kwargs):
            raise AssertionError(message)

    def record_schema_validation(**kwargs):
        validation_calls.append(kwargs["data"])

    yaml_module.validateSchema = record_schema_validation
    try:
        checksum_config = PackageConfigYaml(
            logger=RecordingLogger(),
            name="checksum-test",
            file_data=(
                "- module-name: 'bad' # checksum: 00000000\n"
                "  anti-bloat:\n    - description: 'bad config'\n"
                "- module-name: 'good' # checksum: %s\n"
                "  anti-bloat:\n    - description: 'good config'\n" % good_checksum
            ).encode("utf8"),
            assume_yes_for_downloads=False,
            check_checksums=True,
            lazy=True,
        )

        assert validation_calls == []
        checksum_config.getModuleConfig("good")
        assert validation_calls == []
        checksum_config.getModuleConfig("bad")
        assert len(validation_calls) == 1, validation_calls
        assert validation_calls[0][0]["module-name"] == "bad", validation_calls
    finally:
        yaml_module.validateSchema = original_validate_schema


class NuitkaPluginForTesting(NuitkaPluginBase):
    plugin_name = "package-config-reader-test"

    def __init__(self):
        _runParserChecks()
        _runPyYamlParityChecks()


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
