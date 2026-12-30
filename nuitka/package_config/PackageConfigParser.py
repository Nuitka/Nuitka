#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Reader for Nuitka package configuration files.

The package configuration uses only a small part of YAML, block mappings and
sequences with string values, so it is read here without PyYAML. Entries are
located by their '- module-name:' lines, and an entry is only parsed when its
module configuration is asked for.

The values produced are the same as with PyYAML's safe loader. Everything
outside of the supported part of YAML is an error with a line number rather
than a value that might differ.
"""

import codecs
import re
import sys

from nuitka.__past__ import unichr
from nuitka.containers.OrderedDicts import OrderedDict

from .PackageConfigSchemaGenerated import package_config_entry_shape


class PackageConfigError(Exception):
    """Problem with a package configuration file at a line number."""

    def __init__(self, line_number, reason):
        Exception.__init__(self, line_number, reason)

        self.line_number = line_number
        self.reason = reason


class PackageConfigEntry(object):
    """Text of one module entry, parsed only when needed."""

    __slots__ = ("module_name", "checksum", "line_number", "text")

    def __init__(self, module_name, checksum, line_number, text):
        self.module_name = module_name
        self.checksum = checksum
        self.line_number = line_number
        self.text = text

    def __repr__(self):
        return "<PackageConfigEntry %s line %d>" % (self.module_name, self.line_number)


if str is bytes:

    def _makeString(value):
        # PyYAML gives 'str' for ASCII only values and 'unicode' otherwise.
        try:
            return value.encode("ascii")
        except UnicodeEncodeError:
            return value

else:

    def _makeString(value):
        return value


if sys.maxunicode > 0xFFFF:
    _supported_char_ranges = ((0x10000, 0x10FFFF),)
else:
    # Narrow Python2 builds represent these as surrogate pairs.
    _supported_char_ranges = ((0xD800, 0xDFFF),)

# PyYAML rejects other control characters, and treats NEL, LS and PS as line
# breaks, which would change values of quoted strings.
_unsupported_char_re = re.compile(
    "[^%s]"
    % "".join(
        "%s-%s" % (unichr(low), unichr(high))
        for low, high in (
            (0x09, 0x0A),
            (0x20, 0x7E),
            (0xA0, 0x2027),
            (0x202A, 0xD7FF),
            (0xE000, 0xFFFD),
        )
        + _supported_char_ranges
    )
)

_entry_start = "- module-name:"
_entry_start_re = re.compile("^- module-name:", re.M)

_document_start_re = re.compile("^---(?: +#.*)? *$")

# Plain scalars that YAML 1.1 as implemented by PyYAML 3.13 up to 6.0 resolves
# to booleans, numbers, null, timestamps, merge or value keys, rather than to
# strings. The union of the versions is used, so an accepted plain scalar is a
# string for all of them.
_plain_non_string_re = re.compile(
    "^(?:%s)$"
    % "|".join(
        (
            "yes|Yes|YES|no|No|NO|true|True|TRUE|false|False|FALSE|on|On|ON|off|Off|OFF",
            r"[-+]?(?:[0-9][0-9_]*)\.[0-9_]*(?:[eE][-+][0-9]+)?",
            r"\.[0-9][0-9_]*(?:[eE][-+][0-9]+)?",
            r"[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+\.[0-9_]*",
            r"[-+]?\.(?:inf|Inf|INF)",
            r"\.(?:nan|NaN|NAN)",
            r"[-+]?0b[0-1_]+",
            r"[-+]?0[0-7_]+",
            r"[-+]?(?:0|[1-9][0-9_]*)",
            r"[-+]?0x[0-9a-fA-F_]+",
            r"[-+]?[1-9][0-9_]*(?::[0-5]?[0-9])+",
            "<<",
            "~|null|Null|NULL",
            "=",
            "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]",
            "".join(
                (
                    "[0-9][0-9][0-9][0-9]-[0-9][0-9]?-[0-9][0-9]?",
                    r"(?:[Tt]|[ \t]+)[0-9][0-9]?:[0-9][0-9]:[0-9][0-9](?:\.[0-9]*)?",
                    r"(?:[ \t]*(?:Z|[-+][0-9][0-9]?(?::[0-9][0-9])?))?",
                )
            ),
        )
    )
)

_double_quoted_special_re = re.compile(r'["\\]')

# The escapes of PyYAML 5.1 and higher, older ones lack the "/" escape.
_double_quoted_escapes = {
    "0": "\0",
    "a": "\x07",
    "b": "\x08",
    "t": "\x09",
    "\t": "\x09",
    "n": "\x0a",
    "v": "\x0b",
    "f": "\x0c",
    "r": "\x0d",
    "e": "\x1b",
    " ": "\x20",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": unichr(0x85),
    "_": unichr(0xA0),
    "L": unichr(0x2028),
    "P": unichr(0x2029),
}

_double_quoted_hex_escapes = {"x": 2, "u": 4, "U": 8}

_hex_digits = "0123456789abcdefABCDEF"

_multiple_line_quoted_reason = (
    "quoted strings must end on the same line, use a literal block ('|') instead"
)

_plain_start_errors = (
    ("[{", "flow style lists and mappings are not supported, use block style"),
    ("&*", "anchors and aliases are not supported"),
    ("!", "tags are not supported"),
    (">", "folded strings ('>') are not supported, use a literal block ('|')"),
    ("%@`,]}", "a value cannot start with this character, quote it"),
)

_shape_node_kinds = {
    "string": "scalar",
    "enum": "scalar",
    "list": "list",
    "mapping": "mapping",
    "object": "mapping",
}

_node_kind_descriptions = {
    "scalar": "a string",
    "list": "a list",
    "mapping": "a mapping",
}


def _decodePackageConfigData(file_data):
    if file_data.startswith(codecs.BOM_UTF16_LE):
        encoding = "utf-16-le"
    elif file_data.startswith(codecs.BOM_UTF16_BE):
        encoding = "utf-16-be"
    else:
        encoding = "utf8"

    try:
        text = file_data.decode(encoding)
    except UnicodeDecodeError as e:
        raise PackageConfigError(
            file_data[: e.start].count(b"\n") + 1,
            "the file is not valid '%s' encoded text" % encoding,
        )

    if text.startswith(unichr(0xFEFF)):
        text = text[1:]

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    match = _unsupported_char_re.search(text)

    if match is not None:
        raise PackageConfigError(
            text.count("\n", 0, match.start()) + 1,
            "unsupported character U+%04X" % ord(match.group()),
        )

    return text


def _checkHeader(text, end):
    seen_document_start = False

    for line_index, line in enumerate(text[:end].split("\n")):
        stripped = line.lstrip(" ")

        if not stripped or stripped.startswith("#"):
            continue

        if not seen_document_start and _document_start_re.match(line):
            seen_document_start = True
            continue

        raise PackageConfigError(
            line_index + 1,
            "expected comments, a '---' line, or an entry starting with '%s'"
            % _entry_start,
        )


def readPackageConfigEntries(file_data):
    """Locate the module entries of a package configuration file.

    Notes:
        Only the '- module-name:' line of each entry is parsed here, the rest
        of the entry is parsed by 'parsePackageConfigEntry' when needed.

    Returns:
        list of 'PackageConfigEntry' in file order
    """
    text = _decodePackageConfigData(file_data)

    starts = [match.start() for match in _entry_start_re.finditer(text)]

    _checkHeader(text, starts[0] if starts else len(text))

    result = []
    line_number = text.count("\n", 0, starts[0]) + 1 if starts else 1

    for count, start in enumerate(starts):
        if count + 1 < len(starts):
            end = starts[count + 1]
        else:
            end = len(text)

        entry_text = text[start:end]

        module_name, checksum = _parseModuleNameLine(
            line=entry_text.split("\n", 1)[0], line_number=line_number
        )

        result.append(
            PackageConfigEntry(
                module_name=module_name,
                checksum=checksum,
                line_number=line_number,
                text=entry_text,
            )
        )

        line_number += entry_text.count("\n")

    return result


def _parseModuleNameLine(line, line_number):
    parser = _EntryParser(lines=[line], first_line_number=line_number)

    rest = line[len(_entry_start) :]
    value = rest.lstrip(" ")

    if not value or value.startswith("#") or value == rest:
        parser.raiseError(
            0, "the module name must follow '%s' on the same line" % _entry_start
        )

    module_name, comment = parser.parseInlineString(
        index=0, column=len(line) - len(value), context="'module-name'"
    )

    checksum = None

    if comment is not None and comment.startswith("checksum:"):
        checksum = comment[len("checksum:") :].strip()

    return module_name, checksum


def parsePackageConfigEntry(entry):
    """Parse the text of a module entry.

    Returns:
        'OrderedDict' with the values of the entry, 'module-name' first, as
        PyYAML would have produced it.
    """
    lines = entry.text.split("\n")

    assert lines[0].startswith(_entry_start), entry

    # The entry is a mapping that starts after the list item indicator.
    lines[0] = "  " + lines[0][2:]

    parser = _EntryParser(lines=lines, first_line_number=entry.line_number)

    return parser.parseEntry()


def _getShapeKind(shape):
    return _shape_node_kinds[shape[0]]


def _selectShape(shape, node_kind):
    if shape[0] == "choice":
        for alternative in shape[1]:
            if _getShapeKind(alternative) == node_kind:
                return alternative

        return None

    if _getShapeKind(shape) == node_kind:
        return shape

    return None


def _describeShape(shape):
    if shape[0] == "choice":
        return " or ".join(
            _node_kind_descriptions[_getShapeKind(alternative)]
            for alternative in shape[1]
        )

    if shape[0] == "enum":
        return "one of %s" % ", ".join("'%s'" % value for value in shape[1])

    return _node_kind_descriptions[_getShapeKind(shape)]


def _getIndentation(line):
    return len(line) - len(line.lstrip(" "))


def _isIgnorableLine(line):
    stripped = line.lstrip(" ")

    return not stripped or stripped.startswith("#")


def _isIndicator(line, column, indicator):
    return line.startswith(indicator, column) and (
        len(line) == column + 1 or line[column + 1] == " "
    )


def _isSequenceItem(line, column):
    return _isIndicator(line, column, "-")


class _EntryParser(object):
    """Parser for the block YAML subset of a package configuration entry."""

    __slots__ = ("lines", "first_line_number", "index")

    def __init__(self, lines, first_line_number):
        self.lines = lines
        self.first_line_number = first_line_number
        self.index = 0

    def raiseError(self, index, reason):
        raise PackageConfigError(self.first_line_number + index, reason)

    def _hasLineBreak(self, index):
        return index < len(self.lines) - 1

    def _skipIgnorableLines(self):
        while self.index < len(self.lines) and _isIgnorableLine(self.lines[self.index]):
            self.index += 1

        if self.index == len(self.lines):
            return None

        return self.index

    def _getLineIndentation(self, index):
        line = self.lines[index]
        indentation = _getIndentation(line)

        if line[indentation] == "\t":
            self.raiseError(index, "tab characters cannot be used for indentation")

        return indentation

    def parseEntry(self):
        result = self._parseMapping(
            indentation=2, shape=package_config_entry_shape, context="the entry"
        )

        index = self._skipIgnorableLines()

        if index is not None:
            self.raiseError(
                index,
                "expected an entry starting with '%s', or a key of this entry"
                % _entry_start,
            )

        return result

    def _scanPlain(self, index, column):
        """Scan a plain scalar the way PyYAML does in block context.

        Returns:
            tuple of the value, and the column after its last character
        """
        line = self.lines[index]
        length = len(line)
        position = column
        chunks = []
        spaces = ""

        while position < length and line[position] != "#":
            start = position

            while position < length:
                char = line[position]

                if char in " \t":
                    break

                if char == ":" and (
                    position + 1 == length or line[position + 1] in " \t"
                ):
                    break

                position += 1

            if position == start:
                break

            chunks.append(spaces)
            chunks.append(line[start:position])
            end = position

            while position < length and line[position] == " ":
                position += 1

            spaces = line[end:position]

            if not spaces:
                break

        return "".join(chunks), column + len("".join(chunks))

    def _scanSingleQuoted(self, index, column):
        line = self.lines[index]
        position = column + 1
        chunks = []

        while True:
            end = line.find("'", position)

            if end == -1:
                self.raiseError(index, _multiple_line_quoted_reason)

            chunks.append(line[position:end])

            if line.startswith("'", end + 1):
                chunks.append("'")
                position = end + 2
            else:
                return "".join(chunks), end + 1

    def _scanDoubleQuoted(self, index, column):
        line = self.lines[index]
        position = column + 1
        chunks = []

        while True:
            match = _double_quoted_special_re.search(line, position)

            if match is None:
                self.raiseError(index, _multiple_line_quoted_reason)

            chunks.append(line[position : match.start()])
            position = match.start()

            if line[position] == '"':
                return "".join(chunks), position + 1

            if position + 1 == len(line):
                self.raiseError(index, _multiple_line_quoted_reason)

            escape = line[position + 1]

            if escape in _double_quoted_escapes:
                chunks.append(_double_quoted_escapes[escape])
                position += 2
            elif escape in _double_quoted_hex_escapes:
                length = _double_quoted_hex_escapes[escape]
                digits = line[position + 2 : position + 2 + length]

                if len(digits) != length or any(
                    digit not in _hex_digits for digit in digits
                ):
                    self.raiseError(
                        index,
                        "expected %d hexadecimal digits after '\\%s'"
                        % (length, escape),
                    )

                code_point = int(digits, 16)

                if code_point > 0x10FFFF or 0xD800 <= code_point <= 0xDFFF:
                    self.raiseError(
                        index,
                        "invalid Unicode code point in escape '\\%s%s'"
                        % (escape, digits),
                    )

                chunks.append(
                    codecs.decode(
                        ("\\%s%s" % (escape, digits)).encode("ascii"),
                        "unicode_escape",
                    )
                )
                position += 2 + length
            else:
                self.raiseError(index, "unknown escape '\\%s'" % escape)

    def _scanScalar(self, index, column, context):
        """Scan a quoted or plain scalar on one line.

        Returns:
            tuple of the value, the column after it, and if it was plain
        """
        line = self.lines[index]
        first = line[column]

        if first == "'":
            value, end = self._scanSingleQuoted(index, column)
            return value, end, False

        if first == '"':
            value, end = self._scanDoubleQuoted(index, column)
            return value, end, False

        for chars, reason in _plain_start_errors:
            if first in chars:
                self.raiseError(index, reason)

        if first in "-?:" and (column + 1 == len(line) or line[column + 1] in " \t"):
            self.raiseError(
                index, "unexpected '%s' indicator for %s" % (first, context)
            )

        if first in "|#\t":
            self.raiseError(index, "unexpected '%s' for %s" % (first, context))

        value, end = self._scanPlain(index, column)

        if _plain_non_string_re.match(value):
            if context == "key":
                description = "key '%s'" % value
            else:
                description = "value '%s' of %s" % (value, context)

            self.raiseError(
                index,
                "%s would not be a string in YAML, put it in quotes" % description,
            )

        return value, end, True

    def _scanMappingKey(self, index, column):
        """Scan a mapping key, if the line has one at that column.

        Returns:
            tuple of key and column after the ':', or None if not a key
        """
        line = self.lines[index]

        if line[column] in "'\"":
            key, end, _is_plain = self._scanScalar(index, column, context="key")
        else:
            key, end = self._scanPlain(index, column)

            if not key:
                return None

        position = end

        while position < len(line) and line[position] == " ":
            position += 1

        if line.startswith(":", position) and (
            position + 1 == len(line) or line[position + 1] == " "
        ):
            if line[column] not in "'\"":
                key, _end, _is_plain = self._scanScalar(index, column, context="key")

            return _makeString(key), position + 1

        return None

    def _parseCommentAfter(self, index, column):
        line = self.lines[index]
        rest = line[column:].lstrip(" ")

        if not rest:
            return None

        if rest.startswith("#"):
            return rest[1:].strip(" ")

        if rest.startswith(":") and (len(rest) == 1 or rest[1] == " "):
            self.raiseError(index, "mapping values are not allowed here")

        self.raiseError(index, "unexpected text '%s' after the value" % rest)

    def parseInlineString(self, index, column, context):
        """Parse a scalar value that is on this line only.

        Returns:
            tuple of value and the text of a comment after it or None
        """
        value, end, _is_plain = self._scanScalar(index, column, context=context)

        comment = self._parseCommentAfter(index, end)

        return _makeString(value), comment

    def _parseLiteralHeader(self, index, column):
        """Check the indicators after a literal block's '|'.

        Returns:
            tuple of the chomping indicator '-', '+' or None, and the
            indentation indicator 1 to 9 or None
        """
        line = self.lines[index]
        position = column + 1
        chomping = None
        increment = None

        while position < len(line) and line[position] in "+-0123456789":
            char = line[position]

            if char in "+-":
                if chomping is not None:
                    self.raiseError(index, "repeated chomping indicator")

                chomping = char
            else:
                if increment is not None or char == "0":
                    self.raiseError(
                        index, "expected one indentation indicator from 1 to 9"
                    )

                increment = int(char)

            position += 1

        if position < len(line) and line[position] != " ":
            self.raiseError(
                index, "expected a comment or the end of the line after '|'"
            )

        rest = line[position:].lstrip(" ")

        if rest and not rest.startswith("#"):
            self.raiseError(
                index, "expected a comment or the end of the line after '|'"
            )

        return chomping, increment

    def _scanLiteralIndentation(self, current, minimum_indentation):
        """Skip a literal block's first empty lines, PyYAML's 'scan_block_scalar_indentation'.

        Returns:
            tuple of the first line not skipped, the line breaks skipped, and
            the indentation of the block
        """
        breaks = []
        maximum_indentation = 0

        while current < len(self.lines):
            line = self.lines[current]
            stripped = line.lstrip(" ")

            if stripped:
                maximum_indentation = max(
                    maximum_indentation, len(line) - len(stripped)
                )
                break

            maximum_indentation = max(maximum_indentation, len(line))

            if not self._hasLineBreak(current):
                break

            breaks.append("\n")
            current += 1

        return current, breaks, max(minimum_indentation, maximum_indentation)

    def _scanLiteralBreaks(self, current, indentation):
        """Skip empty lines of a literal block, PyYAML's 'scan_block_scalar_breaks'.

        Returns:
            tuple of the first line not skipped and the line breaks skipped
        """
        breaks = []

        while (
            self._hasLineBreak(current)
            and not self.lines[current].strip(" ")
            and len(self.lines[current]) <= indentation
        ):
            breaks.append("\n")
            current += 1

        return current, breaks

    def _isLiteralContent(self, current, indentation):
        return (
            current < len(self.lines)
            and _getIndentation(self.lines[current]) >= indentation
            and (self._hasLineBreak(current) or len(self.lines[current]) > indentation)
        )

    def _parseLiteral(self, index, column, parent_indentation):
        """Parse a literal block scalar, PyYAML's 'scan_block_scalar' on lines."""
        chomping, increment = self._parseLiteralHeader(index, column)

        minimum_indentation = max(parent_indentation + 1, 1)

        if increment is None:
            current, breaks, indentation = self._scanLiteralIndentation(
                current=index + 1, minimum_indentation=minimum_indentation
            )
        else:
            indentation = minimum_indentation + increment - 1
            current, breaks = self._scanLiteralBreaks(
                current=index + 1, indentation=indentation
            )

        chunks = []
        line_break = ""

        while self._isLiteralContent(current, indentation):
            chunks.extend(breaks)
            chunks.append(self.lines[current][indentation:])
            line_break = "\n" if self._hasLineBreak(current) else ""

            current, breaks = self._scanLiteralBreaks(
                current=current + 1, indentation=indentation
            )

            if self._isLiteralContent(current, indentation):
                chunks.append(line_break)

        if chomping != "-":
            chunks.append(line_break)

        if chomping == "+":
            chunks.extend(breaks)

        self.index = current

        return _makeString("".join(chunks))

    def _parseScalarValue(self, index, column, parent_indentation, shape, context):
        line = self.lines[index]

        if line[column] == "|":
            node_kind = "scalar"
            value_shape = self._checkShape(index, shape, node_kind, context)
            value = self._parseLiteral(index, column, parent_indentation)
        else:
            if _isSequenceItem(line, column):
                self.raiseError(index, "a list cannot start on this line")

            value, _comment = self.parseInlineString(index, column, context=context)
            value_shape = self._checkShape(index, shape, "scalar", context)
            self.index = index + 1

        if value_shape[0] == "enum" and value not in value_shape[1]:
            self.raiseError(
                index,
                "%s must be %s, not '%s'"
                % (context, _describeShape(value_shape), value),
            )

        return value

    def _checkShape(self, index, shape, node_kind, context):
        result = _selectShape(shape, node_kind)

        if result is None:
            self.raiseError(
                index,
                "%s must be %s, not %s"
                % (
                    context,
                    _describeShape(shape),
                    _node_kind_descriptions[node_kind],
                ),
            )

        return result

    def _parseNode(self, index, column, parent_indentation, shape, context):
        """Parse a node that starts at this line and column."""
        line = self.lines[index]

        if _isSequenceItem(line, column):
            return self._parseSequence(
                indentation=column,
                shape=self._checkShape(index, shape, "list", context),
                context=context,
            )

        if (
            _isIndicator(line, column, "?")
            or self._scanMappingKey(index, column) is not None
        ):
            return self._parseMapping(
                indentation=column,
                shape=self._checkShape(index, shape, "mapping", context),
                context=context,
            )

        return self._parseScalarValue(
            index=index,
            column=column,
            parent_indentation=parent_indentation,
            shape=shape,
            context=context,
        )

    def _parseNodeOnNextLines(
        self, index, parent_indentation, shape, context, allow_indentless_sequence
    ):
        self.index = index + 1
        next_index = self._skipIgnorableLines()

        if next_index is not None:
            next_indentation = self._getLineIndentation(next_index)

            if next_indentation > parent_indentation or (
                allow_indentless_sequence
                and next_indentation == parent_indentation
                and _isSequenceItem(self.lines[next_index], next_indentation)
            ):
                return self._parseNode(
                    index=next_index,
                    column=next_indentation,
                    parent_indentation=parent_indentation,
                    shape=shape,
                    context=context,
                )

        self.raiseError(
            index, "missing value for %s, use '' for an empty string" % context
        )

    def _parseMappingKey(self, index, indentation, context):
        """Parse a key, implicit as 'key:' or explicit as '? key' and ': ' line.

        Returns:
            tuple of the key, the index of the line with its ':', and the
            column after the ':'
        """
        line = self.lines[index]

        if _isSequenceItem(line, indentation):
            self.raiseError(
                index,
                "expected a 'key: value' line of %s, not a list item" % context,
            )

        if not _isIndicator(line, indentation, "?"):
            key_and_column = self._scanMappingKey(index, indentation)

            if key_and_column is None:
                self.raiseError(index, "expected a 'key: value' line of %s" % context)

            return key_and_column[0], index, key_and_column[1]

        rest = line[indentation + 1 :].lstrip(" ")

        if not rest or rest.startswith("#"):
            self.raiseError(index, "the key must follow '?' on the same line")

        key = self._parseScalarValue(
            index=index,
            column=len(line) - len(rest),
            parent_indentation=indentation,
            shape=("string",),
            context="key",
        )

        value_index = self._skipIgnorableLines()

        if (
            value_index is None
            or self._getLineIndentation(value_index) != indentation
            or not _isIndicator(self.lines[value_index], indentation, ":")
        ):
            self.raiseError(
                index, "missing value for the key after '?', expected a ': ' line"
            )

        return key, value_index, indentation + 1

    def _parseMapping(self, indentation, shape, context):
        result = OrderedDict()

        while True:
            index = self._skipIgnorableLines()

            if index is None:
                break

            line_indentation = self._getLineIndentation(index)

            if line_indentation < indentation:
                break

            if line_indentation > indentation:
                self.raiseError(index, "unexpected indentation")

            key, value_index, column = self._parseMappingKey(
                index=index, indentation=indentation, context=context
            )

            if key in result:
                self.raiseError(index, "duplicate key '%s' in %s" % (key, context))

            if shape[0] == "object":
                if key not in shape[1]:
                    self.raiseError(
                        index,
                        "unknown key '%s' in %s, expected one of %s"
                        % (
                            key,
                            context,
                            ", ".join("'%s'" % name for name in shape[1]),
                        ),
                    )

                value_shape = shape[1][key]
            else:
                value_shape = shape[1]

            value_context = "'%s'" % key

            value_line = self.lines[value_index]
            rest = value_line[column:].lstrip(" ")

            if not rest or rest.startswith("#"):
                result[key] = self._parseNodeOnNextLines(
                    index=value_index,
                    parent_indentation=indentation,
                    shape=value_shape,
                    context=value_context,
                    allow_indentless_sequence=True,
                )
            else:
                result[key] = self._parseScalarValue(
                    index=value_index,
                    column=len(value_line) - len(rest),
                    parent_indentation=indentation,
                    shape=value_shape,
                    context=value_context,
                )

        return result

    def _parseSequence(self, indentation, shape, context):
        result = []
        item_context = "item of %s" % context

        while True:
            index = self._skipIgnorableLines()

            if index is None:
                break

            line_indentation = self._getLineIndentation(index)

            if line_indentation < indentation:
                break

            if line_indentation > indentation:
                self.raiseError(index, "unexpected indentation")

            line = self.lines[index]

            if not _isSequenceItem(line, indentation):
                break

            rest = line[indentation + 1 :].lstrip(" ")

            if not rest or rest.startswith("#"):
                result.append(
                    self._parseNodeOnNextLines(
                        index=index,
                        parent_indentation=indentation,
                        shape=shape[1],
                        context=item_context,
                        allow_indentless_sequence=False,
                    )
                )
            else:
                column = len(line) - len(rest)

                # The item content reads as if the indicator was a space.
                self.lines[index] = " " * column + rest

                result.append(
                    self._parseNode(
                        index=index,
                        column=column,
                        parent_indentation=indentation,
                        shape=shape[1],
                        context=item_context,
                    )
                )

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
