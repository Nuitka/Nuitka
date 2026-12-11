# Code Generation Guidance

Applies to `nuitka/code_generation/`, including `templates_c/*.c.j2` and `templates/*.py`. The
general rules in `.agents/rules/coding-standards.md` and `.agents/rules/compiler-invariants.md`
still apply; this file holds the codegen-local detail.

- **Never edit generated outputs directly.** Many specialized C helpers are generated from Jinja2
  templates in `templates_c/*.c.j2`: edit the `.j2` template and regenerate with
  `./bin/generate-specialized-c-code` (`.cmd` on Windows). Generated Python helpers come from
  `nuitka/tools/specialize/templates_python/*.py.j2`; see `nuitka/tools/specialize/AGENTS.md`.
- **Template comments:** Use Jinja `{# ... #}` comments for template rationale, disabled ideas, and
  `TODO`s instead of target-language comments (`//`, `/* */`, `#`) that get stamped out across
  generated files. Exception: intentional replacement-hook markers such as `// NUITKA_...` in
  `CodeTemplates*.py`, which commercial plugins match literally - never delete or reword those
  without searching `nuitka/plugins/` and `nuitka/tools/` first.
- **Preserve tool directives:** `WARNING, this code is GENERATED`, `# pylint: disable=...`,
  `# spell-checker: ignore`, and `# isort:start` in generated files must survive regeneration.
- **Handwritten templates:** Do not add new `renderTemplateFromString` calls in `templates/*.py`;
  use plain `%` format strings. Do not manually indent triple-quoted C codegen strings solely for
  unformatted C readability (`clang-format` formats generated C when inspected).
- **Generated classes:** Give them the same concise docstring they would have if hand-written,
  without `"Generated from ..."` meta-boilerplate and without duplicating base-method docstrings on
  overrides.
- **Exception and lifetime alignment:** Keep optimization, `mayRaiseException*()` methods, and C
  code generation in exact agreement, and protect borrowed temporaries with
  `withBorrowedValueScope(context)` / `promoteBorrowedValue(...)`, per
  `.agents/rules/compiler-invariants.md`. Releases belong in `getReleaseCode` /
  `DeferredReleaseCodes`, never as ad-hoc `Py_DECREF` after error checks.
