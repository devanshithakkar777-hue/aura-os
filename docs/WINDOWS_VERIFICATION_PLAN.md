# Windows verification plan (Phase 1 hard gate)

A capability is marked **Verified on Windows** only after the steps below pass on Devanshi's Legion 5:
- Windows 11
- i7-13650HX
- 24 GB RAM
- RTX 4060 8 GB
- repo at `C:\Users\devan\Developer\Projects\aura-os`

Linux results never count. Each run leaves `verify-results\<timestamp>\summary.json` and `selfcheck.json`; attach both to the milestone report.

## Safety rules for the person or session running this
- Nothing in these steps deletes AURA data. `verify_windows.ps1` makes a dated copy of `%LOCALAPPDATA%\AURA`, without `models\`, before installing.
- Do not enter API keys, passwords or tokens. Devanshi does that herself in Settings.
- Do not pull new Ollama models beyond `qwen3:8b`, which she already approved.
- If a step fails, stop and report the output. Do not "fix" things on the machine by hand.

## V0. Prepare (once)
```powershell
cd C:\Users\devan\Developer\Projects\aura-os
git fetch origin
git switch phase1-windows-reliability   # or main once merged
git pull
.\scripts\setup_windows.ps1             # venv + requirements (existing script)
.\.venv\Scripts\python.exe -m pytest -o addopts="" -q
```
**Expected:** all tests pass. On Windows, a few Linux-only tests may report skips; there must be no failures.

## V1. Self-check from source (fast, before building anything)
```powershell
.\.venv\Scripts\python.exe -m backend --verify --restart --deep --json verify-source.json
```
**Expected** (each check is listed in the output):

| Check | Expected on her laptop |
|---|---|
| environment | pass, Windows 11, Python 3.11 |
| real_data | pass. Lists her profile(s) and schema version. Flags old `AURA.exe` in the data folder if the old installer left it |
| migrations, container, backup | pass |
| sqlcipher | pass if `sqlcipher3-wheels` is installed, otherwise skip with the install hint |
| keyring | pass, with backend `keyring.backends.Windows.WinVaultKeyring` |
| gpu | pass, NVIDIA GeForce RTX 4060 Laptop GPU, about 8188 MB |
| ollama | pass, with `qwen3:8b` available. A fail here means the model is not pulled yet |
| speech | pass, with `large-v3-turbo` on `cuda` and a load-and-run time. CPU means the CUDA DLL fix did not work: report it |
| tts | pass, with voices listed. A fail means no Piper voices are downloaded |
| browser | pass. Chromium renders and screenshots |
| restart | pass. A task written before the restart is present after it |

## V2. Build the installer
```powershell
.\scripts\build_installer.ps1
```
**Expected:** `release\AURA-Setup.exe` exists. The build log shows PyInstaller collected `playwright`, `nvidia.cublas`, `nvidia.cudnn` and `sqlcipher3` (if installed).

## V3. Install, upgrade-safety and app checks
Quit AURA from the tray first (right-click, then Quit). Then:
```powershell
.\scripts\verify_windows.ps1 -Deep
```
**Expected:** every line is PASS (or SKIP with a reason).

| Step | What it proves |
|---|---|
| data_backup | A safety copy exists before anything changes |
| install | The silent per-user install succeeded |
| install_location | The program is in `%LOCALAPPDATA%\Programs\AURA` (with `backend\aura-backend.exe`) |
| old_files_cleaned | The installer hook removed the old `AURA.exe`, `uninstall.exe` and `backend\` from the data folder |
| data_unchanged | Every file in her profiles is byte-identical after the install, so the upgrade did not lose data |
| selfcheck.* | The **packaged** backend passes the same checks as V1, including CUDA speech and Playwright inside the frozen build |
| app_start_1/2 | The app starts its backend twice in a row |
| token_required_1/2 | The API refuses calls without the per-launch token |
| backend_stops_1/2 | After a force-close the backend exits within a few seconds (parent watchdog), so the next launch is not blocked by an orphaned backend holding port 8765 with an old token |

Optional:
```powershell
.\scripts\verify_windows.ps1 -SkipInstall -TestUninstall
```
This proves the data folder survives uninstalling.

## V4. Manual checks (need her eyes, ears or keys)
| # | Check | How | Expected |
|---|---|---|---|
| M1 | Tray and close-to-tray | Close the window with X | AURA stays in the tray; Quit from the tray stops it |
| M2 | Start with Windows | Settings, then Start with Windows on; sign out and back in | AURA starts minimised in the tray |
| M3 | Microphone | Push-to-talk, say "Kal ki meeting kitne baje hai" | Transcript appears and is detected as Hindi (not Urdu); reply in Hinglish |
| M4 | Speech speed on GPU | Push-to-talk in English | Transcript in under 3 s |
| M5 | Database encryption | Settings, Security, Encrypt database; restart AURA | Data is still there; the self-check `real_data` shows "encrypted" |
| M6 | Backup restore | Settings, Backups, Create (with password); add a task; Restore | The task added after the backup is gone and everything else is intact |
| M7 | Cloud key (her own) | Settings, Intelligence: add a free Gemini or Groq key, ask a hard question | Answer shows the cloud provider; a sensitive question stays local |
| M8 | Emergency stop | Tray, Emergency stop | Running missions pause and the mic mutes |
| M9 | Open apps (after the desktop increment) | "Open AURA in VS Code", "Open Claude Code in the AURA project" | The right app opens on the right folder, and AURA reports it as verified |

## V5. Answer-quality before/after (from M9)
This is the same procedure as in the M9 report (`docs/milestones/M9_acceptance_and_quality.md`, "How to verify"). Uses `AURA_PROFILE=eval`.

## V6. Research Intelligence live run (P0-7)
1. From the repo folder: `python scripts\eval_research.py`. It sends only search terms and DOIs to Crossref,
   OpenAlex, Semantic Scholar and arXiv. No model is called and no key is needed.
   Expected: `Acceptance: PASS (fabricated marked verified: 0)`; citation cases `real_paper` verified,
   `wrong_doi`, `fabricated_*` and `similar_title` unverified, `retraction` flagged retracted. Result file:
   `evals\results\research.json`.
2. In AURA chat, type her prompt exactly: "2020-2026 literature review of explainable MARL for personalised
   financial advisory, 20 real verified sources in APA". Expected: a research mission starts (not a chat answer),
   its first step searches the databases, and the deliverable ends with a generated APA reference list and a
   source-verification appendix. If fewer than 20 usable sources exist, the mission ends `partial` with the real
   count. Return the mission folder's `research\` files.

## Reporting
Send back:
- `verify-source.json`
- `verify-results\<timestamp>\summary.json` and `selfcheck.json`
- the M-check table filled in

Every failure is fixed upstream, and this plan is then re-run from V1.
