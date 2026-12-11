//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

// Windows crash and MSVC debug CRT modal dialog suppression helpers shared
// between OnefileBootstrap.c and MainProgram.c (must not depend on Python
// C-API).

// This file is included from another C file, help IDEs to still parse it on
// its own.
#ifdef __IDE_ONLY__
#if defined(_WIN32)
#include <windows.h>
#endif
#ifndef __cplusplus
#include <stdbool.h>
#endif
#include <stdint.h>
#include <stdlib.h>
#endif

#if defined(_WIN32) && (defined(Py_DEBUG) || !defined(__NUITKA_NO_ASSERT__))

// MSVC debug CRTs default _CRT_ERROR and _CRT_ASSERT to modal dialogs, and CRT
// abort() shows its own dialog unless _WRITE_ABORT_MSG (0x1) and
// _CALL_REPORTFAULT (0x2) are cleared. Nuitka debug builds still compile with
// the release CRT (/MD or /MT) even when linked with a debug CPython DLL, so
// every loaded CRT DLL is configured explicitly.
static char const *const windows_crt_names[] = {
    "ucrtbased.dll", "ucrtbase.dll",  "msvcr120d.dll", "msvcr120.dll", "msvcr110d.dll",
    "msvcr110.dll",  "msvcr100d.dll", "msvcr100.dll",  "msvcr90d.dll", "msvcr90.dll",
};

void setLoadedCrtReportFilesToStderr(void) {
    typedef void *(__cdecl * crt_set_report_file_t)(int, void *);

    for (size_t i = 0; i < sizeof(windows_crt_names) / sizeof(windows_crt_names[0]); i++) {
        HMODULE crt_module = GetModuleHandleA(windows_crt_names[i]);
        if (crt_module == NULL) {
            continue;
        }

        // Avoid casts between incompatible function types, which newer
        // compilers warn about.
        union {
            FARPROC as_proc;
            crt_set_report_file_t as_report_file;
        } function;

        // _CRT_ERROR = 1, _CRT_ASSERT = 2, _CRTDBG_FILE_STDERR = (_HFILE)(-5).
        // UCRT resolves _CRTDBG_FILE_STDERR to the current STD_ERROR_HANDLE
        // when called, so this is refreshed after console/handle redirection.
        function.as_proc = GetProcAddress(crt_module, "_CrtSetReportFile");
        if (function.as_proc != NULL) {
            void *file_stderr = (void *)(intptr_t)(-5);
            function.as_report_file(1, file_stderr);
            function.as_report_file(2, file_stderr);
        }
    }
}

bool disableWindowsCrashDialogs(void) {
    // Only "0" opts out; empty and unset are handled identically because
    // Windows environment blocks do not preserve empty values across spawns.
    char env_buf[4];
    DWORD env_len = GetEnvironmentVariableA("NUITKA_NO_CRASH_DIALOGS", env_buf, sizeof(env_buf));
    if (env_len > 0) {
        if (env_len == 1 && env_buf[0] == '0') {
            return false;
        }
    } else {
        // Use GetConsoleMode rather than _isatty(_fileno(stderr)) so this runs
        // safely before CRT stdio or console attachment is initialized.
        DWORD console_mode = 0;
        HANDLE stderr_handle = GetStdHandle(STD_ERROR_HANDLE);
        if (stderr_handle != NULL && stderr_handle != INVALID_HANDLE_VALUE &&
            GetConsoleMode(stderr_handle, &console_mode)) {
            return false;
        }
    }

    if (IsDebuggerPresent()) {
        return false;
    }

    UINT error_mode = SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX;
    {
        typedef UINT(WINAPI * get_error_mode_t)(void);
        union {
            FARPROC as_proc;
            get_error_mode_t as_get_error_mode;
        } kernel_function;

        HMODULE kernel32 = GetModuleHandleA("kernel32.dll");
        kernel_function.as_proc = kernel32 != NULL ? GetProcAddress(kernel32, "GetErrorMode") : NULL;
        if (kernel_function.as_proc != NULL) {
            SetErrorMode(kernel_function.as_get_error_mode() | error_mode);
        } else {
            // Windows XP lacks GetErrorMode, so preserve existing flags via two calls.
            UINT previous_mode = SetErrorMode(error_mode);
            SetErrorMode(previous_mode | error_mode);
        }
    }

#if defined(_MSC_VER)
    _set_error_mode(_OUT_TO_STDERR);
    _set_abort_behavior(0, _WRITE_ABORT_MSG | _CALL_REPORTFAULT);
#endif

    setLoadedCrtReportFilesToStderr();

    typedef int(__cdecl * crt_set_report_mode_t)(int, int);
    typedef unsigned int(__cdecl * set_abort_behavior_t)(unsigned int, unsigned int);
    typedef int(__cdecl * set_error_mode_t)(int);

    for (size_t i = 0; i < sizeof(windows_crt_names) / sizeof(windows_crt_names[0]); i++) {
        HMODULE crt_module = GetModuleHandleA(windows_crt_names[i]);
        if (crt_module == NULL) {
            continue;
        }

        // Avoid casts between incompatible function types, which newer
        // compilers warn about.
        union {
            FARPROC as_proc;
            crt_set_report_mode_t as_report_mode;
            set_abort_behavior_t as_abort_behavior;
            set_error_mode_t as_error_mode;
        } function;

        // _CRT_ERROR = 1, _CRT_ASSERT = 2, _CRTDBG_MODE_FILE = 1.
        function.as_proc = GetProcAddress(crt_module, "_CrtSetReportMode");
        if (function.as_proc != NULL) {
            function.as_report_mode(1, 1);
            function.as_report_mode(2, 1);
        }

        function.as_proc = GetProcAddress(crt_module, "_set_abort_behavior");
        if (function.as_proc != NULL) {
            function.as_abort_behavior(0, 0x1 | 0x2);
        }

        // _OUT_TO_STDERR = 1 routes CRT assertion/abort messages to stderr in GUI debug builds.
        function.as_proc = GetProcAddress(crt_module, "_set_error_mode");
        if (function.as_proc != NULL) {
            function.as_error_mode(1);
        }
    }

    return true;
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
