# Milestone 6: Real connectors behind approvals

GitHub, email and calendar actions now run for real, but only through accounts you connect yourself, and only after you approve each action.

Forms and payments still have no executor. Approving one of those records your decision and does nothing else. Forms need the browser milestone.

## 1. Files

New:
- `backend/connectors/github.py`: read issues and pull requests, open issues, comment, close issues.
- `backend/connectors/email.py`: send over SMTP and read over IMAP (read-only).
- `backend/connectors/calendar.py`: writes `.ics` files.
- `backend/connectors/service.py`: settings, status, connect, test and disconnect for each account.
- `backend/api/routes/connectors.py`: the `/connectors` routes.
- `tests/m6/test_connectors.py`: 10 tests.

Changed backend files:
- `approvals/policies.py`: adds `email.read` and `github.read` as CONNECTION policies.
- `approvals/broker.py`: a CONNECTION tool runs automatically once its account is connected.
- `tools/runtime.py`: `ToolContext` now carries `secrets` and `connections`.
- `tools/service.py`: returns "needs connection", and honours `record_only`.
- `config/secrets.py`: adds `GITHUB_TOKEN` and `EMAIL_APP_PASSWORD`, plus `env_fallback`.
- `orchestrator/supervisor.py`:
  - Email, GitHub, calendar, forms and payments requested in chat are recorded only.
  - Approval replies give the real result.
- `studio/agents.py`: custom agents can never read your inbox or GitHub.
- `agents/communication` and `agents/developer`: their read scopes.
- `api/deps.py`: wiring for the new services.

Desktop:
- `pages/Integrations.tsx`, rebuilt:
  - GitHub and Email connection cards.
  - An "Ask AURA to send or create" form for an email, a GitHub issue or a calendar event.
- `approvals/ApprovalCards.tsx`: shows the full email or issue body before you approve.
- `lib/api.ts` and `lib/types.ts` updated to match.

## 2. Architecture and security

- **You connect, AURA uses.**
  - Tokens and app passwords go to Windows Credential Manager and are never returned by the API.
  - Connector secrets are never read from environment variables, so a `GITHUB_TOKEN` that other tools set on your PC is ignored.
  - Saving a connection tests it first (GitHub `/user`, or an SMTP and IMAP login).
- **Reading:**
  - `email.read` and `github.read` run automatically, read-only, once connected.
  - Email is fetched with `BODY.PEEK`, so nothing gets marked as read.
  - All content is wrapped as untrusted data.
- **Sending or changing anything** (`email.send`, `github.modify`, `calendar.create_event`):
  - Always queued.
  - The approval card shows the exact recipients, subject and full body, or repository and title, or event details.
  - Runs only when you approve.
  - If you disconnect between queueing and approving, nothing is sent.
- **GitHub scope:**
  - Only repositories you list can be touched.
  - The only operations are opening, commenting on and closing issues.
  - Push, merge, branch deletion and settings changes do not exist in the code.
- **Email safety:**
  - Recipient addresses are validated one by one.
  - A subject containing a line break is rejected, which blocks header injection.
  - At most 10 recipients per email.
- **Chat is record-only for outbound actions.** A chat request only gives a rough intent, so approving it records your decision and the reply points you to the compose form, where you approve the exact content.
- **Calendar:**
  - The event is written to `Documents\AURA\calendar\*.ics` and opened in your default calendar app, where you confirm it again.
  - No account access is needed and nobody is invited.

## 3. Tests executed and results

`python -m pytest`: **129 passed** in the build sandbox. Network services were replaced with fakes: a mock GitHub API, and fake SMTP and IMAP servers.

The tests cover:
- Each account needs connecting first, and a bad token or password is rejected.
- Secrets never appear in responses, and environment tokens are ignored.
- GitHub reads run automatically and skip pull requests in issue lists.
- Nothing is sent before approval; after approval the exact issue is created.
- Unlisted repositories are refused, and merge and push are not valid operations.
- Custom agents cannot get any account tool.
- Disconnecting after queueing means nothing is sent.
- An email is sent with the exact headers, and an invalid recipient fails at send time.
- Inbox reads are read-only and wrapped as untrusted, including a prompt-injection email.
- Header injection is blocked.
- The `.ics` content and location are correct, and an event that ends before it starts is rejected.
- Chat requests stay record-only even when an account is connected.

Also run: `tsc --noEmit`, `vite build`, and a headless render of the Integrations page.

## 4. Limitations / not tested

- **Not tried against real Gmail or real GitHub.** Both were faked here. The first real test should happen on your laptop with your own accounts.
- Email uses an app password (the simple option). If you choose Google sign-in instead, sending and reading would switch to OAuth. The approval flow stays the same.
- Plain-text email only: no attachments or HTML.
- Calendar is one-way: AURA creates `.ics` files but cannot read your calendar.
- Missions cannot plan email, GitHub or calendar steps; they still produce drafts. This is deliberate for now.
- Forms and payments remain record-only.

## 5. How to verify on your laptop

```powershell
git pull; py -3.11 -m pytest          # expect 129 passed
```

1. Go to **Integrations > GitHub**.
   - Create a fine-grained token with Issues: read and write on one test repository.
   - Paste it, list the repository as `owner/name`, then press **Save & test**. It should say "as <your login>".
2. Go to **Integrations > Email**.
   - Turn on 2-Step Verification, then create an app password at myaccount.google.com/apppasswords.
   - Enter your address and the app password, then press **Save & test**.
3. Open **Ask AURA to send or create** and choose Email.
   - Write to yourself and press **Prepare for approval**.
   - Check the card on the Command Centre and approve it. The email should arrive.
4. Do the same for a GitHub issue, then for a calendar event. The calendar event opens in Outlook or Windows Calendar.
5. Press **Disconnect** on each card to remove the stored secret.

## 6. Remaining work

- A JavaScript-capable browser (Playwright) for the restaurant mission and form filling. This needs your OK to download Chromium (about 150 MB).
- Hardening: database encryption, backup and restore, updates and signing.
- Windows verification of Milestones 4 to 6 and the installer. Rust is still needed for the Tauri build.
