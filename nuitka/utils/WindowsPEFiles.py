#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Helpers for manipulating Windows PE binary headers."""

import ctypes
import errno
import os
import struct

from .Utils import decoratorRetries

if os.name == "nt":
    import ctypes.wintypes
    import msvcrt  # pylint: disable=import-error

    # spell-checker: ignore imagehlp
    _imagehlp = ctypes.WinDLL("imagehlp", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
else:
    msvcrt = None
    _imagehlp = None
    _kernel32 = None

PAGE_READONLY = 0x02
FILE_MAP_READ = 0x04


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


def _getWindowsPECheckSum(filename):
    # MapFileAndCheckSumW converts names to the ANSI code page internally.
    CheckSumMappedFile = _imagehlp.CheckSumMappedFile
    CheckSumMappedFile.argtypes = (
        ctypes.c_void_p,
        ctypes.wintypes.DWORD,
        ctypes.POINTER(ctypes.wintypes.DWORD),
        ctypes.POINTER(ctypes.wintypes.DWORD),
    )
    CheckSumMappedFile.restype = ctypes.c_void_p

    CreateFileMapping = _kernel32.CreateFileMappingW
    CreateFileMapping.argtypes = (
        ctypes.wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.wintypes.DWORD,
        ctypes.wintypes.DWORD,
        ctypes.wintypes.DWORD,
        ctypes.wintypes.LPCWSTR,
    )
    CreateFileMapping.restype = ctypes.wintypes.HANDLE

    MapViewOfFile = _kernel32.MapViewOfFile
    MapViewOfFile.argtypes = (
        ctypes.wintypes.HANDLE,
        ctypes.wintypes.DWORD,
        ctypes.wintypes.DWORD,
        ctypes.wintypes.DWORD,
        ctypes.c_size_t,
    )
    MapViewOfFile.restype = ctypes.c_void_p

    UnmapViewOfFile = _kernel32.UnmapViewOfFile
    UnmapViewOfFile.argtypes = (ctypes.c_void_p,)
    UnmapViewOfFile.restype = ctypes.wintypes.BOOL

    CloseHandle = _kernel32.CloseHandle
    CloseHandle.argtypes = (ctypes.wintypes.HANDLE,)
    CloseHandle.restype = ctypes.wintypes.BOOL

    header_sum = ctypes.wintypes.DWORD(0)
    check_sum = ctypes.wintypes.DWORD(0)

    with open(filename, "rb") as pe_file:
        file_size = os.fstat(pe_file.fileno()).st_size
        if file_size == 0:
            raise OSError(errno.EINVAL, "PE checksum requires an executable image")
        if file_size > 0xFFFFFFFF:
            raise OSError(errno.EFBIG, "PE checksum file size exceeds DWORD range")

        mapping_handle = CreateFileMapping(
            msvcrt.get_osfhandle(pe_file.fileno()), None, PAGE_READONLY, 0, 0, None
        )
        if mapping_handle is None:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            view_address = MapViewOfFile(mapping_handle, FILE_MAP_READ, 0, 0, file_size)
            if view_address is None:
                raise ctypes.WinError(ctypes.get_last_error())

            try:
                ctypes.set_last_error(0)
                res = CheckSumMappedFile(
                    view_address,
                    file_size,
                    ctypes.byref(header_sum),
                    ctypes.byref(check_sum),
                )
                if res is None:
                    error_code = ctypes.get_last_error()
                    if error_code:
                        raise ctypes.WinError(error_code)

                    raise OSError(errno.EINVAL, "CheckSumMappedFile failed")
            finally:
                UnmapViewOfFile(view_address)
        finally:
            CloseHandle(mapping_handle)

    return header_sum.value, check_sum.value


def updateWindowsPECheckSum(filename, logger):
    """Recalculate and store the PE header checksum after resource edits."""
    assert os.path.exists(filename), filename

    @decoratorRetries(
        logger=logger,
        purpose="update PE checksum of file '%s'" % filename,
        consequence="the PE header checksum may remain stale",
        exception_type=(IOError, OSError),
    )
    def _updateWindowsPECheckSum():
        header_sum, check_sum = _getWindowsPECheckSum(filename)

        if check_sum != header_sum:
            _setWindowsPECheckSum(filename, check_sum)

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
