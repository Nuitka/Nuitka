# Compiler Invariants

## Out-of-Memory (`MemoryError`) Handling

Nuitka distinguishes between bounded routine allocations and runtime-sized allocations that can
overflow or exhaust memory:

- **Ignored (`MemoryError` not modeled):** Small, fixed-size, compile-time-sized, or input-bounded
  allocations are assumed to succeed; do **not** add OOM error-handling branches for them.
  - **Compiler nodes & codegen:** Nodes whose C helper can only fail on OOM return `False` from
    `mayRaiseException()` and `mayRaiseExceptionOperation()`, do not call
    `trace_collection.onExceptionRaiseExit(...)`, and generate `needs_check=False` (emitting an
    assertion in debug builds).
    - Examples: `MAKE_SLICE_OBJECT*`, `LIST_COPY`, `DICT_COPY`, `LIST_APPEND*`, `str.splitlines()`,
      and `str.capitalize()`.
  - **C runtime (`nuitka/build/`):** Do **not** add `if (ptr == NULL) { PyErr_NoMemory(); ... }` or
    OOM `NULL`-return rollback branches for small, fixed-size, or bounded C allocations (e.g.,
    `NuitkaMem_Malloc`, `NuitkaMem_Calloc`, `NuitkaObject_Malloc`, `PyMem_Malloc`, `malloc`, small
    `MAKE_TUPLE*`, or fixed-size object and buffer allocations). Check them **only** with assertions
    (`assert(ptr != NULL)` / `CHECK_OBJECT(...)`). Continue to handle genuine non-OOM failure
    returns (such as codec/encoding errors or `%R`/`%S` formatting callbacks that can raise Python
    exceptions).
- **Handled (`MemoryError` / `OverflowError` modeled):** Operations whose allocation size comes from
  runtime values and can overflow `Py_ssize_t` or deliberately trigger `MemoryError` (including in
  tests) **must** keep exception exits (`onExceptionRaiseExit(MemoryError)` / `BaseException`,
  `mayRaiseExceptionOperation() == True`, and `needs_check=True` in C codegen).
  - Examples: sequence repetition (`str * n`, `bytes * n`, `list * n`, `tuple * n`), `bytes(n)` /
    `bytearray(n)`, container construction from large ranges (`list(range(n))` / `tuple(range(n))`
    when length exceeds the compile-time threshold), string padding with runtime widths
    (`str.ljust`, `str.rjust`, `str.center`, `str.zfill`), `str.expandtabs`, and arbitrary-precision
    integer growth (`a ** b`, `a << b`).

## Exception Alignment

- **Derive may-raise from the node:** Code generation must query the node (for example
  `expression.mayRaiseExceptionOperation()` or `statement.mayRaiseException(BaseException)`) rather
  than hardcoding `may_raise` / `needs_check` flags.
- **Exact bidirectional agreement:** Optimization (`computeExpression` /
  `trace_collection.onExceptionRaiseExit(...)`), the node's `mayRaiseException*()` methods, and C
  code generation must agree in both directions - emit a C error exit (`needs_check=True` /
  `may_raise=True`) **if and only if** the operation can raise a modeled exception and optimization
  annotated an exception exit for it.
- **Separate operation raises from child raises:** For expression operations, implement
  `mayRaiseExceptionOperation()` to describe only the operation itself and prefer it over
  `mayRaiseException(BaseException)` in code generation so child-only exceptions do not force
  redundant error checks after the helper call.

## No Bug-Hiding or Silent Fallbacks

- Never mask broken invariants with defensive `if x is None: return None`, broad
  `try: ... except Exception:`, `getattr(env, ..., default)` probes for attributes that should be
  initialized on `env`, or silent fallback defaults (such as mapping an unknown architecture to
  `"x64"`).
- Initialize fields unconditionally where objects are created, and `assert` (or fail loudly with
  `sysexit`) when an invariant is violated.

## Borrowed-Value Protection & Temporary Lifetimes

- Whenever a code generator evaluates multiple expressions sequentially and holds an earlier
  temporary live while evaluating later expressions, wrap the evaluation in
  `withBorrowedValueScope(context)` (if not already inside one) and call
  `promoteBorrowedValue(value_name, later_expressions, emit, context)` after each earlier value.
- Variable writes, deletions, and releases (`StatementAssignmentVariable`, `StatementDelVariable`,
  `StatementReleaseVariable`) all invalidate borrowed references and must be treated uniformly by
  write-detection and promotion helpers.
- Custom or deferred temporary releases belong inside `getReleaseCode` / `DeferredReleaseCodes`,
  never as ad-hoc `Py_DECREF` followed by extra cleanup or placed after error checks and branches.

## Free-threaded Python (NoGIL)

- Trace all readers and writers of a shared field, including inspection and error paths. Another
  thread can replace or clear the value even without a Python callback. A borrowed pointer or an
  atomic load alone does not keep the referent alive.
- Use an existing strong-reference getter or acquire the reference under the same lock that protects
  updates. Swap owned references under the lock and release displaced values after unlocking. A
  finalizer can reenter the object.
- Check the lifetime of a closure cell separately from its contents. An empty cell still needs
  release on normal and exceptional exits. When changing cleanup, test a closure that escapes before
  assignment. Put a weakly referenced marker in the cell, drop the closure and cell, collect garbage
  and check that the marker is gone.
- Exercise concurrent access and the ordinary GIL path. For a NoGIL run, verify that
  `sys._is_gil_enabled()` is false in the process running the test after imports, including the
  compiled program. A free-threaded build can run with the GIL enabled.

## C Runtime, Loader & Debug Contracts

Follow `nuitka/build/AGENTS.md` for the C runtime, loader, hard-import, and debug-build contracts
(loader entries stay `const`, guaranteed hard imports cannot raise, internal C helpers over CPython
DLL calls, debug-only checks under `_NUITKA_DEBUG`).

## AST, Node Design & Concrete Type Checks

- **Single-pass AST visits:** Do not add extra full `ast.walk(...)` passes during tree building;
  enforce syntax and semantic checks during the regular AST visit.
- **Node mixins & constant types:** Use `SideEffectsFromChildrenMixin` when a node has no own side
  effects, use `getCompileTimeConstantType()` (overridden as `@staticmethod` on constant ref node
  classes) instead of `type(node.getCompileTimeConstant())`, and do not add unused
  `computeExpression` overrides on nodes whose computation is handled by `auto_compute_handling`.
- **Concrete type checks:** For internal concrete classes (such as C-API argument descriptors
  `CArg`, `ConstantArg`, `TupleArg`, `OptionalArg`, AST node classes, or built-in scalar/container
  types where subclasses are not expected), prefer exact `type(x) is Cls` / `type(x) in (...)`
  checks over `isinstance(...)`.
- **Versioned nodes over distributed version checks:** Keep each node's semantics consistent. When
  Python versions differ materially, use version-specific node implementations instead of spreading
  version-dependent branches through optimization and code generation. When a Python version adds or
  removes a trailing node child (for example Python 2 vs 3 `compile` `optimize`, or Python 3.12 vs
  3.13+ type parameter `default_value`), split the node into version-specific classes (`*Before*` /
  `*Since*`) with exact `named_children` rather than slicing `arg_desc` in code generation.
