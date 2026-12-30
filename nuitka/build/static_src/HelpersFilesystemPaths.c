//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// Tools for working with file, and paths cross platform
// for use in both onefile bootstrap and python compiled
// program.

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#include "nuitka/prelude.h"
#endif

#ifdef __OpenBSD__
#include <sys/param.h>
#endif

#ifdef __FreeBSD__
#include <sys/sysctl.h>
#endif

#if !defined(_WIN32)
#if !defined(__wasi__)
#include <dlfcn.h>
#endif
#include <errno.h>
#include <fcntl.h>
#include <libgen.h>
#if !defined(__wasi__)
#include <pwd.h>
#endif
#include <stdlib.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>
#endif

#if defined(__APPLE__)
#include <mach-o/dyld.h>
#endif

// We are using in onefile bootstrap as well, so copy it.
#ifndef Py_MIN
#define Py_MIN(x, y) (((x) > (y)) ? (y) : (x))
#endif

#include "nuitka/environment_variables_system.h"
#include "nuitka/filesystem_paths.h"
#include "nuitka/safe_string_ops.h"

#if _NUITKA_DLL_MODE || _NUITKA_MODULE_MODE
static filename_char_t const *_pseudo_dll_filename = NULL;

static filename_char_t const *getDllFilename(void);

void setDllFilename(filename_char_t const *filename) { _pseudo_dll_filename = filename; }

#endif

void normalizePath(filename_char_t *filename) {
    filename_char_t *w = filename;

    while (*w != 0) {
        if (*w == FILENAME_SEP_CHAR) {
            while (*(w + 1) == FILENAME_SEP_CHAR) {
                filename_char_t *f = w;

                for (;;) {
                    *f = *(f + 1);

                    if (*f == 0) {
                        break;
                    }

                    f++;
                }
            }
        }

        w++;
    }

    // TODO: Need to also remove "./" and resolve "/../" sequences for best
    // results.
}

#if defined(_WIN32)
void makeAbsolutePath(filename_char_t *path, size_t buffer_size) {
    filename_char_t temp[MAXPATHLEN];

    DWORD res = GetFullPathNameW(path, (DWORD)buffer_size, temp, NULL);

    if (res == 0 || res >= buffer_size) {
        abort();
    }

    copyStringSafeFilename(path, temp, buffer_size);
}

// Replacement for RemoveFileSpecW, slightly smaller, avoids a link library.
static wchar_t *stripFilenameW(wchar_t *path) {
    wchar_t *last_slash = NULL;

    while (*path != 0) {
        if (*path == L'\\') {
            last_slash = path;
        }

        path++;
    }

    if (last_slash != NULL) {
        *last_slash = 0;
    }

    return last_slash;
}

filename_char_t *stripBaseFilename(filename_char_t const *filename) {
    static wchar_t result[MAXPATHLEN + 1];

    copyStringSafeW(result, filename, sizeof(result) / sizeof(wchar_t));
    stripFilenameW(result);

    return result;
}
#else
filename_char_t *stripBaseFilename(filename_char_t const *filename) {
    static char result[MAXPATHLEN + 1];
    copyStringSafe(result, filename, sizeof(result));

    return dirname(result);
}
#endif

#if defined(_WIN32)
static void makeShortFilename(wchar_t *filename, size_t buffer_size) {
#ifndef _NUITKA_EXPERIMENTAL_AVOID_SHORT_PATH
    wchar_t short_filename[MAXPATHLEN + 1];

    DWORD res = GetShortPathNameW(filename, short_filename, (DWORD)(sizeof(short_filename) / sizeof(wchar_t)));
    if (res == 0) {
        return;
    }

    if (unlikely(res >= sizeof(short_filename) / sizeof(wchar_t))) {
        abort();
    }

    copyStringSafeW(filename, short_filename, buffer_size);
#else
    NUITKA_UNREFERENCED_PARAMETER(filename);
    NUITKA_UNREFERENCED_PARAMETER(buffer_size);
#endif
}

static void makeShortDirFilename(wchar_t *filename, size_t buffer_size) {
    wchar_t *changed = stripFilenameW(filename);
    if (changed != NULL) {
        changed = wcsdup(changed + 1);
    }

    // Shorten only the directory name.
    makeShortFilename(filename, buffer_size);

    if (changed != NULL) {
        appendWCharSafeW(filename, FILENAME_SEP_CHAR, buffer_size);
        appendWStringSafeW(filename, changed, buffer_size);

        free(changed);
    }
}

#endif

#if !defined(_WIN32)
filename_char_t *_getBinaryPath2(void) {
    static filename_char_t binary_filename[MAXPATHLEN] = {0};
    const size_t buffer_size = sizeof(binary_filename);

    if (binary_filename[0] != 0) {
        return binary_filename;
    }

#if defined(__APPLE__)
    uint32_t bufsize = buffer_size;
    int res = _NSGetExecutablePath(binary_filename, &bufsize);

    if (unlikely(res != 0)) {
        abort();
    }
#elif defined(__OpenBSD__) && OpenBSD >= 202610
    if (unlikely(getexecpath(binary_filename, buffer_size) != 0)) {
        abort();
    }
#elif defined(__OpenBSD__) || defined(_AIX) || defined(_NUITKA_EXPERIMENTAL_FORCE_UNIX_BINARY_NAME)
#if _NUITKA_DLL_MODE || _NUITKA_MODULE_MODE
    const char *comm = "invalid";
    NUITKA_CANNOT_GET_HERE("Cannot query program name on this OS. Please help adding that.");
#else
    const char *comm = getOriginalArgv0();
#endif

    bool success = false;

    if (*comm == '/') {
        copyStringSafe(binary_filename, comm, buffer_size);
        success = true;
    } else {
        if (getcwd(binary_filename, buffer_size) == NULL) {
            abort();
        }
        // Add a separator either way, later removed.
        appendCharSafe(binary_filename, '/', buffer_size);
        appendStringSafe(binary_filename, comm, buffer_size);

        if (isExecutableFile(binary_filename)) {
            success = true;
        } else {
            char const *raw_path_value = getenv("PATH");
            char *path_environment_value = raw_path_value != NULL ? strdup(raw_path_value) : NULL;

            if (path_environment_value != NULL) {
                char *sp;
                char *path = strtok_r(path_environment_value, ":", &sp);

                while (path != NULL) {
                    if (*path != '/') {
                        if (getcwd(binary_filename, buffer_size) == NULL) {
                            abort();
                        }

                        appendCharSafe(binary_filename, '/', buffer_size);
                    } else {
                        binary_filename[0] = 0;
                    }
                    appendStringSafe(binary_filename, path, buffer_size);
                    appendCharSafe(binary_filename, '/', buffer_size);
                    appendStringSafe(binary_filename, comm, buffer_size);

                    if (isExecutableFile(binary_filename)) {
                        success = true;
                        break;
                    }

                    path = strtok_r(NULL, ":", &sp);
                }

                free(path_environment_value);
            }
        }
    }

    if (success == true) {
        // TODO: Once it's fully capable, we ought to use this for all methods
        // for consistency.
        normalizePath(binary_filename);
    } else {
        fprintf(stderr, "Error, cannot resolve binary path %s from PATH or current directory.\n", comm);
        abort();
    }
#elif defined(__FreeBSD__)
    // Not all of FreeBSD has /proc file system, so use the appropriate
    // "sysctl" instead.
    int mib[4];
    mib[0] = CTL_KERN;
    mib[1] = KERN_PROC;
    mib[2] = KERN_PROC_PATHNAME;
    mib[3] = -1;
    size_t cb = buffer_size;
    int res = sysctl(mib, 4, binary_filename, &cb, NULL, 0);

    if (unlikely(res != 0)) {
        abort();
    }
#elif defined(__wasi__)
    const char *wasi_filename = "program.wasm";
    copyStringSafe(binary_filename, wasi_filename, buffer_size);
#else
    // "readlink" does not NUL-terminate its output, so zero-fill first.
    memset(binary_filename, 0, buffer_size);
    ssize_t res = readlink("/proc/self/exe", binary_filename, buffer_size - 1);

    if (unlikely(res == -1)) {
        abort();
    }
#endif
    return binary_filename;
}
#endif

filename_char_t const *getBinaryPath(void) {
#if defined(_WIN32)
    static filename_char_t binary_filename[MAXPATHLEN] = {0};

    if (binary_filename[0] != 0) {
        return binary_filename;
    }

    DWORD res = GetModuleFileNameW(NULL, binary_filename, sizeof(binary_filename) / sizeof(wchar_t));
    if (unlikely(res == 0)) {
        abort();
    }

    return binary_filename;
#else
    return _getBinaryPath2();
#endif
}

bool readFileChunk(FILE_HANDLE file_handle, void *buffer, size_t size) {
#if defined(_WIN32)
    DWORD read_size;
    BOOL bool_res = ReadFile(file_handle, buffer, (DWORD)size, &read_size, NULL);

    return bool_res && (read_size == size);
#else
    size_t read_size = fread(buffer, 1, size, file_handle);

    return read_size == size;
#endif
}

bool writeFileChunk(FILE_HANDLE target_file, void const *chunk, size_t chunk_size) {
#if defined(_WIN32)
    DWORD write_size = 0;
    return WriteFile(target_file, chunk, (DWORD)chunk_size, &write_size, NULL);
#else
    size_t written = fwrite(chunk, 1, chunk_size, target_file);
    return written == chunk_size;
#endif
}

FILE_HANDLE createFileForWriting(filename_char_t const *filename) {
#if defined(_WIN32)
    FILE_HANDLE result = CreateFileW(filename, GENERIC_WRITE, FILE_SHARE_WRITE, NULL, CREATE_ALWAYS, 0, NULL);
#else
    FILE *result = fopen(filename, "wb");
#endif

    return result;
}

FILE_HANDLE openFileForReading(filename_char_t const *filename) {
#if defined(_WIN32)
    FILE_HANDLE result = CreateFileW(filename, GENERIC_READ, 0, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
#else
    FILE *result = fopen(filename, "rb");
#endif

    return result;
}

bool closeFile(FILE_HANDLE target_file) {
#if defined(_WIN32)
    CloseHandle(target_file);
    return true;
#else
    int r = fclose(target_file);

    return r == 0;
#endif
}

int64_t getFileSize(FILE_HANDLE file_handle) {
#if defined(_WIN32)
    LARGE_INTEGER file_size;

    if (unlikely(GetFileSizeEx(file_handle, &file_size) == 0)) {
        return -1;
    }

    return (int64_t)file_size.QuadPart;
#else
    int res = fseek(file_handle, 0, SEEK_END);

    if (unlikely(res != 0)) {
        return -1;
    }

    long file_size = ftell(file_handle);

    res = fseek(file_handle, 0, SEEK_SET);

    if (unlikely(res != 0)) {
        return -1;
    }

    return (int64_t)file_size;
#endif
}

#if defined(__MSYS__) || defined(__CYGWIN__) || defined(__HAIKU__) || defined(__OpenBSD__) || defined(__FreeBSD__) ||  \
    defined(_AIX) || defined(__wasi__)
#define NUITKA_SENDFILE_FALLBACK
#endif

#if !defined(_WIN32)
#if defined(__APPLE__)
#include <copyfile.h>
#else
#if defined(NUITKA_SENDFILE_FALLBACK)
static ssize_t sendfileFallback(int output_file, int input_file, off_t *bytesCopied, size_t count) {
    char buffer[32768];

    *bytesCopied = 0;

    while (count > 0) {
        ssize_t read_bytes = read(input_file, buffer, Py_MIN(sizeof(buffer), count));

        if (unlikely(read_bytes < 0)) {
            if (errno == EINTR) {
                continue;
            }

            return -1;
        }

        if (unlikely(read_bytes == 0)) {
            return -1;
        }

        count -= read_bytes;

        ssize_t written_total = 0;

        while (written_total < read_bytes) {
            ssize_t written_bytes = write(output_file, buffer + written_total, read_bytes - written_total);

            if (unlikely(written_bytes < 0)) {
                if (errno == EINTR) {
                    continue;
                }

                return -1;
            }

            if (unlikely(written_bytes == 0)) {
                return -1;
            }

            written_total += written_bytes;
        }

        *bytesCopied += written_total;
    }

    return *bytesCopied;
}
#else
#include <sys/sendfile.h>
#endif
#endif
#endif

#if !defined(_WIN32)
bool isExecutableFile(filename_char_t const *filename) {
    int mode = getFileMode(filename);

    if (mode == -1) {
        return false;
    }
    return mode & S_IXUSR;
}
#endif

bool isExistingDirectory(filename_char_t const *filename) {
#if !defined(_WIN32)
    int mode = getFileMode(filename);

    if (mode == -1) {
        return false;
    }

    return S_ISDIR(mode);
#else
    DWORD attributes = GetFileAttributesW(filename);

    return attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
#endif
}

int getFileMode(filename_char_t const *filename) {
#if !defined(_WIN32)
    struct stat fileinfo = {0};
    if (stat(filename, &fileinfo) == -1) {
        return -1;
    }

    return fileinfo.st_mode;
#else
    // There is no mode on Windows, but callers need to know if the file exists.
    if (GetFileAttributesW(filename) == INVALID_FILE_ATTRIBUTES) {
        return -1;
    }

    return 0;
#endif
}

bool copyFile(filename_char_t const *source, filename_char_t const *dest, int mode) {
#if !defined(_WIN32)
    int input_file = open(source, O_RDONLY);

    if (input_file == -1) {
        return false;
    }

    int output_file = creat(dest, mode);

    if (output_file == -1) {
        close(input_file);
        return false;
    }

#if defined(__APPLE__)
    // Use fcopyfile works on macOS
    bool result = fcopyfile(input_file, output_file, 0, COPYFILE_ALL) == 0;
#else
    struct stat fileinfo = {0};
    fstat(input_file, &fileinfo);

    off_t bytesCopied = 0;
#if defined(NUITKA_SENDFILE_FALLBACK)
    bool result = sendfileFallback(output_file, input_file, &bytesCopied, fileinfo.st_size) != -1;
#else
    // sendfile will work with on Linux 2.6.33+
    bool result = sendfile(output_file, input_file, &bytesCopied, fileinfo.st_size) != -1;
#endif
#endif

    close(input_file);
    close(output_file);

    return result;
#else
    // No mode to copy on Windows.
    NUITKA_UNREFERENCED_PARAMETER(mode);

    return CopyFileW(source, dest, 0) != 0;
#endif
}

bool deleteFile(filename_char_t const *filename) {
#if defined(_WIN32)
    return DeleteFileW(filename) != 0;
#else
    return unlink(filename) == 0;
#endif
}

bool renameFile(filename_char_t const *source, filename_char_t const *dest) {
// spell-checker: ignore _wrename
#if defined(_WIN32)
    return _wrename(source, dest) == 0;
#else
    return rename(source, dest) == 0;
#endif
}

#include "nuitka/checksum_tools.h"

extern error_code_t getLastErrorCode(void) {
#if defined(_WIN32)
    return GetLastError();
#else
    return errno;
#endif
}

#if defined(_WIN32)
struct MapFileToMemoryInfo {
    bool error;
    DWORD error_code;
    char const *erroring_function;
    unsigned char const *data;
    HANDLE file_handle;
    int64_t file_size;
    HANDLE handle_mapping;
};

static struct MapFileToMemoryInfo mapFileToMemory(filename_char_t const *filename) {
    struct MapFileToMemoryInfo result;

    result.file_handle = CreateFileW(filename, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                     NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);

    if (result.file_handle == INVALID_HANDLE_VALUE) {
        result.error = true;
        result.error_code = GetLastError();
        result.erroring_function = "CreateFileW";

        return result;
    }

    result.file_size = getFileSize(result.file_handle);

    if (result.file_size == -1) {
        result.error = true;
        result.error_code = GetLastError();
        result.erroring_function = "GetFileSizeEx";

        CloseHandle(result.file_handle);

        return result;
    }

    if (result.file_size == 0) {
        // CreateFileMappingW fails for empty files with ERROR_FILE_INVALID.
        result.data = NULL;
        result.handle_mapping = NULL;
        result.error = false;
        result.error_code = 0;

        return result;
    }

    result.handle_mapping = CreateFileMappingW(result.file_handle, NULL, PAGE_READONLY, 0, 0, NULL);

    if (result.handle_mapping == NULL) {
        result.error = true;
        result.error_code = GetLastError();
        result.erroring_function = "CreateFileMappingW";

        CloseHandle(result.file_handle);

        return result;
    }

    result.data = (unsigned char const *)MapViewOfFile(result.handle_mapping, FILE_MAP_READ, 0, 0, 0);

    if (unlikely(result.data == NULL)) {
        result.error = true;
        result.error_code = GetLastError();
        result.erroring_function = "MapViewOfFile";

        CloseHandle(result.handle_mapping);
        CloseHandle(result.file_handle);

        return result;
    }

    result.error = false;
    result.error_code = 0;

    return result;
}

static void unmapFileFromMemory(struct MapFileToMemoryInfo *mapped_file) {
    assert(!mapped_file->error);

    if (mapped_file->file_size != 0) {
        UnmapViewOfFile(mapped_file->data);
        CloseHandle(mapped_file->handle_mapping);
    }

    CloseHandle(mapped_file->file_handle);
}
#else

struct MapFileToMemoryInfo {
    bool error;
    int error_code;
    char const *erroring_function;
    unsigned char const *data;
    int file_handle;
    int64_t file_size;
};

static struct MapFileToMemoryInfo mapFileToMemory(filename_char_t const *filename) {
    struct MapFileToMemoryInfo result;

    result.file_handle = open(filename, O_RDONLY);

    if (unlikely(result.file_handle == -1)) {
        result.error = true;
        result.error_code = errno;
        result.erroring_function = "open";
        result.file_size = -1;
        return result;
    }

    result.file_size = lseek(result.file_handle, 0, SEEK_END);
    if (unlikely(result.file_size == -1)) {
        result.error = true;
        result.error_code = errno;
        result.erroring_function = "lseek";

        close(result.file_handle);

        return result;
    }
    off_t res = lseek(result.file_handle, 0, SEEK_SET);

    if (unlikely(res == -1)) {
        result.error = true;
        result.error_code = errno;
        result.erroring_function = "lseek";

        close(result.file_handle);

        return result;
    }

    if (result.file_size == 0) {
        // mmap fails for empty files with EINVAL.
        result.data = NULL;
        result.error = false;

        return result;
    }

    result.data = (unsigned char const *)mmap(NULL, result.file_size, PROT_READ, MAP_PRIVATE, result.file_handle, 0);

    if (unlikely(result.data == MAP_FAILED)) {
        result.error = true;
        result.error_code = errno;
        result.erroring_function = "mmap";

        close(result.file_handle);

        return result;
    }

    result.error = false;
    return result;
}

static void unmapFileFromMemory(struct MapFileToMemoryInfo *mapped_file) {
    assert(!mapped_file->error);

    if (mapped_file->file_size != 0) {
        munmap((void *)mapped_file->data, mapped_file->file_size);
    }

    close(mapped_file->file_handle);
}
#endif

uint32_t getFileCRC32(filename_char_t const *filename) {
    struct MapFileToMemoryInfo mapped_file = mapFileToMemory(filename);

    if (mapped_file.error) {
        return 0;
    }
    uint32_t result = calcCRC32With64BitSize(mapped_file.data, (uint64_t)mapped_file.file_size);

    // Lets reserve "0" value for error indication.
    if (result == 0) {
        result = 1;
    }

    unmapFileFromMemory(&mapped_file);

    return result;
}

#ifdef _WIN32

static DWORD Nuitka_GetFinalPathNameByHandleW(HANDLE hFile, LPWSTR FilePath, DWORD cchFilePath, DWORD dwFlags) {
    typedef DWORD(WINAPI * pfnGetFinalPathNameByHandleW)(HANDLE hFile, LPWSTR FilePath, DWORD cchFilePath,
                                                         DWORD dwFlags);

    // Avoid a cast between incompatible function types, which newer compilers
    // warn about.
    union {
        FARPROC as_proc;
        pfnGetFinalPathNameByHandleW as_function;
    } function;

    function.as_proc = GetProcAddress(GetModuleHandleA("Kernel32.dll"), "GetFinalPathNameByHandleW");

    if (function.as_function != NULL) {
        return function.as_function(hFile, FilePath, cchFilePath, dwFlags);
    } else {
        // There are no symlinks before Windows Vista.
        return 0;
    }
}

static void resolveFileSymbolicLink(wchar_t *resolved_filename, wchar_t const *filename, DWORD resolved_filename_size,
                                    bool resolve_symlinks) {
    if (resolve_symlinks) {
        // Open the file in the most non-exclusive way possible
        HANDLE file_handle = CreateFileW(filename, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);

        // In case, the Windows API for symlinks does not yet exist, just used
        // the unresolved one.
        copyStringSafeW(resolved_filename, filename, resolved_filename_size);

        if (unlikely(file_handle == INVALID_HANDLE_VALUE)) {
            return;
        }

        // Resolve the path, get the result with a drive letter
        DWORD len = Nuitka_GetFinalPathNameByHandleW(file_handle, resolved_filename, resolved_filename_size,
                                                     FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);

        CloseHandle(file_handle);

        if (unlikely(len >= resolved_filename_size)) {
            abort();
        }

        // Avoid network filenames added by just the resolution, revert it if
        // they are pointing to local drive.
        if (wcsncmp(resolved_filename, L"\\\\?\\", 4) == 0) {
            if (wcscmp(resolved_filename + 4, filename) == 0) {
                copyStringSafeW(resolved_filename, filename, resolved_filename_size);
            } else if (resolved_filename[5] == L':') {
                copyStringSafeW(resolved_filename, resolved_filename + 4, resolved_filename_size);
            }
        }

        // Avoid network filenames with UNC prefix, they won't work for loading
        // extension modules and other things, Python avoids them too.
        if (wcsncmp(resolved_filename, L"\\\\?\\UNC\\", 8) == 0) {
            copyStringSafeW(resolved_filename, resolved_filename + 6, resolved_filename_size);
            resolved_filename[0] = L'\\';
        }

    } else {
        copyStringSafeW(resolved_filename, filename, resolved_filename_size);
    }
}

#else

static void resolveFileSymbolicLink(char *resolved_filename, char const *filename, size_t resolved_filename_size,
                                    bool resolve_symlinks) {
#ifdef __wasi__
    if (resolved_filename != filename) {
        copyStringSafe(resolved_filename, filename, resolved_filename_size);
    }
#else
    if (resolve_symlinks) {
        // At least on macOS, realpath cannot allocate a buffer itself, so use a
        // local one.
        char buffer[MAXPATHLEN + 1];

        char *result = realpath(filename, buffer);

        if (unlikely(result == NULL)) {
            if (errno != ENOENT) {
                abort();
            }

            // In case of non-existent path, degrade gracefully still.
            char const *last_sep = strrchr(filename, '/');
            if (last_sep != NULL && last_sep != filename) {
                char dir_part[MAXPATHLEN + 1];
                copyStringSafeN(dir_part, filename, (size_t)(last_sep - filename), sizeof(dir_part));

                if (realpath(dir_part, buffer) != NULL) {
                    appendCharSafe(buffer, '/', sizeof(buffer));
                    appendStringSafe(buffer, last_sep + 1, sizeof(buffer));
                    copyStringSafe(resolved_filename, buffer, resolved_filename_size);
                    return;
                }
            }

            if (resolved_filename != filename) {
                copyStringSafe(resolved_filename, filename, resolved_filename_size);
            }
            return;
        }

        copyStringSafe(resolved_filename, buffer, resolved_filename_size);
    } else if (resolved_filename != filename) {
        copyStringSafe(resolved_filename, filename, resolved_filename_size);
    }
#endif
}
#endif

#ifdef _WIN32
wchar_t const *getBinaryFilenameWideChars(bool resolve_symlinks) {
    static wchar_t raw_binary_filename[MAXPATHLEN + 1] = {0};
    static wchar_t binary_filename[MAXPATHLEN + 1] = {0};
    static wchar_t binary_filename_resolved_buf[MAXPATHLEN + 1] = {0};
    static wchar_t const *binary_filename_resolved = NULL;

    STATIC_ASSERT(sizeof(binary_filename) == sizeof(binary_filename_resolved_buf), "Arrays must have same size");

    if (raw_binary_filename[0] == 0) {
#if _NUITKA_DLL_MODE || _NUITKA_MODULE_MODE
        copyStringSafeW(raw_binary_filename, getDllFilename(), sizeof(raw_binary_filename) / sizeof(wchar_t));
#else
        DWORD res = GetModuleFileNameW(NULL, raw_binary_filename, sizeof(raw_binary_filename) / sizeof(wchar_t));
        assert(res != 0);
#endif
    }

    if (resolve_symlinks) {
        if (binary_filename_resolved == NULL) {
            resolveFileSymbolicLink(binary_filename_resolved_buf, raw_binary_filename,
                                    sizeof(binary_filename_resolved_buf) / sizeof(wchar_t), true);

            if (wcscmp(binary_filename_resolved_buf, raw_binary_filename) == 0) {
                binary_filename_resolved = getBinaryFilenameWideChars(false);
            } else {
                makeShortDirFilename(binary_filename_resolved_buf,
                                     sizeof(binary_filename_resolved_buf) / sizeof(wchar_t));
                binary_filename_resolved = binary_filename_resolved_buf;
            }
        }

        return binary_filename_resolved;
    }

    if (binary_filename[0] == 0) {
        copyStringSafeW(binary_filename, raw_binary_filename, sizeof(binary_filename) / sizeof(wchar_t));
#if !(_NUITKA_DLL_MODE || _NUITKA_MODULE_MODE)
        makeShortDirFilename(binary_filename, sizeof(binary_filename) / sizeof(wchar_t));
#endif
    }

    return binary_filename;
}
#endif

#ifdef _WIN32
extern wchar_t const *getBinaryFilenameWideChars(bool resolve_symlinks);

char const *getBinaryFilenameHostEncoded(bool resolve_symlinks) {
    static char *binary_filename = NULL;
    static char *binary_filename_resolved = NULL;

    char **binary_filename_target;

    if (resolve_symlinks) {
        binary_filename_target = &binary_filename_resolved;
    } else {
        binary_filename_target = &binary_filename;
    }

    if (*binary_filename_target != NULL) {
        return *binary_filename_target;
    }

    wchar_t const *w = getBinaryFilenameWideChars(resolve_symlinks);
    char *other_target = resolve_symlinks ? binary_filename : binary_filename_resolved;

    if (other_target != NULL && w == getBinaryFilenameWideChars(!resolve_symlinks)) {
        *binary_filename_target = other_target;
        return *binary_filename_target;
    }

    DWORD bufsize = WideCharToMultiByte(CP_ACP, 0, w, -1, NULL, 0, NULL, NULL);
    assert(bufsize != 0);

    *binary_filename_target = (char *)malloc(bufsize + 1);
    assert(*binary_filename_target);

    DWORD res2 = WideCharToMultiByte(CP_ACP, 0, w, -1, *binary_filename_target, bufsize, NULL, NULL);
    assert(res2 != 0);

    if (unlikely(res2 > bufsize)) {
        abort();
    }

    return (char const *)*binary_filename_target;
}

#else
char const *getBinaryFilenameHostEncoded(bool resolve_symlinks) {
    const int buffer_size = MAXPATHLEN + 1;

    static char binary_filename[MAXPATHLEN + 1] = {0};
    static char binary_filename_resolved_buf[MAXPATHLEN + 1] = {0};
    static char const *binary_filename_resolved = NULL;

    if (resolve_symlinks) {
        if (binary_filename_resolved == NULL) {
            char const *unresolved = getBinaryFilenameHostEncoded(false);
            resolveFileSymbolicLink(binary_filename_resolved_buf, unresolved, buffer_size, true);

            if (strcmp(binary_filename_resolved_buf, unresolved) == 0) {
                binary_filename_resolved = unresolved;
            } else {
                binary_filename_resolved = binary_filename_resolved_buf;
            }
        }

        return binary_filename_resolved;
    }

    if (binary_filename[0] == 0) {
#if _NUITKA_DLL_MODE || _NUITKA_MODULE_MODE
        copyStringSafe(binary_filename, getDllFilename(), buffer_size);
#else
        copyStringSafe(binary_filename, _getBinaryPath2(), buffer_size);
#endif
    }

    return binary_filename;
}
#endif

static void generateXorShift32RandomBytes(unsigned int state, unsigned char *buffer, size_t length) {
    // Xorshift breaks if the state is exactly 0.
    if (state == 0) {
        state = 1;
    }

    for (size_t i = 0; i < length; i++) {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;

        // The lower bits of Xorshift are high quality, so direct casting is safe.
        buffer[i] = (unsigned char)state;
    }
}

#if defined(_WIN32)

// Note: Keep this separate line, must be included before other Windows headers.
#include <windows.h>

#include <ntsecapi.h>
#include <shlobj.h>
#include <shlwapi.h>

// For less complete C compilers.
#ifndef CSIDL_LOCAL_APPDATA
#define CSIDL_LOCAL_APPDATA 28
#endif
#ifndef CSIDL_PROFILE
#define CSIDL_PROFILE 40
#endif

// spell-checker: ignore csidl,ntsecapi

static bool appendStringCSIDLPathW(wchar_t *target, int csidl_id, size_t buffer_size) {
    wchar_t path_buffer[MAX_PATH];
    int res = SHGetFolderPathW(NULL, csidl_id, NULL, 0, path_buffer);

    if (res != S_OK) {
        return false;
    }
    appendWStringSafeW(target, path_buffer, buffer_size);

    return true;
}

static void getSecureRandomBytes(unsigned char *buffer, size_t length) {
    assert((size_t)(ULONG)length == length);

    if (RtlGenRandom(buffer, (ULONG)length)) {
        return;
    }

    LARGE_INTEGER li;
    QueryPerformanceCounter(&li);

    unsigned int folded_time = (unsigned int)(li.QuadPart ^ (li.QuadPart >> 32));

#ifdef _WIN64
    unsigned int folded_ptr = (unsigned int)(((size_t)&li) ^ (((size_t)&li) >> 32));
#else
    unsigned int folded_ptr = (unsigned int)((size_t)&li);
#endif

    unsigned int seed = folded_time ^ folded_ptr ^ GetCurrentProcessId();

    generateXorShift32RandomBytes(seed, buffer, length);
}

static void formatRandomBase64URLW(unsigned char const *rand_bytes, wchar_t *random_buffer) {
    wchar_t const *alphabet = L"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

    random_buffer[0] = alphabet[(rand_bytes[0] >> 2)];
    random_buffer[1] = alphabet[(((rand_bytes[0] & 0x3) << 4) | (rand_bytes[1] >> 4))];
    random_buffer[2] = alphabet[(((rand_bytes[1] & 0xF) << 2) | (rand_bytes[2] >> 6))];
    random_buffer[3] = alphabet[(rand_bytes[2] & 0x3F)];

    random_buffer[4] = alphabet[(rand_bytes[3] >> 2)];
    random_buffer[5] = alphabet[(((rand_bytes[3] & 0x3) << 4) | (rand_bytes[4] >> 4))];
    random_buffer[6] = alphabet[(((rand_bytes[4] & 0xF) << 2) | (rand_bytes[5] >> 6))];
    random_buffer[7] = alphabet[(rand_bytes[5] & 0x3F)];

    random_buffer[8] = alphabet[(rand_bytes[6] >> 2)];
    random_buffer[9] = alphabet[(((rand_bytes[6] & 0x3) << 4) | (rand_bytes[7] >> 4))];
    random_buffer[10] = alphabet[((rand_bytes[7] & 0xF) << 2)];
    random_buffer[11] = L'\0';
}

bool expandTemplatePathW(wchar_t *target, wchar_t const *source, size_t buffer_size) {
    target[0] = 0;

    wchar_t var_name[1024];
    wchar_t *w = NULL;

    bool var_started = false;

    while (*source != 0) {
        if (*source == L'{') {
            assert(var_started == false);
            var_started = true;

            w = var_name;
            *w = 0;

            source++;

            continue;
        } else if (*source == L'}') {
            assert(var_started == true);
            if (w == NULL) {
                return false;
            }
            var_started = false;

            *w = 0;

            bool is_path = false;

            if (wcsicmp(var_name, L"TEMP") == 0) {
                GetTempPathW((DWORD)buffer_size, target);
                is_path = true;
            } else if (wcsicmp(var_name, L"PROGRAM") == 0) {
#if _NUITKA_ONEFILE_TEMP_BOOL && _NUITKA_ONEFILE_DLL_MODE
                // The DLL payload runs in the original executable.
                appendWStringSafeW(target, getBinaryPath(), buffer_size);
#elif _NUITKA_ONEFILE_TEMP_BOOL
                // The extracted executable receives the original program path as argv[0].
                appendWStringSafeW(target, __wargv[0], buffer_size);
#else
                if (!GetModuleFileNameW(NULL, target, (DWORD)buffer_size)) {
                    return false;
                }
#endif
            } else if (wcsicmp(var_name, L"PROGRAM_BASE") == 0) {
                if (expandTemplatePathW(target, L"{PROGRAM}", buffer_size - wcslen(target)) == false) {
                    return false;
                }

                size_t length = wcslen(target);

                if ((length >= 4) && (wcsicmp(target + length - 4, L".exe") == 0)) {
                    target[length - 4] = 0;
                }
            } else if (wcsicmp(var_name, L"PROGRAM_DIR") == 0) {
                if (expandTemplatePathW(target, L"{PROGRAM}", buffer_size - wcslen(target)) == false) {
                    return false;
                }

                stripFilenameW(target);
            } else if (wcsicmp(var_name, L"PID") == 0) {
                // Python binaries from onefile use onefile parent pid
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_PARENT");
#endif
                if (environment_value != NULL) {
                    checkWStringNumber(environment_value);

                    appendWStringSafeW(target, getEnvironmentVariable("NUITKA_ONEFILE_PARENT"), buffer_size);
                } else {
                    char pid_buffer[128];
                    snprintf(pid_buffer, sizeof(pid_buffer), "%ld", GetCurrentProcessId());
                    appendStringSafeW(target, pid_buffer, buffer_size);
                }
            } else if (wcsicmp(var_name, L"HOME") == 0) {
                if (appendStringCSIDLPathW(target, CSIDL_PROFILE, buffer_size) == false) {
                    return false;
                }
                is_path = true;
            } else if (wcsicmp(var_name, L"CACHE_DIR") == 0) {
                if (appendStringCSIDLPathW(target, CSIDL_LOCAL_APPDATA, buffer_size) == false) {
                    return false;
                }
                is_path = true;
#ifdef NUITKA_COMPANY_NAME
            } else if (wcsicmp(var_name, L"COMPANY") == 0) {
                appendWStringSafeW(target, L"" NUITKA_COMPANY_NAME, buffer_size);
#endif
#ifdef NUITKA_PRODUCT_NAME
            } else if (wcsicmp(var_name, L"PRODUCT") == 0) {
                appendWStringSafeW(target, L"" NUITKA_PRODUCT_NAME, buffer_size);
#endif
#ifdef NUITKA_VERSION_COMBINED
            } else if (wcsicmp(var_name, L"VERSION") == 0) {
                appendWStringSafeW(target, L"" NUITKA_VERSION_COMBINED, buffer_size);
#endif
#ifdef NUITKA_FILE_VERSION
            } else if (wcsicmp(var_name, L"FILE_VERSION") == 0) {
                appendWStringSafeW(target, L"" NUITKA_FILE_VERSION, buffer_size);
#endif
#ifdef NUITKA_PRODUCT_VERSION
            } else if (wcsicmp(var_name, L"PRODUCT_VERSION") == 0) {
                appendWStringSafeW(target, L"" NUITKA_PRODUCT_VERSION, buffer_size);
#endif
            } else if (wcsicmp(var_name, L"RANDOM") == 0) {
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_RANDOM");
#endif

                if (environment_value != NULL) {
                    appendWStringSafeW(target, getEnvironmentVariable("NUITKA_ONEFILE_RANDOM"), buffer_size);
                } else {
                    unsigned char rand_bytes[8];
                    getSecureRandomBytes(rand_bytes, sizeof(rand_bytes));

                    wchar_t random_buffer[12];
                    formatRandomBase64URLW(rand_bytes, random_buffer);

#if _NUITKA_ONEFILE_MODE
                    setEnvironmentVariable("NUITKA_ONEFILE_RANDOM", random_buffer);
#endif

                    appendWStringSafeW(target, random_buffer, buffer_size);
                }
            } else if (wcsicmp(var_name, L"TIME_US") == 0) {
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_TIME_US");
#endif

                if (environment_value != NULL) {
                    appendWStringSafeW(target, getEnvironmentVariable("NUITKA_ONEFILE_TIME_US"), buffer_size);
                } else {
                    wchar_t time_buffer[128];

                    __int64 time = 0;
                    STATIC_ASSERT(sizeof(time) == sizeof(FILETIME), "__int64 must match FILETIME size");
                    GetSystemTimeAsFileTime((LPFILETIME)&time);

                    long usec = (long)((time / 10) % 1000000);
                    swprintf(time_buffer, sizeof(time_buffer) / sizeof(wchar_t), L"%06ld", usec);

#if _NUITKA_ONEFILE_MODE
                    setEnvironmentVariable("NUITKA_ONEFILE_TIME_US", time_buffer);
#endif

                    appendWStringSafeW(target, time_buffer, buffer_size);
                }
            } else if (wcsicmp(var_name, L"TIME") == 0) {
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_START");
#endif

                if (environment_value != NULL) {
                    appendWStringSafeW(target, getEnvironmentVariable("NUITKA_ONEFILE_START"), buffer_size);
                } else {
                    wchar_t time_buffer[1024];

                    // spell-checker: ignore LPFILETIME
                    __int64 time = 0;
                    STATIC_ASSERT(sizeof(time) == sizeof(FILETIME), "__int64 must match FILETIME size");
                    GetSystemTimeAsFileTime((LPFILETIME)&time);

                    swprintf(time_buffer, sizeof(time_buffer) / sizeof(wchar_t), L"%lld", time);

#if _NUITKA_ONEFILE_MODE
                    setEnvironmentVariable("NUITKA_ONEFILE_START", time_buffer);
#endif
                    appendWStringSafeW(target, time_buffer, buffer_size);
                }

            } else {
                return false;
            }

            // Skip over appended stuff.
            while (*target) {
                target++;
                buffer_size -= 1;
            }

            if (is_path) {
                while (*(target - 1) == FILENAME_SEP_CHAR) {
                    target--;
                    *target = 0;
                    buffer_size += 1;
                }
            }

            w = NULL;
            source++;

            continue;
        }

        if (w != NULL) {
            if ((size_t)(w - var_name) + 1 >= sizeof(var_name) / sizeof(var_name[0])) {
                return false;
            }

            *w++ = *source++;
            continue;
        }

        if (buffer_size < 2) {
            return false;
        }

        *target++ = *source++;
        *target = 0;
        buffer_size -= 1;
    }

    *target = 0;

    assert(var_started == false);
    return true;
}

#else

#if defined(_MSC_VER) && (defined(__i386__) || defined(__x86_64__))
#include <intrin.h>
#endif

static uint64_t getCpuCycleCounter(void) {
#if defined(__i386__) || defined(__x86_64__)
#if defined(_MSC_VER)
    return __rdtsc();
#else
    unsigned int low_value;
    unsigned int high_value;

    __asm__ volatile("rdtsc" : "=a"(low_value), "=d"(high_value));

    return (((uint64_t)high_value) << 32) | low_value;
#endif
#elif defined(__aarch64__)
    uint64_t val;
    __asm__ volatile("mrs %0, cntvct_el0" : "=r"(val));
    return val;
#else
    return 0;
#endif
}

static void getSecureRandomBytes(unsigned char *buffer, size_t length) {
    int fd = open("/dev/urandom", O_RDONLY);
    if (fd != -1) {
        ssize_t res = read(fd, buffer, length);
        close(fd);
        if (res == (ssize_t)length) {
            return;
        }
    }

    uint64_t cycles = getCpuCycleCounter();

    unsigned int folded_time = (unsigned int)(cycles ^ (cycles >> 32));

#ifdef __LP64__
    unsigned int folded_ptr = (unsigned int)(((size_t)&cycles) ^ (((size_t)&cycles) >> 32));
#else
    unsigned int folded_ptr = (unsigned int)((size_t)&cycles);
#endif

    unsigned int seed = folded_time ^ folded_ptr;

    generateXorShift32RandomBytes(seed, buffer, length);
}

static void formatRandomBase64URL(unsigned char const *rand_bytes, char *random_buffer) {
    char const *alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

    random_buffer[0] = alphabet[(rand_bytes[0] >> 2)];
    random_buffer[1] = alphabet[(((rand_bytes[0] & 0x3) << 4) | (rand_bytes[1] >> 4))];
    random_buffer[2] = alphabet[(((rand_bytes[1] & 0xF) << 2) | (rand_bytes[2] >> 6))];
    random_buffer[3] = alphabet[(rand_bytes[2] & 0x3F)];

    random_buffer[4] = alphabet[(rand_bytes[3] >> 2)];
    random_buffer[5] = alphabet[(((rand_bytes[3] & 0x3) << 4) | (rand_bytes[4] >> 4))];
    random_buffer[6] = alphabet[(((rand_bytes[4] & 0xF) << 2) | (rand_bytes[5] >> 6))];
    random_buffer[7] = alphabet[(rand_bytes[5] & 0x3F)];

    random_buffer[8] = alphabet[(rand_bytes[6] >> 2)];
    random_buffer[9] = alphabet[(((rand_bytes[6] & 0x3) << 4) | (rand_bytes[7] >> 4))];
    random_buffer[10] = alphabet[((rand_bytes[7] & 0xF) << 2)];
    random_buffer[11] = '\0';
}

bool expandTemplatePath(char *target, char const *source, size_t buffer_size) {
    target[0] = 0;

    char var_name[1024];
    char *w = NULL;

    NUITKA_MAY_BE_UNUSED bool var_started = false;

    while (*source != 0) {
        if (*source == '{') {
            assert(var_started == false);
            var_started = true;

            w = var_name;
            *w = 0;

            source++;

            continue;
        } else if (*source == '}') {
            assert(var_started == true);
            if (w == NULL) {
                return false;
            }
            var_started = false;
            *w = 0;

            bool is_path = false;

            if (strcasecmp(var_name, "TEMP") == 0) {
                char const *tmp_dir = getenv("TMPDIR");
                if (tmp_dir == NULL) {
                    tmp_dir = "/tmp";
                }

                appendStringSafe(target, tmp_dir, buffer_size);
                is_path = true;
            } else if (strcasecmp(var_name, "PROGRAM") == 0) {
                char const *exe_name = getBinaryPath();

                appendStringSafe(target, exe_name, buffer_size);
            } else if (strcasecmp(var_name, "PROGRAM_BASE") == 0) {
                if (expandTemplatePath(target, "{PROGRAM}", buffer_size - strlen(target)) == false) {
                    return false;
                }

                size_t length = strlen(target);

#if defined(__CYGWIN__) || defined(__MSYS__)
                if ((length >= 4) && (strcasecmp(target + length - 4, ".exe") == 0)) {
                    target[length - 4] = 0;
                }
#else
                if ((length >= 4) && (strcasecmp(target + length - 4, ".bin") == 0)) {
                    target[length - 4] = 0;
                }
#endif
            } else if (strcasecmp(var_name, "PROGRAM_DIR") == 0) {
                if (expandTemplatePath(target, "{PROGRAM}", buffer_size - strlen(target)) == false) {
                    return false;
                }

                size_t length = strlen(target);

                // TODO: We should have an inplace strip dirname function, like for
                // Win32 stripFilenameW, but that then knows the length and check
                // if that empties the string, but this works for now.
                while (true) {
                    if (length == 0) {
                        return false;
                    }

                    length -= 1;

                    if (target[length] == '/') {
                        break;
                    }

                    target[length] = 0;
                }

                is_path = true;
            } else if (strcasecmp(var_name, "PID") == 0) {
                // Python binaries from onefile use onefile parent pid
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_PARENT");
#endif
                if (environment_value != NULL) {
                    checkStringNumber(environment_value);

                    appendStringSafe(target, getEnvironmentVariable("NUITKA_ONEFILE_PARENT"), buffer_size);
                } else {
                    char pid_buffer[128];

                    snprintf(pid_buffer, sizeof(pid_buffer), "%d", getpid());

                    appendStringSafe(target, pid_buffer, buffer_size);
                }
            } else if (strcasecmp(var_name, "HOME") == 0) {
                char const *home_path = getenv("HOME");
                if (home_path == NULL) {
#ifdef __wasi__
                    return false;
#else
                    struct passwd *pw_data = getpwuid(getuid());

                    if (unlikely(pw_data == NULL)) {
                        return false;
                    }

                    home_path = pw_data->pw_dir;
#endif
                }

                appendStringSafe(target, home_path, buffer_size);
                is_path = true;
            } else if (strcasecmp(var_name, "CACHE_DIR") == 0) {
                char const *xdg_cache_home = getenv("XDG_CACHE_HOME");

                if (xdg_cache_home != NULL && xdg_cache_home[0] == '/') {
                    appendStringSafe(target, xdg_cache_home, buffer_size);
                } else {
                    if (expandTemplatePath(target, "{HOME}/.cache", buffer_size - strlen(target)) == false) {
                        return false;
                    }
                }
                is_path = true;
#ifdef NUITKA_COMPANY_NAME
            } else if (strcasecmp(var_name, "COMPANY") == 0) {
                appendStringSafe(target, NUITKA_COMPANY_NAME, buffer_size);
#endif
#ifdef NUITKA_PRODUCT_NAME
            } else if (strcasecmp(var_name, "PRODUCT") == 0) {
                appendStringSafe(target, NUITKA_PRODUCT_NAME, buffer_size);
#endif
#ifdef NUITKA_VERSION_COMBINED
            } else if (strcasecmp(var_name, "VERSION") == 0) {
                appendStringSafe(target, NUITKA_VERSION_COMBINED, buffer_size);
#endif
#ifdef NUITKA_FILE_VERSION
            } else if (strcasecmp(var_name, "FILE_VERSION") == 0) {
                appendStringSafe(target, NUITKA_FILE_VERSION, buffer_size);
#endif
#ifdef NUITKA_PRODUCT_VERSION
            } else if (strcasecmp(var_name, "PRODUCT_VERSION") == 0) {
                appendStringSafe(target, NUITKA_PRODUCT_VERSION, buffer_size);
#endif
            } else if (strcasecmp(var_name, "RANDOM") == 0) {
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_RANDOM");
#endif

                if (environment_value != NULL) {
                    appendStringSafe(target, getEnvironmentVariable("NUITKA_ONEFILE_RANDOM"), buffer_size);
                } else {
                    unsigned char rand_bytes[8];
                    getSecureRandomBytes(rand_bytes, sizeof(rand_bytes));

                    char random_buffer[12];
                    formatRandomBase64URL(rand_bytes, random_buffer);

#if _NUITKA_ONEFILE_MODE
                    setEnvironmentVariable("NUITKA_ONEFILE_RANDOM", random_buffer);
#endif

                    appendStringSafe(target, random_buffer, buffer_size);
                }
            } else if (strcasecmp(var_name, "TIME_US") == 0) {
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_TIME_US");
#endif

                if (environment_value != NULL) {
                    appendStringSafe(target, getEnvironmentVariable("NUITKA_ONEFILE_TIME_US"), buffer_size);
                } else {
                    char time_buffer[128];

                    struct timeval current_time;
                    gettimeofday(&current_time, NULL);

                    snprintf(time_buffer, sizeof(time_buffer), "%06ld", (long)current_time.tv_usec);

#if _NUITKA_ONEFILE_MODE
                    setEnvironmentVariable("NUITKA_ONEFILE_TIME_US", time_buffer);
#endif

                    appendStringSafe(target, time_buffer, buffer_size);
                }
            } else if (strcasecmp(var_name, "TIME") == 0) {
                environment_char_t const *environment_value = NULL;

#if _NUITKA_ONEFILE_MODE
                environment_value = getEnvironmentVariable("NUITKA_ONEFILE_START");
#endif

                if (environment_value != NULL) {
                    appendStringSafe(target, getEnvironmentVariable("NUITKA_ONEFILE_START"), buffer_size);
                } else {
                    char time_buffer[1024];

                    struct timeval current_time;
                    gettimeofday(&current_time, NULL);
                    snprintf(time_buffer, sizeof(time_buffer), "%lld_%ld", (long long)current_time.tv_sec,
                             (long)current_time.tv_usec);

#if _NUITKA_ONEFILE_MODE
                    setEnvironmentVariable("NUITKA_ONEFILE_START", time_buffer);
#endif

                    appendStringSafe(target, time_buffer, buffer_size);
                }
            } else {
                return false;
            }
            // Skip over appended stuff.
            while (*target) {
                target++;
                buffer_size -= 1;
            }

            if (is_path) {
                while (*(target - 1) == FILENAME_SEP_CHAR) {
                    target--;
                    *target = 0;
                    buffer_size += 1;
                }
            }

            w = NULL;
            source++;

            continue;
        }

        if (w != NULL) {
            if ((size_t)(w - var_name) + 1 >= sizeof(var_name)) {
                return false;
            }

            *w++ = *source++;
            continue;
        }

        if (buffer_size < 2) {
            return false;
        }

        *target++ = *source++;
        *target = 0;
        buffer_size -= 1;
    }

    *target = 0;

    assert(var_started == false);
    return true;
}

#endif

#if _NUITKA_DLL_MODE || _NUITKA_MODULE_MODE

#if defined(_WIN32)
// Small helper function to get current DLL handle, spell-checker: ignore lpcstr
static HMODULE getDllModuleHandle(void) {
    static HMODULE hm = NULL;

    if (hm == NULL) {
        int res =
            GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               (LPCSTR)&getDllModuleHandle, &hm);
        assert(res != 0);
    }

    assert(hm != NULL);
    return hm;
}
#endif

#if defined(_AIX)
#include "AixDllAddr.c"
#endif

static filename_char_t const *getDllFilename(void) {
#if defined(_WIN32)
    static WCHAR dll_filename[MAXPATHLEN + 1] = {0};

    if (dll_filename[0] == 0) {
        if (_pseudo_dll_filename != NULL) {
            copyStringSafeW(dll_filename, _pseudo_dll_filename, MAXPATHLEN);
            makeAbsolutePath(dll_filename, MAXPATHLEN);
        } else {
            int res = GetModuleFileNameW(getDllModuleHandle(), dll_filename, MAXPATHLEN);
            assert(res != 0);
        }

        makeShortDirFilename(dll_filename, sizeof(dll_filename) / sizeof(wchar_t));
    }

    return dll_filename;
#else
    static char dll_filename[MAXPATHLEN + 1] = {0};

    if (dll_filename[0] == 0) {
        // Cygwin and MSYS2 store 'dli_fname' as an inline array in 'Dl_info',
        // so keep 'where' in scope until it is copied into static storage.
        Dl_info where;
        char const *raw_filename = _pseudo_dll_filename;

        if (raw_filename == NULL) {
            NUITKA_MAY_BE_UNUSED int res = dladdr((void *)getDllDirectory, &where);
            assert(res != 0);

            raw_filename = where.dli_fname;
        }

        if (raw_filename[0] == '/') {
            copyStringSafe(dll_filename, raw_filename, sizeof(dll_filename));
        } else {
            if (unlikely(getcwd(dll_filename, sizeof(dll_filename)) == NULL)) {
                abort();
            }

            appendCharSafe(dll_filename, '/', sizeof(dll_filename));
            appendStringSafe(dll_filename, raw_filename, sizeof(dll_filename));
        }

        normalizePath(dll_filename);
    }

    return dll_filename;
#endif
}

#if _NUITKA_DLL_MODE
void promoteDllToGlobalScope(void) {
#if defined(__linux__) || defined(__APPLE__) || defined(__FreeBSD__) || defined(__NetBSD__) || defined(__OpenBSD__) || \
    defined(__DragonFly__)
    static bool promoted = false;

    if (promoted) {
        return;
    }

    // CPython extension modules do not link against libpython and resolve its symbols through the
    // global scope. Reopening a DLL that the host loaded with "RTLD_LOCAL" promotes it and its
    // dependencies to that scope.
    void *handle = dlopen(getDllFilename(), RTLD_GLOBAL | RTLD_NOW);
    assert(handle != NULL);

    promoted = true;
#endif
}
#endif

filename_char_t const *getDllDirectory(void) {
#if defined(_WIN32)
    static WCHAR path[MAXPATHLEN + 1] = {0};
    if (path[0] == 0) {
        copyStringSafeFilename(path, getDllFilename(), MAXPATHLEN);
        stripFilenameW(path);
    }

    return path;
#else
    static char path[MAXPATHLEN + 1] = {0};

    if (path[0] == 0) {
        char temp[MAXPATHLEN + 1];
        copyStringSafe(temp, getDllFilename(), sizeof(temp));
        copyStringSafe(path, dirname(temp), sizeof(path));
    }

    return path;
#endif
}
#endif

//     Part of "Nuitka", an optimizing Python compiler that is compatible and
//     integrates with CPython, but also works on its own.
//
//     Licensed under the GNU Affero General Public License, Version 3 (the "License");
//     you may not use this file except in compliance with the License.
//     You may obtain a copy of the License at
//
//        https://www.gnu.org/licenses/agpl-3.0.txt
//
//     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
//     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
//
//     Unless required by applicable law or agreed to in writing, software
//     distributed under the License is distributed on an "AS IS" BASIS,
//     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//     See the License for the specific language governing permissions and
//     limitations under the License.
