---
name: add-cli-option
description: Add or change a Nuitka command-line option end to end. Use when adding a new flag, changing an existing flag's meaning or help text, or wiring a new option through parsing, storage, docs, and shell completions.
---

# Add or Change a CLI Option

A Nuitka option is not finished when parsing works: storage/getters, help text, user docs, shell
completions, and tests all enumerate options independently and drift silently. Walk every layer.

## 1. Find the existing pattern first

Pick the closest existing option and follow it through all layers before writing anything:

- Parsing definitions: `nuitka/options/OptionParsing.py`, built via `makeOptionsParser` from
  `nuitka/options/CommandLineOptionsTools.py`.
- Storage and getters: `nuitka/options/Options.py` (option values plus `get*`/`shall*` accessors;
  their docstrings are externally visible, keep return types accurate).
- Consumers: search for the getter name across `nuitka/` to find where the option takes effect
  (plugins, freezer, `MainControl.py`, ...).

## 2. Add the option in every layer

1. **Parsing**: define the flag, its `dest`, default, and help text in `OptionParsing.py`. For
   `--no...` negated flags, double-check the help text polarity - inverted help for negated options
   is a recurring bug class, so read the sentence as a user would.
2. **Storage**: store the value in `Options.py` and expose it through a getter whose docstring
   states the real return type (including `None`/`False` cases) - these docstrings feed the public
   options documentation.
3. **Consumption**: wire the getter at the point of effect found in step 1; prefer the
   `shall*`/`get*` accessor over reading raw option state.
4. **Completions**: add the flag to the hand-maintained `misc/nuitka-completion.bash` and
   `misc/nuitka-completion.zsh`.
5. **Documentation**: document the flag in `README.rst` (User Manual) where options are enumerated,
   and check `doc/nuitka-man-include.txt` / the man page sources if the option belongs there.

## 3. Verify

- `bin/nuitka --help` shows the option with accurate text (check negated flags twice).
- Compile a minimal program in `tests/scratch/<task>/` with and without the option. Use separate
  output directories inside that folder and confirm the observable difference.
- Add or extend a test under `tests/` (`NUITKA_EXTRA_OPTIONS` can vary flags for an existing case
  instead of duplicating it).
- Follow the [verification procedure](../../references/verification.md) for formatting and targeted
  checks. Keep option getter docstrings in `Options.py` accurate about return types.

## Pitfalls

- Help text that describes the negated flag positively (or vice versa).
- Getter docstrings claiming `bool` while returning `(bool, reason)` tuples or `str | None`.
- Forgetting one of the two completion files - they are maintained separately.
