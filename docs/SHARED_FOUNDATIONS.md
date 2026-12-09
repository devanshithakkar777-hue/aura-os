# Shared foundations (Evidence & Source layer, consent, eval dashboard)

Approved by Devanshi on 2026-12-09. Built once in the core and used by Research, Market Intelligence and
Samarthya (and later FinAura and BizIQ). Domains build on these and must not create parallel stores.
Status: implemented and tested in the Linux build (11 tests in `tests/m10/test_foundations.py`); schema is
migration `0009_shared_foundations.sql` in the main AURA database.

## Evidence & Source layer: `backend/evidence` (`container.evidence`, class `EvidenceStore`)

| Need | API |
|---|---|
| Source record | `add_source(SourceIn(scope, url, title, publisher, owner_group, kind, doi, published_on, retrieved_on, access, meta))`. Idempotent per (scope, canonical URL). `kind`: official, academic, established, industry, news, aggregator, third_party, other. `access`: ok, abstract, metadata, paywalled, unreachable. |
| Claim with sources | `add_claim(scope, claim, source_ids, status, checker, detail)`, `attach_sources(claim_id, source_ids, actor)` (idempotent, status unchanged), `recheck(...)`, `claim(id)` |
| Claim statuses | research: verified, partially_verified, unverified. market: verified_official, corroborated, single_source, opinion, rumour, conflicting. Generic: rejected. Verified/corroborated claims need a source. |
| Independent corroboration | `independent_sources(claim_id)` counts distinct `owner_group` values (two outlets of one group = one) |
| Reviewed content (draft, in_review, published, unpublished) | `create_item`, `edit` (editing published sends it back to draft), `submit(id, actor, last_verified)` (needs a source), `publish(id, reviewer)`, `reject`, `unpublish`, `reverify` |
| Reviewer rules | The reviewer must be a named person, different from the editor, and never AURA or an agent (`agent:*`, `aura*`, `claude*`, `model:*`, `ai:*`). Only reviewers unpublish or re-verify. |
| Retrieval | `published(scope)` returns published, non-stale items only. Staleness is per scope (`samarthya` 180 days, `market` 7, `research` 365), configurable via `EvidenceStore(db, stale_days={...})` |
| Audit | Every change is in `ev_audit`: `audit_log(target_id)` (actor, action, detail, at) |
| Unanswered questions (identity-free) | `record_unanswered(scope, question)` redacts emails, links, long numbers and "my name is ..." and counts by normalized text; `unanswered(scope, status="open")` sorted by times asked; `resolve_question(id, reviewer, item_id=None, dismiss=False)` (named person only). Rows hold normalized text, one redacted example, times_asked, first_asked, last_asked; no user, conversation or profile id. |
| Export, delete | `export_scope(scope)`, `delete_scope(scope)` (both include unanswered questions) |

HTTP: `GET /api/v1/evidence/sources?scope=`, `/evidence/claims/{id}`, `/evidence/items?scope=&status=`,
`/evidence/items/{id}/audit`, `POST /evidence/items/{id}/publish|reject|unpublish {reviewer, reason}`,
`GET /evidence/questions?scope=&status=`, `POST /evidence/questions {scope, question}`,
`POST /evidence/questions/{id}/resolve {reviewer, item_id, dismiss}`.

The research pipeline already writes here: every verified source of a research mission (scope `research`,
kind `academic`) and every audited claim, with its support score and access level. This is the start of the
Research Evidence Graph.

## Consent model: `backend/consent` (`container.consent`, class `ConsentStore`)

- Scopes are `domain.area` (`career.resume`, `wellness.journal`, `market.watchlist`). `domain.*` grants a whole
  domain, but a wildcard never covers a sensitive scope.
- Defaults: `profile.basic` is open to built-in agents. Everything else is deny until granted. Sensitive scopes
  (wellness, health, medical, mental, journal, finance.personal, identity, documents.id, location, contacts,
  messages) must be granted by name.
- `allowed(agent, scope)`, `require(agent, scope)` (raises `ConsentError`), `grant(agent, scope)` (only
  `granted_by="user"`; agents can never grant themselves), `revoke(agent, scope)` (history kept with timestamps),
  `grants(include_revoked)`.
- Aggregates: `set_aggregate_opt_in(on)`, `aggregate_allowed(cohort_size)` is true only with opt-in and k >= 10.
- Per-domain export and delete: `register_domain(name, export=fn, delete=fn)`, then `export_domain`,
  `delete_domain` (also revokes that domain's grants). HTTP delete needs `{"confirm": "DELETE"}`.

HTTP: `GET/POST/DELETE /api/v1/consent/grants`, `PUT /consent/aggregate`, `GET /consent/domains`,
`GET /consent/domains/{d}/export`, `POST /consent/domains/{d}/delete`.

## Eval dashboard: `backend/evals` (`container.evals`, class `EvalStore`)

- `record(suite, metric, value, n, label, higher_is_better)`; `series(suite, metric)`.
- `register_provider(suite, fn)` for live metrics (Market registers forecast calibration from its scoreboard).
- `dashboard()` returns latest, previous and trend per suite and metric; mission success rate is built in.
- `scripts/eval_answers.py` records automatically; `scripts/eval_research.py --record http://127.0.0.1:8765`.

HTTP: `GET /api/v1/evals/dashboard`, `POST /api/v1/evals/results`.

## For domain threads

- Register: in `build_container`, `consent.register_domain("market", export=..., delete=...)` and
  `evals.register_provider("market_forecast", ...)`.
- Keep domain-specific tables in your own store if you need them, but sources, claims, reviewed content and
  consent go through these classes so one audit log, one consent screen and one export exist.

## API discovery catalogue: `backend/gateway` (`container.catalogue`, class `ApiCatalogue`)

Candidate data sources from public-apis. `search(q, category, verified_only=True)` returns only entries whose
documentation answered within 30 days AND whose terms a named person reviewed as OK. `check(id)` /
`check_many(category=...)` fetch docs pages (public addresses only) and scan for terms, licence and pricing
links; `review_terms(id, reviewer, status, note, terms_url)` is person-only. Domains may browse unverified
entries as ideas but must not use one as a data source until it is verified.
HTTP: `GET /api/v1/catalogue`, `/catalogue/summary`, `/catalogue/categories`, `POST /catalogue/import`,
`POST /catalogue/check`, `POST /catalogue/{id}/check`, `POST /catalogue/{id}/review`.

## Chat intent hooks: `container.supervisor.register_intent(name, classify, answer)`

`classify(text)` returns an intent or None; `answer(text, intent, conversation_id)` returns the reply text
(from your own sourced data, no model call) or None to let normal chat answer. Hooks run after desktop actions
and explicit "start a mission ..." requests, never for messages that queue a sensitive action, and a hook that
raises is skipped. The reply is stored with provider `aura`, model `domain:<name>`. Register from your
`attach()` (Samarthya) or in `deps.py` (Market: `classify` / `quick_answer`).

