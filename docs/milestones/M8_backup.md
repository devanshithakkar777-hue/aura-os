# Milestone 8 (hardening, part 1): Backup and restore

## 1. Files

New:
- `backend/hardening/backup.py`: the backup service.
- `backend/api/routes/backups.py`: the `/backups` routes.
- `apps/desktop/src/settings/Backups.tsx`: the Backups section in Settings.
- `tests/m8/test_backup.py`: 7 tests.

Changed:
- `api/deps.py` and `api/main.py`: wire the service and run the daily scheduler.
- `requirements.txt`: adds `cryptography`.
- `SettingsPanel.tsx` and `lib/api.ts`: show the Backups section.

## 2. Features

- **What a backup contains:** the database (conversations, memories, tasks, missions, approvals, World Model, skills, workspaces and agents), the mission folders and AURA's documents folder.
  - Backups are taken with SQLite's online backup API, so AURA can keep running while one is made.
- **Encryption is optional.** Give a password of 8 or more characters and the backup is encrypted with AES-256-GCM, using a key derived from the password with scrypt.
  - AURA does not keep the password.
  - A lost password means the backup cannot be opened.
- **Automatic daily backup** while AURA runs, keeping the last 7. It is on by default and can be turned off.
  - The folder is `%LOCALAPPDATA%\AURA\profiles\default\backups` by default, or one of the folders you allowed.
- **Verify** checks every file against the backup's checksums.
- **Restore** works in this order:
  1. You type RESTORE to confirm.
  2. AURA checks every path and checksum.
  3. It refuses if a mission is running or waiting.
  4. It saves a safety backup of the current state.
  5. It replaces the database safely and restores your files.
  6. It brings an older backup up to the current database version.

## 3. Security

- Secrets are never in backups. API keys, the GitHub token and the email app password stay in Windows Credential Manager. A test checks that a stored key does not appear in the backup.
- Restore rejects damaged files, files that try to write outside AURA's folder (`../` or absolute paths), and unexpected files.
- The backup folder can only be the default one or a folder you allowed. Agents have no tool that touches backups.

## 4. Tests executed and results

`python -m pytest`: **140 passed** in the build sandbox. The new tests cover:
- An encrypted round trip: data is unreadable in the file, and restore brings back the exact earlier state.
- A wrong password is rejected.
- Restore needs RESTORE typed to go ahead, and keeps a safety backup.
- The manifest is present and secrets are absent.
- Damaged backups and path-escape attempts are rejected.
- Restore is refused during a mission.
- Automatic backups rotate and do not run twice in a day.
- The backup folder must be one you allowed.

I also made a live backup through the running backend and rendered the Settings panel without errors.

## 5. Limitations / not done yet

- **The database itself is not encrypted on disk.** Encrypting SQLite needs SQLCipher, which is fragile to bundle on Windows. For now the recommendation is to turn on BitLocker (or Windows Device Encryption) for drive C:. I'm not claiming the database is encrypted.
- Backups stay on the same PC unless you copy them elsewhere, for example OneDrive or a USB drive.
- Not run on Windows yet.
- Still to do in hardening: an update check, code signing (this needs a certificate, which costs money; your call later), and an installer test on Windows.

## 6. How to verify on your laptop

1. `git pull` then `py -m pip install -r requirements.txt` (adds `cryptography`), then `py -3.11 -m pytest`. Expect 140 passed.
2. Go to Settings → Backups. Enter a password and press **Back up now**. Press **Verify** with the same password.
3. Add a test task. Press **Restore**, enter the password and type RESTORE. The test task should be gone, and a "before-restore" backup should appear in the list.
