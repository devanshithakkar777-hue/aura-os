"""Research Intelligence: real scholarly sources, citation verification, evidence-grounded reports.

Why this exists (traced 2026-12-08): the "To verify" references in Devanshi's research mission were
written by the language model from memory. The research template had no search step, STEP_PROMPT
asked the model to mark doubtful items "To verify", and the qwen3:4b model produced plausible
titles. Nothing was retrieved from any database. This package replaces that with retrieval first:
the model may only cite records AURA actually found, and an auditor rejects anything else."""
