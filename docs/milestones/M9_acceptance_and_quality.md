# Milestone 8 (part 2) and Milestone 9: hardening, acceptance tests, answer quality

Date: 2026-12-08 · Branch `milestone-9` merged to `main`

## 1. What was built

| Area | What it does |
|---|---|
| Encryption at rest | SQLCipher (AES-256). Off by default. Settings → *Encryption and updates*, then type ENCRYPT. The key exists only in Windows Credential Manager (`DB_KEY`). Turning it on or off copies the database, compares every table's row count, then swaps the file. Manual backups need a password while encryption is on. |
| Update check | Settings → *Check now*. Checks your private GitHub repo (latest release, otherwise latest commit on main). It only tells you; it never downloads or installs. |
| Gujarati | Removed from voice languages, as you asked. Text in Gujarati script is still recognised. |
| Restaurant mission (acceptance test 1) | Website missions use a fixed plan: read the listing (with your approval) → shortlist with evidence → checkpoint → design brief → build → `site.build` → `site.check` → **owner approval** → `site.package`. The check covers viewport, title, h1, alt text, internal links and anchors, link syntax, scripts, forms, size, and layout at 375 px and 1280 px in Chromium (fails on sideways scrolling, saves screenshots). If Chromium is missing, the check fails and says *not tested*. Scripts and inline handlers are removed from built pages. Missions shows a sandboxed preview with a phone/laptop toggle. The zip is made only after owner approval. AURA never publishes. |
| Skill learning (acceptance test 3) | Skill Forge → *Teach AURA by doing*. Record, then do the task through AURA. AURA only sees tool runs that passed its permission checks, and it skips failed runs. It then asks about every specific value (path, date, URL, text): keep it fixed, or make it a parameter? *Test workflow* is a dry run: arguments are validated and the broker decision is shown, but nothing runs. Saved skills run as normal missions with approvals. Editing a skill saves a new version (v2, v3…) and keeps the old one. |
| Background watch (acceptance test 4) | Integrations → *Background watch*. Watches GitHub issues and PRs in your listed repos. Inbox watching is opt-in and reads headers only. The first check sets a baseline (no alerts for old items). Only important items notify: bug/blocker/security/urgent/P0/P1 labels, crash/security words, important senders, or urgent subjects. Everything else goes into one daily digest. There are quiet hours and a daily limit. Each item is reported once and carries evidence (link, or sender, subject and date). Every read is a logged, permission-checked tool run. |
| Answer quality | See section 3. |
| Model routing and providers | qwen3:8b is the default local model. Harder requests go to a cloud model if you added a key: Claude (paid), or free Gemini, Groq or OpenRouter. Sensitive requests never leave the PC. Cloud models get no profile or memory facts unless you allow it. Rate limits and errors fall back to the next option, ending with local. Configure in Settings → *Intelligence*. |
| Laptop e2e fixes | All 16 items from the laptop run are applied upstream (section 6). |

## 2. Architecture changes
- `backend/memory/driver.py`: one connection factory for plain SQLite and SQLCipher. `hardening/encryption.py` and `hardening/updates.py` are new.
- `backend/tools/site.py`: three new mission-scoped tools. They take no path arguments, run offline, and are AUTOMATIC in the policy table.
- `missions/planner.py`: `website_plan()`, plus a `step_done` criterion. Receipts now list the tests run and the preview path.
- `skills/recorder.py`: migration `0007_skill_learning.sql` adds `skill_recordings`, plus `skills.version` and `parent_id`.
- `dream/watch.py`: `Watcher`, with its own scheduler thread, started with the other background jobs.
- `models/providers.py`: `CloudProvider` with presets (Claude, plus OpenAI-compatible Gemini, Groq, OpenRouter and OpenAI), and cool-down on 429 or 5xx.
- `models/router.py`: `Routing` settings, stored per profile in `models.json`.
- `models/quality.py`: difficulty, sensitivity, Hinglish detection and response cleanup.
- Terminal: `git switch` is allowed. Options that discard work or rewrite history (`-D`, `--hard`, `--amend`, `--discard-changes`, `-f`, `-C`…) are always refused.

## 3. Answer quality: what was wrong and what changed
Found by reading the prompt pipeline:
1. **Context window.** Ollama was called without `num_ctx`, so its small default window could cut off the long system prompt plus history without any error. Now `num_ctx` is 8192 (configurable), with `keep_alive` 30 min.
2. **qwen3 thinking.** Reasoning could leak into replies. Now requests send `think: false`, and closed, unclosed or orphan `<think>` text is stripped.
3. **Persona.** Each specialist introduced itself as "X Agent here", and the prompt was mostly approval boilerplate. Now there is one voice (AURA) with a specialist focus and concrete answering rules: answer first, size the reply to the question, never invent facts or links, state assumptions, no filler.
4. **No date or time.** "Today", "this week" and deadlines were guesses. The current date, time and time zone are now in every prompt.
5. **Hinglish.** Latin-script Hinglish was treated as English. It is now detected, and AURA replies in Hinglish.
6. **Memory noise.** Up to 4 past messages were injected on a single shared word. Now at most 2, with a much higher relevance bar, and old "offline mode" replies are excluded.
7. **History pollution.** Offline-mode notices and approval receipts were fed back to the model. They are dropped now, and turns keep strict user/assistant alternation (Claude requires it).
8. **Output cleanup.** Removes "Assistant:" labels, "As your X agent" openers and "Let me know if…" closers. It never changes the content itself.

**Eval set:** `evals/answer_quality.json` has 22 cases: chat, honesty, planning, research, writing, code, Hinglish and Hindi, style, privacy. `scripts/eval_answers.py` scores any running AURA with objective rule checks, plus an optional `--judge`, and `--compare before.json after.json` prints the difference.
**Before and after: NOT RUN YET.** This build sandbox cannot reach any model (Ollama, Hugging Face and the cloud APIs are blocked). The real comparison has to run on your laptop: main @ a3f3724 with qwen2.5-coder:7b (before) against this build with qwen3:8b (after). In the sandbox, the scorer was checked against a live backend: the offline fallback scores 0%, as it should.

## 4. Tests run (this environment, Linux, Python 3.13, Chromium)
- `python -m pytest -o addopts="" -q`: **178 passed**.
  - `tests/acceptance/` covers acceptance tests 1–6:
    1. Restaurant website end to end, with the Kothrud listing page rendered by real Chromium. Also: an overflowing site fails, owner rejection blocks packaging, and no listing means AURA asks instead of inventing.
    2. Software development: a real git repo, a bug found by failing tests, a safe branch, the fix, tests passing, the commit, 9 destructive git commands refused, main and uncommitted notes intact, and an explanation mission that reads the diff.
    3. Skill learning: record, questions, dry run, save, run with approval, version 2.
    4. Background watch: baseline, important item notified, digest, no repeats, quiet hours, daily limit, switched off, disconnected, opt-in headers-only inbox, never sends.
    5. Offline: the real router, no model or network. AURA launches, memory, tasks and search work, missions refuse to fake work, cloud tools say they are unavailable, nothing is lost after a restart, and a local Ollama model is used when present.
    6. Profile isolation: two profiles on one install with one shared keychain, separate preferences, memories, agents, tasks, keys and files. No leakage into prompts or the database.
  - `tests/e2e/test_api_sweep.py`: **every API route** was called with empty, junk and list bodies and with unknown and path-traversal ids (300+ calls), with **zero 5xx**. Every parameterless GET returns 200. Emergency stop blocks tools and missions.
  - `tests/m9/`: routing (local first, hard → cloud, sensitive stays local, 429 cool-down, fallback modes, persistence), the cloud prompt without personal facts, Ollama options, history hygiene, Hinglish, cleanup, and the laptop fixes.
- `python scripts/e2e_ui.py`: the real built UI plus the real backend, driven by Chromium, with a scripted local model server. **21/21 passed**:
  - all 14 screens;
  - chat;
  - add a task;
  - Settings encryption and update check;
  - Skill Forge record and stop;
  - Background watch;
  - the full restaurant website mission in the UI (both approvals, preview, "All required checks passed", site.zip);
  - zero console errors, page errors or 5xx.
- Bugs found and fixed by these tests:
  - a browser pop-up race (M7);
  - the recorder capturing actions from before it started (same-second timestamps);
  - stale `.pyc` making AURA rerun old code after an edit;
  - a 500 on `PUT /models/routing` with some routers;
  - chat replies hidden until the Chat panel was opened.

## 5. Not verified (needs your laptop)
- **Installer:** the NSIS hook (install to `%LOCALAPPDATA%\Programs\AURA`, clean `backend\`), the bundle resource mapping, and the console-less backend. These are written to match the laptop findings but have not been built or installed.
- SQLCipher on Windows. The wheel exists for Python 3.11, but it was tested here on Linux only.
- **GPU Whisper:** the cuBLAS DLL path, large-v3-turbo, the CPU fallback and Urdu→Hindi. Logic is tested with fakes only.
- **Cloud providers:** tested with mocked HTTP only. Real keys and real free-tier limits are untested.
- qwen3:8b answer quality (the eval needs her models), and the restaurant mission against a live maps or directory page.

## 6. Laptop e2e fixes applied
1. Bundle keeps the `_internal` tree.
2. Null std streams in the console-less backend.
3. The installer never uses the data folder.
4. `backend\` is cleared on reinstall.
5. Playwright is bundled.
6. The WebGL probe runs once and its context is released (black orb).
7. The chat panel opens on send.
8. Nav buttons have accessible names.
9. Vite ignores `src-tauri/**`.
10. CUDA DLL dirs are added, with a permanent CPU fallback; `setup_voice.ps1` installs cuBLAS/cuDNN when `nvidia-smi` exists.
11. Urdu is merged into Hindi before choosing the language.
12. `whisper_model=auto` means large-v3-turbo on GPU and small on CPU.
13. No Gujarati in the defaults.
14. Short pieces (haiku, tagline…) need 30+ characters, not 200.
15. Calendar `\;` escape.
16. `release/` is gitignored.

## 7. Security
- The tools to send, publish or contact anyone are unchanged; the owner gate is mandatory even with checkpoints off.
- Cloud routing:
  - Sensitive patterns (passwords, PIN, OTP, Aadhaar, PAN, bank, card numbers, health) keep a request local, even when no local model is running (offline reply instead).
  - Cloud models get only your name and the conversation unless you tick *share profile and memory*.
  - The free-tier training notice is shown in Settings.
- Keys for Gemini, Groq and OpenRouter join the Credential Manager allowlist and are never read from env vars.
- Git safety: history rewrites and discards are refused even with your approval.
- Watch: read-only, CONNECTION tools only, logged.

## 8. Performance
- `num_ctx` 8192 with qwen3:8b Q4 is about 6.5 GB VRAM, which fits the 8 GB RTX 4060.
- `keep_alive` 30 min avoids reloads between questions.
- Whisper large-v3-turbo on GPU adds about 1.6 GB VRAM. If both don't fit at once, the GPU path falls back to CPU automatically.
- `site.check` takes about 3–5 s (two Chromium renders).

## 9. How to run and verify
```powershell
git pull; .\.venv\Scripts\pip install -r requirements.txt
ollama pull qwen3:8b
.\.venv\Scripts\python -m backend          # then npm run tauri dev in apps\desktop
.\.venv\Scripts\python -m pytest -o addopts="" -q
.\.venv\Scripts\python scripts\e2e_ui.py   # after: cd apps\desktop; npm run build
# answer quality (use a separate profile so test chats stay out of your data):
$env:AURA_PROFILE="eval"; .\.venv\Scripts\python -m backend
.\.venv\Scripts\python scripts\eval_answers.py --label after
```

## 10. Remaining
- The answer-quality before/after run on the laptop.
- Building and installing the installer on Windows to confirm fixes 1–4.
- Code signing needs a paid certificate (your decision).
- Real keys for the free cloud tiers.
- A live web run of the restaurant mission.
