# ChangeJournal — native C++17
[Русский](README.ru.md)

Read-only Windows inventory and snapshot comparison: OS version, uninstall-entry software metadata, signed-driver metadata, hotfixes, startup **names only**, and eight fixed non-secret numeric settings. No registry writes, process changes, install/uninstall, arbitrary logs or startup command values. Stable SHA-256 IDs for Windows uninstall/driver/startup rows; no raw device identifiers or command strings. Native Win32 GUI and native C++ normalization/comparison/JSON; collector runs a fixed embedded allowlisted Windows PowerShell query through GetSystemDirectoryW, no profile, system module path, no user-provided script or remote query.

Linux comparison build: `g++ -std=c++17 -O2 -pthread src/main.cpp -o ChangeJournal`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib /Fe:ChangeJournal.exe`.

- `ChangeJournal gui`: capture/cancel/load before/load current/use current as before/compare/save report.
- `ChangeJournal capture new.json` Windows only.
- `ChangeJournal compare before.json after.json --lang en --json --output diff.json` offline, including Linux fixture comparisons.
- `ChangeJournal --self-test`

Sections unavailable in either snapshot are skipped, not treated as removal. Duplicate conflicting IDs rejected; live and fixture snapshots cannot be mixed, baseline must not be newer. 100k rows per section, 64 MiB snapshot/output and 120s query limits. Startup path explicit local known folders only, direct remote drive/reparse ancestors rejected; mapped/mounted paths and races not an exhaustive security boundary. No automatic external sharing. Reports include names, versions, publisher, scopes and setting values; review locally before sharing. Explicit new-file export; no overwrite or automatic cleanup deletion. Linux GCC synthetic normalization/privacy/diff tests and CLI fixture comparison verified; Windows x64 cross-link verified with Zig c++, real Windows PowerShell/CIM/registry/GUI runtime untested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ChangeJournal-0.2.0-native-source.zip)
