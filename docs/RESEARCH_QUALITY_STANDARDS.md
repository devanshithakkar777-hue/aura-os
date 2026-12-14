# Research quality standards

These rules are enforced in code (`backend/research/`). A language model's opinion never changes a status.

## Verification statuses

| Status | Rule |
|---|---|
| VERIFIED | Retrieved from a scholarly index AND identity confirmed independently: the DOI resolves in a registry (Crossref, then OpenAlex) to the same title, year (within one year, for online-first) and first author; or, with no DOI, two independent databases returned it with the same title, year and first author. Registry metadata then replaces the discovered metadata. |
| PARTIALLY VERIFIED | Exists in at least one index, but something could not be confirmed: no DOI and only one database, the registry disagrees on year or first author, or the DOI did not resolve although two databases agree. |
| UNVERIFIED | Nothing confirmed it, the DOI does not resolve, or the DOI belongs to a different work. Never offered to the drafting model, never cited. |

Title matching: identical after normalisation; or the shorter title is the longer one minus a subtitle (6+
words); or character similarity of at least 0.90 where every differing word is a spelling variant
(personalised/personalized). "... financial advisory" and "... financial planning" are different works.

Retracted works (Crossref `update-to`/`updated-by` retraction, OpenAlex `is_retracted`) are excluded from the
selection and reported in the source table.

## Access levels

Every source states what AURA actually read: `metadata only`, `abstract` or `full text`. Today it is never full
text. Reports must not present abstract-level reading as a full-text review.

## Citations

- The model cites only `[S#]` ids from the source brief. The bibliography is generated from verified metadata in
  APA 7, IEEE or Harvard; a model-written reference list is always discarded.
- Unknown ids and unknown DOIs are removed and listed in `audit.json`.

## Eval suite and metrics

Fixture cases (run in every test pass, `tests/m10/test_research.py`): real paper, wrong DOI, fabricated
citation (with and without DOI), similar titles, conflicting authors, abstract-only and metadata-only access,
duplicates across databases, retraction, limited literature, all databases unreachable, unsupported and weakly
supported claims, all three citation styles, the mission end to end.

Live cases: `evals/research_quality.json` via `scripts/eval_research.py`.

| Metric | Definition | Target |
|---|---|---|
| Fabricated marked verified | Fabricated or wrong-DOI citations with status VERIFIED | **0 (hard fail)** |
| Citation precision | Verified sources / sources cited | at least 0.99 of cited sources real; verified share reported |
| Metadata accuracy | Sources with title, authors and year matching the registry | 1.0 for VERIFIED |
| Relevance | Mean ranking score of selected sources; manual spot check | reported |
| Claim coverage | Claim sentences with a citation / claim sentences | at least 0.8 |
| Unsupported-claim rate | Uncited claim sentences / claim sentences | at most 0.2 |
| Retrieval success | Database queries answered / queries sent | reported per run |
| Duplicate detection | Same work from several databases merged into one record | every DOI duplicate merged |
| Report completeness | Required sections present | 1.0 |

A mission fails acceptance if any fabricated citation is marked verified. A mission with fewer usable sources
than requested ends `partial`, with the real count.
