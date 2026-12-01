#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Helpers for manipulating Windows PE binary headers."""

import ctypes
import os
import struct

from .Utils import decoratorRetries

if os.name == "nt":
    import ctypes.wintypes


def _setWindowsPECheckSum(filename, checksum):
    with open(filename, "r+b") as pe_file:
        dos_header = pe_file.read(64)
        assert len(dos_header) == 64 and dos_header[:2] == b"MZ", filename

        pe_offset = struct.unpack("<I", dos_header[60:64])[0]
        pe_file.seek(pe_offset)
        pe_header = pe_file.read(26)
        assert len(pe_header) == 26 and pe_header[:4] == b"PE\x00\x00", filename

        optional_header_size = struct.unpack("<H", pe_header[20:22])[0]
        optional_magic = struct.unpack("<H", pe_header[24:26])[0]
        assert optional_magic in (0x10B, 0x20B) and optional_header_size >= 68, (
            filename,
            optional_magic,
            optional_header_size,
        )

        # OptionalHeader.CheckSum sits at offset 64 in both PE32 and PE32+.
        pe_file.seek(pe_offset + 24 + 64)
        pe_file.write(struct.pack("<I", checksum))


def updateWindowsPECheckSum(filename, logger):
    """Recalculate and store the PE header checksum after resource edits."""
    assert os.path.exists(filename), filename

    # spell-checker: ignore imagehlp
    if type(filename) is str and str is bytes:
        MapFileAndCheckSum = ctypes.windll.imagehlp.MapFileAndCheckSumA
        MapFileAndCheckSum.argtypes = (
            ctypes.wintypes.LPCSTR,
            ctypes.POINTER(ctypes.wintypes.DWORD),
            ctypes.POINTER(ctypes.wintypes.DWORD),
        )
    else:
        MapFileAndCheckSum = ctypes.windll.imagehlp.MapFileAndCheckSumW
        MapFileAndCheckSum.argtypes = (
            ctypes.wintypes.LPCWSTR,
            ctypes.POINTER(ctypes.wintypes.DWORD),
            ctypes.POINTER(ctypes.wintypes.DWORD),
        )

    MapFileAndCheckSum.restype = ctypes.wintypes.DWORD

    @decoratorRetries(
        logger=logger,
        purpose="update PE checksum of file '%s'" % filename,
        consequence="the PE header checksum may remain stale",
    )
    def _updateWindowsPECheckSum():
        header_sum = ctypes.wintypes.DWORD(0)
        check_sum = ctypes.wintypes.DWORD(0)

        res = MapFileAndCheckSum(
            filename,
            ctypes.byref(header_sum),
            ctypes.byref(check_sum),
        )
        if res != 0:
            raise OSError("MapFileAndCheckSum failed with code %d" % res)

        if check_sum.value != header_sum.value:
            _setWindowsPECheckSum(filename, check_sum.value)

    _updateWindowsPECheckSum()


def clearWindowsPECheckSum(filename, logger):
    """Zero the PE header checksum after appending an overlay."""
    assert os.path.exists(filename), filename

    @decoratorRetries(
        logger=logger,
        purpose="clear PE checksum of file '%s'" % filename,
        consequence="the PE header checksum may remain stale",
    )
    def _clearWindowsPECheckSum():
        _setWindowsPECheckSum(filename, 0)

    _clearWindowsPECheckSum()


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
