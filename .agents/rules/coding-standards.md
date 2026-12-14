---
trigger: always_on
description: Python and C coding standards, naming conventions, docstring, and comment rules for Nuitka.
---

# Editing Nuitka

Before editing or reviewing source or templates, read
[.agents/references/coding-standards.md](../references/coding-standards.md), including the comment
audit.

Use CamelCase classes, camelCase functions, snake_case arguments, explicit internal arguments, and
Nuitka's file and execution helpers. Document non-obvious contracts. Keep comments about external
constraints and remove stale narration in touched scopes. Preserve replacement hooks, tool
directives and existing TODOs. Use braces for C control flow. Edit generators at the source.

Never change the Git index with `git add` or `git reset` unless explicitly asked. The user may be
selectively staging reviewed hunks.
