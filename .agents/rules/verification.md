---
trigger: always_on
description: Formatting, static analysis, verification matrix, and execution workflow for Nuitka.
---

# Verification scope

Analysis and reviews are read-only. Before changing files, diagnosing a failure or running checks,
follow [.agents/references/verification.md](../references/verification.md). Use targeted checks
while iterating. For implementation, finish with formatting, pylint, codespell and focused tests.
Include new untracked files explicitly and preserve unrelated work. Put transient output in
`tests/scratch/<task>/`.

Before finishing a change or diagnosis, the primary agent must request an independent read-only
review as described in the **Independent review** section of that file. Skip it only when the task
is clearly trivial and no findings are reasonably expected, such as a typo in ordinary prose. If in
doubt, request review. Honor explicit review requests and opt-outs. Reviewers must not delegate
another review.
