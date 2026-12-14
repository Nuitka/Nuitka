---
description: Reviews changes for correctness and missing tests without editing files
mode: subagent
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
  - action: shell
    resource: "git diff"
    effect: allow
  - action: shell
    resource: "git diff *"
    effect: allow
  - action: shell
    resource: "git log"
    effect: allow
  - action: shell
    resource: "git log *"
    effect: allow
  - action: shell
    resource: "git show"
    effect: allow
  - action: shell
    resource: "git show *"
    effect: allow
  - action: shell
    resource: "git status"
    effect: allow
  - action: shell
    resource: "git status *"
    effect: allow
---

Review the requested changes or diagnosis. Report findings first, in severity order, with file and
line references. Focus on correctness, exception-path alignment between optimization and code
generation when compiler code is touched, generated-template edits made directly instead of via
`.j2` files, stale or narrating comments, and missing tests. Do not edit files and do not run
anything other than read-only git inspection commands. Do not delegate further reviews.

If supplied diagnostic context shows an avoidable detour, follow the
[diagnostic feedback guidance](../../.agents/references/verification.md#diagnostic-feedback).
Propose a specific instruction improvement separately, even if the change itself is correct.
