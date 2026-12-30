---
name: change-scons
description: Modify Nuitka's SCons build configuration, compiler selection, caching, or backend and onefile compilation flags.
---

# Change the SCons backend

1. Read `nuitka/build/AGENTS.md`. Record `python bin/nuitka --version` and the failing command with
   `--show-scons`. Identify the actual compiler, target architecture and mode.
2. Trace the option from `nuitka/MainControl.py` or `nuitka/freezer/Onefile.py` through
   `nuitka/build/SconsInterface.py` to `Backend.scons` or `Onefile.scons` in `nuitka/build/`.
   Inspect the matching compiler settings and spawn helpers. Distinguish arguments for the payload
   from those for the onefile bootstrap. Preserve compiler cache behavior and the cache policy in
   the verification procedure.
3. Compare `python tests/basics/AssertsTest.py` with builds of the same script using
   `python bin/nuitka --mode=<mode> --output-dir=tests/scratch/<task>/<mode> --show-scons tests/basics/AssertsTest.py`.
   Exercise accelerated, standalone, module and onefile modes for shared changes. For an isolated
   change cover the affected modes and document the scope. Run executables with `--run`. For module
   mode, import `AssertsTest` from the output directory with the matching interpreter and verify the
   imported file is the compiled extension.
4. Inspect the compiler and linker commands for the intended difference. Compare output and exit
   status, then rerun the original failing command. Record untested toolchains.
