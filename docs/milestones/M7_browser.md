# Milestone 7: Private JavaScript browser

AURA can now open pages whose content is built by JavaScript, such as directories, maps-style listings and single-page apps, and read them. It does this in its own private Chromium.

## 1. Files

New:
- `backend/tools/browser_js.py`: the `browser.render` tool and its status check.
- `scripts/setup_browser.ps1`: installs Playwright and Chromium (about 150 MB) on Windows.
- `requirements-browser.txt`: the optional Playwright dependency.
- `tests/m7/test_browser.py`: 4 tests.

Changed:
- `tools/runtime.py`: registers the executor.
- `approvals/policies.py`: `browser.render` needs approval and is low risk.
- `tools/__init__.py`: the catalogue now reports what really executes. This also covers the Milestone 6 connectors.
- `missions/planner.py`: missions can plan `browser.render`. As with `browser.fetch`, the URL must appear in your objective, so the model cannot invent one.
- `health.py`: adds a `browser` component.
- Agent scopes: Research, Opportunity and Founder can use `browser.render`.

## 2. Security

- **Fresh profile on every run.** No cookies, saved logins or history, and nothing is shared with your own Chrome or Edge.
- **Downloads, pop-ups and dialogs are refused.**
- **Every request is checked, not only the first page.** This includes scripts, images and the page's own fetch calls, and uses the same guard as `browser.fetch`. Localhost, your router and LAN addresses are blocked, and so is a redirect to them.
- **Read-only.** AURA reads text and links and can save a screenshot inside an allowed folder. It does not type, click or log in. Form filling will be its own approval-gated step.
- **Page text is wrapped as untrusted data.**
- **Every page open needs your approval,** like `browser.fetch`.

## 3. Tests executed and results

`python -m pytest`: **133 passed** in the build sandbox. These use real Chromium through Playwright 1.65 against a local test page.

The tests check that:
- Text created by JavaScript is read, and the original "Loading…" placeholder is not.
- Content is wrapped as untrusted, and links are extracted.
- The page's background request to a blocked address is stopped and logged.
- A pop-up and an alert do not break the run.
- A screenshot is saved inside the allowed folder, and a path that tries to escape it is refused.
- Local addresses and `file://` URLs are blocked by default.
- The tool needs approval and can be planned in a mission.

## 4. Limitations / not tested

- **Not run on Windows yet.** Chromium still has to be installed on your laptop with `scripts\setup_browser.ps1`. The laptop setup thread will do this.
- There is still no search-engine connector, so for the restaurant mission you give AURA a listing page URL, such as a directory page for Kothrud restaurants. Building and deploying the preview site, and the owner-approval step, are the next pieces of that mission.
- Clicking through pagination or "load more" buttons is not supported. AURA reads what the page shows after loading.
- The browser is not bundled into the installer. It is installed separately to keep the installer small.

## 5. How to verify on your laptop

```powershell
git pull
powershell -ExecutionPolicy Bypass -File scripts\setup_browser.ps1
py -3.11 -m pytest tests\m7          # 4 passed
```

1. Restart AURA. In System Monitor, Health should show "browser: ok".
2. Start a Research mission whose objective includes a URL, for example: "Read https://… and list the restaurants that have no website".
3. Approve the page open when the card appears.

## 6. Remaining work

- Hardening: database encryption, backup and restore, updates and signing.
- The rest of the restaurant mission: build the site, test it, deploy a preview, and get the owner's approval before anything goes public.
- Windows verification of Milestones 4 to 7 and the installer.
