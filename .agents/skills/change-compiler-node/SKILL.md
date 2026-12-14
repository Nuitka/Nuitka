---
name: change-compiler-node
description: Change a Nuitka compiler node, optimization value trace, or C code-generation helper. Use when modifying nuitka/nodes/, nuitka/optimizations/, nuitka/code_generation/, nuitka/c_types/, or their Jinja templates, or when implementing a compiler fix after diagnosis.
---

# Change a Compiler Node or Code-Generation Helper

Most compiler changes span three layers that must agree exactly: the node and its optimization
(`computeExpression` / value traces), its `mayRaiseException*()` contract, and the C code generator
(plus the C helper or Jinja template it calls). Work through them deliberately instead of editing
one layer and hoping the others follow.

Read the [compiler contracts](../../references/compiler-invariants.md) for OOM modeling, exception
alignment, borrowed-value protection and node design. Consult the local guidance in
`nuitka/code_generation/AGENTS.md`, `nuitka/tools/specialize/AGENTS.md`, and
`nuitka/build/AGENTS.md`. This skill is the sequence; those files are the contracts.

## 1. Map the operation end to end

Before editing, locate every layer of the feature or bug by searching for the node/operation name:

- Node class and children in `nuitka/nodes/` (and shapes in `nuitka/nodes/shapes/`, specs in
  `nuitka/specs/` when the operation is spec-driven).
- Optimization handling: `computeExpression` overrides, `auto_compute_handling`, and
  `trace_collection.onExceptionRaiseExit(...)` calls in `nuitka/optimizations/`.
- Code generation: the `get*Code` function in `nuitka/code_generation/` (and `c_types/` when the C
  type descriptor changes).
- C helper: `nuitka/build/static_src/` handwritten code, or a `templates_c/*.c.j2` template when the
  helper is generated.

## 2. Classify exception behavior first

Use the OOM rule in the compiler contracts to decide whether the operation's failures are ignored
(fixed-size/bounded allocation only) or modeled (runtime-sized allocation,
`MemoryError`/`OverflowError` possible). Then keep all three sides in exact bidirectional agreement:

- Optimization annotates the exception exit if and only if the operation can raise the modeled
  exception.
- `mayRaiseExceptionOperation()` describes only the operation itself (not child expressions).
- Code generation derives `needs_check` from the node, never hardcodes it.

Misalignment here produces either missing error checks (crashes) or redundant checks (silent
performance loss), and tests often only catch the former.

## 3. Check borrowed-value lifetimes

If the generator evaluates several expressions sequentially and holds an earlier temporary while
later ones run, wrap it in `withBorrowedValueScope(context)` and call `promoteBorrowedValue(...)`
after each earlier value. Variable writes/deletes/releases invalidate borrowed references. Custom
releases belong in `getReleaseCode` / `DeferredReleaseCodes`, never as ad-hoc `Py_DECREF` after
error branches.

## 4. Edit templates, not generated files

- Generated C/Python helpers: edit the `.j2` template, then regenerate with
  `./bin/generate-specialized-c-code` or `./bin/generate-specialized-python-code` (`.cmd` on
  Windows) and inspect the diff of generated outputs.
- New behavior across Python versions: prefer version-specific node classes (`*Before*` / `*Since*`)
  with exact `named_children` over slicing arguments in code generation.
- New nodes with no own side effects: use `SideEffectsFromChildrenMixin`; use
  `getCompileTimeConstantType()` instead of probing constant types.

## 5. Reproduce, then verify

- For a bug: build an MRE first with the `create-mre` skill (oracle defined, scratch copy in
  `tests/scratch/<task>/`, separate baseline and reduced outputs).
- Find the nearest existing test (`tests/basics/`, `tests/programs/`, `tests/optimizations/`,
  `tests/syntax/`) and extend it, or add one alongside the change. Vary flags through
  `NUITKA_EXTRA_OPTIONS` instead of duplicating test files.
- Run the affected test through `bin/nuitka`; for C-runtime or template changes, also compile/run a
  representative program and use `./bin/check-nuitka-with-clangd` on touched C files.
- Finish with the targeted checks and final gate in the
  [verification procedure](../../references/verification.md).

## Common pitfalls

- Recording an exception exit in optimization but forgetting `mayRaiseExceptionOperation()` (or the
  reverse) - verification compiles, but compiled code then checks (or skips) wrongly.
- Editing a generated file; the next regeneration silently discards the change.
- Promotion of borrowed values only for assignments, forgetting deletes/releases also invalidate.
