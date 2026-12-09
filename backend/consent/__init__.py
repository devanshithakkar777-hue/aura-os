"""Shared profile & consent model: which agent may read which scope of your personal data.

    from backend.consent import ConsentStore
    cs = container.consent
    cs.allowed("career", "career.resume")      # False until you grant it (sensitive scopes always default deny)
    cs.grant("career", "career.resume")        # timestamped; revoke() keeps the history
    cs.require("career", "career.resume")      # raises ConsentError when not granted
    cs.register_domain("samarthya", export=fn, delete=fn)   # per-domain export and delete
    cs.export_domain("samarthya"); cs.delete_domain("samarthya")
    cs.aggregate_allowed(cohort_size)          # k >= 10 AND you opted in

Scopes are "<domain>.<area>" (career.resume, wellness.journal, profile.basic, market.watchlist ...).
Default: `profile.basic` (name, timezone, language) is readable by every built-in agent; everything else needs a
grant; scopes matching SENSITIVE can never be default-granted and are never shared with cloud models by this
layer. The user grants and revokes; an agent can never grant itself anything (grants require granted_by="user")."""
from backend.consent.store import SENSITIVE, ConsentError, ConsentStore

__all__ = ["ConsentStore", "ConsentError", "SENSITIVE"]
