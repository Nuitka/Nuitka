# Standard Package Config Guidance

Applies to `standard.nuitka-package.config.yml` in this directory. The general rules in
`.agents/rules/coding-standards.md` still apply; this file holds the config-local detail.

- **Checksum lines are auto-managed:** `# checksum:` markers belong to
  `bin/autoformat-nuitka-source`. Never edit or remove them by hand; run the autoformatter on this
  file after any change so the checksum and schema formatting stay valid.
- **`description:` values are user-visible:** Anti-bloat descriptions are logged to users. Keep them
  factually accurate, but do not churn formulaic text that is already accurate.
- **Missing implicit imports:** Follow the `fix-module-not-found-error` skill, which includes
  running the autoformatter on this file and verifying with a standalone build.
- **Verify package changes** with a standalone MRE that imports/runs correctly, per the "Package
  config change" row of the verification matrix in `.agents/rules/verification.md`.
