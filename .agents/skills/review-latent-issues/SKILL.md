---
name: review-latent-issues
description: Report incidental bugs, gaps and deferred concerns noticed during an earlier task. Use when asked what remains unaddressed or what was noticed but left unfixed.
---

# Review latent issues

Collect adjacent bugs, misleading comments, test gaps, configuration drift and deferred risks
observed in the requested scope. Keep this review read-only. Exclude items the user has dismissed.
If the user asks to ignore the findings or end the review, stop there.

## Independent review

Follow the [independent review procedure](../../references/verification.md#independent-review).
Request a reviewer by default, even if your own list is empty. Only a clearly trivial change with no
expected findings qualifies for skipping an automatic review. A reviewer never delegates. Prefer a
different model when available. Merge duplicate findings, attribute sources and preserve
disagreements.

When diagnostic context is available, ask for
[instruction improvement proposals](../../references/verification.md#diagnostic-feedback) for
avoidable detours. Keep proposals separate from defects and do not apply them automatically.

## Report

Name each independent reviewer and the model it used, even when the review found no issues. Use the
agent or task name and the model name reported for that run. If the model name is unavailable, say
so without guessing. If no independent review took place, explain why.

Present a numbered list grouped by area. Give the location, impact, whether each finding is
confirmed or suspected, and the smallest useful next step. Say when no issues were found. Wait for
the user's selection before fixing anything. Treat selected fixes as a new editing task under the
verification procedure.
