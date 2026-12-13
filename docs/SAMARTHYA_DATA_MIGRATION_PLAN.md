# Samarthya data migration plan

## 1. What exists to migrate

| Data | Where in Samarthya | Real data today? |
|---|---|---|
| Content (63-table schema: qualifications, roles, sectors, skills, companies, lessons, library, questions, assessments, scenarios, opportunities, briefs, countries, timeline, wellness, tools) | PostgreSQL via Alembic (`apps/api/alembic/versions`, 10 migrations) | **No published content.** Draft imports exist as CSV in `content/imports/` |
| Draft imports | `content/imports/*.csv` (13 files, 906 usable rows after dedupe) | Yes, all drafts dated 2026-11-26 |
| Personal records (profiles, resumes, applications, journal, notes, decks, practice, ventures...) | PostgreSQL | Only if a Samarthya deployment was used; BUILD_STATUS says it was never verified on Render/Neon |
| Users, roles, OTP codes, audit log | PostgreSQL | Dev data only |

So the realistic migration is: the CSV drafts now, and an optional one-time import of a Samarthya database export later if
Devanshi has one.

## 2. Strategy

1. **Never write to Samarthya.** Its repository and any Postgres database stay read-only and recoverable.
2. **Drafts first (done in increment 1).** The 13 CSV files are copied byte for byte into `backend/samarthya/seed/` with a
   SHA-256 manifest (`MANIFEST.json`, origin commit `0fb06f0`). `catalogue.load()` reads them as draft Items: dedupe by
   (kind, slug), first file wins, `ugc_streams.csv` sets streams, `enrich_*.csv` adds official-source details and replaces
   the source with the awarding body's page, exactly as Samarthya's CLI does. Status is always `draft`. Rows whose source is
   the brief's placeholder URL (565 qualifications) are flagged and cannot be submitted.
3. **Into the shared Evidence layer (done in increment 1).** `POST /api/v1/samarthya/content/import {editor}` writes each
   draft with its source and origin (scope `samarthya`), keyed on (kind, slug). Re-running adds nothing and never touches an
   existing row, so reviewed or edited content is never overwritten. A changed CSV in a future Samarthya commit is a new
   seed version; its differences will be offered as edits for review, not applied silently.
4. **Personal records (optional, increment 3+).** If Devanshi has a Samarthya export (`GET /v1/me/export` JSON or a
   `pg_dump`), a one-way importer maps it into AURA's profile and Samarthya scopes. No live sync, no second source of truth:
   after import, AURA is the only place those records live.
5. **Never auto-publish.** Imported content stays draft until a named reviewer approves it in AURA. Published status from a
   Samarthya database is not trusted on import: it is re-reviewed.

## 3. Mapping

| Samarthya | AURA |
|---|---|
| `sources` | shared Evidence `source` |
| content tables with `status`, `source_id`, `last_verified`, `created_by_id`, `reviewed_by_id` | shared Evidence item, domain `samarthya`, kind per table, Samarthya fields in `data` |
| `role_requirements`, `role_qualifications`, `company_roles`, `qualification_sectors` | nested in the role / qualification item's `data`, so they publish and are reviewed with their parent (as Samarthya's LINKED rules require) |
| `audit_log` | shared Evidence audit |
| `unanswered_questions` | shared Evidence unanswered list (no identity) |
| `profiles`, `master_entries` | AURA profile + `samarthya.profile` scope |
| `resumes`, `resume_versions`, `portfolios` | `samarthya.resume` |
| `applications` | `samarthya.applications` (+ AURA tasks and .ics) |
| `journal_entries` | `samarthya.wellness` (re-encrypted with an AURA key; the Samarthya `JOURNAL_KEY` is needed once to decrypt) |
| `users`, `otp_codes`, `members`, institution and employer tables | not migrated (AURA has no accounts; multi-user features are hosted, deferred) |

## 4. SQLite versus PostgreSQL

AURA stays on SQLite per profile (ADR-17, local-first). Samarthya's Postgres-specific pieces are small: JSON columns become
JSON text, enums become checked strings, full-text search becomes Python token matching (Samarthya's Ask already does this in
Python). No Postgres is installed on the laptop.

## 5. Rollback

- Content adds **no tables**; it writes only rows tagged scope `samarthya` in the shared layer (migration 0009, owned by
  the platform track).
- Personal records (increment 3) live in Samarthya's own tables `sam_records`, `sam_journal` and `sam_access_log`, created
  by Samarthya's own migration ledger `samarthya_schema_migrations` (`backend/samarthya/records.py`), so they never take a
  number in AURA's core migration sequence. They are inside the same SQLite file, so SQLCipher and backups cover them.
  The journal is AES-GCM encrypted with a key kept only in Credential Manager (`SAMARTHYA_JOURNAL_KEY`); a backup restored
  on another machine cannot read old journal entries without that key.
- Rollback = `POST /api/v1/samarthya/delete {"confirm": "DELETE SAMARTHYA"}` (removes every Samarthya
  item, source and grant, tested) or restoring AURA's pre-migration backup (`aura.db.bak-<version>`) or a daily backup.
- Reverting the code leaves any imported rows in place but unused; the delete call above clears them.
- The Samarthya repository and seed checksums make the import repeatable from scratch at any time.

## 6. Tests

`tests/samarthya/test_catalogue.py` pins: seed files byte-identical, 906 rows all draft with a dated source, counts not
padded, blank fields left blank (MBBS duration), placeholder sources blocked, no invented opportunity deadlines. Import
idempotency, export and delete are covered by `tests/samarthya/test_shared.py`.
