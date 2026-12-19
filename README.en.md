# Windows Space Cleanup

[简体中文](README.md) · [Preview downloads](https://github.com/hszy6/windows-space-cleanup/releases) · [Rights notice](NOTICE.md) · [Security](SECURITY.md)

Investigate Windows disk usage, compare snapshots, and review cleanup candidates in a local, interactive report. Use it as a Codex skill or a command-line tool. The main branch supports English and Chinese reports. This preview has no open-source license.

## Desktop Preview 10

The installer updates a verified Space Cleanup shortcut by default and keeps the old installation. After a test save, use **Review and reclaim** for an eligible folder in the latest batch. This requires a separate confirmation and a verified backup. Restore missing originals before undoing that batch. Only the measured free-space delta reflects the change on disk.

The home screen distinguishes suggested and planned destinations from active locations. It checks folder existence separately and only labels a move complete when the recorded migration and current location agree.

Open the app to review storage locations. **Optimize** applies selected changes after one confirmation. Media folders, supported WeChat, QQ and WeCom attachment folders, and the Codex workspace are opt-in. Other tools are available for the session in Settings.

Set a storage profile, exclude apps and review changes with a single confirmation. The first confirmed plan establishes a baseline. Subsequent checks show newly detected locations and settings that reverted to the system drive. The optional daily check sends local reminders only. Codex can turn preferences into a shared plan. Use `python -I -B desktop/storage_plan.py check` for a read-only review. See the [planning guide](references/storage.md).

The desktop supports VS Code and Cursor clone destinations, OBS recording paths and opt-in relocation for supported project and draft folders. Folder originals are retained. Eligible stopped WSL 2 distributions move via WSL after a verified offline backup. Docker Desktop requires a manual move in its settings after backup. Recheck the location and test the app before relying on it. See [desktop notes](desktop/README.md) for limits and rollback instructions.

## Everyday review

Ask Codex to help clean up C: or run `python -B scripts/space.py checkup`. One read-only review covers accessible file metadata, software relocation options and future project or download locations. Configuration evidence is distinct from existing project files. Add `--output review.html` for a private Chinese report with local paths. Keep it on this computer. For a focused follow-up run `python -B scripts/space.py goal --routine` for a read-only check. No target size is required. Review one action, its evidence and possible disruption. If uncertain, keep the category. Use the local Tk picker only when you want to choose downloads. Picking never authorizes a move. Review and confirm a step separately, and use the returned batch to preview a restore. The desktop includes its own offline controls. Checking files updates the estimate in place. Preview rechecks the files and available space.

## Recoverable goals

Ask Codex to free **another** 20 GB on C: using D: while leaving WeChat alone, or to reach **60 GiB free in total**. Desktop Preview 10 has offline controls using the same planner. For a read-only estimate run `python -B scripts/space.py goal --extra 20GB --destination-drive D: --protect wechat` or use `--final 60GiB` instead of `--extra 20GB`.

Only individually selected Downloads can be staged on a different local NTFS volume. Verify the file list before confirming. The verified copy can become the only copy. Keep the storage folder and local recovery index. Use `holds` and preview `unstage BATCH` to restore without overwriting conflicts. No automatic purge. See the [goal guide in Chinese](references/goals.md).

## On main, after the first preview

Run `python -B scripts/space.py report --output plan.html --goal-gib 60 --lang en` for a read-only comparison of three strategies to reach 60 GiB free on C:. See [planning and offline upgrades](docs/planning.md) for capacity scores, estimates and version rollback. These features are newer than the first preview ZIP.

Use `python -B scripts/space.py doctor` for read-only diagnostics. The `operations` command lists up to 500 local change attempts. Use `batches` for age, capacity and interrupted copies, then `verify BATCH` for content verification. Only use `repair BATCH` on interrupted staging after reviewing the original and redundant copies. For interrupted migration before switching directories, `resume SOURCE DESTINATION` previews reuse of fully verified files. Neither operation applies without its own token.

Use `scan --quick` for disk totals or `scan --deep --progress --workers 2` for folder measurements. Ctrl+C or creation of the file named by --cancel-file cancels the scan. Opt-in --incremental caches metadata fingerprints, never file contents. Use a fresh scan for authoritative figures. See the [stability guide](docs/stability.md) for constraints and NTFS benchmarks.

## Try it without scanning your computer

Download the versioned ZIP and its matching .sha256 file from Releases. Check the digest with `Get-FileHash .\windows-space-cleanup-v0.4.0-rc.3.zip -Algorithm SHA256`. Extract the ZIP and run the following commands in the folder containing SKILL.md. Use Windows and CPython 3.10 or later. Runtime commands use the standard library.

```powershell
python -B examples/demo.py demo.html
python -B examples/demo.py demo.xlsx
python -B examples/demo.py demo.csv
```

Open the HTML locally. Select a rectangle to explore a folder. Use 返回上级 to go up, 根目录 to return to the root, and 深色模式 to switch themes. All examples above use synthetic data. See the [trial checklist](docs/testing.md) for a safe feedback exercise.

## Optional Codex installation

```powershell
python -B setup_skill.py install
python -B setup_skill.py install --apply
```

The first command previews the destination. The second creates a new folder under CODEX_HOME/skills, or under ~/.codex/skills when CODEX_HOME is unset. Supply `--home "D:\Codex\Home"` to choose an actual local Codex home. Existing installations are never overwritten. Restart Codex and ask “Use $windows-space-cleanup to explain where my disk space went. Preview only.”

For upgrades from a newer package, preview `python -B setup_skill.py upgrade` and add `--apply` to switch. Before uninstalling, remove any scheduled task with `python -B scripts/space.py monitor uninstall` if you enabled it. From the extracted package outside the installation directory, run `python -B setup_skill.py uninstall --apply` to move the installed skill to skill-backups under the same home. Keep that backup until you verify the upgrade. Settings, history and quarantined files remain in place.

## Inspect real data

```powershell
python -B scripts/space.py scan
python -B scripts/space.py report --deep --output profile.html
python -B scripts/space.py report --tree "D:\Projects" --ai --projects "D:\Projects" --output review.html
python -B scripts/space.py report --duplicates "D:\Photos" --min-mib 5 --output duplicates.xlsx
python -B scripts/space.py snapshot --output before.json
python -B scripts/space.py report --compare before.json --output after.html
```

Use existing local input folders and new output names. The tree uses logical sizes, skips redirected and offline items, and groups smaller branches after 2,000 nodes. Duplicate detection reads file content. Project dependencies, model files and duplicates are review-only. Snapshots match volume identity and capacity. Changes can include other applications writing data.

Raw JSON, configuration, receipts and detailed output can contain private paths. Default reports hide custom names but reveal software and capacity information. Use `--show-paths` only for local troubleshooting. Do not publish real reports.

## Review before changing anything

```powershell
python -B scripts/space.py clean temp --details
python -B scripts/space.py batches
python -B scripts/space.py restore BATCH
```

These commands are previews or listings. Replace BATCH with a real batch ID. Only after reviewing a specific operation and obtaining approval, repeat its preview command without --details and append `--apply TOKEN` using its own 15-minute token. Quarantine verifies copies before removing originals. Same-drive quarantine does not reclaim disk space. Restoration skips conflicts and retains the quarantined copy. A purge may destroy the last copy. Permanent deletion bypasses the Recycle Bin. Preserve all copies if a result is partial.

Migration is limited to ordinary user-owned data folders on local NTFS volumes. Close writing applications, make an independent backup, and review the [migration guide in Chinese](references/migration.md). A move creates a working copy and backup, keeps the old data, and uses a junction. Release of originals requires separate approval. Do not move live databases, system directories, virtual disks or synced folders.

## Settings and monitoring

Use `config show` or `config init` after scripts/space.py. The default file is %LOCALAPPDATA%\WindowsSpaceCleanup\settings.json. Place --config before the command for another local JSON file. Options include projects, exclude, quarantine_dir, retention_days and warn_free.

Monitoring starts disabled. Add --record to scan or report for a daily reading. For opt-in daily monitoring, review `monitor preview --at 09:00` before `monitor install --at 09:00`. Use monitor status, pause, resume or uninstall. This runs only in the current user's interactive session. It records local history, creates weekly and monthly reports and requests desktop alerts. It never schedules deletion. See [operating details in Chinese](docs/experience.md).

[Contributing](CONTRIBUTING.md) · [Version history](CHANGELOG.md) · [Compatibility and testing](docs/testing.md)
