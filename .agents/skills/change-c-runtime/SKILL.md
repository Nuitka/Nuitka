---
name: change-c-runtime
description: Change handwritten C runtime helpers, loader code or headers under nuitka/build/. Use for reference ownership, C API and debug-build changes.
---

# Change a runtime helper

1. Read `nuitka/build/AGENTS.md` and the
   [compiler contracts](../../references/compiler-invariants.md). Trace the declaration, definition
   and generated callers. If a helper is generated, follow the `change-compiler-node` skill and edit
   the corresponding Jinja template.
2. Check the C API replacement table in `Developer_Manual.rst` and existing helpers in
   `nuitka/build/include/nuitka/`. Establish whether each argument is borrowed or stolen and whether
   the return is borrowed, owned or a status code. Account for early exits and callbacks that can
   invalidate references. Preserve the active exception during cleanup. For shared mutable fields,
   apply the [NoGIL checks](../../references/compiler-invariants.md#free-threaded-python-nogil).
3. Match real failure modes to caller checks. Distinguish runtime-sized allocations from ignored OOM
   and guaranteed imports. Keep debug checks under `_NUITKA_DEBUG` and search for replacement
   markers before changing comments.
4. Exercise success and failure paths in a small compiled program.
   [Compare with CPython](../../references/verification.md#comparing-with-cpython) and rerun with
   `--debug` for ownership or assertion changes. Include relevant version or platform branches in
   the test report.
5. Run the [C API audit](../../references/verification.md#c-api-audit) on the final diff and follow
   the C verification checks, including clangd.
