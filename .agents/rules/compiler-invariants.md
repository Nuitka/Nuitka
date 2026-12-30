---
trigger: always_on
description: Core Nuitka compiler invariants for OOM/MemoryError modeling, exception alignment, borrowed values, C runtime contracts, and node design.
---

# Compiler invariants

For work on the tree, nodes, optimization, code generation, runtime or templates, read
[.agents/references/compiler-invariants.md](../references/compiler-invariants.md) before analysis or
edits.

Align optimization exits, operation-specific raises and C error checks in both directions.
Distinguish ignored bounded OOM from modeled runtime growth. Protect borrowed values across later
expressions, including deletion and release. Assert invariants instead of masking defects.
