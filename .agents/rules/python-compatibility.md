---
trigger: always_on
description: Strict Python 2.6/2.7 compatibility rules for Nuitka source code.
---

# Python compatibility

Nuitka implementation code must parse and run on Python 2.6 and 2.7. Version checks cannot hide
newer syntax. Use `nuitka.__past__` and cross-version helpers. Standalone developer scripts with a
Python 3 shebang may target Python 3. Before Python work, read the constraints in
[.agents/references/python-compatibility.md](../references/python-compatibility.md).
