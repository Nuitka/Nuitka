---
description: Reduce a reproducer to a minimal example following the create-mre skill
---

Follow the `create-mre` skill to reduce $ARGUMENTS to a minimal, self-contained reproducer:

- Work only on the scratch copy in `tests/scratch/`, define the reproduction oracle first, and
  revert any reduction step that stops matching it.
- Keep the original failing invocation as close as possible, with
  `--report=tests/scratch/compilation-report.xml`.
- Present the final minimal code when done.
