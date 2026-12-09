# Research Intelligence architecture

Status: built and tested on fixtures in the Linux build environment (22 tests). **Not yet run against the live
databases** (the build sandbox cannot reach them). The live run is `python scripts/eval_research.py` on the laptop.

## Why the old research mission produced "To verify" references

Traced in code, not guessed:

1. `missions/planner.py` `TEMPLATES["research"]` had three model steps ("Clarify", "Gather and compare what is
   known", "Write findings with open questions and sources to check") and **no retrieval step**.
2. `model_plan` only allows `browser.fetch` for URLs already in the objective, so nothing searched a database.
3. `missions/engine.py` `STEP_PROMPT` tells the model to mark doubtful items "To verify".
4. So qwen3:4b wrote the four references from memory and labelled them "To verify". They were never looked up.

Fixing the prompt alone could not fix this: the model had no sources to cite. The fix is a pipeline in which
the model can only cite records AURA retrieved and verified, and an auditor removes anything else.

## Pipeline (a first-class mission type in the existing engine)

`make_plan` sends academic objectives (literature review, systematic review, "N verified sources", "in APA",
scholarly or peer-reviewed literature) of kind `research`/`general` to `research_plan`. In chat, a literature
review request starts this mission automatically (`workflow.LIT_REVIEW_RE`), because answering from model memory
is exactly how fabricated citations happen.

| # | Step | Kind | Code |
|---|---|---|---|
| 0 | Only if the objective looks sensitive: approve sending search terms | approval | `planner.research_plan` |
| 1 | Search scholarly databases and verify every source | tool `research.discover` | `research/pipeline.py` |
| (2) | Optional checkpoint: review the verified sources | approval | |
| 3 | Draft the review citing only `[S#]` ids | draft (one model call) | `RESEARCH_DRAFT` prompt |
| 4 | Audit every citation and claim | tool `research.audit` | `pipeline.audit` |
| 5 | Verify against acceptance criteria, write receipt | verify | `engine._research_check` |

Inside `research.discover`:
1. **Scope**: years, target count and citation style parsed from the question (`parse_scope`).
2. **Strategy**: a deterministic set of up to five queries (core topic, narrower halves, acronym expansion such
   as MARL to "multi-agent reinforcement learning"). Logged in `question.md`.
3. **Discovery**: every query to every database (OpenAlex, Crossref, Semantic Scholar, arXiv). Each request,
   result count and error is logged in `search_log.json`. Rate limits and outages are logged, not treated as
   "no results".
4. **De-duplication**: by DOI, otherwise by normalised title and year. Different DOIs never merge. Each record
   keeps the list of databases that returned it.
5. **Ranking**: query-term overlap with title (double weight) and abstract, plus a small citation-count term.
6. **Verification** (`research/verify.py`) of the top candidates, against the DOI registries. Statuses are
   VERIFIED, PARTIALLY VERIFIED and UNVERIFIED (rules in `RESEARCH_QUALITY_STANDARDS.md`).
7. **Selection**: verified first, then partially verified; unverified and retracted works are never offered to
   the model. Ids S1..Sn are assigned.
8. **Brief**: the drafting model sees only the selected sources with their status, access level and abstract.
   If fewer than the target were found, the brief says LIMITED LITERATURE and the model is told not to pad.

Inside `research.audit` (the Evidence Auditor, no model involved):
1. Removes any reference list the model wrote and any DOI that is not among the verified sources.
2. Replaces `[S#]` ids that AURA did not retrieve with "[citation removed]" and logs each rejection.
3. Maps every claim sentence to its cited sources (`evidence.json`) with a lexical support score; claims whose
   cited abstract does not mention their content are flagged "weak support: check the source says this".
4. Counts uncited claims (unsupported-claim rate) and checks the required report sections.
5. Converts ids to the chosen style (APA/Harvard author-year, IEEE numeric) and appends the bibliography
   generated from registry metadata, plus an appendix table of every source's status, access and databases.

The mission deliverable is `research/report.md`, never the raw draft.

## Workspace (inside the mission folder)

`research/question.md`, `search_log.json`, `sources.json` (every checked candidate with its checks),
`chosen.json`, `scope.json`, `bibliography.md`, `evidence.json`, `audit.json`, `report.md`.

## Acceptance criteria added to research missions

- r1: at least the requested number of usable sources were found and verified. When the literature is limited
  the mission ends `partial` with the real count, it is never padded.
- r2: no citation outside the verified sources survived the audit (fabricated marked verified = 0).

## Privacy and policy

- Only search terms and DOIs leave the computer. No email, name or key. A generic User-Agent. (Crossref's
  "polite pool" asks for an email; AURA deliberately does not send one.)
- New policies `research.discover` and `research.audit` are AUTOMATIC, low risk, research agent only. This is a
  policy change Devanshi requested (Research Intelligence 2.0) and is recorded in the security audit.
- Sensitive-looking objectives get an approval gate before any search term is sent.
- Abstracts and metadata are untrusted data; the draft prompt labels tool output as data, not instructions.

## Limits today (honest)

- Full text is not read: AURA reads abstracts and metadata and says so in every report.
- Ranking is lexical. Embedding-based relevance and model-assisted screening are next (P1-R3).
- The support score is lexical and only flags; a human or a stronger model must still judge whether a source
  really supports a claim.
- Live behaviour of the four APIs (rate limits, missing abstracts in Crossref, Semantic Scholar throttling
  without a key) has not been observed yet.

## Next

- P0-R1: live eval on the laptop (`scripts/eval_research.py`), then her MARL prompt as a mission.
- P1-R2: open-access full text (Unpaywall-style `oa_url` from OpenAlex, arXiv PDF) with page-level evidence.
- P1-R3: model-assisted screening and query refinement, with the auditor still final.
- P1-R4: research workspace screen (sources table, statuses, evidence map, export to DOCX).
