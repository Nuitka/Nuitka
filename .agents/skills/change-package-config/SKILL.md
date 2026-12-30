---
name: change-package-config
description: Change Nuitka package configuration for implicit imports, DLLs, data files or anti-bloat rules. Use when editing .nuitka-package.config.yml files.
---

# Change package configuration

- Read `nuitka/plugins/standard/AGENTS.md`. Establish a standalone baseline with the affected
  package version. Capture the compilation report and test the actual runtime feature.
- Locate the responsible module in the report and compare nearby entries with
  `nuitka/package_config/nuitka-package-config-schema.json`. For an omitted dependency use the
  `fix-module-not-found-error` skill.
- Choose the matching section. Use `implicit-imports` for Python modules, `dlls` for native runtime
  libraries, and `data-files` for resources. For `anti-bloat`, confirm the removed dependency is
  optional and exercise the remaining path. Limit conditions to affected platforms, versions or
  modes when the evidence warrants it.
- Run `./bin/autoformat-nuitka-source <config-file>` (`.cmd` on Windows) for schema and checksum
  validation. Rebuild, compare the report entries and run the standalone binary outside the source
  directory. Verify onefile extraction too if the fix depends on it.
