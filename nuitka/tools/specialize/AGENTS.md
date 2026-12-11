# Specialization Template Guidance

Applies to `nuitka/tools/specialize/`, including `templates_python/*.py.j2` which generate the
specialized Python node classes and mixins (e.g. `nuitka/nodes/*Generated.py`,
`ChildrenHavingMixins.py`). The general rules in `.agents/rules/coding-standards.md` still apply;
this file holds the template-local detail.

- **Never edit generated outputs directly.** Edit the `.py.j2` template here and regenerate with
  `./bin/generate-specialized-python-code` (`.cmd` on Windows), then inspect the `git diff` of the
  generated files. Specialized C helpers are generated from `nuitka/code_generation/templates_c/`
  instead; see `nuitka/code_generation/AGENTS.md`.
- **Template comments:** Use Jinja `{# ... #}` comments for template rationale, disabled ideas, and
  `TODO`s instead of Python `#` comments or docstring text that gets stamped out across every
  generated file.
- **Preserve tool directives:** `WARNING, this code is GENERATED`, `# pylint: disable=...`,
  `# spell-checker: ignore`, and `# isort:start` in generated files must survive regeneration.
- **Generated classes:** Give them the same concise docstring they would have if hand-written,
  without `"Generated from ..."` meta-boilerplate and without duplicating base-method docstrings on
  overrides.
