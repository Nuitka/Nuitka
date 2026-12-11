# Build & C Runtime Guidance

Applies to `nuitka/build/` (SCons scripts, `include/`, and `static_src/` C runtime). The general
rules in `.agents/rules/coding-standards.md` and `.agents/rules/compiler-invariants.md` still apply;
this file holds the build-local detail.

- **Loader entries stay `const`:** Never store mutable runtime load state inside
  `Nuitka_MetaPathBasedLoaderEntry`; keep mutable module state in separate variables.
- **Guaranteed hard imports cannot raise:** `IMPORT_HARD_*` and direct-entry hard imports abort on
  missing standard-library modules rather than raising Python exceptions. Keep error checks omitted
  for guaranteed hard imports and assert non-`NULL` where checks are skipped.
- **Internal C helpers over CPython DLL calls:** Always prefer Nuitka's own C helpers over slow or
  hookable CPython DLL calls, and avoid calling any CPython C-API function that has a replacement in
  the C-API replacement table of `Developer_Manual.rst` (for example `NuitkaMem_*` /
  `NuitkaObject_*`, `DICT_GET_ITEM0`/`1`, `Nuitka_Unicode_CompareWithASCIIString`,
  `CHECK_AND_CLEAR_ERROR_OCCURRED`, `RAISE_IMPORT_ERROR*`, `unlikely(...)` on error branches). Do
  not add redundant `PyUnicode_Check` checks before helpers that already check it, and avoid
  hashing-error paths for known string constants.
- **No OOM handling for small or bounded allocations:** Do not add
  `if (ptr == NULL) { PyErr_NoMemory(); ... }` or OOM `NULL`-return rollback branches for small,
  fixed-size, or bounded C allocations; assume they succeed and check only with
  `assert(ptr != NULL)` or `CHECK_OBJECT(...)` (see "Out-of-Memory (`MemoryError`) Handling" in
  `.agents/rules/compiler-invariants.md`).
- **Debug-only checks stay out of release builds:** Sanity magic markers, extra payload-name checks,
  and heap-preservation capacity checks belong under `#ifdef _NUITKA_DEBUG` inside a single shared
  function body (never duplicated debug/release function bodies).
- **Replacement-hook comments:** Never delete, reword, or reformat `// NUITKA_...` markers or stage
  marker comments in `static_src/*.c` without first searching `nuitka/plugins/` and `nuitka/tools/`
  for literal string-replacement matches; see the "Preserve Plugin Replacement-Hook Comments" rule
  in `.agents/rules/coding-standards.md`.
- **SCons changes:** Verify with `bin/nuitka --version` plus `tests/basics/AssertsTest.py` in the
  relevant compilation modes, per the "SCons change" row of the verification matrix in
  `.agents/rules/verification.md`.
