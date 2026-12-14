# Standard Package Config Guidance

For `standard.nuitka-package.config.yml` in this directory, follow the
[coding standards](../../../.agents/references/coding-standards.md).

- **Checksum lines are auto-managed:** `# checksum:` markers belong to
  `bin/autoformat-nuitka-source`. Never edit or remove them by hand; run the autoformatter on this
  file after any change so the checksum and schema formatting stay valid.
- **`description:` values are user-visible:** Anti-bloat descriptions are logged to users. Keep them
  factually accurate, but do not churn formulaic text that is already accurate.
- **Missing implicit imports:** Follow the `fix-module-not-found-error` skill, which includes
  running the autoformatter on this file and verifying with a standalone build.
- **Verify package changes** with a standalone MRE that imports/runs correctly, per the "Package
  config change" row of the [verification matrix](../../../.agents/references/verification.md).
