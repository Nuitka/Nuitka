# Verification procedure

## Choose the scope

Use `git status --short`, the staged and unstaged diffs, and the branch comparison to distinguish
task changes from existing work. Apply every relevant row for a mixed change.

| Task                                   | Checks                                                                                                                     |
| -------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Analysis or review                     | Read-only inspection. Skip the editing gate.                                                                               |
| Planning or documentation only         | Format and spellcheck touched files. Use the manual check below for RST.                                                   |
| Agent configuration                    | Format, spellcheck, validate affected examples and follow any checkout-specific configuration checks.                      |
| Implementation, including tool changes | Run the final gate and the focused checks below.                                                                           |
| Pre-push verification                  | Check the full branch with `--un-pushed` and the relevant focused tests. Use `--check-only` for formatting when reviewing. |

`--un-pushed` selects modified tracked files and changes against the upstream (or a merge base). It
skips new untracked files and submodule contents. Pass new task files separately by name to each
applicable tool, without `--un-pushed`. Never stage files to make them visible to a check. For
unrelated edits, format only your own files and use `--check-only` for the broad pass. For shared
files, inspect the diff and preserve existing hunks. Report unrelated failures separately. If there
are no tracked changes, use explicit paths. Report skipped checks and reasons.

### Fast Inner-Loop Checks (During Iteration)

While iterating across multiple edits, avoid re-running full `--un-pushed` `pylint` after every
small edit (especially on branches with many unpushed commits). Instead, use fast targeted checks on
the touched files during iteration:

- **Python checks:** Run `./bin/check-nuitka-with-pylint <file.py>` on just the edited file (and,
  when installed, `./bin/check-nuitka-with-ruff <file.py>` or
  `./bin/check-nuitka-with-pyright <file.py>`; use `.cmd` on Windows).
- **C static checks:** `./bin/check-nuitka-with-clangd --assume-yes-for-downloads <file.c>` (on
  Windows: `.\bin\check-nuitka-with-clangd.cmd ...`). Requires `.clangd` in the checkout root; run
  `python misc/vscode_config_gen.py` once if missing (e.g., in a fresh worktree).
- **Spellcheck & comment directives:** Run `./bin/check-nuitka-with-codespell <file>` (on Windows:
  `.\bin\check-nuitka-with-codespell.cmd <file>`) whenever adding, editing, or deleting comments,
  docstrings, or string literals (`codespell` fails if deleting a comment leaves an unused word in
  `# spell-checker: ignore`). When deleting or rewording comments in `nuitka/build/static_src/` or
  `nuitka/code_generation/templates/`, verify first that the comment text is not matched by
  `injectCodeAtMarker` or `.replace(...)` in `nuitka/plugins/` or `nuitka/tools/`.

### Final gate for implementation and pre-push checks

Run the following checks once at the end, in order, with the scope above. For each tool, check new
files by explicit path as part of the same step.

1. **Auto-Formatting:** Apply auto-formatting to any file you touch (Python, C, YAML, RST, MD,
   JSON).

   - Command: `./bin/autoformat-nuitka-source --un-pushed --assume-yes-for-downloads`
   - On Windows, use `.\bin\autoformat-nuitka-source.cmd --un-pushed --assume-yes-for-downloads`
     instead.
   - This script applies `black` (plus Python 2 fixups), `isort`, `clang-format`, `mdformat`, and
     YAML schema/formatting checks.
   - On Windows, if a `.cmd` launcher fails with "Python not found", run
     `{Python.exe} misc\vscode_config_gen.py` first to generate `.vscode\.python_alias_path` and
     `.clangd`.

2. **Linting:** Run the project's pylint script after auto-formatting.

   - Command: `./bin/check-nuitka-with-pylint --un-pushed`
   - On Windows, use `.\bin\check-nuitka-with-pylint.cmd --un-pushed` instead.
   - *Constraint:* If pylint fails, fix the errors before asking for review. Do not suppress
     warnings without a very strong reason.

3. **Spellcheck & Comment Hygiene:** Run `codespell` and verify comment discipline on touched
   scopes.

   - Command: `./bin/check-nuitka-with-codespell --un-pushed` (on Windows:
     `.\bin\check-nuitka-with-codespell.cmd --un-pushed`).
   - If the Windows launcher reports a character decoding error on UTF-8 text, run
     `python -X utf8 bin/check-nuitka-with-codespell --un-pushed` with the same scope.
   - Remove any `# spell-checker: ignore` words made unused by comment or docstring edits.
   - Confirm touched functions, classes, and templates contain no code-restating comments, no
     cross-code condition speculation, and no stale copy-pasted comments or docstrings (per
     [the coding standards](./coding-standards.md)).

### Change-Type Verification Matrix

Exercise the changed behavior and compare results with the baseline.
[Audit new CPython API calls](#c-api-audit) even when the change is entirely in a Python code
generator.

| Change type                  | Additional verification                                                                                                                                       |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Python implementation change | [Compare with CPython](#comparing-with-cpython) for output parity. Use `bin/nuitka` directly for compiler-specific checks.                                    |
| Developer tool               | Run the tool and a focused regression check for the changed behavior.                                                                                         |
| C change                     | Run `check-nuitka-with-clangd --un-pushed --assume-yes-for-downloads` and compile/run a representative program exercising the changed helper or runtime path. |
| Package config change        | Build a standalone MRE for the affected package and confirm the compiled binary imports/runs correctly.                                                       |
| SCons change                 | Run `bin/nuitka --version` and exercise `tests/basics/AssertsTest.py` in the relevant compilation modes.                                                      |
| Release/OBS issue            | Fetch the raw OBS/build log, identify the terminal failure, and verify the changed release tooling path.                                                      |
| CPython-suite change         | Use the matching `tests/CPython*` submodule workflow and run the changed CPython comparison test.                                                             |
| Developer Manual             | Run `./bin/check-nuitka-with-restlint` on the touched `Developer_Manual.rst`.                                                                                 |

- **Temporary Verification Files:**

  - All temporary test scripts, reproduction scripts, and their artifacts created during
    verification MUST be placed in `tests/scratch/<task>/`.
  - This directory is git-ignored and ensures the repository remains clean.

### Comparing with CPython

Prefer the existing suite runner or `bin/compare_with_cpython` for regression tests that compare
compiled and interpreted behavior. It normalizes output and suppresses warnings by default. Avoid
adding local warning filters or custom output cleanup to match those defaults. Use direct runs when
the warning itself or the exact raw output is under test.

For example, run a single success case with the target interpreter from the repository root. The two
log options prevent the runner from writing logs beside the test.

```sh
python bin/compare_with_cpython tests/basics/ClassesTest36.py expect_success no_verbose_log no_inclusion_log --output-dir=tests/scratch/class-cell
```

### Reproducing Windows code page problems

For Windows locale or code page problems, see
[Windows code page reproduction](./windows-codepages.md) for process-specific manifests and isolated
Windows Sandbox procedures.

### C API audit

Before finishing, inspect added lines in C sources, headers, templates and C emitted from Python.
Use `git diff -U0 <base> -- nuitka/` with the commit preceding the task as the base. Include any
staged hunks and untracked files missing from that diff. Check each new CPython API call against the
replacement table in `Developer_Manual.rst` and use the applicable Nuitka helper.

When changing exception construction, raise the error inside an active `except` block and compare
`__context__` with CPython. When replacing `PyErr_Format`, remember that the numbered
`SET_CURRENT_EXCEPTION_TYPE0_FORMAT*` helpers take C strings. For Python 3 formats such as `%R` or
`%S`, use `Nuitka_String_FromFormat` and handle callback failure before passing the message to an
exception helper. Test with a raising `__repr__` or `__str__`. On Python 2 the helper maps to
`PyString_FromFormat`, which does not support these object conversions.

## Independent review

The primary agent requests one independent read-only review of the completed work before reporting
back. Only skip automatic review for trivial work with no expected findings. Passing tests, an empty
self-review or a small diff alone do not justify skipping it. A one-line change to ownership, an
exception check or a build flag can affect behavior. An explicit review request always counts, even
for a typo. An existing independent review of the same work satisfies this step.

Use the configured reviewer or an available read-only subagent. Give it the user goal, exact scope
including relevant staged and untracked changes, and test evidence. Ask for correctness, regressions
and missing tests with file and line evidence. Explicitly ask for violations of all applicable
project rules; passing tests do not replace checking those rules. Include the diagnostic question
below when applicable. Wait for the result, assess findings and verify any corrections within scope.
If delegation is unavailable or disallowed, review the work yourself and disclose the limitation.

### Diagnostic feedback

When a reasoning summary, investigation notes or tool results are available, give the reviewer the
relevant redacted observations. Ask whether an earlier clue could have led to the confirmed cause
with substantially less work. Use only evidence available at the time. A long investigation alone or
a necessary check that ruled out a plausible cause does not establish a detour.

For an avoidable detour, propose the smallest reusable change to an existing rule, skill or subtree
guide. Name the file, the missed clue, the earlier check and the suggested wording. Check whether
the guidance already exists. If so, improve its discoverability where needed. Report proposals
separately from correctness findings, even when there are no defects. Leave instructions unchanged
unless the user asks for an edit. Omit proposals without supporting evidence.

## Workflow

- **Bugs & Implementation:**

  - For file operations, prefer functions in `nuitka.utils.FileOperations` and add them if missing.

- **Tests:**

  - On Windows, ensure a suitable Python version is installed (e.g.,
    `~/AppData/Local/Programs/Python/Python313`, or check `.vscode/.python_alias_path`).
  - Under WSL, the Windows host installs are runnable directly through `/mnt/c`, e.g.
    `/mnt/c/Python27/python.exe` for Python 2.7 and `/mnt/c/Python26/python.exe` for Python 2.6;
    those binaries cannot open `/home/...` paths, so use a Windows-accessible checkout and its
    scratch directory. Prompt the user to install if missing a suitable version.
  - When you only need to vary Nuitka command line flags for an existing repository test case,
    prefer reusing it via `NUITKA_EXTRA_OPTIONS`.
  - For SCons changes, follow the `change-scons` skill for the mode matrix and output comparison.

- **Execution:**

  - Pass `--output-dir=tests/scratch/<task>/` and keep reports and logs there too. For direct
    compiler runs use `bin/nuitka` to avoid setting `PYTHONPATH` manually.
  - On Windows (`cmd` or PowerShell), `bin/nuitka` has no file extension and cannot be executed
    bare; always invoke `<python> bin\nuitka ...` (using `python` or the interpreter path in
    `.vscode\.python_alias_path`).
  - Do not disable ccache or clache by default; they are expected to invalidate correctly, and
    bypassing them is not a general-purpose fix.
  - If a ccache or clache issue is suspected, stop and prompt the user before disabling or clearing
    the cache, including the observed evidence and exact command.

## Documentation & Conduct

- Follow the [coding standards](./coding-standards.md) when editing or reviewing code.
- Refer to [`README.rst`](../../README.rst) for User Manual and usage context.
