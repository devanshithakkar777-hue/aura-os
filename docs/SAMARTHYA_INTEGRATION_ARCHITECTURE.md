# Samarthya integration architecture

Status: increment 1 (December 2026). Source: `devanshithakkar777-hue/Samarthya` at commit `0fb06f0`, read in full
(README, BUILD_STATUS, 10 Alembic migrations, 63 tables, 219 API routes, 95 web pages, 188 API tests, content imports).
The Samarthya repository is never modified; it stays the recoverable original.

## 1. Decision in one paragraph

Samarthya becomes a **domain inside AURA** (`backend/samarthya/`, `/api/v1/samarthya`, later a Samarthya environment
with seven sections in the desktop app). It keeps its own rules, vocabulary, content kinds and seven destinations. It does
**not** keep its own database, accounts, model client or sound system: those come from AURA. Content provenance and the
review workflow run on AURA's **shared Evidence & Source layer**, and personal data on AURA's **shared profile and consent
model**, both approved by Devanshi on 9 December 2026, owned by the platform track and specified in
[SHARED_FOUNDATIONS.md](SHARED_FOUNDATIONS.md) (`backend/evidence`, `backend/consent`). Samarthya adds its stricter rules
on top (four-eyes review, 180-day staleness, k >= 10 aggregates, wellness isolation). One source of truth per fact.

## 2. What each side brings

| AURA provides | Samarthya provides |
|---|---|
| Desktop shell (Tauri), local FastAPI, SQLite per profile, optional SQLCipher, backups | Seven destinations and their information architecture |
| Model router (Ollama local + Claude, Gemini, Groq, OpenRouter), persona, chat | Editorial workflow rules and per-kind publish checks |
| Mission engine, approval broker, tools, connectors (.ics calendar, email, GitHub) | Retrieval-only Ask and its 50-question eval set |
| Research Intelligence (verified sources, citation auditor) | Four-answer fit engine, requirement tiers |
| Voice pipeline (faster-whisper, Piper, wake word) | Resume, defence, interview, growth, venture, wellness logic |
| Immersive 3D and synthesised sound system | Calculators, scam checker, interest explorer |
| Shared Evidence layer and consent model (platform track) | Draft catalogue: 722 qualifications, 127 roles, 22 sectors, helplines, tools |

## 3. Domain boundaries

```
AURA Core ── chat · missions · approvals · memory · voice · model router
   │
   ├── Shared Evidence & Source layer  (platform track)  ◄── Research, Market, Samarthya
   ├── Shared profile + consent model  (platform track)  ◄── Memory, Market, Samarthya
   │
   └── backend/samarthya/        (this domain)
         workflow.py   editorial rules, provenance, staleness (pure)
         ask.py        sourced Ask over published Items (pure)
         calc.py       calculators (unchanged port)
         scam.py       scam checker (unchanged port)
         scenario.py   scenario validator (unchanged port)
         vocab.py      Samarthya vocabulary (unchanged port of meta.py)
         catalogue.py  read-only draft catalogue from seed/ (byte-identical CSVs)
         parity.py     feature status, single source for the matrix doc and API
         ports.py      EvidenceStore + ConsentGate protocols, safe defaults
         shared.py     adapters onto container.evidence / container.consent; domain export+delete
         api.py        /api/v1/samarthya
```

Rules for the boundary:

- Samarthya code reaches AURA only through `shared.py` (the shared layers) and the FastAPI request. `shared.attach()` is
  called once in `backend/api/main.py`; `backend/api/deps.py` is not touched.
- Other AURA modules read Samarthya facts only as published items in the shared Evidence layer (scope `samarthya`) and
  Samarthya personal data only through the consent model. Without the shared layers (isolated unit tests) the defaults in
  `ports.py` apply: nothing published, every scope denied.
- Samarthya does not duplicate AURA: no second LLM client (Samarthya's `services/llm.py` is replaced by AURA's router), no
  sign-in, no rate limiter (single local process), no separate sound system.
- Multi-user features (community boards, mentors, employers, institutions, pay aggregates, peer feedback) need a hosted
  service. They are kept in the matrix and the design but deferred with AURA's commercial work, because a single local user
  cannot meet their safeguards (k >= 10, independent mentor approval).

## 4. Content model on the shared Evidence layer

Samarthya's content kinds (`workflow.KIND_TITLE`): qualification, sector, role, skill, company, lesson, library_item,
question, assessment, scenario, opportunity, global_brief, country, timeline_event, wellness_resource, practical_tool, news.
Each is an `Item`: kind, slug, data, source, last_verified, status, created_by, reviewed_by, reviewed_at, origin.

How a Samarthya item sits in the shared layer: one `ev_items` row per item (scope `samarthya`, `kind` = Samarthya kind,
`title`, `body` = JSON `{slug, data, origin, claimed_last_verified}`), its source one `ev_sources` row (Samarthya's
`open_data` and `licensed` kinds map to `other`, with the original kept in `meta.samarthya_kind`). The shared store keeps
the single audit log (`ev_audit`) and applies 180-day staleness to scope `samarthya`.

Questions Ask cannot answer go to the shared layer's identity-free unanswered list (`ev_questions`, redacted text and
counts only), served as Samarthya's content to-do list at `GET /api/v1/samarthya/unanswered`.

Samarthya's rules, enforced by `workflow.transition()` before every shared-store call (the shared store then adds its own
named, different, non-agent reviewer check):

1. Submit and publish need a source and a last-verified date; placeholder or non-https sources are refused.
2. Only a human reviewer approves, never their own work. An AURA agent or model may draft but can never submit, review,
   approve, unpublish or verify.
3. Per-kind checks: lessons need a 100+ character body, library items an https link plus a licence basis and note,
   opportunities an official https link and a deadline or "rolling", helplines a phone number, roles their requirements
   with valid tiers, partner or accredited credentials an issuer and link, scenarios a valid graph.
4. Only published, reviewed, sourced items are facts (`published_only`). Ask, agents and screens read nothing else.
5. Items not re-verified for 180 days show "may be out of date".

### Single-user honesty note
On Devanshi's own desktop there may be only one person. AURA records the reviewer's name and refuses self-approval, but it
cannot prove the reviewer is a different human. The design keeps the rule anyway: a named second reviewer (faculty mentor,
professional) must approve. AURA never approves on anyone's behalf.

## 5. Personal data on the shared consent model

Samarthya scopes (`shared.PERSONAL_SCOPES`): `samarthya.profile`, `.resume`, `.applications`, `.practice`, `.learning`,
`.growth`, `.ventures`, and `wellness.samarthya_journal`. The journal sits under `wellness.` so the shared model treats it as
sensitive: never shared by default, never covered by a wildcard, never used in cloud model prompts.
Details: [SAMARTHYA_PRIVACY_AND_CONSENT_MODEL.md](SAMARTHYA_PRIVACY_AND_CONSENT_MODEL.md).

## 6. AI companion and Ask

- **Sourced mode** (Samarthya Ask): retrieval-only, every sentence copied from published content with citations, the plain
  refusal otherwise, no predictions, guarantees or salary estimates. A model may later only rephrase retrieved passages and
  must still pass `tests/samarthya/eval_ask_set.py`.
- **General mode**: AURA's normal chat, clearly labelled as general, with Samarthya's guardrails (no diagnosis, no
  medical, legal or financial advice, crisis hand-off) carried over from Samarthya `services/safety.py` in a later increment.
- Samarthya content reaches the companion only as published Items; personal context only through the consent gate.
- Wiring (supervisor.register_intent, `shared.chat_hook`): a message that names Samarthya ("Samarthya, what does a data
  analyst need?") is answered in strict sourced mode, refusals included, with no model call. An ordinary career question is
  answered by Samarthya only when published, reviewed content covers it, with sources listed; otherwise AURA's general chat
  answers as usual. Nothing is claimed while nothing is published.

## 7. Agents

AURA's existing profiles are extended rather than duplicated: career (Career Intelligence, Resume, Interview Coach,
Company Intelligence), learning (Education Research, Learning Planner), opportunity (Opportunity Research, Study-Abroad
Research), research (Global Affairs, with the Market track's evidence), founder (Venture Development), personal (Personal
Growth, Wellness Resource). Mentorship and Community waits for the hosted edition. Agents use AURA missions and approvals;
every outbound action (applications, emails, calendar) stays approval-first.

## 8. UI

A Samarthya environment in the desktop app with the seven destinations as sections, built on the immersive design system
(PR #2: `apps/desktop/src/experience/`) with 2D fallbacks and reduced motion. Coordinated with the immersive track; no
frontend code in increment 1, to avoid clashing with its open PR.

## 9. Increment 1 (this PR)

Delivered:
- the domain package with unchanged ports of the calculators, scam checker, scenario validator and vocabulary;
- the editorial rules (`workflow.py`) and the Ask engine with Samarthya's full 50-question eval set;
- the draft catalogue (906 rows, checksummed against Samarthya) and an idempotent import into the shared Evidence layer,
  as drafts only;
- the editorial workspace API on the shared layer: list, submit, approve (different named human reviewer), reject,
  unpublish, re-verify, audit, stale list; Ask answers from published items with citations;
- registration with the shared consent model: domain export and typed delete (which also revokes Samarthya grants);
- increment 2: the four-answer fit engine (published roles only, never one score), resume gap analysis, resume defence
  (5 levels, study / practice / simulation, six shown-or-not-yet-shown checks, adaptive follow-up), all stateless;
- the parity data, the generated matrix and `/api/v1/samarthya/capabilities`;
- sourced Ask in AURA chat through the supervisor intent hook;
- increment 3: personal records (profile, master entries, resume versions, applications with official-link check and .ics
  reminders, practice log without scores or streaks, learning plan, growth log, ventures) and the encrypted wellness journal,
  in Samarthya's own tables with their own migration ledger; agents read a scope only with a grant (every attempt logged);
  export and typed delete cover records and the journal key;
- the Samarthya screen in the desktop app: seven destinations, Live tools, editorial desk, privacy (export, delete, agent
  reads), each destination listing what works today from the parity data; checked in `scripts/e2e_ui.py`;
- 125 tests in `tests/samarthya`.

Nothing leaves the machine, no draft is shown as a fact, and nothing is marked complete or Windows-verified. AURA agents can
read records only through the consent-gated reader; no agent or mission uses Samarthya automatically yet. Order of the rest:
[SAMARTHYA_INTEGRATION_ROADMAP.md](SAMARTHYA_INTEGRATION_ROADMAP.md).
