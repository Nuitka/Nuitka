# Reproducing Windows code page problems

On Windows 11, use the process-specific Fusion manifest setting `activeCodePage` with a locale name,
e.g. `zh-CN` for ANSI/OEM code page 936 or `ja-JP` for 932. This does not require changing the host
system locale or restarting Windows. Windows 10 only supports `UTF-8` here. See
[Microsoft's application manifest documentation](https://learn.microsoft.com/en-us/windows/win32/sbscs/application-manifests#activecodepage).

For a native repro, copy the executable (or the distribution if it requires adjacent DLLs) into
`tests/scratch/<task>/`. Preserve its existing manifest, including trust, compatibility and
long-path settings. With the Windows SDK's Manifest Tool (`mt.exe`), extract resource 1, add the
following element under the existing asm.v3 `application/windowsSettings` element, then embed the
modified manifest in the **scratch copy only**:

```xml
<activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">zh-CN</activeCodePage>
```

For PowerShell, given `$mt` (the SDK tool path), `$original`, `$copy` and `$manifest`:

```powershell
& $mt "-inputresource:$original;#1" "-out:$manifest"
# Edit the extracted XML, preserving namespaces and existing settings.
& $mt "-manifest" $manifest "-outputresource:$copy;#1"
```

Verify the effective code pages **inside the tested process**, e.g. with
`ctypes.windll.kernel32.GetACP()` and `GetOEMCP()`. A console code page is separate: verify
`GetConsoleCP()` and `GetConsoleOutputCP()`, and if needed set it with `chcp` in a separately
created console, never the user's shared console. Pass Unicode filenames through Python's
`subprocess` argument list and use UTF-8 logs rather than relying on console rendering. Compare
ASCII and non-ASCII names under both the normal and modified code pages, including CPython.

This reproduces process-level code page behavior without administrative changes. GDI and some other
system-locale-dependent APIs can still use the host system code page. If the bug remains
unreproduced, use an isolated Windows VM or Sandbox with the real target system locale, verifying it
after a guest restart. Do not change the host's system locale for a repro without explicit
permission.

## Real Windows system locale in Windows Sandbox

If the manifest approach cannot reproduce a system-locale-dependent failure, Windows 11 24H2 and
later can use the new Store-based Windows Sandbox client. The `wsb.exe` CLI may only become
available after the first launch or client upgrade. Use an isolated Sandbox, not the host locale.

- Create a `.wsb` XML configuration with networking and clipboard redirection disabled, a read-only
  mapped input directory containing the scratch repro, and a separate writable mapped results
  directory. Start with `wsb start --config <XML> --raw` and retain the returned Sandbox ID.
- Explicitly connect via `wsb connect --id <ID>` to establish the guest's interactive
  `ExistingLogin` session. Use
  `wsb exec --id <ID> --run-as ExistingLogin --command 'powershell.exe ...'` to execute the guest
  command, including after reconnecting.
- Before changing anything in the guest, guard that the user is `WDAGUtilityAccount` and the
  computer is not the host. For Chinese (Simplified), run `Set-WinSystemLocale -SystemLocale zh-CN`
  in the guest, then restart **that guest only**. Reconnect to the same Sandbox ID and verify
  `Get-WinSystemLocale` reports `zh-CN` and both `GetACP()` and `GetOEMCP()` return code page 936
  before testing.
- Write the actual program exit status and UTF-8 test logs into the mapped results directory. Leave
  the host locale unchanged and stop only the Sandbox instance created for this test.

This was verified for the original PySide6 non-ASCII executable-name repro: the executables built
with CPython 3.12.6 and Nuitka 4.1.2, with ASCII and Chinese names, both created a QApplication and
completed the event loop with exit status 0 under the real Chinese guest system locale. The host
retained its ANSI/OEM code pages 1252/850. That is a valid negative repro, not an issue fix.
