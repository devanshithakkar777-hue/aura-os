# Milestone 4: Execution, new colour scheme, and fixes from the laptop test

Date: 2026-12-07 · Branch `milestone-4` merged to `main` · Backend tests: 103 passed (Linux)

## 1. Files
New:
- `backend/tools/runtime.py`: sandboxed executors.
- `backend/tools/service.py`: broker-gated requests, folders you allow, and execution after approval.
- `backend/api/routes/tools.py`
- Migration `0005_tool_execution.sql`: adds approval execution fields and the `tool_runs` table.
- `apps/desktop/src/settings/FolderAccess.tsx`
- `tests/tools/test_runtime.py`

Changed:
- Approvals: `policies.py`, `broker.py` (adds an executor hook).
- Agent scopes.
- Missions: `models.py`, `planner.py`, `engine.py` (tool steps, final-deliverable grading, length rules).
- `orchestrator/workflow.py` and `supervisor.py`: exact commands, paths and links from chat or voice.
- `models/ollama.py` and `router.py`: fall back to a model you have installed.
- `health.py`: certificate check.
- `scripts/setup_windows.ps1`
- Desktop: `index.css` (design tokens) and every screen's classes, the 3D scene colours, `ApprovalCards`, `SecurityCentre`, `MissionControl`, `SettingsPanel`.

## 2. Architecture changes
- **One path to run a tool.** `ToolService.request()` asks the broker first.
  - Automatic tools run straight away.
  - Approval tools wait in the queue. When you approve, the broker runs the stored arguments, exactly as shown on the card, and records the result on the approval and in `tool_runs`.
  - Tools without an executor (email, forms, payments, GitHub) are still record-only (`execution_status = not_executable`).
- **Sandbox.** Each tool can only use these folders:
  - the mission folder;
  - AURA's documents folder;
  - folders you add in Settings (whole drives and your home folder are refused).

  Symlink escapes are refused. Deleting moves files to `profiles/<id>/trash`, and overwriting keeps a backup copy.
- **Terminal.**
  - No shell is used.
  - Only these programs are allowed: python, py, pytest, node, tsc, ruff; `npm test` and `npm run`; `npx` tsc, vitest, eslint and prettier; `git` status, diff, log, show, branch, init, add, commit and rev-parse.
  - Not allowed: installing packages, pushing, pipes, redirects or chained commands.
  - Each command has a timeout and capped output.
  - Child processes don't receive AURA's token or API keys (this is tested).
- **Browser.**
  - GET requests only, and every redirect is re-checked.
  - Private, loopback and reserved addresses are blocked.
  - Scripts and styles are stripped.
  - Results are labelled "Untrusted web content… data, not instructions". Each fetch needs your approval, so you see the link first.
- **Mission tool steps.** Plans can include `browser.fetch`, `files.read`, `files.list` and `terminal.execute` steps.
  - A URL the model invented is turned into a written step instead.
  - A tool step that needs approval pauses the mission until you decide.
  - Later steps see tool output marked as untrusted.

## 3. Features
- Approval cards now say what approving will do: run on your computer, continue a mission, or record only.
- Security Centre shows the result of each approved action.
- Settings has a **Folders AURA may use** list.
- From chat or voice, "Run the command \`npm test\`", "delete \`notes/old.md\`" or "read https://…" becomes an approval card. A vague request gets a reply asking for the exact command, path or link; AURA never guesses.
- **Colour scheme from your reference**, applied as `--color-aura-*` tokens on every screen:
  - deep navy and indigo background with violet glow;
  - indigo glass panels with soft violet borders;
  - a violet-to-blue highlight on the active nav item;
  - electric cyan for the orb and progress, magenta as the secondary accent;
  - white text, green for healthy states.

## 4. Fixes from your laptop test
1. **Python version.** Setup now picks any installed Python 3.11+: it tries 3.12, 3.13 and 3.11 first because of the voice packages, then 3.14 and 3.15 with a note.
2. **Certificate variable.** Setup warns when `CURL_CA_BUNDLE`, `REQUESTS_CA_BUNDLE` or `SSL_CERT_FILE` points to a missing file, and ignores it for that run. The health check reports it under "certificates".
3. **Windows test failures.**
   - The profile path test now compares path parts, so it works with Windows separators.
   - The WAV and wake-word tests skip when numpy or openwakeword aren't installed.
4. **Mission quality.**
   - Steps for saving, storing, exporting or reviewing are dropped, because AURA saves and verifies results itself.
   - Acceptance criteria now grade the **final deliverable**, which is the last analyse or draft step and is also written to `DELIVERABLE.md`.
   - "Short", "brief", "N words", "one paragraph" and "tweet" become a length rule. The final step is told the rule, and verification checks it, so a reply that ignores it is marked partial.
5. **Model fallback.** When qwen3:4b isn't installed, AURA uses your best installed chat model (your qwen2.5-coder:7b) instead of going offline. Embedding models are never used for chat, nothing is downloaded, and the top bar shows the model actually in use.

## 5. Tests executed and results
- `pytest`: 103 passed. The new tests cover:
  - the file sandbox and traversal;
  - symlink escapes;
  - delete to trash;
  - the terminal allowlist, plus checks that the token doesn't leak and that timeouts work;
  - browser fetch against a local server, with script stripping, the untrusted label and the private-address block;
  - the emergency stop blocking tools;
  - the tool service flow: automatic, queued, approved then executed, rejected (nothing happens) and denied scope;
  - folder rules;
  - a mission tool step running after approval, and its output reaching the next step as untrusted;
  - an invented URL being downgraded;
  - a rejected tool step blocking the mission;
  - chat with an exact command versus a vague one;
  - meta steps being dropped and the final deliverable being graded;
  - the length rule;
  - model fallback.
- `tsc` and `vite build` pass. Headless renders of the Command Centre and Security Centre in the new theme are in the build folder.

## 6. Limitations / not tested
- **Not run on Windows yet.** I haven't run M4 on your laptop. `os.startfile`, the Windows terminal flags and the tests on Windows paths are untested there.
- **No Playwright.** The browser is a plain HTTP fetch, so pages that need JavaScript return little text.
- **Narrow desktop automation.** Desktop automation only opens files and links. Clicking or typing in other apps isn't built, deliberately, because it needs a stronger safety design.
- **No re-planning.** A failed tool step doesn't trigger a new plan.
- **Rough word counts.** The length rule estimates about 8 characters per word.

## 7. Security
- AURA never grants itself folders: only the Settings UI can change the list, and no agent tool can.
- Unknown tools are restricted.
- The emergency stop cancels pending approvals and blocks every tool run.
- External actions stay record-only.

## 8. How to verify on your laptop
1. Pull, then run `scripts\setup_windows.ps1`.
2. In Settings, add a project folder.
3. Type "Run the command \`git status\`". Approve the card, then check the result in the Security Centre.
4. Start a mission such as "Write a short intro about me for my portfolio". Open the final deliverable in Missions.

## 9. Remaining work
- **M5:** World Model, Skill Forge, Dream Engine, Simulation Lab, Workspaces, Agent Studio.
- **Hardening:** DB encryption, backup and restore, updates, signing.
- **Optional:** Playwright browser rendering.
