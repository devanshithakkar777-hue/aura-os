# Samarthya privacy and consent model

Samarthya's personal-data safeguards, carried into AURA unchanged, and how they map onto AURA's shared profile and consent
model (platform track, approved 9 December 2026). Nothing here weakens a Samarthya rule.

## 1. Safeguards kept from Samarthya

| Samarthya safeguard | Where it is in Samarthya | In AURA |
|---|---|---|
| Anonymous on-device use, account optional | `apps/web/lib/student.tsx`, README | AURA has no accounts; everything is local to the Windows profile |
| Full export and delete | `routers/me.py` GET /v1/me/export, DELETE /v1/me | Registered with the shared consent model: `/api/v1/samarthya/export` and `/delete` (typed "DELETE SAMARTHYA"; also revokes Samarthya grants) |
| Wellness journal encrypted, no diagnosis | `services/crypto.py`, `routers/me_life.py` | Journal stored only under the sensitive scope, encrypted with a key in Credential Manager; never in cloud prompts |
| Institution data aggregates only, k >= 10, off by default, explicit consent | `routers/institution.py` | `ports.AGGREGATE_MIN_K = 10`; hosted feature, deferred |
| Pay ranges only at k >= 10 | `routers/me_more.py` /v1/salary-ranges | Same rule; a single local user never reaches it, so ranges stay hidden |
| Employer counts hidden under 10 | `routers/me_more.py` /v1/employer/dashboard | Same rule (hosted, deferred) |
| Peer feedback anonymous, shown at 3+ replies | `routers/me_more.py` feedback | Same rule (needs other people) |
| Parent link opt-in, revocable, token redacted | `routers/me_family.py` | Not planned for a single adult user; documented for a future edition |
| Public portfolio opt-in, indexable flag | `routers/me_build.py` portfolio | Same; publishing outside the machine needs AURA approval |
| No public leaderboards, private streaks only | `services/badges.py` | No leaderboards; progress private; no streak nudges |
| Unanswered questions stored as text only, no identity | `services/ask.py` record_unanswered | `ask.normalize_unanswered`; stored in the shared Evidence layer without any user link |
| Scam checker stores nothing pasted | `services/scam.py` | Same; test `test_pasted_scam_text_is_not_stored` scans every table |
| Mentor contact details blocked in messages | `services/safety.py` | Carried over with the Connect features |

## 2. Scopes

| Scope | Contains | Default sharing |
|---|---|---|
| `samarthya.profile` | education, qualifications, interests, skills | none until granted |
| `samarthya.resume` | resumes, versions, portfolio | none until granted |
| `samarthya.applications` | applications, reminders | none until granted |
| `samarthya.practice` | interview, defence, assessment, practice history | none until granted |
| `samarthya.learning` | learning plans, study items, notes, decks, capability profile | none until granted |
| `samarthya.growth` | growth log, 30-60-90, KPIs/OKRs, leadership log | none until granted |
| `samarthya.ventures` | venture tracker | none until granted |
| `wellness.samarthya_journal` | journal, mood | **sensitive** (the shared model's `wellness.` rule): never shared by default, never covered by `samarthya.*`, never sent to cloud models, excluded from AURA memory and the Dream Engine |

A grant names a scope and a grantee (an AURA agent such as `career`, an external service, an employer, an institution, the
public portfolio) and records when it was given and revoked. Revoking takes effect at once. Grants are made only by Devanshi (`POST /api/v1/consent/grants`); agents can never
grant themselves. Deleting the Samarthya domain revokes every `samarthya.*` grant and the journal grant (tested).

## 3. Rules for agents and models

1. An agent sees a Samarthya scope only with a live grant for that agent.
2. Samarthya personal data marked sensitive stays on local models; cloud routing is refused for prompts that contain it.
3. Facts from Samarthya content reach agents only as published, reviewed Items.
4. No agent may state that Devanshi is or is not qualified, predict promotions or outcomes, or invent salaries.
5. Every outbound action built on Samarthya data (an application email, a calendar entry, a portfolio publish) goes through
   AURA's approval broker.

## 4. Inspect, correct, export, delete

- Inspect and correct: each record is visible and editable in its destination; the profile is AURA's single profile with
  Samarthya sections.
- Export: one JSON of every Samarthya record, the decrypted journal and the agent access log, from
  `/api/v1/samarthya/export` (Privacy tab: "Download everything"). DOCX/PDF resume export is not ported yet.
- Agent reads: `GET /api/v1/samarthya/me/agent-read/{agent}/{scope}` is the only path for an agent; it refuses without a
  grant and logs every attempt, allowed or refused, shown in the Privacy tab.
- Journal key custody: a random 256-bit key in Credential Manager (`SAMARTHYA_JOURNAL_KEY`), never in the database or
  backups. Without an OS keychain the journal refuses to write. Deleting the domain deletes the entries and the key. If the
  key is lost, old entries cannot be read; this is stated in the screen.
- Delete: domain-wide with the typed confirmation, or per record. Backups follow AURA's backup retention (7 daily), which
  the delete screen will state plainly.

## 5. Legal items still open (from Samarthya's review checklist)

DPDP Act 2023 consent text, journal key custody and key-loss behaviour, library licence basis, badge wording, portfolio
takedown. These need a lawyer before any hosted or commercial use; personal use on Devanshi's laptop does not change them.
