# Security and privacy audit

Date: 2026-12-08. Scope: `main` at 84f9a4e (backend, desktop shell, packaging). Method: code review and the existing test suite. No penetration test or Windows run was done; items that need one are marked.

## Summary

The safety design is sound. Every action goes through one approval broker. Agents cannot change policy. Secrets live in Windows Credential Manager. The local API needs a per-launch token. Web and file content is labelled as untrusted.

The main gaps:
- the planned execution features (npm installs, dev servers, uploads, search) will widen the attack surface, and each needs its own control before it ships;
- SQLCipher, the token path and Credential Manager have never been verified on Windows;
- injection resistance relies on prompt labelling plus the broker, with no content isolation for tool-using loops yet;
- there is no dependency scanning or CI.

## Controls in place

| Area | Control | Where | Status |
|---|---|---|---|
| Local API auth | Per-launch bearer token from the Tauri shell; constant-time compare; `/health` open; the wake WebSocket checks a `token` query parameter | `api/main.py`, `api/routes/voice.py` | Tested in CI; not verified on Windows |
| Network exposure | Binds 127.0.0.1 only; CORS limited to Tauri and dev origins | `config/settings.py`, `api/main.py` | Tested in CI |
| Approvals | Policy classes: automatic, approval, restricted, connection. Unknown tools are restricted. Per-agent tool scopes. Expiry. Chat-guessed outbound actions are record-only. The emergency stop cancels and blocks | `approvals/` | Tested in CI; approve/reject verified on Windows |
| Self-escalation | Agents, skills, Dream Engine and Evolution cannot write policies or scopes. Learning never widens permissions | `approvals/policies.py`, `skills/forge.py` | Tested in CI |
| Paths | `resolve_in_roots` resolves symlinks and enforces allowed folders. Mission tools are confined to the mission folder. Evidence route serves `.png` only, with a resolved-path check | `tools/runtime.py`, `api/routes/missions.py` | Tested in CI |
| Subprocess | No shell. Allowlist per program. Chaining, pipes and redirects blocked. `pip install` blocked. Destructive git flags blocked. Clean environment. Timeouts. `CREATE_NO_WINDOW` | `tools/runtime.py` | Tested in CI |
| Web fetch | Private, loopback and link-local addresses refused (SSRF). Read-only. Page text labelled untrusted | `tools/runtime.py`, `tools/browser_js.py` | Tested in CI |
| Secrets | `keyring` / Credential Manager with an allowlist of names. Cloud keys read with `env_fallback=False`. Without a keychain, memory only, never disk. Never logged | `config/secrets.py` | Tested in CI; Credential Manager not verified on Windows |
| Database | Opt-in SQLCipher with the key in Credential Manager; migration in place with a row-count check | `hardening/encryption.py` | Tested in CI where sqlcipher3 is present; **not verified on Windows** |
| Backups | AES-GCM with a scrypt-derived password key, SHA-256 manifest, verify before restore, pre-restore safety copy | `hardening/backup.py` | Tested in CI |
| Cloud privacy | Sensitive requests never go to cloud. The cloud prompt omits profile, memory and World Model unless sharing is on. Free-tier training notice shown | `models/router.py`, `models/quality.py` | Tested in CI |
| Profiles | Separate database and folders per profile; PIN option | `profile.py`, `api/routes/profiles` | Tested in CI (acceptance test 6) |
| Logs | Request log holds method, path, status and timing only (no bodies). Rotating 2 MB × 3 | `api/middleware/logging.py` | Tested in CI |

## Findings and actions

| ID | Severity | Finding | Action | Phase |
|---|---|---|---|---|
| S1 | High (before Phase 3) | npm and uv installs run third-party install scripts with the user's rights | Restrict to the mission workspace. Use `--ignore-scripts` where the stack allows it. Show the package list in the plan. Docker-isolated builds as the next step | 3 |
| S2 | High (before Phase 2 uploads) | Uploaded files and folders can carry prompt injection and malicious content | Label as data blocks. Never auto-run code. Extract archives safely (no `..`, size and count caps). Store by hash outside allowed roots. An injection fixture in tests | 2 |
| S3 | High (before the act loop) | A tool-using loop lets model output pick tool arguments | Every call stays on the broker. Per-step tool allowlist from the Outcome Contract. Budgets. Untrusted tool output never alters the system block | 2 |
| S4 | Medium | Some secrets (`GITHUB_TOKEN`, `EMAIL_APP_PASSWORD`) still allow an environment-variable fallback (`env_fallback=True` default), unlike cloud keys | Default `env_fallback=False` for all user secrets in the packaged app; keep env for dev only behind `AURA_DEV=1`. **Needs her OK: it changes how secrets load** | 1 (ask) |
| S5 | Medium | SQLCipher, Credential Manager and the token handshake are unverified on Windows | Covered by `WINDOWS_VERIFICATION_PLAN.md` steps V5 to V7 | 1 |
| S6 | Medium | No dependency scanning, no CI | Add a GitHub Actions workflow with pytest, `pip-audit` and `npm audit` (read-only reports) | 1 |
| S7 | Medium | Dev servers started by AURA could bind beyond localhost | Process manager forces `--host 127.0.0.1` and kills on mission end, emergency stop and exit | 3 |
| S8 | Medium | Search results and job pages are untrusted and may be poisoned | Extraction keeps provenance. Claims are checked against the saved page text. Fields not on the page are `unknown` | 3 |
| S9 | Low | `/health` is unauthenticated (version and uptime only) | Acceptable; it reveals no personal data | — |
| S10 | Low | Binaries are unsigned, so SmartScreen warns | Her decision (decision card open); buy nothing | 8 |
| S11 | Low | Update check does not yet verify a signature on downloads (it only informs) | Before any auto-update: signed manifest with the Tauri updater key | 8 |
| S13 | Info (policy change she requested) | `research.discover` sends search terms and DOIs to Crossref, OpenAlex, Semantic Scholar and arXiv automatically (low risk, research agent only) | Only search terms leave the PC; no email, name or key; sensitive objectives get an approval gate first | done |
| S12 | Info | Image and video models carry varied licences (some non-commercial) | Show the licence before every model download; record it in the integration manifest | 3b |

## Threat model summary (high-risk subsystems)

| Subsystem | Assets | Threats | Mitigations |
|---|---|---|---|
| Act loop | Files, accounts, compute | Injected instructions in web or file content causing harmful tool calls | Broker on every call, contract allowlists, budgets, labelled data, emergency stop |
| Terminal and package managers | User files, system | Malicious packages, command injection | No shell, allowlist, workspace scope, ignore-scripts, Docker later |
| Browser automation | Sessions, personal data | Credential capture, unwanted submits, SSRF | Separate profile, no saved logins, submits need approval, private IP block, no captcha bypass |
| Connectors | Email, GitHub, calendar | Over-broad tokens, silent sends | Fine-grained tokens, read vs write scopes, sends need approval with exact content |
| Uploads | Her documents | Malicious files, leaks to cloud | Hash store, type and size validation, local processing by default, cloud only with notice |
| Cloud models | Prompts | Training on data, leaks | Sensitive stays local, minimal cloud prompt, notice, provider choice |

## What she must decide

- S4: whether to switch every secret to Credential Manager only, in the packaged app.
- S10: code signing (decision card already posted).
