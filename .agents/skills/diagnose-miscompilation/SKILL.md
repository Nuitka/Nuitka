---
name: diagnose-miscompilation
description: Diagnose different results, exceptions or crashes between CPython and a compiled program. Use before changing compiler logic to isolate the first divergence.
---

# Isolate a miscompilation

1. Record the interpreter, Nuitka version, options, inputs and environment. With the same
   interpreter, compare direct execution against the compiled binary, including exit status, stdout
   and stderr. Separate build failures from differences at runtime.
2. Use the `create-mre` skill to preserve that difference. Check for dependence on a specific mode,
   Python version or input by varying one factor at a time. For a missing module in standalone mode,
   use the `fix-module-not-found-error` skill.
3. Inspect the optimized tree with `--xml=tests/scratch/<task>/tree.xml` and trace the first
   divergent expression into the generated module C. Use `--generate-c-only` for faster inspection
   once the failing binary is established. Compare evaluation order, side effects, exception exits
   and temporary ownership. Use a debug build for runtime assertions.
4. Identify the first incorrect layer. For an authorized fix follow the `change-compiler-node` skill
   or the `change-c-runtime` skill. Capture a regression case in the nearest suite, verify the
   original failure disappears, then repeat the same CPython comparison.
