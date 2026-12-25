# ChangeJournal

**Preview 0.1.0** — [Download the complete source tree (ZIP)](ChangeJournal-0.1.0-source.zip). Extract the archive before running the instructions below. The package includes tests and all nested files.


**See what changed on your PC.** Before troubleshooting a slowdown, driver problem or unexpected behavior, compare a saved known-good inventory with a new one. ChangeJournal is a free, local-only Windows utility. It never changes drivers, registry settings or installed programs.

[Русский README](README.ru.md)

## Quick start

Requirements: Windows 10/11, Python 3.10+ and Windows PowerShell. No administrator elevation is requested; inaccessible groups are marked unavailable. The comparison engine and demo also run on Linux/macOS.

From this directory:

```powershell
py -m changejournal.gui
```

With a Windows Python installation that associates .pyw files, you can alternatively double-click ChangeJournal.pyw. A standalone EXE is not included.

The native Tk desktop interface has baseline/current file pickers, snapshot capture with cancellation, a change table with detail pane, English/Russian report output and a JSON report export.

Or use the CLI:

```powershell
py -m changejournal capture good.snapshot.json
# Later, when something changes:
py -m changejournal capture current.snapshot.json
py -m changejournal compare good.snapshot.json current.snapshot.json
py -m changejournal compare good.snapshot.json current.snapshot.json --lang ru
py -m changejournal compare good.snapshot.json current.snapshot.json --output results.report.json
```

Each capture writes a new file to your chosen path; existing files are never overwritten. There is no background service or scheduler. Capture a baseline while the machine works normally, before making a major change.

## What it compares

| Section | Included evidence |
|---|---|
| OS | Windows edition, version and build |
| Software | Win32 uninstall registry entries: display name, version, publisher, install-date field, user/machine scope |
| Drivers | PnP signed driver inventory: device name, version, provider, signing status, date |
| Updates | Hotfix IDs, descriptions and dates returned by Get-HotFix |
| Startup | Names and scope of common Run/RunOnce entries and Startup-folder files |
| Settings | Explicit small list of numeric values: hidden files, file extensions, protected files, hibernation, fast startup, update policy, UAC, Game DVR |

Added/removed/changed are observations between timestamps. If either capture could not obtain a section, it is excluded from comparison rather than reported as removed.

## Privacy and limitations

- No network, telemetry, admin elevation, startup command contents, device serials, full user paths, browser data, passwords or token collection. Raw driver identifiers and registry uninstall keys are represented by SHA-256 IDs for stable matching.
- Names, publishers and version strings are local system metadata; they may still include personal details chosen by software vendors or users. Review reports before sharing.
- Captures are point-in-time observations. They are not event histories; an item added and removed between snapshots will not be detected.
- A changed registry key or an updated driver does not prove it caused an issue. Missing data can reflect permission, identity or inventory changes.
- This is not a full inventory of every Store app, scheduled task, service, Windows update, driver or registry value. Startup command modifications with an unchanged entry name are deliberately not collected.
- GUI English chrome with English/Russian report text. The current initial release has fixture-backed cloud tests; live Windows collector and visual GUI verification require a Windows test run. Keep both snapshots from the same Windows machine and user.

## Offline demo and tests

```bash
python -m changejournal compare examples/before.json examples/after.json --lang en
python -m unittest discover -s tests -v
```

The example files are synthetic, not real machine inventory. Source is MIT-licensed. Python's standard library suffices; Tk must be available to use the optional GUI. No package install is required from the source directory.
