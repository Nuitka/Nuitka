---
description: Run the verification checks for the current changes
---

Run the verification for the current changes, following `.agents/rules/verification.md`:

1. Run fast targeted inner-loop checks on the touched files only (pylint, clangd for C, and
   codespell when comments or strings changed).
2. Then run the mandatory final gate once, in order:
   `./bin/autoformat-nuitka-source --un-pushed --assume-yes-for-downloads`,
   `./bin/check-nuitka-with-pylint --un-pushed`, `./bin/check-nuitka-with-codespell --un-pushed`
   (`.cmd` variants on Windows).
3. Run the focused verification from the change-type matrix for the area touched.

Focus area (optional): $ARGUMENTS

Report each command's outcome separately. Fix failures you introduced; do not suppress warnings
without a strong reason.
