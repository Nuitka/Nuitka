//     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file

/* The main program for a compiled program.
 *
 * It needs to prepare the interpreter and then loads and executes
 * the "__main__" module.
 *
 * For multiprocessing, joblib, loky there is things here that will
 * allow them to fork properly with their intended entry points.
 *
 * spell-checker: ignore anyio joblib loky platlibdir
 *
 */

#if defined(_WIN32)
#include <io.h>
#include <windows.h>
#endif

#include "nuitka/prelude.h"

#if defined(__FreeBSD__)
#include <fenv.h>
#endif

#if defined(__APPLE__)
#include <unistd.h>
#endif

#include "nuitka/unfreezing.h"

#if !defined(_WIN32)
#include <signal.h>
#endif

#if _NUITKA_ONEFILE_MODE && !defined(_WIN32)
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#endif

#ifndef __IDE_ONLY__
// Generated during build with optional defines.
#include "build_definitions.h"
#else
// For the IDE to know these exist.
#define SYSFLAG_PY3K_WARNING 0
#define SYSFLAG_DIVISION_WARNING 0
#define SYSFLAG_UNICODE 0
#define SYSFLAG_OPTIMIZE 0
#define SYSFLAG_NO_SITE 0
#define SYSFLAG_VERBOSE 0
#define SYSFLAG_BYTES_WARNING 0
#define SYSFLAG_UTF8 0
#define SYSFLAG_UNBUFFERED 0
#define SYSFLAG_DONTWRITEBYTECODE 0
#define SYSFLAG_GIL -1
#define NUITKA_MAIN_MODULE_NAME "__main__"
#define NUITKA_MAIN_IS_PACKAGE_BOOL false
#define NUITKA_HAS_FROZEN_MODULES_BOOL 1
#define _NUITKA_ATTACH_CONSOLE_WINDOW 1
#if defined(__APPLE__)
#define _NUITKA_MACOS_BUNDLE_MODE 1
#endif
#endif

// It doesn't work for MinGW64 to update the standard output handles early on,
// so make a difference here.
#if defined(NUITKA_FORCED_STDOUT_PATH) || defined(NUITKA_FORCED_STDERR_PATH)
#if defined(__MINGW64__) || defined(__MINGW32__)
#define NUITKA_STANDARD_HANDLES_EARLY 0
#else
#define NUITKA_STANDARD_HANDLES_EARLY 1
#endif
#else
#define NUITKA_STANDARD_HANDLES_EARLY 0
#endif

#if defined(_WIN32) && (defined(_NUITKA_ATTACH_CONSOLE_WINDOW) || defined(_NUITKA_HIDE_CONSOLE_WINDOW))
#include "HelpersConsole.c"
#endif

#if defined(_WIN32) && (defined(Py_DEBUG) || !defined(__NUITKA_NO_ASSERT__))
#include "HelpersCrashDialogs.c"
#endif

#if defined(_WIN32) && (defined(_NUITKA_ATTACH_CONSOLE_WINDOW) || defined(_NUITKA_DISABLE_CONSOLE_WINDOW))
#include "HelpersDialogs.c"
#endif

#if _NUITKA_STANDALONE_MODE && (defined(__CYGWIN__) || defined(__MSYS__))
#include "HelpersPosixWindows.c"
#endif

// No longer in header files, but still usable.
#if PYTHON_VERSION >= 0x3f0
PyAPI_FUNC(wchar_t *) Py_GetPath(void);
#endif
#if PYTHON_VERSION >= 0x400
PyAPI_FUNC(void) Py_SetProgramName(const wchar_t *);
PyAPI_FUNC(void) PySys_SetArgv(int, wchar_t **);
PyAPI_DATA(int) Py_UTF8Mode;
PyAPI_DATA(const char *) Py_FileSystemDefaultEncoding;
PyAPI_DATA(int) Py_HasFileSystemDefaultEncoding;
#endif

#if NO_PYTHON_WARNINGS || (PYTHON_NO_UNRAISABLE && PYTHON_VERSION >= 0x380)
#include "HelpersWarnings.c"
#endif

// We are open to having this defined otherwise, this is a default only.
#if defined(_WIN32) && defined(NUITKA_COMPANY_NAME) && defined(NUITKA_PRODUCT_NAME) &&                                 \
    !defined(NUITKA_APP_MODEL_USER_ID)
#define NUITKA_APP_MODEL_USER_ID L"" NUITKA_COMPANY_NAME L"." NUITKA_PRODUCT_NAME
#endif

#if defined(_WIN32) && defined(NUITKA_APP_MODEL_USER_ID)
// spell-checker: ignore HRESULT,PCWSTR
typedef HRESULT(WINAPI *pfnSetCurrentProcessExplicitAppUserModelID)(PCWSTR AppID);

static void setCurrentProcessExplicitAppUserModelID(wchar_t const *app_user_model_id) {
    // Avoid a cast between incompatible function types, which newer compilers
    // warn about.
    union {
        FARPROC as_proc;
        pfnSetCurrentProcessExplicitAppUserModelID as_function;
    } function;

    function.as_proc = GetProcAddress(GetModuleHandleA("Shell32.dll"), "SetCurrentProcessExplicitAppUserModelID");

    if (function.as_function != NULL) {
        function.as_function(app_user_model_id);
    }
}
#endif

/* For later use in "Py_GetArgcArgv" we expose the needed value  */
#if PYTHON_VERSION >= 0x300
static wchar_t **orig_argv;
#else
static char **orig_argv;
#endif
static int orig_argc;

#if NUITKA_HAS_FROZEN_MODULES_BOOL
extern void copyFrozenModulesTo(struct _frozen *destination);
extern Py_ssize_t getFrozenModuleCount(void);

// The original frozen modules list.
#if PYTHON_VERSION < 0x300
static struct _frozen *old_frozen = NULL;
#else
static struct _frozen const *old_frozen = NULL;
#endif

static void prepareFrozenModules(void) {
    // Tell the CPython library to use our pre-compiled modules as frozen
    // modules. This for those modules/packages like "encoding" that will be
    // loaded during "Py_Initialize" already, for the others they may be
    // compiled.

    // The CPython library before 3.11 has some pre-existing frozen modules, we
    // only append to those to keep compatible.
    struct _frozen const *search = PyImport_FrozenModules;
    int pre_existing_count;

    if (search) {
        while (search->name) {
            search++;
        }
        pre_existing_count = (int)(search - PyImport_FrozenModules);
    } else {
        pre_existing_count = 0;
    }

    // Allocate new memory and merge the tables. Keeping the old ones has the
    // advantage that e.g. "import this" is going to be compatible, and there
    // might be Python flavors that add more.
    struct _frozen *merged =
        (struct _frozen *)malloc(sizeof(struct _frozen) * (getFrozenModuleCount() + pre_existing_count + 1));
    assert(merged != NULL);

    memcpy(merged, PyImport_FrozenModules, pre_existing_count * sizeof(struct _frozen));
    copyFrozenModulesTo(merged + pre_existing_count);
    old_frozen = PyImport_FrozenModules;
    PyImport_FrozenModules = merged;
}
#endif

#include "nuitka/environment_variables.h"

#if _NUITKA_STANDALONE_MODE

#include "pythonrun.h"

static environment_char_t const *old_env_path;
static environment_char_t const *old_env_pythonhome;
#if PYTHON_VERSION >= 0x360
static environment_char_t const *old_env_pythonmalloc;
#endif
#if PYTHON_VERSION >= 0x300
static environment_char_t const *old_env_pythontracemalloc;
#endif
#if PYTHON_VERSION >= 0x370
static environment_char_t const *old_env_pythondevmode;
#endif
#if defined(Py_GIL_DISABLED)
static environment_char_t const *old_env_pythongil;
#endif
#if defined(_WIN32) && _NUITKA_DLL_MODE && !defined(_NUITKA_ONEFILE_DLL_MODE)
static DLL_DIRECTORY_COOKIE dll_directory_cookie = NULL;
#endif

static void prepareStandaloneEnvironment(void) {
#if defined(__CYGWIN__) || defined(__MSYS__)
    ensurePosixWindowsMounts();
#endif

    /* Setup environment variables to tell CPython that we would like it to use
     * the provided binary directory as the place to look for DLLs and for
     * extension modules.
     */
    old_env_path = getEnvironmentVariable("PATH");
    // Remove the PATH during Python init, so it won't pick up stuff from there.
    setEnvironmentVariable("PATH", makeEnvironmentLiteral("/"));

    old_env_pythonhome = getEnvironmentVariable("PYTHONHOME");
#if defined(_WIN32)
    setEnvironmentVariable("PYTHONHOME", getBinaryDirectoryWideChars(true));
#else
    setEnvironmentVariable("PYTHONHOME", getBinaryDirectoryHostEncoded(true));
#endif

    // Ignore allocator and interpreter mode settings from the environment, the
    // standalone binary should use its build time defaults.
#if PYTHON_VERSION >= 0x360
    old_env_pythonmalloc = getEnvironmentVariable("PYTHONMALLOC");
    unsetEnvironmentVariable("PYTHONMALLOC");
#endif

#if PYTHON_VERSION >= 0x300
    old_env_pythontracemalloc = getEnvironmentVariable("PYTHONTRACEMALLOC");
    unsetEnvironmentVariable("PYTHONTRACEMALLOC");
#endif

#if PYTHON_VERSION >= 0x370
    old_env_pythondevmode = getEnvironmentVariable("PYTHONDEVMODE");
    unsetEnvironmentVariable("PYTHONDEVMODE");
#endif

#if defined(Py_GIL_DISABLED)
    // Free-threaded builds only, added in Python 3.13.
    old_env_pythongil = getEnvironmentVariable("PYTHON_GIL");
    unsetEnvironmentVariable("PYTHON_GIL");
#endif

#if defined(_WIN32)
#if _NUITKA_EXE_MODE
    SetDllDirectoryW(L"");
#elif defined(_NUITKA_ONEFILE_DLL_MODE)
    SetDllDirectoryW(getDllDirectory());
#else
    dll_directory_cookie = AddDllDirectory(getDllDirectory());
    assert(dll_directory_cookie != NULL);
#endif
#endif

#if PYTHON_VERSION < 0x300
    char *binary_directory = (char *)getBinaryDirectoryHostEncoded(true);
    NUITKA_PRINTF_TRACE("main(): Binary dir is %s\n", binary_directory);

    Py_SetPythonHome(binary_directory);
#elif PYTHON_VERSION < 0x370
    wchar_t *binary_directory = (wchar_t *)getBinaryDirectoryWideChars(true);
    NUITKA_PRINTF_TRACE("main(): Binary dir is %S\n", binary_directory);

    Py_SetPythonHome(binary_directory);
    Py_SetPath(binary_directory);

#endif

#if PYTHON_VERSION >= 0x380 && PYTHON_VERSION < 0x3b0 && defined(_WIN32)
    _Py_path_config.isolated = 1;
#endif
}

static void restoreStandaloneEnvironment(void) {
    // Make sure to use the optimal value for standalone mode only.
#if PYTHON_VERSION < 0x300
    PySys_SetPath((char *)getBinaryDirectoryHostEncoded(true));
#elif PYTHON_VERSION < 0x370
    PySys_SetPath(getBinaryDirectoryWideChars(true));
    Py_SetPath(getBinaryDirectoryWideChars(true));
#endif

#ifdef _NUITKA_EXPERIMENTAL_DUMP_PY_PATH_CONFIG
#if PYTHON_VERSION < 0x3e0
    wprintf(L"_Py_path_config.program_full_path='%lS'\n", _Py_path_config.program_full_path);
    wprintf(L"_Py_path_config.program_name='%lS'\n", _Py_path_config.program_name);
    wprintf(L"_Py_path_config.prefix='%lS'\n", _Py_path_config.prefix);
    wprintf(L"_Py_path_config.exec_prefix='%lS'\n", _Py_path_config.exec_prefix);
    wprintf(L"_Py_path_config.module_search_path='%lS'\n", _Py_path_config.module_search_path);
    wprintf(L"_Py_path_config.home='%lS'\n", _Py_path_config.home);
#else
    wprintf(L"PyConfig_Get(program_full_path)='%lS'\n", PyConfig_Get("program_full_path"));
    wprintf(L"PyConfig_Get(program_name)='%lS'\n", PyConfig_Get("program_name"));
    wprintf(L"PyConfig_Get(prefix)='%lS'\n", PyConfig_Get("prefix"));
    wprintf(L"PyConfig_Get(exec_prefix)='%lS'\n", PyConfig_Get("exec_prefix"));
    wprintf(L"PyConfig_Get(module_search_path)='%lS'\n", PyConfig_Get("module_search_path"));
    wprintf(L"PyConfig_Get(home)='%lS'\n", PyConfig_Get("home"));
#endif
#endif
}

#endif

extern void _initCompiledCellType();
extern void _initCompiledGeneratorType(PyThreadState *tstate);
extern void _initCompiledFunctionType();
extern void _initCompiledMethodType();
extern void _initCompiledFrameType();

#include <locale.h>

// Types of command line arguments are different between Python2/3.
#if PYTHON_VERSION >= 0x300 && _NUITKA_NATIVE_WCHAR_ARGV == 0
static wchar_t **convertCommandLineParameters(int argc, char **argv) {
    static wchar_t **argv_copy;
    argv_copy = (wchar_t **)malloc(sizeof(wchar_t *) * argc);
    assert(argv_copy != NULL);

    // Temporarily disable locale for conversions to not use it.
    char *old_locale = strdup(setlocale(LC_ALL, NULL));
    assert(old_locale != NULL);
    setlocale(LC_ALL, "");

    for (int i = 0; i < argc; i++) {
#if PYTHON_VERSION >= 0x350
        // On Python 3.7 the "Py_UTF8Mode" global set above is used, on
        // Python 3.8+ the pre-initialization has applied it already.
        argv_copy[i] = Py_DecodeLocale(argv[i], NULL);
#elif defined(__APPLE__) && PYTHON_VERSION >= 0x300
        argv_copy[i] = _Py_DecodeUTF8_surrogateescape(argv[i], strlen(argv[i]));
#else
        argv_copy[i] = _Py_char2wchar(argv[i], NULL);
#endif

        assert(argv_copy[i]);
    }

    setlocale(LC_ALL, old_locale);
    free(old_locale);

    return argv_copy;
}
#endif

#if _DEBUG_REFCOUNTS
static void PRINT_REFCOUNTS(void) {
    // spell-checker: ignore Asend,Athrow

    PRINT_STRING("REFERENCE counts at program end:\n");
    PRINT_STRING("active | allocated | released\n");
    PRINT_FORMAT("Compiled Functions: %d | %d | %d (module/class ownership may occur)\n",
                 count_active_Nuitka_Function_Type, count_allocated_Nuitka_Function_Type,
                 count_released_Nuitka_Function_Type);
    PRINT_FORMAT("Compiled Methods: %d | %d | %d (instance ownership may occur)\n", count_active_Nuitka_Method_Type,
                 count_allocated_Nuitka_Method_Type, count_released_Nuitka_Method_Type);
    PRINT_FORMAT("Compiled Generators: %d | %d | %d\n", count_active_Nuitka_Generator_Type,
                 count_allocated_Nuitka_Generator_Type, count_released_Nuitka_Generator_Type);
#if PYTHON_VERSION >= 0x350
    PRINT_FORMAT("Compiled Coroutines: %d | %d | %d\n", count_active_Nuitka_Coroutine_Type,
                 count_allocated_Nuitka_Coroutine_Type, count_released_Nuitka_Coroutine_Type);
    PRINT_FORMAT("Compiled Coroutines Wrappers: %d | %d | %d\n", count_active_Nuitka_CoroutineWrapper_Type,
                 count_allocated_Nuitka_CoroutineWrapper_Type, count_released_Nuitka_CoroutineWrapper_Type);

    PRINT_FORMAT("Compiled Coroutines AIter Wrappers: %d | %d | %d\n", count_active_Nuitka_AIterWrapper_Type,
                 count_allocated_Nuitka_AIterWrapper_Type, count_released_Nuitka_AIterWrapper_Type);
#endif
#if PYTHON_VERSION >= 0x360
    PRINT_FORMAT("Compiled Asyncgen: %d | %d | %d\n", count_active_Nuitka_Asyncgen_Type,
                 count_allocated_Nuitka_Asyncgen_Type, count_released_Nuitka_Asyncgen_Type);
    PRINT_FORMAT("Compiled Asyncgen Wrappers: %d | %d | %d\n", count_active_Nuitka_AsyncgenValueWrapper_Type,
                 count_allocated_Nuitka_AsyncgenValueWrapper_Type, count_released_Nuitka_AsyncgenValueWrapper_Type);
    PRINT_FORMAT("Compiled Asyncgen Asend: %d | %d | %d\n", count_active_Nuitka_AsyncgenAsend_Type,
                 count_allocated_Nuitka_AsyncgenAsend_Type, count_released_Nuitka_AsyncgenAsend_Type);
    PRINT_FORMAT("Compiled Asyncgen Athrow: %d | %d | %d\n", count_active_Nuitka_AsyncgenAthrow_Type,
                 count_allocated_Nuitka_AsyncgenAthrow_Type, count_released_Nuitka_AsyncgenAthrow_Type);
#endif

    PRINT_FORMAT("Compiled Frames: %d | %d | %d (cache usage may occur)\n", count_active_Nuitka_Frame_Type,
                 count_allocated_Nuitka_Frame_Type, count_released_Nuitka_Frame_Type);
    PRINT_FORMAT("Compiled Cells: %d | %d | %d (function ownership may occur)\n", count_active_Nuitka_Cell_Type,
                 count_allocated_Nuitka_Cell_Type, count_released_Nuitka_Cell_Type);
    PRINT_STRING("CACHED counts at program end:\n");
    PRINT_STRING("active | allocated | released | hits\n");
    PRINT_FORMAT("Cached Frames: %d | %d | %d | %d\n", count_active_frame_cache_instances,
                 count_allocated_frame_cache_instances, count_released_frame_cache_instances,
                 count_hit_frame_cache_instances);
}
#endif

#if SYSFLAG_NO_SITE == 1 && !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_SITE_BUILTINS)
static char const *getNoSiteBuiltinNameFromException(PyThreadState *tstate, PyObject *exception_value,
                                                     bool *global_name_error) {
    PyObject *exception_text = BUILTIN_STR_OR_UNICODE1(exception_value);

    if (unlikely(exception_text == NULL)) {
        CLEAR_ERROR_OCCURRED(tstate);
        return NULL;
    }

    char const *message = Nuitka_String_AsString_Unchecked(exception_text);
    char const *missing_name = NULL;

    *global_name_error = false;

    if (strcmp(message, "name 'exit' is not defined") == 0) {
        missing_name = "exit";
    } else if (strcmp(message, "name 'help' is not defined") == 0) {
        missing_name = "help";
    } else if (strcmp(message, "name 'quit' is not defined") == 0) {
        missing_name = "quit";

#if PYTHON_VERSION < 0x300
    } else if (strcmp(message, "global name 'exit' is not defined") == 0) {
        *global_name_error = true;
        missing_name = "exit";
    } else if (strcmp(message, "global name 'help' is not defined") == 0) {
        *global_name_error = true;
        missing_name = "help";
    } else if (strcmp(message, "global name 'quit' is not defined") == 0) {
        *global_name_error = true;
        missing_name = "quit";
#endif
    }

    Py_DECREF(exception_text);

    return missing_name;
}

static PyObject *makeNoSiteBuiltinNameErrorMessage(char const *missing_name, bool global_name_error) {
#if PYTHON_VERSION < 0x300
    char const *message_format =
        global_name_error
            ? "global name '%s' is not defined. This standalone program was created with "
              "'--python-flag=no_site', which omits 'site' module built-ins like 'exit' and 'help'. "
              "Disable with '--no-deployment-flag=site-builtins'."
            : "name '%s' is not defined. This standalone program was created with '--python-flag=no_site', "
              "which omits 'site' module built-ins like 'exit' and 'help'. Disable with "
              "'--no-deployment-flag=site-builtins'.";
#else
    assert(global_name_error == false);

    char const *message_format =
        "name '%s' is not defined. This standalone program was created with '--python-flag=no_site', "
        "which omits 'site' module built-ins like 'exit' and 'help'. Disable with "
        "'--no-deployment-flag=site-builtins'.";
#endif

    return Nuitka_String_FromFormat(message_format, missing_name);
}

static void raiseReplacementNameError(PyThreadState *tstate, struct Nuitka_ExceptionPreservationItem *exception_state,
                                      PyObject *exception_arg) {
#if PYTHON_VERSION < 0x3c0
    NORMALIZE_EXCEPTION_STATE(tstate, exception_state);
#endif

    struct Nuitka_ExceptionPreservationItem new_exception_state;
    PyTracebackObject *traceback = Nuitka_ExceptionState_GetTracebackRef(exception_state);
    SET_EXCEPTION_PRESERVATION_STATE_FROM_ARGS(tstate, &new_exception_state, PyExc_NameError, exception_arg, traceback);
    Py_XDECREF(traceback);
    Py_INCREF_IMMORTAL(PyExc_NameError);

    RESTORE_ERROR_OCCURRED_STATE(tstate, &new_exception_state);
}
#endif

#if _NUITKA_DLL_MODE && !defined(_NUITKA_ONEFILE_DLL_MODE)
// CPython's "PyErr_PrintEx" terminates the whole process via "Py_Exit" when
// "PyExc_SystemExit" is active, so extract the status and print any non-integer
// payload without exiting the host process.
static int handleSystemExitWithoutProcessExit(PyThreadState *tstate) {
    struct Nuitka_ExceptionPreservationItem exception_state;
    FETCH_ERROR_OCCURRED_STATE(tstate, &exception_state);

#if PYTHON_VERSION < 0x3c0
    NORMALIZE_EXCEPTION_STATE(tstate, &exception_state);
#endif

    PyObject *code_value = exception_state.exception_value;
    PyObject *extracted_code = NULL;

    if (code_value != NULL && PyExceptionInstance_Check(code_value)) {
        extracted_code = PyObject_GetAttrString(code_value, "code");
        if (extracted_code != NULL) {
            code_value = extracted_code;
        } else {
            CLEAR_ERROR_OCCURRED(tstate);
        }
    }

    int exit_code;

    if (code_value == NULL || code_value == Py_None) {
        exit_code = 0;
    } else if (
#if PYTHON_VERSION < 0x300
        PyInt_Check(code_value) || PyLong_Check(code_value)
#else
        PyLong_Check(code_value)
#endif
    ) {
        exit_code = (int)PyLong_AsLong(code_value);
        DROP_ERROR_OCCURRED(tstate);
    } else {
        PyObject *stdout_file = Nuitka_SysGetObject("stdout");
        if (stdout_file != NULL && stdout_file != Py_None) {
            PyObject *flush_result = PyObject_CallMethod(stdout_file, (char *)"flush", NULL);
            if (flush_result == NULL) {
                CLEAR_ERROR_OCCURRED(tstate);
            } else {
                Py_DECREF(flush_result);
            }
        }

        PyObject *stderr_file = Nuitka_SysGetObject("stderr");
        if (stderr_file != NULL && stderr_file != Py_None) {
            PyFile_WriteObject(code_value, stderr_file, Py_PRINT_RAW);
        } else {
            PyObject_Print(code_value, stderr, Py_PRINT_RAW);
            fflush(stderr);
        }

        PySys_WriteStderr("\n");
        DROP_ERROR_OCCURRED(tstate);

        exit_code = 1;
    }

    Py_XDECREF(extracted_code);
    RELEASE_ERROR_OCCURRED_STATE(&exception_state);

    return exit_code;
}
#endif

static int HANDLE_PROGRAM_EXIT(PyThreadState *tstate) {
#if _DEBUG_REFCOUNTS
    PRINT_REFCOUNTS();
#endif

    int exit_code;

    if (HAS_ERROR_OCCURRED(tstate)) {
#if _NUITKA_DLL_MODE && !defined(_NUITKA_ONEFILE_DLL_MODE)
        if (EXCEPTION_MATCH_BOOL_SINGLE(tstate, GET_ERROR_OCCURRED(tstate), PyExc_SystemExit)) {
            return handleSystemExitWithoutProcessExit(tstate);
        }
#endif
#if PYTHON_VERSION >= 0x380
        // Since Python 3.8, CPython reports an unhandled KeyboardInterrupt
        // like a SIGINT driven exit, or "STATUS_CONTROL_C_EXIT" on Windows.
        bool is_keyboard_interrupt =
            EXCEPTION_MATCH_BOOL_SINGLE(tstate, GET_ERROR_OCCURRED(tstate), PyExc_KeyboardInterrupt);
#endif

        // TODO: Clarify which versions this applies to still
#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x3c0
        /* Remove the frozen importlib traceback part, which would not be compatible. */

        while (tstate->curexc_traceback) {
            PyTracebackObject *tb = (PyTracebackObject *)tstate->curexc_traceback;
            PyFrameObject *frame = tb->tb_frame;

            PyObject *filename = Nuitka_Frame_GetCodeObject(frame)->co_filename;

            if (Nuitka_Unicode_CompareWithASCIIString(filename, "<frozen importlib._bootstrap>") == 0) {
                tstate->curexc_traceback = (PyObject *)tb->tb_next;
                // Process is exiting, not releasing the old head frame
                // here is acceptable.
                Py_XINCREF(tb->tb_next);

                continue;
            }

            break;
        }

#endif

#if !defined(_NUITKA_DEPLOYMENT_MODE)
#if PYTHON_VERSION < 0x3c0
        PyObject *exception_value = tstate->curexc_value;
#else
        PyObject *exception_value = tstate->current_exception;
#endif

        if (exception_value != NULL) {
            PyTypeObject *exception_type = Py_TYPE(exception_value);
            char const *exception_name = exception_type->tp_name;

            if (unlikely(strcmp(exception_name, "DistributionNotFound") == 0)
#if SYSFLAG_NO_SITE == 1 && !defined(_NUITKA_NO_DEPLOYMENT_SITE_BUILTINS)
                || strcmp(exception_name, "NameError") == 0
#endif
            ) {
                struct Nuitka_ExceptionPreservationItem saved_exception;
                FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

                if (unlikely(strcmp(exception_name, "DistributionNotFound") == 0)) {
                    PyObject *exception_arg = PyUnicode_FromFormat("\
Nuitka: Distribution metadata not found, use --include-distribution-metadata to avoid '%R' \
and for 3rd party packages doing it, please raise a Nuitka issue so we can make this be \
included by default",
                                                                   saved_exception.exception_value);

                    CHECK_OBJECT(exception_arg);

                    raiseReplacementRuntimeError(tstate, &saved_exception, exception_arg);
#if SYSFLAG_NO_SITE == 1 && !defined(_NUITKA_NO_DEPLOYMENT_SITE_BUILTINS)
                } else {
                    bool global_name_error = false;
                    char const *missing_name =
                        getNoSiteBuiltinNameFromException(tstate, saved_exception.exception_value, &global_name_error);

                    if (missing_name != NULL) {
                        PyObject *exception_arg = makeNoSiteBuiltinNameErrorMessage(missing_name, global_name_error);
                        CHECK_OBJECT(exception_arg);

                        raiseReplacementNameError(tstate, &saved_exception, exception_arg);
                    } else {
                        RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);
                    }
#endif
                }
            }
        }
#endif
        // NUITKA_FINALIZE_PROGRAM(tstate);

        PyErr_PrintEx(0);

#if PYTHON_VERSION >= 0x380
#if defined(_WIN32)
        exit_code = is_keyboard_interrupt ? (int)0xC000013A : 1;
#else
        exit_code = is_keyboard_interrupt ? 128 + SIGINT : 1;
#endif
#else
        exit_code = 1;
#endif
    } else {
        exit_code = 0;
    }

    return exit_code;
}

#if _NUITKA_STANDALONE_MODE
static PyObject *EXECUTE_MAIN_MODULE_ENTRY(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry) {
    if (entry == NULL || entry->m_import_module == NULL) {
        RAISE_IMPORT_ERROR_STR(tstate, "startup module is not included");
        return NULL;
    }

    return entry->m_import_module(tstate, entry, NULL);
}

#else
static PyObject *EXECUTE_MAIN_MODULE_BY_NAME(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                             char const *module_name, bool is_package) {
    if (entry != NULL && entry->m_import_module != NULL) {
        return entry->m_import_module(tstate, entry, NULL);
    }

    if (is_package) {
        char const *w = module_name;

        for (;;) {
            char const *s = strchr(w, '.');

            if (s == NULL) {
                break;
            }

            w = s + 1;

            char buffer[1024];
            memset(buffer, 0, sizeof(buffer));
            memcpy(buffer, module_name, s - module_name);

            PyObject *result = IMPORT_EMBEDDED_MODULE(tstate, buffer, false);

            if (HAS_ERROR_OCCURRED(tstate)) {
                Py_XDECREF(result);
                return NULL;
            }

            Py_XDECREF(result);
        }
    }

    return IMPORT_EMBEDDED_MODULE(tstate, module_name, false);
}
#endif

static PyObject *EXECUTE_MAIN_MODULE(PyThreadState *tstate, struct Nuitka_MetaPathBasedLoaderEntry const *entry,
                                     char const *module_name, bool is_package) {
    // NUITKA_INIT_PROGRAM_LATE(module_name);

#if _NUITKA_STANDALONE_MODE
    return EXECUTE_MAIN_MODULE_ENTRY(tstate, entry);
#else
    return EXECUTE_MAIN_MODULE_BY_NAME(tstate, entry, module_name, is_package);
#endif
}

#if _NUITKA_PLUGIN_WINDOWS_SERVICE_ENABLED
#include "nuitka_windows_service.h"

// Callback from Windows Service logic.
void SvcStartPython(void) {
    PyThreadState *tstate = PyThreadState_GET();

    EXECUTE_MAIN_MODULE(tstate, Nuitka_MainModuleEntry, NUITKA_MAIN_MODULE_NAME, NUITKA_MAIN_IS_PACKAGE_BOOL);

    NUITKA_PRINT_TIMING("SvcStartPython() Python exited.")

    int exit_code = HANDLE_PROGRAM_EXIT(tstate);

    // TODO: Log exception and call ReportSvcStatus

    NUITKA_PRINT_TIMING("SvcStartPython(): Calling Py_Exit.");
    Py_Exit(exit_code);
}

void SvcStopPython(void) { PyErr_SetInterrupt(); }

#endif

static bool is_multiprocessing_fork = false;
static bool is_multiprocessing_forkserver = false;
static int multiprocessing_forkserver_fd1 = -1;
static int multiprocessing_forkserver_fd2 = -1;
#if PYTHON_VERSION >= 0x3e0
static int multiprocessing_forkserver_authkey_fd = -1;
static int multiprocessing_forkserver_argv_offset = -1;
#endif

static int multiprocessing_resource_tracker_arg = -1;
static char const *multiprocessing_tracker_module_name = NULL;

#ifdef _WIN32
static bool is_joblib_popen_loky_win32 = false;
static int loky_joblib_pipe_handle_arg = 0;
static int loky_joblib_parent_pid_arg = 0;
#else
static bool is_joblib_popen_loky_posix = false;
#endif

static int loky_resource_tracker_arg = -1;

static bool is_anyio_to_process = false;

static bool command_line_parameters_set = false;

#if _NUITKA_NATIVE_WCHAR_ARGV == 0
static void setCommandLineParameters(int argc, char **argv) {
#else
static void setCommandLineParameters(int argc, wchar_t **argv) {
#endif
#ifdef _NUITKA_DEBUG_SELF_FORKING
#if _NUITKA_NATIVE_WCHAR_ARGV == 0
    printf("Command line: ");
    for (int i = 0; i < argc; i++) {
        if (i != 0) {
            printf(" ");
        }
        printf("'%s'", argv[i]);
    }
    printf("\n");
#else
    wprintf(L"Command line: '%lS' %d\n", GetCommandLineW(), argc);
#endif
#endif

    for (int i = 1; i < argc; i++) {
        if ((i + 1 < argc) && (strcmpFilename(argv[i], FILENAME_EMPTY_STR "--multiprocessing-fork")) == 0) {
            is_multiprocessing_fork = true;
            break;
        }

        if ((i + 1 < argc) && (strcmpFilename(argv[i], FILENAME_EMPTY_STR "--multiprocessing-resource-tracker")) == 0) {
#if _NUITKA_NATIVE_WCHAR_ARGV == 0
            multiprocessing_resource_tracker_arg = atoi(argv[i + 1]);
#else
            multiprocessing_resource_tracker_arg = _wtoi(argv[i + 1]);
#endif
            multiprocessing_tracker_module_name = "multiprocessing.resource_tracker";
            break;
        }

        if (i == 1) {
#if _NUITKA_PLUGIN_WINDOWS_SERVICE_ENABLED
            if (strcmpFilename(argv[i], FILENAME_EMPTY_STR "install") == 0) {
                NUITKA_PRINT_TRACE("main(): Calling plugin SvcInstall().");

                SvcInstall(_NUITKA_WINDOWS_SERVICE_NAME_WIDE_STRING);
                NUITKA_CANNOT_GET_HERE("main(): SvcInstall must not return");
            }
#endif
        }

        if ((i + 1 < argc) && (strcmpFilename(argv[i], FILENAME_EMPTY_STR "-c") == 0)) {
            // Make parameter variable to allow strip of potential imports.
            filename_char_t const *cmd_arg = argv[i + 1];

            // Newer Python versions added this for forkserver, but lets do it
            // for all, just in case this gets added some more.
            if (strncmpFilename(cmd_arg, FILENAME_EMPTY_STR "import sys; ", 12) == 0) {
                cmd_arg += 12;
            }

            // The multiprocessing resource tracker can launch like this.
            if (scanFilename(cmd_arg, FILENAME_EMPTY_STR "from multiprocessing.resource_tracker import main; main(%i)",
                             &multiprocessing_resource_tracker_arg) == 1 ||
                scanFilename(cmd_arg, FILENAME_EMPTY_STR "from multiprocessing.resource_tracker import main;main(%i)",
                             &multiprocessing_resource_tracker_arg) == 1) {
                multiprocessing_tracker_module_name = "multiprocessing.resource_tracker";
                break;
            }

            // Older Python versions still launch the semaphore tracker like this.
            if (scanFilename(cmd_arg, FILENAME_EMPTY_STR "from multiprocessing.semaphore_tracker import main; main(%i)",
                             &multiprocessing_resource_tracker_arg) == 1 ||
                scanFilename(cmd_arg, FILENAME_EMPTY_STR "from multiprocessing.semaphore_tracker import main;main(%i)",
                             &multiprocessing_resource_tracker_arg) == 1) {
                multiprocessing_tracker_module_name = "multiprocessing.semaphore_tracker";
                break;
            }

            // The joblib loky resource tracker is launched like this.
            if (scanFilename(cmd_arg,
                             FILENAME_EMPTY_STR
                             "from joblib.externals.loky.backend.resource_tracker import main; main(%i, False)",
                             &loky_resource_tracker_arg)) {
                break;
            }

#if PYTHON_VERSION < 0x3e0
            if (scanFilename(cmd_arg,
                             FILENAME_EMPTY_STR
                             "from multiprocessing.forkserver import main; main(%i, %i, ['__main__'],",
                             &multiprocessing_forkserver_fd1, &multiprocessing_forkserver_fd2)) {
                is_multiprocessing_forkserver = true;
                break;
            }
#else
            if (scanFilename(cmd_arg,
                             FILENAME_EMPTY_STR
                             "from multiprocessing.forkserver import main; main(%i, %i, ['__main__']",
                             &multiprocessing_forkserver_fd1, &multiprocessing_forkserver_fd2)) {
                filename_char_t const *authkey_arg = findFilenameSubstring(cmd_arg, FILENAME_EMPTY_STR "'authkey_r': ");

                if (authkey_arg != NULL) {
                    if (scanFilename(authkey_arg, FILENAME_EMPTY_STR "'authkey_r': %i",
                                     &multiprocessing_forkserver_authkey_fd) != 1) {
                        multiprocessing_forkserver_authkey_fd = -1;
                    }
                }

                // The args after the command are the ones of the parent process,
                // remove our own "-c" invocation from "sys.argv" later.
                multiprocessing_forkserver_argv_offset = i + 2;

                is_multiprocessing_forkserver = true;
                break;
            }
#endif

#if defined(_WIN32)
            if (strcmpFilename(cmd_arg, FILENAME_EMPTY_STR
                               "from joblib.externals.loky.backend.popen_loky_win32 import main; main()") == 0) {
                is_joblib_popen_loky_win32 = true;
                break;
            }

            if (scanFilename(cmd_arg,
                             FILENAME_EMPTY_STR "from joblib.externals.loky.backend.popen_loky_win32 import main; "
                                                "main(pipe_handle=%i, parent_pid=%i)",
                             &loky_joblib_pipe_handle_arg, &loky_joblib_parent_pid_arg)) {
                is_joblib_popen_loky_win32 = true;
                break;
            }

#endif
        }

        if ((i + 1 < argc) && (strcmpFilename(argv[i], FILENAME_EMPTY_STR "-m") == 0)) {
#if !defined(_WIN32)
            // The joblib loky posix popen is launching like this.
            if (strcmpFilename(argv[i + 1], FILENAME_EMPTY_STR "joblib.externals.loky.backend.popen_loky_posix") == 0) {
                is_joblib_popen_loky_posix = true;
                break;
            }
#endif

            // The anyio.to_process module is launching like this.
            if (strcmpFilename(argv[i + 1], FILENAME_EMPTY_STR "anyio.to_process") == 0) {
                is_anyio_to_process = true;
                break;
            }
        }

#if !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_SELF_EXECUTION)
        if ((i + 1 < argc) && ((strcmpFilename(argv[i], FILENAME_EMPTY_STR "-c") == 0) ||
                               (strcmpFilename(argv[i], FILENAME_EMPTY_STR "-m") == 0))) {
            fprintf(stderr,
                    "Error, the program tried to call itself with '" FILENAME_FORMAT_STR
                    "' argument: '" FILENAME_FORMAT_STR "'. Disable with "
                    "'--no-deployment-flag=self-execution'.\n",
                    argv[i], argv[i + 1]);
            exit(2);
        }
#endif
    }
}

#if _NUITKA_ONEFILE_MODE && !_NUITKA_DLL_MODE

static long onefile_ppid;

#if defined(_WIN32)
static DWORD WINAPI doOnefileParentMonitoring(LPVOID lpParam) {
    NUITKA_PRINT_TRACE("Onefile parent monitoring starts.");

    for (;;) {
        Sleep(1000);

        HANDLE handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, onefile_ppid);

        if (handle == NULL) {
            if (GetLastError() == ERROR_INVALID_PARAMETER) {
                break;
            } else {
                continue;
            }
        } else {
            DWORD ret = WaitForSingleObject(handle, 0);

            CloseHandle(handle);

            if (ret == WAIT_OBJECT_0) {
                break;
            }
        }
    }

    NUITKA_PRINT_TRACE("Onefile parent monitoring causes KeyboardInterrupt.");
    PyErr_SetInterrupt();

    Sleep(_NUITKA_ONEFILE_CHILD_GRACE_TIME_INT);

    NUITKA_PRINT_TRACE("Onefile parent monitoring hard kills after ignored KeyboardInterrupt.");
    ExitProcess(1);

    return 0;
}
#else
static void *doOnefileParentMonitoring(void *arg) {
    NUITKA_PRINT_TRACE("Onefile parent monitoring starts.");

    for (;;) {
        sleep(1);

        if (kill(onefile_ppid, 0) == -1 && errno == ESRCH) {
            break;
        }
    }

    NUITKA_PRINT_TRACE("Onefile parent monitoring causes KeyboardInterrupt.");
    PyErr_SetInterrupt();

    usleep(_NUITKA_ONEFILE_CHILD_GRACE_TIME_INT * 1000);

    NUITKA_PRINT_TRACE("Onefile parent monitoring hard kills after ignored KeyboardInterrupt.");
    _exit(1);

    return NULL;
}
#endif
#endif

#if defined(_WIN32) && PYTHON_VERSION < 0x300
static char **getCommandLineToArgvA(char *lpCmdline) {
    char *s = lpCmdline;

    int argc = 1;

    if (*s == '"') {
        s++;

        while (*s != 0) {
            if (*s++ == '"') {
                break;
            }
        }
    } else {
        while (*s != 0 && *s != ' ' && *s != '\t') {
            s++;
        }
    }

    while (*s == ' ' || *s == '\t') {
        s++;
    }

    if (*s != 0) {
        argc++;
    }

    int quote_count = 0;
    int slash_count = 0;

    while (*s != 0) {
        if ((*s == ' ' || *s == '\t') && quote_count == 0) {
            while (*s == ' ' || *s == '\t') {
                s++;
            }

            if (*s != 0) {
                argc++;
            }
            slash_count = 0;
        } else if (*s == '\\') {
            slash_count++;
            s++;
        } else if (*s == '"') {
            if ((slash_count & 1) == 0) {
                quote_count++;
            }

            slash_count = 0;
            s++;

            while (*s == '"') {
                quote_count++;
                s++;
            }

            quote_count = quote_count % 3;

            if (quote_count == 2) {
                quote_count = 0;
            }
        } else {
            slash_count = 0;
            s++;
        }
    }

    char **argv = (char **)malloc((argc + 1) * sizeof(char *) + (strlen(lpCmdline) + 1));
    assert(argv);

    char *cmdline = (char *)(argv + argc + 1);
    strcpy(cmdline, lpCmdline);

    argv[0] = cmdline;
    argc = 1;

    char *d = cmdline;

    if (*d == '"') {
        s = d + 1;

        while (*s != 0) {
            if (*s == '"') {
                s++;
                break;
            }

            *d++ = *s++;
        }
    } else {
        while (*d && *d != ' ' && *d != '\t') {
            d++;
        }

        s = d;

        if (*s) {
            s++;
        }
    }

    *d++ = 0;

    while (*s == ' ' || *s == '\t') {
        s++;
    }

    if (*s == 0) {
        argv[argc] = NULL;
        return argv;
    }

    argv[argc++] = d;
    quote_count = 0;
    slash_count = 0;

    while (*s != 0) {
        if ((*s == ' ' || *s == '\t') && quote_count == 0) {
            *d++ = 0;
            slash_count = 0;

            do {
                s++;
            } while (*s == ' ' || *s == '\t');

            if (*s) {
                argv[argc++] = d;
            }

        } else if (*s == '\\') {
            *d++ = *s++;
            slash_count++;
        } else if (*s == '"') {
            if ((slash_count & 1) == 0) {
                d -= slash_count / 2;
                quote_count++;
            } else {
                d = d - slash_count / 2 - 1;
                *d++ = '"';
            }
            s++;
            slash_count = 0;

            while (*s == '"') {
                if (++quote_count == 3) {
                    *d++ = '"';
                    quote_count = 0;
                }
                s++;
            }
            if (quote_count == 2) {
                quote_count = 0;
            }
        } else {
            *d++ = *s++;
            slash_count = 0;
        }
    }

    *d = '\0';
    argv[argc] = NULL;

    return argv;
}
#endif

// Disable wild card expansion for MinGW64, spell-checker: ignore _dowildcard
#if defined(__MINGW64__) || defined(__MINGW32__)
int _dowildcard = 0;
#endif

#ifdef _WIN32
static HANDLE getPythonFileHandle(PyThreadState *tstate, PyObject *file_handle, PyObject **msvcrt_module) {
    PyObject *file_no_value = CALL_METHOD_NO_ARGS(tstate, file_handle, const_str_plain_fileno);

    if (unlikely(file_no_value == NULL)) {
        return INVALID_HANDLE_VALUE;
    }

#if defined(__MINGW32__)
    // MinGW and CPython can use different C runtimes and therefore different
    // file descriptor tables. Query the one that owns the Python file object.
    if (*msvcrt_module == NULL) {
        PyObject *module_name = Nuitka_String_FromString("msvcrt");
        if (unlikely(module_name == NULL)) {
            Py_DECREF(file_no_value);
            return INVALID_HANDLE_VALUE;
        }

        *msvcrt_module = IMPORT_MODULE1(tstate, module_name);
        Py_DECREF(module_name);

        if (unlikely(*msvcrt_module == NULL)) {
            Py_DECREF(file_no_value);
            return INVALID_HANDLE_VALUE;
        }
    }

    PyObject *method_name = Nuitka_String_FromString("get_osfhandle");
    if (unlikely(method_name == NULL)) {
        Py_DECREF(file_no_value);
        return INVALID_HANDLE_VALUE;
    }

    PyObject *handle_value = CALL_METHOD_WITH_SINGLE_ARG(tstate, *msvcrt_module, method_name, file_no_value);
    Py_DECREF(method_name);
    Py_DECREF(file_no_value);

    if (unlikely(handle_value == NULL)) {
        return INVALID_HANDLE_VALUE;
    }

    // msvcrt.get_osfhandle uses PyLong_FromVoidPtr; preserve the full HANDLE.
    HANDLE os_handle = (HANDLE)PyLong_AsVoidPtr(handle_value);
    Py_DECREF(handle_value);

    return os_handle;
#else
    int overflow;
    long file_number = Nuitka_PyLong_AsLongAndOverflow(file_no_value, &overflow);
    Py_DECREF(file_no_value);

    if (unlikely(file_number < 0 || overflow != 0)) {
        return INVALID_HANDLE_VALUE;
    }

    return (HANDLE)_get_osfhandle((int)file_number);
#endif
}

static void setStdFileHandleNumber(PyThreadState *tstate, DWORD std_handle_id, PyObject *file_handle,
                                   PyObject **msvcrt_module) {
    if (std_handle_id == STD_INPUT_HANDLE) {
        return;
    }

    struct Nuitka_ExceptionPreservationItem saved_exception;
    FETCH_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    HANDLE os_handle = getPythonFileHandle(tstate, file_handle, msvcrt_module);

    CLEAR_ERROR_OCCURRED(tstate);
    RESTORE_ERROR_OCCURRED_STATE(tstate, &saved_exception);

    if (os_handle != INVALID_HANDLE_VALUE && os_handle != NULL && os_handle != (HANDLE)(intptr_t)-2) {
        SetStdHandle(std_handle_id, os_handle);
    }
}
#endif

static bool shallSetStandardHandleToNull(char const *name) {
#if NUITKA_FORCED_STDOUT_NULL_BOOL
    if (strcmp(name, "stdout") == 0) {
        return true;
    }
#endif

#if NUITKA_FORCED_STDERR_NULL_BOOL
    if (strcmp(name, "stderr") == 0) {
        return true;
    }
#elif defined(NUITKA_FORCED_STDERR_PATH) || defined(NUITKA_FORCED_STDERR_NONE_BOOL)
    if (strcmp(name, "stderr") == 0) {
        return false;
    }
#endif

#if _NUITKA_DLL_MODE
    return false;
#endif

#if !defined(_WIN32)
    // CPython leaves "sys.stdin" as None when file descriptor 0 is closed.
    // Replacing that with "/dev/null" changes the behavior of child processes,
    // which e.g. multiprocessing relies on, so keep it closed on POSIX.
    if (strcmp(name, "stdin") == 0) {
        return false;
    }
#endif

    PyObject *sys_std_handle = Nuitka_SysGetObject(name);
    if (sys_std_handle == NULL || sys_std_handle == Py_None) {
        return true;
    }

    return false;
}

static void setStdinHandle(PyThreadState *tstate, PyObject *stdin_file, PyObject **msvcrt_module) {

    CHECK_OBJECT(stdin_file);
    Nuitka_SysSetObject("stdin", stdin_file);

#ifdef _WIN32
    setStdFileHandleNumber(tstate, STD_INPUT_HANDLE, stdin_file, msvcrt_module);
#endif
}

static void setStdoutHandle(PyThreadState *tstate, PyObject *stdout_file, PyObject **msvcrt_module) {
    CHECK_OBJECT(stdout_file);
    Nuitka_SysSetObject("stdout", stdout_file);

#ifdef _WIN32
    setStdFileHandleNumber(tstate, STD_OUTPUT_HANDLE, stdout_file, msvcrt_module);
#endif
}

static void setStderrHandle(PyThreadState *tstate, PyObject *stderr_file, PyObject **msvcrt_module) {
    CHECK_OBJECT(stderr_file);

    Nuitka_SysSetObject("stderr", stderr_file);

#ifdef _WIN32
    setStdFileHandleNumber(tstate, STD_ERROR_HANDLE, stderr_file, msvcrt_module);
#endif
}

#if NUITKA_STANDARD_HANDLES_EARLY == 0
#if defined(NUITKA_FORCED_STDOUT_PATH) || defined(NUITKA_FORCED_STDERR_PATH)
#ifdef _WIN32
static PyObject *getExpandedTemplatePath(wchar_t const *template_path) {
    wchar_t filename_buffer[1024];
    bool res = expandTemplatePathW(filename_buffer, template_path, sizeof(filename_buffer) / sizeof(wchar_t));

    if (res == false) {
        puts("Error, couldn't expand pattern:");
        abort();
    }

    return NuitkaUnicode_FromWideChar(filename_buffer, -1);
}
#else
static PyObject *getExpandedTemplatePath(char const *template_path) {
    char filename_buffer[1024];
    bool res = expandTemplatePath(filename_buffer, template_path, sizeof(filename_buffer));

    if (res == false) {
        printf("Error, couldn't expand pattern: %s\n", template_path);
        abort();
    }

    return Nuitka_String_FromString(filename_buffer);
}
#endif
#endif
#endif

static void setInputOutputHandles(PyThreadState *tstate) {
    // Lazily keep the Python CRT module for this initialization only.
    PyObject *msvcrt_module = NULL;

    // We support disabling the stdout/stderr through options as well as
    // building for GUI on Windows, which has inputs disabled by default, this
    // code repairs that by setting or forcing them to "os.devnull"
    // input/outputs

    // This defaults to "utf-8" internally. We may add an argument of use
    // platform ones in the future.
    PyObject *encoding = NULL;

// Reconfigure stdout for line buffering, for mixing traces and Python IO
// better, and force it to utf-8, it often becomes platform IO for no good
// reason.
#if NUITKA_STANDARD_HANDLES_EARLY == 1 && PYTHON_VERSION >= 0x370
    NUITKA_PRINT_TRACE("setInputOutputHandles(): Early handles.");
#if defined(NUITKA_FORCED_STDOUT_PATH) || defined(NUITKA_FORCED_STDERR_PATH)
    PyObject *args = MAKE_DICT_EMPTY(tstate);

    DICT_SET_ITEM1_INFALLIBLE(tstate, args, const_str_plain_encoding, Nuitka_String_FromString("utf-8"));
    DICT_SET_ITEM_INFALLIBLE(tstate, args, const_str_plain_line_buffering, Py_True);

#if defined(NUITKA_FORCED_STDOUT_PATH)
    NUITKA_PRINT_TRACE("setInputOutputHandles(): Forced stdout update.");
    {
        PyObject *sys_stdout = Nuitka_SysGetObject("stdout");

        PyObject *method = LOOKUP_ATTRIBUTE(tstate, sys_stdout, const_str_plain_reconfigure);
        if (method == NULL) {
            DROP_ERROR_OCCURRED(tstate);
        } else {
            CHECK_OBJECT(method);

            PyObject *result = CALL_FUNCTION_WITH_KW_ARGS(tstate, method, args);
            Py_DECREF(method);

            Py_XDECREF(result);
        }
    }
#endif

#if defined(NUITKA_FORCED_STDERR_PATH)
    NUITKA_PRINT_TRACE("setInputOutputHandles(): Forced stderr update.");
    {
        PyObject *sys_stderr = Nuitka_SysGetObject("stderr");
        PyObject *method = LOOKUP_ATTRIBUTE(tstate, sys_stderr, const_str_plain_reconfigure);
        if (method == NULL) {
            DROP_ERROR_OCCURRED(tstate);
        } else {
            CHECK_OBJECT(method);

            PyObject *result = CALL_FUNCTION_WITH_KW_ARGS(tstate, method, args);
            Py_DECREF(method);

            Py_XDECREF(result);
        }
    }
#endif

    Py_DECREF(args);
#endif

    NUITKA_PRINT_TRACE("setInputOutputHandles(): Done with early handles.");
#endif

#if NUITKA_STANDARD_HANDLES_EARLY == 0
    NUITKA_PRINT_TRACE("setInputOutputHandles(): Late handles.");
#if defined(NUITKA_FORCED_STDOUT_PATH)
    {
#if defined(_WIN32)
        PyObject *filename = getExpandedTemplatePath(L"" NUITKA_FORCED_STDOUT_PATH);
#else
        PyObject *filename = getExpandedTemplatePath(NUITKA_FORCED_STDOUT_PATH);
#endif
        PyObject *stdout_file = BUILTIN_OPEN_SIMPLE(tstate, filename, "w", SYSFLAG_UNBUFFERED != 1, encoding);
        if (unlikely(stdout_file == NULL)) {
            PyErr_PrintEx(1);
            Py_Exit(1);
        }

        setStdoutHandle(tstate, stdout_file, &msvcrt_module);
    }
#endif

#if defined(NUITKA_FORCED_STDERR_PATH)
    {
#ifdef _WIN32
        PyObject *filename = getExpandedTemplatePath(L"" NUITKA_FORCED_STDERR_PATH);
#else
        PyObject *filename = getExpandedTemplatePath(NUITKA_FORCED_STDERR_PATH);
#endif
        PyObject *stderr_file = BUILTIN_OPEN_SIMPLE(tstate, filename, "w", false, encoding);
        if (unlikely(stderr_file == NULL)) {
            PyErr_PrintEx(1);
            Py_Exit(1);
        }

        setStderrHandle(tstate, stderr_file, &msvcrt_module);
    }
#endif
#endif

    {
#if defined(_WIN32)
        PyObject *devnull_filename = Nuitka_String_FromString("NUL:");
#else
        PyObject *devnull_filename = Nuitka_String_FromString("/dev/null");
#endif

        NUITKA_PRINT_TRACE("setInputOutputHandles(): Considering stdin.");

        if (shallSetStandardHandleToNull("stdin")) {
            NUITKA_PRINT_TRACE("setInputOutputHandles(): Set stdin to NULL file.");

            // CPython core requires stdin to be buffered due to methods usage, and it won't matter
            // here much.
            PyObject *stdin_file = BUILTIN_OPEN_SIMPLE(tstate, devnull_filename, "r", true, encoding);
            CHECK_OBJECT(stdin_file);

            setStdinHandle(tstate, stdin_file, &msvcrt_module);
        }

        NUITKA_PRINT_TRACE("setInputOutputHandles(): Considering stdout.");

        if (shallSetStandardHandleToNull("stdout")) {
            NUITKA_PRINT_TRACE("setInputOutputHandles(): Set stdout to NULL file.");

            PyObject *stdout_file = BUILTIN_OPEN_SIMPLE(tstate, devnull_filename, "w", false, encoding);
            CHECK_OBJECT(stdout_file);

            setStdoutHandle(tstate, stdout_file, &msvcrt_module);
        }

        NUITKA_PRINT_TRACE("setInputOutputHandles(): Considering stderr.");

        if (shallSetStandardHandleToNull("stderr")) {
            NUITKA_PRINT_TRACE("setInputOutputHandles(): Set stderr to NULL file.");

            PyObject *stderr_file = BUILTIN_OPEN_SIMPLE(tstate, devnull_filename, "w", false, encoding);
            CHECK_OBJECT(stderr_file);

            setStderrHandle(tstate, stderr_file, &msvcrt_module);
        }

        Py_DECREF(devnull_filename);
    }

#if NUITKA_FORCED_STDOUT_NONE_BOOL
    NUITKA_PRINT_TRACE("setInputOutputHandles(): Forcing stdout to None.");
    setStdoutHandle(tstate, Py_None, &msvcrt_module);
#endif

#if NUITKA_FORCED_STDERR_NONE_BOOL
    NUITKA_PRINT_TRACE("setInputOutputHandles(): Forcing stderr to None.");
    setStderrHandle(tstate, Py_None, &msvcrt_module);
#endif

    Py_XDECREF(msvcrt_module);
    Py_XDECREF(encoding);
}

static void Nuitka_Py_Initialize(void) {
    // This dead code is a good spot to put this code that is just intended to
    // for linking this API in.
#if !defined(_WIN32) && PYTHON_VERSION >= 0x3d0
    if (orig_argc == -1) {
        _PyInterpreterConfig_AsDict(NULL);
    }
#endif

#if PYTHON_VERSION < 0x380 || defined(_NUITKA_EXPERIMENTAL_OLD_PY_INITIALIZE)
    Py_Initialize();
#else
#if PYTHON_VERSION < 0x3d0
    PyStatus status = _PyRuntime_Initialize();
    if (unlikely(status._type != 0)) {
        Py_ExitStatusException(status);
    }
    NUITKA_MAY_BE_UNUSED _PyRuntimeState *runtime = &_PyRuntime;
    assert(!runtime->initialized);
#else
    PyStatus status;
#endif

    PyConfig config;
    _PyConfig_InitCompatConfig(&config);

#if PYTHON_VERSION >= 0x400
    // Python 3.16 removed the global variables that the compatibility
    // configuration used to read, so set these values in the configuration.
    config.parser_debug = 0;
    config.inspect = 0;
    config.interactive = 0;
    config.optimization_level = SYSFLAG_OPTIMIZE;
    config.write_bytecode = SYSFLAG_DONTWRITEBYTECODE ? 0 : 1;
    config.user_site_directory = SYSFLAG_NO_SITE ? 0 : 1;
    config.use_environment = 1;
    config.verbose = SYSFLAG_VERBOSE;
    config.bytes_warning = SYSFLAG_BYTES_WARNING;
    config.buffered_stdio = SYSFLAG_UNBUFFERED ? 0 : 1;
#if SYSFLAG_NO_RANDOMIZATION == 1
    config.use_hash_seed = 0;
    config.hash_seed = 0;
#endif

    // This suppresses warnings from getpath.c
    config.pathconfig_warnings = 0;

    // We want to import the "site" module, but only after we finished our own
    // setup. The "site" module import will be the first thing, the main module
    // does.
    config.site_import = 0;
#endif

    assert(orig_argv[0]);
    status = PyConfig_SetArgv(&config, orig_argc, orig_argv);

    if (PyStatus_Exception(status)) {
        Py_ExitStatusException(status);
    }

#if _NUITKA_STANDALONE_MODE
    wchar_t *binary_directory = (wchar_t *)getBinaryDirectoryWideChars(true);

    PyConfig_SetString(&config, &config.executable, orig_argv[0]);
    PyConfig_SetString(&config, &config.prefix, binary_directory);
    PyConfig_SetString(&config, &config.exec_prefix, binary_directory);
    PyConfig_SetString(&config, &config.base_prefix, binary_directory);
    PyConfig_SetString(&config, &config.base_exec_prefix, binary_directory);
    PyConfig_SetString(&config, &config.home, binary_directory);
#if PYTHON_VERSION >= 0x390
    PyConfig_SetString(&config, &config.platlibdir, binary_directory);
#endif

    PyWideStringList_Append(&config.module_search_paths, binary_directory);
    config.module_search_paths_set = 1;
#endif

    // Need to disable frozen modules, Nuitka can handle them better itself.
#if PYTHON_VERSION >= 0x3b0
#if _NUITKA_STANDALONE_MODE
    config.use_frozen_modules = 0;
#else
// Emulate PYTHON_FROZEN_MODULES for accelerated mode, we need to control
// it for controlling things for accelerated binaries too.
#if PYTHON_VERSION >= 0x3b0
    environment_char_t const *frozen_modules_env = getEnvironmentVariable("PYTHON_FROZEN_MODULES");

    if (frozen_modules_env == NULL ||
        (compareEnvironmentString(frozen_modules_env, makeEnvironmentLiteral("off")) == 0)) {
        config.use_frozen_modules = 0;
    }
#endif
#endif
#endif

    config.install_signal_handlers = 1;

    // A deployed program is not a debug target, so turn off the PEP 768 remote
    // debugging, through which another process can attach to it and execute
    // code in it with "sys.remote_exec", unless "--devel-remote-debug" keeps
    // it for our own debugging.
#if PYTHON_VERSION >= 0x3e0 && !defined(_NUITKA_DEVEL_REMOTE_DEBUG)
    config.remote_debug = 0;
#endif

#if PYTHON_VERSION >= 0x3b0 && SYSFLAG_SAFE_PATH == 1
    config.safe_path = 1;
#endif

#if defined(Py_GIL_DISABLED) && SYSFLAG_GIL != -1
    config.enable_gil = SYSFLAG_GIL;
#endif

    NUITKA_PRINT_TIMING("Nuitka_Py_Initialize(): Calling 'Py_InitializeFromConfig'.");

    status = Py_InitializeFromConfig(&config);
    NUITKA_PRINT_TIMING("Nuitka_Py_Initialize(): 'Py_InitializeFromConfig' returned.");

    if (unlikely(status._type != 0)) {
        Py_ExitStatusException(status);
    }

#if _NUITKA_STANDALONE_MODE
    assert(wcscmp(config.exec_prefix, binary_directory) == 0);

// Empty "sys.path" first time, will be revived, but keep it
// short lived.
#if SYSFLAG_ISOLATED
    Nuitka_SysSetObject("path", PyList_New(0));
#endif
#endif

#endif

    // The allocators must be captured after Python initialization, so that
    // allocator configuration done during initialization, e.g. from the
    // "PYTHONMALLOC" environment variable, is respected. This must happen
    // before any generated code runs, which the allocator accessors assert.
#if PYTHON_VERSION >= 0x350 && !defined(_NUITKA_EXPERIMENTAL_DISABLE_ALLOCATORS)
    initNuitkaAllocators();
#endif
}

#include <fcntl.h>

#if NUITKA_STANDARD_HANDLES_EARLY == 1
#if defined(_WIN32)

static void changeStandardHandleTarget(int std_handle_id, FILE *std_handle, filename_char_t const *template_path) {
    filename_char_t filename_buffer[1024];

    bool res =
        expandTemplatePathFilename(filename_buffer, template_path, sizeof(filename_buffer) / sizeof(filename_char_t));

    if (res == false) {
        printf("Error, couldn't expand pattern '" FILENAME_FORMAT_STR "'\n", template_path);
        abort();
    }

    // The CRT may temporarily allocate one of descriptors 0, 1 or 2 and
    // publish or clear its corresponding Win32 standard handle. Preserve
    // unrelated slots, which may have been set independently of the CRT.
    struct {
        DWORD id;
        HANDLE original;
        HANDLE backup;
        bool valid;
    } saved_std_handles[] = {{STD_INPUT_HANDLE, NULL, NULL, false},
                             {STD_OUTPUT_HANDLE, NULL, NULL, false},
                             {STD_ERROR_HANDLE, NULL, NULL, false}};

    for (size_t i = 0; i < sizeof(saved_std_handles) / sizeof(saved_std_handles[0]); i++) {
        if (saved_std_handles[i].id == std_handle_id) {
            continue;
        }

        HANDLE original = GetStdHandle(saved_std_handles[i].id);
        saved_std_handles[i].original = original;

        DWORD flags;
        if (original != NULL && original != INVALID_HANDLE_VALUE && GetHandleInformation(original, &flags)) {
            saved_std_handles[i].valid = true;

            // Usually the original handle stays open. It can also alias the
            // redirected CRT handle, however, which dup2 may close. Keep a
            // backup in that case, preserving whether the handle is inheritable.
            HANDLE backup;
            if (DuplicateHandle(GetCurrentProcess(), original, GetCurrentProcess(), &backup, 0,
                                (flags & HANDLE_FLAG_INHERIT) != 0, DUPLICATE_SAME_ACCESS)) {
                saved_std_handles[i].backup = backup;
            }
        }
    }

    bool is_input = std_handle_id == STD_INPUT_HANDLE;
    int file_number = fileno(std_handle);

    // A valid CRT file descriptor must be retained, even if its Win32 slot is empty.
    if (file_number < 0) {
        FILE *file_handle = _wfreopen(filename_buffer, is_input ? L"rb" : L"wb", std_handle);

        if (file_handle == NULL) {
            perror("_wfreopen");
            abort();
        }

        *std_handle = *file_handle;

        file_number = fileno(std_handle);
        assert(fileno(file_handle) == file_number);

        if (file_number < 0) {
            perror("fileno");
            abort();
        }

        DWORD mode = 0;
        if (GetConsoleMode((HANDLE)_get_osfhandle(file_number), &mode)) {
            exit(66);
        }
    } else {
        HANDLE new_handle =
            CreateFileW(filename_buffer, is_input ? GENERIC_READ : GENERIC_READ | GENERIC_WRITE,
                        FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, is_input ? OPEN_EXISTING : CREATE_ALWAYS, 0, NULL);

        if (new_handle == INVALID_HANDLE_VALUE) {
            printOSErrorMessage("standard handle failed to create", GetLastError());
            abort();
        }

        // _open_osfhandle transfers ownership of the Win32 handle to the CRT descriptor.
        int new_fd = _open_osfhandle((intptr_t)new_handle, is_input ? _O_RDONLY | _O_BINARY : _O_WRONLY | _O_TEXT);

        if (new_fd == -1) {
            perror("_open_osfhandle");
            CloseHandle(new_handle);
            abort();
        }

        if (new_fd != file_number) {
            if (dup2(new_fd, file_number) == -1) {
                perror("dup2");
                close(new_fd);
                abort();
            }

            close(new_fd);
        }
    }

    // The standard handle must refer to the final CRT descriptor, not to the
    // temporary descriptor's handle that was closed after dup2.
    HANDLE os_handle = (HANDLE)_get_osfhandle(file_number);

    if (os_handle == INVALID_HANDLE_VALUE || os_handle == (HANDLE)(intptr_t)-2 || os_handle == NULL) {
        perror("_get_osfhandle");
        abort();
    }

    // dup2 normally makes the target inheritable. Ensure the same when the
    // newly opened descriptor was already the desired standard descriptor.
    if (SetHandleInformation(os_handle, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT) == 0) {
        printOSErrorMessage("standard handle inheritance failed to update", GetLastError());
        abort();
    }

    for (size_t i = 0; i < sizeof(saved_std_handles) / sizeof(saved_std_handles[0]); i++) {
        DWORD other_id = saved_std_handles[i].id;
        if (other_id == std_handle_id) {
            continue;
        }

        HANDLE restored_handle = saved_std_handles[i].original;
        DWORD flags;
        if (saved_std_handles[i].valid && !GetHandleInformation(restored_handle, &flags)) {
            if (saved_std_handles[i].backup == NULL) {
                printOSErrorMessage("standard handle failed to restore", GetLastError());
                abort();
            }

            // The original was closed. Transfer the backup to the Win32 slot
            // instead of publishing a stale handle; do not close that backup.
            restored_handle = saved_std_handles[i].backup;
            saved_std_handles[i].backup = NULL;
        }

        if (GetStdHandle(other_id) != restored_handle) {
            // Preserve NULL and INVALID_HANDLE_VALUE, but do not republish an
            // invalid non-sentinel handle that was already stale on entry.
            if (!saved_std_handles[i].valid && restored_handle != NULL && restored_handle != INVALID_HANDLE_VALUE) {
                restored_handle = NULL;
            }

            if (SetStdHandle(other_id, restored_handle) == 0) {
                printOSErrorMessage("standard handle failed to restore", GetLastError());
                abort();
            }
        }

        if (saved_std_handles[i].backup != NULL) {
            CloseHandle(saved_std_handles[i].backup);
        }
    }

    if (SetStdHandle(std_handle_id, os_handle) == 0) {
        printOSErrorMessage("standard handle failed to update", GetLastError());
        abort();
    }

    setvbuf(std_handle, NULL, _IOLBF, 4096);
}
#else
static void changeStandardHandleTarget(FILE *std_handle, filename_char_t const *template_path) {
    filename_char_t filename_buffer[1024];

    bool res = expandTemplatePath(filename_buffer, template_path, sizeof(filename_buffer) / sizeof(filename_char_t));

    if (res == false) {
        printf("Error, couldn't expand pattern: '%s'\n", template_path);
        abort();
    }

    int os_handle = open(filename_buffer, O_CREAT | O_WRONLY, S_IRUSR | S_IWUSR | S_IRGRP | S_IROTH);
    if (os_handle == -1) {
        perror("open");
        abort();
    }

    int int_res = dup2(os_handle, fileno(std_handle));
    if (int_res == -1) {
        perror("dup2");
        abort();
    }

    close(os_handle);
}
#endif
#endif

#if defined(_NUITKA_EXPERIMENTAL_SHOW_STARTUP_TIME)
static void Nuitka_at_exit(void) { NUITKA_PRINT_TIMING("Nuitka_at_exit(): Called by C exit()"); }
#endif

#if !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_SEGFAULT)
#include <signal.h>

#if defined(_WIN32)
static void nuitka_segfault_handler(int sig) {
#else
static void nuitka_segfault_handler(int sig, siginfo_t *info, void *ucontext) {
#endif
    // Restore default handler to avoid recursion.
    signal(SIGSEGV, SIG_DFL);

    puts("Nuitka: A segmentation fault has occurred. This is highly unusual and can");
    puts("have multiple reasons. Please check https://nuitka.net/info/segfault.html");
    puts("for solutions.");

#ifdef _NUITKA_EXPERIMENTAL_DUMP_C_TRACEBACKS
    DUMP_C_BACKTRACE_FROM_CONTEXT(ucontext);
#endif

    raise(SIGSEGV);
}
#endif

#if _NUITKA_NATIVE_WCHAR_ARGV == 1
extern wchar_t const *getBinaryFilenameWideChars(bool resolve_symlinks);
#else
extern char const *getBinaryFilenameHostEncoded(bool resolve_symlinks);
#endif

// Preserve and provide the original argv[0] as recorded by the bootstrap stage.
static native_command_line_argument_t const *original_argv0 = NULL;

PyObject *getOriginalArgv0Object(void) {
    assert(original_argv0 != NULL);
    return Nuitka_String_FromFilename(original_argv0);
}

native_command_line_argument_t const *getOriginalArgv0(void) {
    assert(original_argv0 != NULL);
    return original_argv0;
}

#if _NUITKA_MACOS_BUNDLE_MODE
#include <CoreFoundation/CoreFoundation.h>

bool _setLANGSystemLocaleMacOS(void) {
    CFArrayRef preferred_languages = CFLocaleCopyPreferredLanguages();
    if (unlikely(!preferred_languages)) {
        return false;
    }

    CFStringRef preferred_language = (CFStringRef)CFArrayGetValueAtIndex(preferred_languages, 0);
    if (unlikely(!preferred_language)) {
        return false;
    }

    CFStringRef canonical_locale_id =
        CFLocaleCreateCanonicalLocaleIdentifierFromString(kCFAllocatorDefault, preferred_language);
    if (unlikely(!canonical_locale_id)) {
        return false;
    }

    char locale_buffer[256];
    const char *locale_c_string = CFStringGetCStringPtr(canonical_locale_id, kCFStringEncodingUTF8);

    if (unlikely(!locale_c_string)) {
        if (unlikely(!CFStringGetCString(canonical_locale_id, locale_buffer, sizeof(locale_buffer),
                                         kCFStringEncodingUTF8))) {
            return false;
        }

        locale_c_string = locale_buffer;
    }

    CFRelease(canonical_locale_id);
    CFRelease(preferred_languages);

    if (setlocale(LC_ALL, locale_c_string) == NULL) {
        // Replace hyphens with underscores and append ".UTF-8" if that failed.
        char fallback_locale[256];

        copyStringSafe(fallback_locale, locale_c_string, sizeof(fallback_locale));
        for (char *p = fallback_locale; *p; p++) {
            if (*p == '-') {
                *p = '_';
            }
        }
        appendStringSafe(fallback_locale, ".UTF-8", sizeof(fallback_locale));

        if (setlocale(LC_ALL, fallback_locale) == NULL) {
            return false;
        }
    }

    return true;
}

void setLANGSystemLocaleMacOS(void) {
    bool success = _setLANGSystemLocaleMacOS();

    if (success == false) {
        setlocale(LC_ALL, "en_US.UTF-8");
    }

    char const *current_lang = setlocale(LC_ALL, NULL);
    setEnvironmentVariable("LANG", current_lang);
}
#endif

#if _NUITKA_ONEFILE_MODE && !defined(_WIN32)
// In onefile mode, the onefile bootstrap parent process forwards signals
// to the child. When SIGINT is delivered to the process group (killpg),
// the child receives it both from the group delivery and from the parent
// forwarding. This detects and suppresses the duplicate.

static void (*_python_saved_sigint_handler)(int) = NULL;
static volatile struct timeval _last_sigint_timeval = {0, 0};
static volatile sig_atomic_t _last_sigint_from_parent = 0;

static void _ourSigintDeduplicationHandler(int sig, siginfo_t *info, void *ucontext) {
#if defined(__APPLE__)
    // On macOS, kill(2) delivers si_code == 0 rather than SI_USER.
    bool from_parent = (info != NULL && info->si_pid == getppid());
#else
    bool from_parent = (info != NULL && info->si_code == SI_USER && info->si_pid == getppid());
#endif

    // Same decision as the onefile bootstrap makes about forwarding, signals
    // from the terminal are not forwarded, so no duplicate is to be expected.
#if defined(SI_KERNEL)
    bool from_terminal = (info != NULL && info->si_code == SI_KERNEL);
#elif defined(__APPLE__)
    bool from_terminal = false;
#else
    bool from_terminal = (info != NULL && info->si_code == 0);
#endif

    int saved_errno = errno;
    struct timeval now;

    if (gettimeofday(&now, NULL) == 0) {
        if (_last_sigint_timeval.tv_sec != 0) {
            long elapsed_ms =
                (now.tv_sec - _last_sigint_timeval.tv_sec) * 1000 + (now.tv_usec - _last_sigint_timeval.tv_usec) / 1000;

            if (elapsed_ms >= 0 && elapsed_ms < 100) {
                if (from_parent || _last_sigint_from_parent) {
                    // Duplicate detected, suppress.
                    return;
                }
            }
        }

        // The parent bootstrap forwards SIGINT to us, but it can run after
        // us already received the same signal from the process group. Give
        // that forwarding a chance to arrive while SIGINT is blocked, so it
        // is suppressed as a duplicate rather than interrupting shutdown.
        if (from_parent == false && from_terminal == false) {
            // Let handlers running in other threads meanwhile know about it.
            _last_sigint_timeval.tv_sec = now.tv_sec;
            _last_sigint_timeval.tv_usec = now.tv_usec;
            _last_sigint_from_parent = from_parent;

            struct timespec duplicate_delay = {0, 100000000L};

            // Other signals must not cut the delay short.
            for (;;) {
                if (nanosleep(&duplicate_delay, &duplicate_delay) == 0 || errno != EINTR) {
                    break;
                }
            }

            gettimeofday(&now, NULL);
        }

        _last_sigint_timeval.tv_sec = now.tv_sec;
        _last_sigint_timeval.tv_usec = now.tv_usec;
        _last_sigint_from_parent = from_parent;
    }

    errno = saved_errno;

    if (_python_saved_sigint_handler != NULL) {
        _python_saved_sigint_handler(sig);
    }
}
#endif

static int Nuitka_Main(int argc, native_command_line_argument_t **argv) {
#if defined(_WIN32) && (defined(Py_DEBUG) || !defined(__NUITKA_NO_ASSERT__))
    bool windows_crash_dialogs_disabled = disableWindowsCrashDialogs();
#endif

#if defined(_WIN32) && defined(_NUITKA_HIDE_CONSOLE_WINDOW) && (!_NUITKA_DLL_MODE || defined(_NUITKA_ONEFILE_DLL_MODE))
    hideConsoleIfSpawned();
#endif

#if !defined(_NUITKA_DEPLOYMENT_MODE) && !defined(_NUITKA_NO_DEPLOYMENT_SEGFAULT)
#if defined(_WIN32)
    signal(SIGSEGV, nuitka_segfault_handler);
#else
    struct sigaction sa;
    sa.sa_flags = SA_SIGINFO;
    sigemptyset(&sa.sa_mask);
    sa.sa_sigaction = nuitka_segfault_handler;
    sigaction(SIGSEGV, &sa, NULL);
#endif
#endif

#ifdef _NUITKA_EXPERIMENTAL_DUMP_C_TRACEBACKS
    INIT_C_BACKTRACES();
#endif
#if defined(_NUITKA_EXPERIMENTAL_SHOW_STARTUP_TIME)
    atexit(Nuitka_at_exit);
#endif

    // Attach to the parent console respecting redirection only, otherwise we
    // cannot even output traces. In onefile DLL mode the bootstrap (static
    // CRT) already attached, but the DLL (dynamic CRT) has a separate CRT
    // instance whose stdout is still uninitialized.
#if defined(_WIN32) && defined(_NUITKA_ATTACH_CONSOLE_WINDOW) &&                                                       \
    (!_NUITKA_DLL_MODE || defined(_NUITKA_ONEFILE_DLL_MODE))
    inheritAttachedConsole();
#endif

#if defined(_WIN32) && defined(NUITKA_APP_MODEL_USER_ID) && (!_NUITKA_DLL_MODE || defined(_NUITKA_ONEFILE_DLL_MODE))
    setCurrentProcessExplicitAppUserModelID(NUITKA_APP_MODEL_USER_ID);
#endif

#if _NUITKA_NATIVE_WCHAR_ARGV == 0
    original_argv0 = argv[0];
#if !_NUITKA_ONEFILE_MODE && !_NUITKA_DLL_MODE
    argv[0] = (char *)getBinaryFilenameHostEncoded(false);
#endif
#endif

#if _NUITKA_MACOS_BUNDLE_MODE
    // TODO: This is only derived from start directory, checking the parent
    // to be finder or launchctl might be more reliable.
    bool terminal_launch = true;

    {
        char *current_dir = getcwd(NULL, -1);

        if (strcmp(current_dir, "/") == 0) {
            terminal_launch = false;

            chdir(getBinaryDirectoryHostEncoded(false));
            chdir("../../../");
        }

        free(current_dir);
    }
#endif

#if NUITKA_STANDARD_HANDLES_EARLY == 1
#if defined(NUITKA_FORCED_STDOUT_PATH)
#ifdef _WIN32
    changeStandardHandleTarget(STD_OUTPUT_HANDLE, stdout, L"" NUITKA_FORCED_STDOUT_PATH);
#else
    changeStandardHandleTarget(stdout, NUITKA_FORCED_STDOUT_PATH);
#endif
#endif
#if defined(NUITKA_FORCED_STDERR_PATH)
#ifdef _WIN32
    changeStandardHandleTarget(STD_ERROR_HANDLE, stderr, L"" NUITKA_FORCED_STDERR_PATH);
#else
    changeStandardHandleTarget(stderr, NUITKA_FORCED_STDERR_PATH);
#endif
#endif
#if defined(NUITKA_FORCED_STDIN_PATH)
#ifdef _WIN32
    changeStandardHandleTarget(STD_INPUT_HANDLE, stdin, L"" NUITKA_FORCED_STDIN_PATH);
#else
    changeStandardHandleTarget(stdin, NUITKA_FORCED_STDIN_PATH);
#endif
#endif
#endif

#if defined(_WIN32) && (defined(Py_DEBUG) || !defined(__NUITKA_NO_ASSERT__))
    if (windows_crash_dialogs_disabled) {
        setLoadedCrtReportFilesToStderr();
    }
#endif

#if SYSFLAG_UNBUFFERED == 1
    setbuf(stdin, (char *)NULL);
    setbuf(stdout, (char *)NULL);
    setbuf(stderr, (char *)NULL);

#if PYTHON_VERSION >= 0x300
    // spell-checker: ignore PYTHONUNBUFFERED

    environment_char_t const *old_env_unbuffered = getEnvironmentVariable("PYTHONUNBUFFERED");
    setEnvironmentVariable("PYTHONUNBUFFERED", makeEnvironmentLiteral("1"));
#endif
#endif

    NUITKA_PRINT_TIMING("main(): Entered.");

    // NUITKA_INIT_PROGRAM_EARLY(argc, argv);

#ifdef __FreeBSD__
    // Mask overflow exceptions while preserving the other floating-point exception masks.
    fedisableexcept(FE_OVERFLOW);
#endif

#if _NUITKA_STANDALONE_MODE
    NUITKA_PRINT_TIMING("main(): Prepare standalone environment.");
    prepareStandaloneEnvironment();
#endif

#if NUITKA_HAS_FROZEN_MODULES_BOOL
    NUITKA_PRINT_TIMING("main(): Preparing frozen modules.");
    prepareFrozenModules();
#endif

#if PYTHON_VERSION < 0x400
    Py_DebugFlag = 0;
#if PYTHON_VERSION < 0x300
    Py_Py3kWarningFlag = SYSFLAG_PY3K_WARNING;
    Py_DivisionWarningFlag = SYSFLAG_DIVISION_WARNING;
    Py_UnicodeFlag = SYSFLAG_UNICODE;
    Py_TabcheckFlag = 0;
#endif
    Py_InspectFlag = 0;
    Py_InteractiveFlag = 0;
    Py_OptimizeFlag = SYSFLAG_OPTIMIZE;
    Py_DontWriteBytecodeFlag = SYSFLAG_DONTWRITEBYTECODE;
    Py_NoUserSiteDirectory = SYSFLAG_NO_SITE;
    Py_IgnoreEnvironmentFlag = 0;
    Py_VerboseFlag = SYSFLAG_VERBOSE;
    Py_BytesWarningFlag = SYSFLAG_BYTES_WARNING;
#if PYTHON_VERSION >= 0x300 && SYSFLAG_UNBUFFERED == 1
    Py_UnbufferedStdioFlag = SYSFLAG_UNBUFFERED;
#endif
#if SYSFLAG_NO_RANDOMIZATION == 1
    Py_HashRandomizationFlag = 0;
#if PYTHON_VERSION < 0x300
    // For Python2 this is all it takes to have static hashes.
    _PyRandom_Init();
#endif
#endif
#endif
#if PYTHON_VERSION >= 0x370
    Py_UTF8Mode = SYSFLAG_UTF8;

#if !defined(_WIN32)
    // CPython enables the UTF-8 mode by default for the C and POSIX locales
    // (PEP 540), and Nuitka should behave the same, or else non-ASCII paths
    // in these locales can break, because Nuitka decodes them as UTF-8. The
    // environment is not considered for this, as usual for Nuitka.
    if (Py_UTF8Mode == 0) {
        // Make sure the locale from the environment is considered.
        setlocale(LC_CTYPE, "");

        char const *ctype_locale = setlocale(LC_CTYPE, NULL);

        if (ctype_locale != NULL && (strcmp(ctype_locale, "C") == 0 || strcmp(ctype_locale, "POSIX") == 0)) {
            Py_UTF8Mode = 1;
        }
    }
#endif

    if (Py_UTF8Mode) {
        if (Py_FileSystemDefaultEncoding == NULL) {
            Py_FileSystemDefaultEncoding = "utf-8";
            Py_HasFileSystemDefaultEncoding = 1;
        }
    }
#endif

#if PYTHON_VERSION >= 0x380 && !defined(_WIN32)
    // Pre-initialize Python with the UTF-8 mode that was decided on above,
    // so that "Py_DecodeLocale" uses it for command line argument conversion
    // and the filesystem encoding of the interpreter matches it.
    {
        PyPreConfig preconfig;
        PyPreConfig_InitPythonConfig(&preconfig);

        preconfig.utf8_mode = Py_UTF8Mode;
        preconfig.parse_argv = 0;

        // The environment is not considered for the UTF-8 mode, and the
        // locale is not coerced, like it was decided on above.
        preconfig.coerce_c_locale = 0;
        preconfig.coerce_c_locale_warn = 0;

        PyStatus status = Py_PreInitialize(&preconfig);

        if (PyStatus_Exception(status)) {
            Py_ExitStatusException(status);
        }
    }
#endif

#ifdef _MONOLITHPY
    NUITKA_PRINT_TIMING("main(): Preparing static modules.");
    Py_InitStaticModules();
#endif

#if PYTHON_VERSION < 0x400
    /* This suppresses warnings from getpath.c */
    Py_FrozenFlag = 1;

    /* We want to import the site module, but only after we finished our own
     * setup. The site module import will be the first thing, the main module
     * does.
     */
    Py_NoSiteFlag = 1;
#endif

#if _NUITKA_ONEFILE_MODE
    {
        environment_char_t const *parent_original_argv0 = getEnvironmentVariable("NUITKA_ORIGINAL_ARGV0");

        // If forked from the parent process, it's set, otherwise fall back
        // to standalone executable binary name as set above.
        if (parent_original_argv0 != NULL) {
            original_argv0 = strdupFilename(parent_original_argv0);

            unsetEnvironmentVariable("NUITKA_ORIGINAL_ARGV0");
        }
    }
#endif

#if PYTHON_VERSION >= 0x300 && _NUITKA_NATIVE_WCHAR_ARGV == 0
    NUITKA_PRINT_TRACE("main(): Calling convertCommandLineParameters.");
    orig_argv = convertCommandLineParameters(argc, argv);
#elif PYTHON_VERSION < 0x300 && _NUITKA_NATIVE_WCHAR_ARGV == 1
    NUITKA_PRINT_TRACE("main(): Calling getCommandLineToArgvA.");
    orig_argv = getCommandLineToArgvA(GetCommandLineA());
#else
    orig_argv = argv;
#endif

#if _NUITKA_NATIVE_WCHAR_ARGV == 1
    original_argv0 = argv[0];
#if PYTHON_VERSION >= 0x300 && !defined(_NUITKA_ONEFILE_MODE) && !_NUITKA_DLL_MODE
    orig_argv[0] = (wchar_t *)getBinaryFilenameWideChars(false);
#endif
#endif

    // Make sure the compiled path of Python is replaced.
    Py_SetProgramName(orig_argv[0]);

    orig_argc = argc;

    if (!command_line_parameters_set) {
        NUITKA_PRINT_TRACE("main(): Calling setCommandLineParameters.");
        setCommandLineParameters(argc, argv);
    }

    /* For Python installations that need the home set, we inject it back here. */
#if defined(PYTHON_HOME_PATH)
#if PYTHON_VERSION < 0x300
    NUITKA_PRINT_TRACE("main(): Prepare run environment '" PYTHON_HOME_PATH "'.");
    Py_SetPythonHome(PYTHON_HOME_PATH);
#else
    NUITKA_PRINTF_TRACE("main(): Prepare run environment '%S'.\n", L"" PYTHON_HOME_PATH);
    Py_SetPythonHome(L"" PYTHON_HOME_PATH);
    // Make sure the above Py_SetPythonHome call has effect already.
    Py_GetPath();
#endif
#endif

#if PYTHON_VERSION >= 0x300 && SYSFLAG_NO_RANDOMIZATION == 1
    environment_char_t const *old_env_hash_seed = getEnvironmentVariable("PYTHONHASHSEED");
    setEnvironmentVariable("PYTHONHASHSEED", makeEnvironmentLiteral("0"));
#endif

#if !_NUITKA_STANDALONE_MODE && defined(Py_GIL_DISABLED) && SYSFLAG_GIL != -1
    environment_char_t const *old_env_pythongil = getEnvironmentVariable("PYTHON_GIL");
    unsetEnvironmentVariable("PYTHON_GIL");
#endif

#if _NUITKA_MACOS_BUNDLE_MODE
    if (terminal_launch == false) {
        setLANGSystemLocaleMacOS();
    }
#endif

#if NO_PYTHON_WARNINGS
    setupWarningsEarly();
#endif

// Workaround older Python not handling stream setup on redirected files properly.
#if PYTHON_VERSION >= 0x300 && PYTHON_VERSION < 0x380
    {
        char const *encoding = NULL;

        if (SYSFLAG_UTF8) {
            encoding = "utf-8";
        } else {
            encoding = getenv("PYTHONIOENCODING");
            if (encoding == NULL) {
                encoding = "utf-8";
            }
        }

        Py_SetStandardStreamEncoding(encoding, NULL);
    }
#endif

    NUITKA_PRINT_TIMING("main(): Calling Nuitka_Py_Initialize to initialize interpreter.");
    Nuitka_Py_Initialize();

#if _NUITKA_ONEFILE_MODE && !defined(_WIN32)
    // Install a SIGINT wrapper that suppresses duplicate signals from
    // killpg + parent forwarding in onefile mode.
    {
        struct sigaction old_action;

        if (sigaction(SIGINT, NULL, &old_action) == 0) {
            if (old_action.sa_handler != SIG_DFL && old_action.sa_handler != SIG_IGN) {
                _python_saved_sigint_handler = old_action.sa_handler;

                struct sigaction new_action;
                new_action.sa_sigaction = _ourSigintDeduplicationHandler;
                new_action.sa_flags = SA_SIGINFO;
                sigemptyset(&new_action.sa_mask);
                sigaction(SIGINT, &new_action, NULL);
            }
        }
    }
#endif

    PyThreadState *tstate = PyThreadState_GET();

#if _NUITKA_STANDALONE_MODE
    NUITKA_PRINT_TRACE("main(): Restore standalone environment.");
    restoreStandaloneEnvironment();
#else
    {
        environment_char_t const *python_path_cstr = getEnvironmentVariable("NUITKA_PYTHONPATH");

        if (python_path_cstr != NULL) {
            PyObject *python_path_str = Nuitka_String_FromFilename(python_path_cstr);
#ifdef _WIN32
            PyObject *python_path_list = PyObject_CallMethod(python_path_str, (char *)"split", (char *)"s", ";");
#else
            PyObject *python_path_list = PyObject_CallMethod(python_path_str, (char *)"split", (char *)"s", ":");
#endif
            Py_DECREF(python_path_str);

            Nuitka_SysSetObject("path", python_path_list);

            unsetEnvironmentVariable("NUITKA_PYTHONPATH");
        }
    }
#endif

#if PYTHON_VERSION < 0x400
    /* Lie about it, believe it or not, there are "site" files, that check
     * against later imports, see below.
     */
    Py_NoSiteFlag = SYSFLAG_NO_SITE;
#endif

    PySys_SetArgv(argc, orig_argv);

    // Empty or reduce "sys.path" again, the above adds program directory to it.
#if SYSFLAG_ISOLATED
    Nuitka_SysSetObject("path", PyList_New(0));
#elif PYTHON_VERSION >= 0x3b0 && SYSFLAG_SAFE_PATH == 1
    NUITKA_MAY_BE_UNUSED bool res = LIST_DEL_SLICE(Nuitka_SysGetObject("path"), 0, 1);
    assert(res);
#endif

    /* Initialize the built-in module tricks used and builtin-type methods */
    NUITKA_PRINT_TRACE("main(): Calling _initBuiltinModule().");
    _initBuiltinModule(tstate);

    /* Initialize the Python constant values used. This also sets
     * "sys.executable" while at it.
     */
    NUITKA_PRINT_TIMING("main(): Calling createGlobalConstants().");
    createGlobalConstants(tstate);
    NUITKA_PRINT_TIMING("main(): Returned createGlobalConstants().");

#if PYTHON_VERSION >= 0x3d0
    // Must be done before module constants are created, since those may
    // contain references to the original builtins.
    NUITKA_PRINT_TRACE("main(): Calling patchBuiltinFrameFunctions().");
    patchBuiltinFrameFunctions(tstate);
#endif

    /* Complex call helpers need "__main__" constants, even if we only
     * go into "__parents__main__" module as a start point.
     */
    NUITKA_PRINT_TIMING("main(): Calling createMainModuleConstants().");
    createMainModuleConstants(tstate);
    NUITKA_PRINT_TIMING("main(): Returned createMainModuleConstants().");

    NUITKA_PRINT_TRACE("main(): Calling _initBuiltinOriginalValues().");
    _initBuiltinOriginalValues(tstate);

    /* Revert the wrong "sys.flags" value, it's used by "site" on at least
     * Debian for Python 3.3, more uses may exist.
     */
#if SYSFLAG_NO_SITE == 0
#if PYTHON_VERSION < 0x300
    PyStructSequence_SET_ITEM(Nuitka_SysGetObject("flags"), 9, const_int_0);
#else
    PyStructSequence_SetItem(Nuitka_SysGetObject("flags"), 6, const_int_0);
#endif

#if PYTHON_VERSION >= 0x3e0 && defined(_NUITKA_EXPERIMENTAL_SUBINTERPRETERS) && defined(_NUITKA_USE_UNEXPOSED_API)
    // We disabled site during initialization to import it later ourselves.
    // Subinterpreters inherit the configuration, so restore it for them.
    // This uses an internal API only available with static libpython.
    PyConfig *interpreter_config = (PyConfig *)_PyInterpreterState_GetConfig(_PyInterpreterState_GET());
    interpreter_config->site_import = 1;
#endif
#endif

    _initCompiledCellType();
    _initCompiledGeneratorType(tstate);
    _initCompiledFunctionType();
    _initCompiledMethodType();
    _initCompiledFrameType();

    _initSlotCompare();
#if PYTHON_VERSION >= 0x270
    _initSlotIterNext();
#endif

    NUITKA_PRINT_TRACE("main(): Calling enhancePythonTypes().");
    enhancePythonTypes();

    NUITKA_PRINT_TRACE("main(): Calling patchTypeComparison().");
    patchTypeComparison();

    NUITKA_PRINT_TRACE("main(): Calling patchTracebackDealloc().");
    patchTracebackDealloc();

#ifndef NUITKA_USE_PYCORE_THREAD_STATE
    /* Allow to override the ticker value, to remove checks for threads in
     * CPython core from impact on benchmarks. */
    char const *ticker_value = getenv("NUITKA_TICKER");
    if (ticker_value != NULL) {
        _Py_Ticker = atoi(ticker_value);
        assert(_Py_Ticker >= 20);
    }
#endif

#if defined(_WIN32) && defined(_NUITKA_ATTACH_CONSOLE_WINDOW) &&                                                       \
    (!_NUITKA_DLL_MODE || defined(_NUITKA_ONEFILE_DLL_MODE))
    if (needs_stdout_attaching) {
        PyObject *filename = Nuitka_String_FromString("CONOUT$");
        // This defaults to "utf-8" internally. We may add an argument of use
        // platform ones in the future.
        PyObject *encoding = NULL;

        PyObject *stdout_file = BUILTIN_OPEN_SIMPLE(tstate, filename, "w", SYSFLAG_UNBUFFERED != 1, encoding);
        if (unlikely(stdout_file == NULL)) {
            PyErr_PrintEx(1);
            Py_Exit(1);
        }

        Py_DECREF(filename);

        Nuitka_SysSetObject("stdout", stdout_file);
    }

    if (needs_stderr_attaching) {
        PyObject *filename = Nuitka_String_FromString("CONOUT$");
        // This defaults to "utf-8" internally. We may add an argument of use
        // platform ones in the future.
        PyObject *encoding = NULL;

        PyObject *stderr_file = BUILTIN_OPEN_SIMPLE(tstate, filename, "w", SYSFLAG_UNBUFFERED != 1, encoding);
        if (unlikely(stderr_file == NULL)) {
            PyErr_PrintEx(1);
            Py_Exit(1);
        }

        Py_DECREF(filename);

        Nuitka_SysSetObject("stderr", stderr_file);
    }

    if (needs_stdin_attaching) {
        PyObject *filename = Nuitka_String_FromString("CONIN$");
        // This defaults to "utf-8" internally. We may add an argument of use
        // platform ones in the future.
        PyObject *encoding = NULL;

        // CPython core requires stdin to be buffered due to methods usage, and it won't matter
        // here much.
        PyObject *stdin_file = BUILTIN_OPEN_SIMPLE(tstate, filename, "r", true, encoding);

        Py_DECREF(filename);

        Nuitka_SysSetObject("stdin", stdin_file);
    }
#endif

    NUITKA_PRINT_TRACE("main(): Setting Python input/output handles.");
    setInputOutputHandles(tstate);

#if _NUITKA_STANDALONE_MODE

#if PYTHON_VERSION >= 0x300
    // Make sure the importlib fully bootstraps as we couldn't load it with the
    // standard loader.
    {
        NUITKA_MAY_BE_UNUSED PyObject *importlib_module = getImportLibBootstrapModule();
        CHECK_OBJECT(importlib_module);
    }
#endif

    NUITKA_PRINT_TRACE("main(): Calling setEarlyFrozenModulesFileAttribute().");

    setEarlyFrozenModulesFileAttribute(tstate);
#endif

#if NUITKA_HAS_FROZEN_MODULES_BOOL
    NUITKA_PRINT_TRACE("main(): Removing early frozen module table again.");
    PyImport_FrozenModules = old_frozen;
#endif

    NUITKA_PRINT_TRACE("main(): Calling setupMetaPathBasedLoader().");

#if _NUITKA_PGO_PYTHON
    // Profiling with our own Python PGO if enabled. Must be initialized
    // before the meta path loader, otherwise PGO probes triggered during
    // loader setup will write to an uninitialized 'pgo_output' and crash.
    PGO_Initialize();
#endif

    setupMetaPathBasedLoader(tstate);

#if PYTHON_VERSION < 0x3d0
    _PyWarnings_Init();
#endif

#if NO_PYTHON_WARNINGS
    setupWarningsLate(tstate);
#endif

#if PYTHON_NO_UNRAISABLE && PYTHON_VERSION >= 0x380
    setupUnraisableIgnoring();
#endif

#if PYTHON_VERSION >= 0x300
    NUITKA_PRINT_TRACE("main(): Calling patchInspectModule().");
    patchInspectModule(tstate);
#endif

#if PYTHON_VERSION >= 0x300 && SYSFLAG_NO_RANDOMIZATION == 1
    NUITKA_PRINT_TRACE("main(): Reverting to initial 'PYTHONHASHSEED' value.");
    undoEnvironmentVariable(tstate, "PYTHONHASHSEED", old_env_hash_seed);
#endif

#if !_NUITKA_STANDALONE_MODE && defined(Py_GIL_DISABLED) && SYSFLAG_GIL != -1
    NUITKA_PRINT_TRACE("main(): Reverting to initial 'PYTHON_GIL' value.");
    undoEnvironmentVariable(tstate, "PYTHON_GIL", old_env_pythongil);
#endif

#if PYTHON_VERSION >= 0x300 && SYSFLAG_UNBUFFERED == 1
    NUITKA_PRINT_TRACE("main(): Reverting to initial 'PYTHONUNBUFFERED' value.");
    undoEnvironmentVariable(tstate, "PYTHONUNBUFFERED", old_env_unbuffered);
#endif

#if _NUITKA_STANDALONE_MODE
    // Restore the PATH, so the program can use it.
    NUITKA_PRINT_TRACE("main(): Reverting to initial 'PATH' value.");
    undoEnvironmentVariable(tstate, "PATH", old_env_path);
    undoEnvironmentVariable(tstate, "PYTHONHOME", old_env_pythonhome);
#if PYTHON_VERSION >= 0x360
    undoEnvironmentVariable(tstate, "PYTHONMALLOC", old_env_pythonmalloc);
#endif
#if PYTHON_VERSION >= 0x300
    undoEnvironmentVariable(tstate, "PYTHONTRACEMALLOC", old_env_pythontracemalloc);
#endif
#if PYTHON_VERSION >= 0x370
    undoEnvironmentVariable(tstate, "PYTHONDEVMODE", old_env_pythondevmode);
#endif
#if defined(Py_GIL_DISABLED)
    undoEnvironmentVariable(tstate, "PYTHON_GIL", old_env_pythongil);
#endif
#endif

#if _NUITKA_PROFILE
    // Profiling with "vmprof" if enabled.
    startProfiling();
#endif

    // Execute the main module unless plugins want to do something else. In case
    // of multiprocessing making a fork on Windows, we should execute
    // "__parents_main__" instead. And for Windows Service we call the plugin C
    // code to call us back to launch main code in a callback.
#ifdef _NUITKA_PLUGIN_MULTIPROCESSING_ENABLED
    if (unlikely(is_multiprocessing_fork)) {
        NUITKA_PRINT_TRACE("main(): Calling __parents_main__.");
        EXECUTE_MAIN_MODULE(tstate, Nuitka_ParentsMainModuleEntry, "__parents_main__", false);

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINT_TRACE("main(): Calling __parents_main__ Py_Exit.");
        Py_Exit(exit_code);
    } else if (unlikely(is_multiprocessing_forkserver)) {
        NUITKA_PRINT_TRACE("main(): Calling multiprocessing.forkserver.");
        PyObject *forkserver_module =
            EXECUTE_MAIN_MODULE(tstate, Nuitka_ForkserverModuleEntry, "multiprocessing.forkserver", true);

        PyObject *main_function = PyObject_GetAttrString(forkserver_module, "main");
        CHECK_OBJECT(main_function);

#if PYTHON_VERSION >= 0x3e0
        if (multiprocessing_forkserver_argv_offset != -1) {
            // Remove the "-c" and its command from "sys.argv", like CPython does
            // for the forkserver, leaving the arguments of the parent process.
            PyObject *argv_list = Nuitka_SysGetObject("argv");
            NUITKA_MAY_BE_UNUSED bool res = LIST_DEL_SLICE(argv_list, 0, multiprocessing_forkserver_argv_offset);
            assert(res);
        }
#endif

        PyObject *main_list = MAKE_LIST_EMPTY(tstate, 1);
        PyList_SET_ITEM(main_list, 0, Nuitka_String_FromString("__main__"));

        PyObject *args[] = {Nuitka_PyInt_FromLong(multiprocessing_forkserver_fd1),
                            Nuitka_PyInt_FromLong(multiprocessing_forkserver_fd2), main_list};

#if PYTHON_VERSION < 0x3e0
        CALL_FUNCTION_WITH_ARGS3(tstate, main_function, args);
#else
        if (multiprocessing_forkserver_authkey_fd == -1) {
            CALL_FUNCTION_WITH_ARGS3(tstate, main_function, args);
        } else {
            PyObject *kw_names = MAKE_TUPLE_EMPTY(tstate, 1);
            PyTuple_SET_ITEM(kw_names, 0, Nuitka_String_FromString("authkey_r"));

            PyObject *kw_values[] = {Nuitka_PyInt_FromLong(multiprocessing_forkserver_authkey_fd)};

            PyObject *result = CALL_FUNCTION_WITH_ARGS3_KW_SPLIT(tstate, main_function, args, kw_values, kw_names);
            Py_DECREF(kw_names);
            Py_XDECREF(result);
        }
#endif

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINT_TRACE("main(): Calling multiprocessing.forkserver Py_Exit.");
        Py_Exit(exit_code);
#if defined(_WIN32)
    } else if (unlikely(is_joblib_popen_loky_win32)) {
        NUITKA_PRINT_TRACE("main(): Calling joblib.externals.loky.backend.popen_loky_win32.");
        PyObject *joblib_popen_loky_win32_module = EXECUTE_MAIN_MODULE(
            tstate, Nuitka_JoblibPopenLokyWin32ModuleEntry, "joblib.externals.loky.backend.popen_loky_win32", true);

        // Remove the "-c" and options part like CPython would do as well.
        PyObject *argv_list = Nuitka_SysGetObject("argv");
        Py_ssize_t size = PyList_Size(argv_list);

        // Negative indexes are not supported by this function.
        NUITKA_MAY_BE_UNUSED bool res = LIST_DEL_SLICE(argv_list, 1, size - 2);
        assert(res);

        PyObject *main_function = PyObject_GetAttrString(joblib_popen_loky_win32_module, "main");
        CHECK_OBJECT(main_function);

        if (loky_joblib_pipe_handle_arg == 0) {
            CALL_FUNCTION_NO_ARGS(tstate, main_function);
        } else {
            char const *kw_keys[] = {"pipe_handle", "parent_pid"};
            PyObject *kw_values[] = {
                Nuitka_PyLong_FromLong(loky_joblib_pipe_handle_arg),
                Nuitka_PyLong_FromLong(loky_joblib_parent_pid_arg),
            };

            PyObject *kw_args = MAKE_DICT_CSTR_X(tstate, kw_keys, kw_values, sizeof(kw_values) / sizeof(PyObject *));

            CALL_FUNCTION_WITH_KW_ARGS(tstate, main_function, kw_args);
        }

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINT_TRACE("main(): Calling 'joblib.externals.loky.backend.popen_loky_posix' Py_Exit.");
        Py_Exit(exit_code);
#else
    } else if (unlikely(is_joblib_popen_loky_posix)) {
        NUITKA_PRINT_TRACE("main(): Calling joblib.externals.loky.backend.popen_loky_posix.");
        PyObject *joblib_popen_loky_posix_module = EXECUTE_MAIN_MODULE(
            tstate, Nuitka_JoblibPopenLokyPosixModuleEntry, "joblib.externals.loky.backend.popen_loky_posix", true);

        // Remove the "-m" like CPython would do as well.
        NUITKA_MAY_BE_UNUSED bool res = LIST_DEL_SLICE(Nuitka_SysGetObject("argv"), 0, 2);
        assert(res);

        PyObject *main_function = PyObject_GetAttrString(joblib_popen_loky_posix_module, "main");
        CHECK_OBJECT(main_function);

        CALL_FUNCTION_NO_ARGS(tstate, main_function);

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINT_TRACE("main(): Calling 'joblib.externals.loky.backend.popen_loky_posix' Py_Exit.");
        Py_Exit(exit_code);
#endif
    } else if (unlikely(multiprocessing_resource_tracker_arg != -1)) {
        struct Nuitka_MetaPathBasedLoaderEntry const *tracker_entry = NULL;
        char const *tracker_module_name = multiprocessing_tracker_module_name;

        if (tracker_module_name == NULL) {
            tracker_module_name = "multiprocessing.resource_tracker";
            tracker_entry = Nuitka_ResourceTrackerModuleEntry;
        } else if (strcmp(tracker_module_name, "multiprocessing.semaphore_tracker") == 0) {
            tracker_entry = Nuitka_SemaphoreTrackerModuleEntry;
        } else {
            tracker_entry = Nuitka_ResourceTrackerModuleEntry;
        }

        NUITKA_PRINTF_TRACE("main(): Launching as '%s'.\n", tracker_module_name);
        PyObject *resource_tracker_module = EXECUTE_MAIN_MODULE(tstate, tracker_entry, tracker_module_name, true);

        PyObject *main_function = PyObject_GetAttrString(resource_tracker_module, "main");
        CHECK_OBJECT(main_function);

        CALL_FUNCTION_WITH_SINGLE_ARG(tstate, main_function,
                                      Nuitka_PyInt_FromLong(multiprocessing_resource_tracker_arg));

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINTF_TRACE("main(): Calling '%s' Py_Exit.\n", tracker_module_name);
        Py_Exit(exit_code);
    } else if (unlikely(loky_resource_tracker_arg != -1)) {
        NUITKA_PRINT_TRACE("main(): Launching as 'joblib.externals.loky.backend.resource_tracker'.");
        PyObject *resource_tracker_module = EXECUTE_MAIN_MODULE(tstate, Nuitka_JoblibResourceTrackerModuleEntry,
                                                                "joblib.externals.loky.backend.resource_tracker", true);
        CHECK_OBJECT(resource_tracker_module);

        PyObject *main_function = PyObject_GetAttrString(resource_tracker_module, "main");
        CHECK_OBJECT(main_function);

        CALL_FUNCTION_WITH_SINGLE_ARG(tstate, main_function, Nuitka_PyInt_FromLong(loky_resource_tracker_arg));

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINT_TRACE("main(): Calling 'joblib.externals.loky.backend.resource_tracker' Py_Exit.");
        Py_Exit(exit_code);
    } else if (unlikely(is_anyio_to_process)) {
        PyObject *anyio_module =
            EXECUTE_MAIN_MODULE(tstate, Nuitka_AnyioToProcessModuleEntry, "anyio.to_process", false);

        PyObject *main_function = PyObject_GetAttrString(anyio_module, "process_worker");
        CHECK_OBJECT(main_function);

        CALL_FUNCTION_NO_ARGS(tstate, main_function);

        int exit_code = HANDLE_PROGRAM_EXIT(tstate);

        NUITKA_PRINT_TRACE("main(): Calling 'anyio.to_process' Py_Exit.");
        Py_Exit(exit_code);
    } else {
#endif
#if _NUITKA_ONEFILE_MODE && !_NUITKA_DLL_MODE
        {
            environment_char_t const *parent_pid_str = getEnvironmentVariable("NUITKA_ONEFILE_PARENT");

            if (parent_pid_str != NULL && parent_pid_str[0] != 0) {
                if (getEnvironmentVariableValueAsLong(parent_pid_str, &onefile_ppid)) {
#if defined(_WIN32)
                    CreateThread(NULL, 0, doOnefileParentMonitoring, NULL, 0, NULL);
#else
                    pthread_t thread;
                    pthread_create(&thread, NULL, doOnefileParentMonitoring, NULL);
                    pthread_detach(thread);
#endif
                }
            }
        }
#endif
        DICT_REMOVE_ITEM_STRING(tstate, Nuitka_GetSysModules(tstate), NUITKA_MAIN_MODULE_NAME);
        DROP_ERROR_OCCURRED(tstate);

#if _NUITKA_PLUGIN_WINDOWS_SERVICE_ENABLED
        NUITKA_PRINT_TRACE("main(): Calling plugin SvcLaunchService() entry point.");
        SvcLaunchService(_NUITKA_WINDOWS_SERVICE_NAME_WIDE_STRING, _NUITKA_WINDOWS_SERVICE_GRACE_TIME_INT,
                         _NUITKA_WINDOWS_SERVICE_CLI_BOOL == 1);
#else
    NUITKA_PRINT_TIMING("main(): Calling " NUITKA_MAIN_MODULE_NAME ".");
    EXECUTE_MAIN_MODULE(tstate, Nuitka_MainModuleEntry, NUITKA_MAIN_MODULE_NAME, NUITKA_MAIN_IS_PACKAGE_BOOL);
    NUITKA_PRINT_TIMING("main(): Exited from " NUITKA_MAIN_MODULE_NAME ".");

#endif
#ifdef _NUITKA_PLUGIN_MULTIPROCESSING_ENABLED
    }
#endif

#if _NUITKA_PROFILE
    stopProfiling();
#endif

#if _NUITKA_PGO_PYTHON
    // Write out profiling with our own Python PGO if enabled.
    PGO_Finalize();
#endif

#ifndef __NUITKA_NO_ASSERT__
    checkGlobalConstants();

    /* TODO: Walk over all loaded compiled modules, and make this kind of checks. */
#if !NUITKA_MAIN_IS_PACKAGE_BOOL
    checkModuleConstants___main__(tstate);
#endif

#endif

    int exit_code = HANDLE_PROGRAM_EXIT(tstate);

#if _NUITKA_DLL_MODE && !defined(_NUITKA_ONEFILE_DLL_MODE)
    NUITKA_PRINT_TIMING("main(): Calling Py_Finalize.");
#if PYTHON_VERSION >= 0x360
    if (Py_FinalizeEx() < 0) {
        exit_code = 120;
    }
#else
    Py_Finalize();
#endif

#if defined(_WIN32) && _NUITKA_STANDALONE_MODE
    if (dll_directory_cookie != NULL) {
        RemoveDllDirectory(dll_directory_cookie);
        dll_directory_cookie = NULL;
    }
#endif

    return exit_code;
#else
    NUITKA_PRINT_TIMING("main(): Calling Py_Exit.");
    Py_Exit(exit_code);

    NUITKA_CANNOT_GET_HERE("Py_Exit does not return");
#endif
}

#ifdef _NUITKA_WINMAIN_ENTRY_POINT
int __stdcall wWinMain(HINSTANCE hInstance, HINSTANCE hPrevInstance, wchar_t *lpCmdLine, int nCmdShow) {
    NUITKA_UNREFERENCED_PARAMETER(hInstance);
    NUITKA_UNREFERENCED_PARAMETER(hPrevInstance);
    NUITKA_UNREFERENCED_PARAMETER(lpCmdLine);
    NUITKA_UNREFERENCED_PARAMETER(nCmdShow);

    /* MSVC, MINGW64 both have this */
    int argc = __argc;
    wchar_t **argv = __wargv;

    return Nuitka_Main(argc, argv);
}
#else
#if defined(_WIN32)
int wmain(int argc, wchar_t **argv) { return Nuitka_Main(argc, argv); }
#else
int main(int argc, char **argv) { return Nuitka_Main(argc, argv); }
#endif
#endif

#if _NUITKA_DLL_MODE

#if defined(_WIN32) && defined(_NUITKA_ONEFILE_DLL_MODE)
#if defined(__ZIG__)
#define NUITKA_DLL_FUNCTION __declspec(dllexport)
#elif defined(__GNUC__)
#define NUITKA_DLL_FUNCTION __attribute__((used, visibility("default")))
#else
#define NUITKA_DLL_FUNCTION
#endif
#elif defined(_WIN32) || defined(__CYGWIN__) || defined(__MSYS__)
#define NUITKA_DLL_FUNCTION __declspec(dllexport)
#else
#define NUITKA_DLL_FUNCTION __attribute__((visibility("default")))
#endif

static bool isForkingChildProcess(void) {
    return is_multiprocessing_fork || is_multiprocessing_forkserver || multiprocessing_resource_tracker_arg != -1 ||
           loky_resource_tracker_arg != -1 || is_anyio_to_process ||
#if defined(_WIN32)
           is_joblib_popen_loky_win32;
#else
           is_joblib_popen_loky_posix;
#endif
}

#ifdef __cplusplus
extern "C" {
#endif

#include "nuitka/dll_export.h"

#if !defined(_NUITKA_ONEFILE_DLL_MODE)
static bool claimDllExecution(bool check_only) {
#if defined(_WIN32)
    static volatile LONG dll_execution_started = 0;

    if (check_only) {
        return InterlockedCompareExchange(&dll_execution_started, 0, 0) == 0;
    }

    return InterlockedCompareExchange(&dll_execution_started, 1, 0) == 0;
#elif defined(__GNUC__) || defined(__clang__)
    static volatile int dll_execution_started = 0;

    if (check_only) {
        return __sync_fetch_and_add(&dll_execution_started, 0) == 0;
    }

    return __sync_bool_compare_and_swap(&dll_execution_started, 0, 1);
#else
    static volatile bool dll_execution_started = false;

    if (dll_execution_started) {
        return false;
    }

    if (!check_only) {
        dll_execution_started = true;
    }

    return true;
#endif
}

static int rejectRepeatedDllExecution(void) {
    fputs("Nuitka: Error, 'run_code' cannot be called more than once.\n", stderr);
    fflush(stderr);
    return -1;
}
#endif

NUITKA_DLL_FUNCTION int run_code(int argc, nuitka_dll_char_t **argv, nuitka_dll_char_t const *dll_filename,
                                 bool fork_only) {
#if !defined(_NUITKA_ONEFILE_DLL_MODE)
    if (!claimDllExecution(fork_only)) {
        return rejectRepeatedDllExecution();
    }
#endif

    if (dll_filename != NULL) {
        setDllFilename(dll_filename);
    }

    promoteDllToGlobalScope();

    static native_command_line_argument_t *default_argv[2];
    if (argc <= 0 || argv == NULL || argv[0] == NULL) {
        default_argv[0] = (native_command_line_argument_t *)getBinaryPath();
        default_argv[1] = NULL;
        argc = 1;
        argv = default_argv;
    }

    if (fork_only) {
        setCommandLineParameters(argc, argv);

        if (!isForkingChildProcess()) {
            return 0;
        }

#if !defined(_NUITKA_ONEFILE_DLL_MODE)
        if (!claimDllExecution(false)) {
            return rejectRepeatedDllExecution();
        }
#endif

        command_line_parameters_set = true;
    }

    return Nuitka_Main(argc, argv);
}

#ifdef __cplusplus
}
#endif

#endif

/* This is an unofficial API, not available on Windows, but on Linux and others
 * it is exported, and has been used by some code.
 */
#if !defined(_WIN32) && !defined(__MSYS__) && !defined(__CYGWIN__)
#ifdef __cplusplus
extern "C" {
#endif

#if PYTHON_VERSION >= 0x300
#if defined(__GNUC__)
__attribute__((weak)) __attribute__((visibility("default")))
#endif
void Py_GetArgcArgv(int *argc, wchar_t ***argv) {
    *argc = orig_argc;

    *argv = orig_argv;
}
#else
#if defined(__GNUC__)
__attribute__((weak)) __attribute__((visibility("default")))
#endif
void Py_GetArgcArgv(int *argc, char ***argv) {
    *argc = orig_argc;
    *argv = orig_argv;
}
#endif

#if defined(__linux__)
__attribute__((weak)) __attribute__((visibility("default")))
#endif
#if PYTHON_VERSION >= 0x300
int Py_Main(int argc, wchar_t **argv) {
    return 0;
}
#else
int Py_Main(int argc, char **argv) { return 0; }
#endif
#ifdef __cplusplus
}
#endif
#endif

// For cases of gcc used to compile with Nuitka vs. the one used to compile
// libpython.
#if defined(__linux__) && defined(__GNUC__) && !defined(__ZIG__) && !defined(__clang__)
__attribute__((weak)) void __warn_memset_zero_len(void) {}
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
