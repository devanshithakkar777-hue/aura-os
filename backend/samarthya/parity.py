"""Samarthya -> AURA feature-parity data: the single source for docs/SAMARTHYA_FEATURE_PARITY_MATRIX.md
and GET /api/v1/samarthya/capabilities.

Every feature named in Samarthya's BUILD_STATUS.md (commit 0fb06f0: 22 pillars, blueprint pillars
23-27, and every later round, including the "still not built" lists) has one row. Statuses come from
reading the code, not only the document.

samarthya_status:
  built          software works end to end in Samarthya (its content may still be empty or draft)
  built_client   works, but only in the browser (no API, nothing stored)
  partial        some of it is built; the note says what is missing
  not_built      Samarthya does not have it
  human_only     needs people (reviewers, mentors, institutions, lawyers), not code
integration (in AURA):
  none           not integrated yet
  partial        part of the feature ported and tested in AURA (logic, and for some rows records and a screen);
                 never the whole Samarthya feature, never Windows-verified
  integrated     usable in AURA end to end (UI + storage + tests). Nothing is here yet, on purpose.
                 (Rows marked partial with storage run on the shared Evidence/consent layers via the API.)
needs: content (sourced material to author), review (second-person / professional review),
       provider (external data or service), people (real mentors/employers/institutions),
       legal (lawyer), specialist (3D artist, recording coach...), shared_layer (AURA Evidence or
       Consent layer, owned by the platform track).
verified_windows / release_ready: False for every row until the laptop thread runs the checks.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

DESTINATIONS = {"learn": "Learn", "explore": "Explore", "practise": "Practise", "grow": "Grow", "live": "Live",
                "connect": "Connect", "journey": "My Journey", "core": "Samarthya core (cross-cutting)"}
SAM_STATUS = {"built", "built_client", "partial", "not_built", "human_only"}
INTEGRATION = {"none", "partial", "integrated"}
NEEDS = {"content", "review", "provider", "people", "legal", "specialist", "shared_layer"}


@dataclass(frozen=True)
class Feature:
    id: str
    destination: str
    name: str
    origin: str              # where BUILD_STATUS lists it: "P1".."P27", "R-latest", "R-second", "R-blueprint", "R-final", "R-closing", "not-built"
    source: str              # exact Samarthya implementation (API route / service / web page)
    samarthya_status: str
    aura_existing: str       # what AURA already has that overlaps ("-" for nothing)
    aura_target: str         # where it lands in AURA
    integration: str = "none"
    needs: tuple[str, ...] = ()
    test: str = ""           # AURA test that covers the ported logic, if any
    note: str = ""
    verified_windows: bool = False
    release_ready: bool = False

    def as_dict(self) -> dict:
        d = asdict(self)
        d["needs"] = list(self.needs)
        return d


F = Feature
API, WEB = "apps/api/app/", "apps/web/app/"
T = "tests/samarthya/"

FEATURES: list[Feature] = [
    # ---------------- 27 blueprint pillars (BUILD_STATUS table + blueprint round) ----------------
    F("p01-library", "learn", "Academic Intelligence and E-Library (link-only, licence basis per item)", "P1",
      f"{API}routers/content.py GET /v1/library, /v1/library/{{slug}}; {WEB}library", "built", "-",
      "backend/samarthya (library kind) + Learn environment", "partial", ("content", "review", "legal", "shared_layer"),
      f"{T}test_workflow.py", "Library publish check (https link, licence status + note) ported. 9 draft items in seed. No copies hosted."),
    F("p02-academy", "learn", "Foundational Intelligence Academy (lessons, per-learner progress)", "P2",
      f"{API}routers/content.py /v1/lessons; me_learn.py /v1/me/progress; {WEB}academy", "built", "learning agent profile only",
      "Learn", "partial", ("content", "review", "shared_layer"), f"{T}test_workflow.py", "Lesson publish check ported; 2 draft lessons."),
    F("p03-jugaad", "practise", "Practical Intelligence / Jugaad Lab (drills, open practice)", "P3",
      f"{API}routers/me_learn.py /v1/me/practice/*; {WEB}practise, practise/open, practise/drill", "built", "-",
      "Practise", "none", ("content", "review")),
    F("p04-careers", "explore", "Career Intelligence (sectors, roles, pathways)", "P4",
      f"{API}routers/public.py /v1/sectors, /v1/roles, /v1/pathways; services/fit.py; {WEB}explore, roles, pathways", "built",
      "career agent profile (keywords only)", "Explore + Career Intelligence agent", "partial", ("content", "review", "shared_layer"),
      f"{T}test_catalogue.py", "22 sectors and 127 NCO role groups loaded as drafts. Fit engine not ported yet."),
    F("p05-companies", "explore", "Company Intelligence (company pages with sources)", "P5",
      f"{API}routers/public.py /v1/companies; {WEB}companies", "built", "-", "Explore + Company Intelligence agent", "none",
      ("content", "review")),
    F("p06-skills", "learn", "Skills and Learning Resources", "P6", f"{API}routers/public.py /v1/skills/{{slug}}; content.py /v1/skills; {WEB}skills",
      "built", "profile.skills (free text)", "Learn", "none", ("content", "review")),
    F("p07-resume", "journey", "Resume and Personal Branding (versions, check, DOCX/PDF export, opt-in portfolio)", "P7",
      f"{API}routers/me_build.py /v1/me/resumes*, /v1/me/portfolio, /v1/me/branding; services/resume.py; {WEB}build/resumes, build/portfolio",
      "built", "-", "My Journey + Resume agent", "partial", (), f"{T}test_records.py",
      "Resume versions and master entries saved under samarthya.resume with a My Journey screen and gap check. DOCX/PDF export and portfolio not ported; PDF export cannot render Indic scripts without a Noto font."),
    F("p08-defence", "journey", "Resume Defence / Interview (question bank, answers, readiness)", "P8",
      f"{API}routers/me_build.py /v1/me/resumes/{{id}}/defence, /v1/me/defence/*; {WEB}build/defence", "built", "-",
      "Practise + Interview Coach", "none", ("content",)),
    F("p09-cases", "practise", "Cases and Situational Readiness (cases, scenarios)", "P9",
      f"{API}routers/content.py /v1/scenarios; me_learn.py /v1/me/scenarios/*; services/scenario.py; {WEB}practise/cases", "built",
      "Simulation Lab (different purpose)", "Practise", "partial", ("content", "review"), f"{T}test_workflow.py",
      "Scenario validator ported (publish check)."),
    F("p10-global", "explore", "Global Intelligence (briefs, country guides, map)", "P10",
      f"{API}routers/content.py /v1/briefs, /v1/countries, /v1/impact-map; {WEB}world", "built",
      "Market & World Intelligence track (news, events)", "Explore, sharing the Market track's evidence layer", "none",
      ("content", "review", "shared_layer")),
    F("p11-ai-era", "learn", "AI-Era Employability (lesson pillar)", "P11", f"{WEB}academy?pillar=ai-era", "built", "-", "Learn", "none",
      ("content", "review")),
    F("p12-life", "live", "Life Skills (calculators)", "P12", f"{API}services/calc.py, routers/content.py POST /v1/calc/{{name}}; {WEB}live",
      "built", "-", "Live (backend/samarthya/calc.py)", "partial", (), f"{T}test_tools.py",
      "Calculators ported unchanged at /api/v1/samarthya/calc/{name}; six of seven on the Live screen (offer comparison is API only)."),
    F("p13-wellness", "live", "Wellness (crisis box, resources, encrypted journal, no diagnosis)", "P13",
      f"{API}routers/content.py /v1/crisis, /v1/wellness/resources; me_life.py /v1/me/journal*; services/crypto.py; {WEB}live/wellness",
      "built", "-", "Live + Wellness Resource agent (no diagnosis)", "partial", ("review", "legal", "shared_layer"), f"{T}test_workflow.py",
      "Wellness publish check ported; 11 draft resources (helplines need human re-check). Journal ported: AES-GCM encrypted, key in Credential Manager, sensitive scope (wildcards never cover it), refuses to write without a keychain. Crisis box needs reviewed helplines."),
    F("p14-social", "learn", "Social and Leadership (lesson pillar)", "P14", f"{WEB}academy?pillar=social", "built", "-", "Learn", "none",
      ("content", "review")),
    F("p15-opportunities", "explore", "Opportunities Marketplace (listings, match, tracker, reminders, .ics)", "P15",
      f"{API}routers/content.py /v1/opportunities; me_life.py /v1/me/applications*, /v1/me/opportunities/matches; {WEB}opportunities, applications",
      "built", "opportunity agent profile; calendar .ics connector; Research Intelligence", "Explore + Opportunity Research agent",
      "partial", ("content", "review"), f"{T}test_records.py",
      "Opportunity publish check (official https link, deadline or rolling) ported; 5 drafts with no deadlines on purpose. Application tracker with official-link check and .ics deadline reminders ported; listings and matching wait for reviewed content."),
    F("p16-community", "connect", "Community and Mentorship (moderated boards, reports, mentor requests)", "P16",
      f"{API}routers/connect.py /v1/community/*, /v1/mentors/*, /v1/moderation/*; {WEB}connect", "built", "-",
      "Connect (needs a server; AURA is local-first)", "none", ("people", "review", "legal"),
      "", "Multi-user by nature; needs a hosted service, which is deferred with AURA's commercial work."),
    F("p17-profile", "journey", "Unified Student Profile (master profile feeding resumes and portfolio)", "P17",
      f"{API}routers/me.py /v1/me/profile; me_build.py /v1/me/master*; {WEB}build, journey", "built", "backend/profile.py (Personal Intelligence Profile)",
      "Shared AURA profile + Samarthya scopes", "partial", (), f"{T}test_records.py",
      "Anonymous profile (name optional) and master entries under samarthya.profile / samarthya.resume, used by My fit and the gap check. Portfolio not ported."),
    F("p18-companion", "journey", "AI Companion (rule-based default; optional LLM behind guardrails)", "P18",
      f"{API}routers/me_learn.py /v1/me/companion*; services/llm.py, services/safety.py; {WEB}companion", "built",
      "AURA chat, model router, persona", "AURA Core chat with a Samarthya 'sourced' mode", "none", ("provider", "review"),
      "", "Never tested with a real model in Samarthya."),
    F("p19-learning-engine", "learn", "Personalised Learning Engine (recommendations, planner, decks)", "P19",
      f"{API}routers/me_learn.py /v1/me/recommendations, /v1/me/study*, /v1/me/decks*; services/srs.py; {WEB}for-you, study", "built",
      "learning agent profile; tasks", "Learn + Learning Planner", "none", ("shared_layer",)),
    F("p20-gamification", "practise", "Gamification (private streaks, internal badges, no leaderboards)", "P20",
      f"{API}services/badges.py; {WEB}progress", "built", "-", "My Journey (private progress only)", "none", (),
      "", "Mandate forbids manipulative streaks; AURA will keep progress private and opt-in, no leaderboards."),
    F("p21-assessments", "practise", "Assessment and Certification (internal badges, not accredited)", "P21",
      f"{API}routers/content.py /v1/assessments; me_learn.py /v1/me/assessments/*, /v1/me/transcript.pdf; {WEB}practise/assessments",
      "built", "-", "Practise", "partial", ("content", "review"), f"{T}test_workflow.py", "Credential-type check ported."),
    F("p22-institution", "connect", "Institution Ecosystem (join code, consent, aggregates k>=10)", "P22",
      f"{API}routers/institution.py; {WEB}institution", "built", "-", "Connect (hosted, deferred)", "none",
      ("people", "legal", "shared_layer")),
    F("p23-teamwork", "connect", "Teamwork, Collaboration and Leadership Academy", "P23", f"{WEB}academy?pillar=teamwork", "built", "-",
      "Connect / Learn", "none", ("content", "review")),
    F("p24-grooming", "live", "Personal Grooming and Professional Presence", "P24",
      f"{WEB}academy?pillar=grooming, live/presence (components/live/Presence.tsx)", "partial", "-", "Live / Grow", "none",
      ("content", "review"), "", "Presence checklists built (browser only). Outfit guide not built."),
    F("p25-elocution", "learn", "Communication, Elocution and Confidence Academy", "P25", f"{WEB}learn/speaking, learn/elocution", "built_client",
      "AURA voice pipeline (faster-whisper, Piper)", "Learn + Practise, using AURA's local voice", "none", ("legal", "specialist"),
      "", "Simulators are unrecorded; a recording coach needs legal review."),
    F("p26-growth", "grow", "Career Growth and Workplace Excellence", "P26", f"{API}routers/me_more.py /v1/me/growth-summary; {WEB}build/growth, grow",
      "built", "-", "Grow + Personal Growth agent", "partial", (), f"{T}test_records.py", "Private growth log on the Grow screen. Growth summary not ported."),
    F("p27-venture", "grow", "Entrepreneurship, Venture and Independent Work", "P27", f"{API}routers/me_more.py /v1/me/ventures*; {WEB}build/venture",
      "built", "founder agent profile; Workspaces", "Grow + Venture Development agent", "partial", (), f"{T}test_records.py", "Venture tracker records only; lessons need content."),

    # ---------------- latest round ----------------
    F("scam-check", "live", "Scam checker (rule-based, never says an offer is genuine)", "R-latest",
      f"{API}services/scam.py; routers/tools.py POST /v1/tools/scam-check; {WEB}live/scam-check", "built", "-",
      "Live (backend/samarthya/scam.py)", "partial", (), f"{T}test_tools.py", "Ported unchanged; nothing pasted is stored. On the Live screen."),
    F("interest-explorer", "explore", "Interest explorer", "R-latest", f"{API}services/interests.py; routers/tools.py /v1/tools/interests; {WEB}explore/discover",
      "built", "-", "Explore", "none", ()),
    F("daily-briefing", "explore", "Daily briefing / weekly briefing", "R-latest", f"{API}routers/public.py /v1/briefing; {WEB}world/daily, briefing",
      "built", "Market track daily brief (planned)", "Explore + AURA daily brief", "none", ("content", "review", "shared_layer")),
    F("events", "connect", "Events page", "R-latest", f"{WEB}connect/events", "built", "-", "Connect", "none", ("content", "people")),
    F("citation-helper", "learn", "Citation helper", "R-latest", f"{WEB}learn/cite (components/learn/Cite.tsx)", "built_client",
      "Research Intelligence citation verification (PR #1)", "Learn, backed by Research Intelligence", "none", ()),
    F("speaking", "learn", "Speaking practice (browser speech recognition, disclosed)", "R-latest", f"{WEB}learn/speaking", "built_client",
      "AURA local STT", "Learn, on AURA's local voice", "none", ()),
    F("growth-log", "grow", "Private growth log", "R-latest", f"{API}routers/me_build.py /v1/me/master (growth sections); {WEB}build/growth",
      "built", "-", "Grow", "none", ("shared_layer",)),
    F("parent-link", "journey", "Opt-in read-only parent link (revocable, no-store)", "R-latest", f"{API}routers/me_family.py; {WEB}parent/[token]",
      "built", "-", "Not planned for personal AURA (single adult user)", "none", (), "", "Kept documented; revisit for the commercial edition."),
    F("inst-aggregates", "connect", "Extra institution aggregates (k>=10 kept)", "R-latest", f"{API}routers/institution.py /v1/institution/{{slug}}/overview",
      "built", "-", "Connect (hosted, deferred)", "none", ("people", "shared_layer")),
    F("library-search", "learn", "Library multi-word search", "R-latest", f"{API}routers/content.py /v1/library", "built", "-", "Learn", "none", ()),

    # ---------------- second round ----------------
    F("library-notes", "learn", "Library notes and highlights (own words; no book text stored)", "R-second",
      f"{API}routers/me_more.py /v1/me/library-notes/*; {WEB}learn/notes", "built", "Memory / Knowledge", "Learn", "none", ("shared_layer",)),
    F("concept-maps", "learn", "Concept maps", "R-second", f"{API}routers/me_more.py /v1/me/concept-maps*; {WEB}learn/concept-maps", "built", "-",
      "Learn", "none", ()),
    F("study-assistant", "learn", "Study assistant (sourced pages + own notes; AI when a key is set)", "R-second",
      f"{API}routers/me_more.py POST /v1/me/study-assistant; services/ask.py top_passages; {WEB}learn/study-assistant", "built",
      "AURA chat + model routing", "Learn + Study assistance in AURA Core", "none", ("provider", "shared_layer")),
    F("mock-interview", "practise", "Mock interviewer (typed or dictated; rule-based or AI feedback)", "R-second",
      f"{API}routers/me_more.py /v1/me/mock-interview*; {WEB}practise/mock-interview", "built", "AURA voice", "Practise + Interview Coach",
      "none", ("provider",), "", "Video is not recorded."),
    F("group-sessions", "connect", "Group mentoring sessions (mentor adds own link)", "R-second", f"{API}routers/me_more.py /v1/mentor-sessions*; {WEB}connect/sessions",
      "built", "-", "Connect (hosted, deferred)", "none", ("people",)),
    F("mentor-dashboard", "connect", "Mentor dashboard", "R-second", f"{API}routers/me_more.py /v1/professional/dashboard; {WEB}connect/mentor-dashboard",
      "built", "-", "Connect (hosted, deferred)", "none", ("people",)),
    F("employer-dashboard", "connect", "Employer dashboard (drafts only; counts hidden under 10)", "R-second",
      f"{API}routers/me_more.py /v1/employer/*, /v1/org-admin/employers; {WEB}connect/employer", "built", "-", "Connect (hosted, deferred)",
      "none", ("people",), "", "No admin screen for creating employers (API only)."),
    F("venture-tracker", "grow", "Entrepreneur venture tracker", "R-second", f"{API}routers/me_more.py /v1/me/ventures*; {WEB}build/venture",
      "built", "founder agent; Workspaces", "Grow + Venture Development agent", "partial", (), f"{T}test_records.py", "Saved under samarthya.ventures, Grow screen."),
    F("prep-packs", "explore", "Company preparation packs (lessons/questions tagged prep-<company>)", "R-second",
      f"{API}routers/me_more.py GET /v1/companies/{{slug}}/prep; {WEB}companies/[slug]/prep", "built", "-", "Explore + Company Intelligence agent",
      "none", ("content", "review"), "", "Empty until editors write them."),
    F("career-switch", "explore", "Career-switch roadmap", "R-second", f"{API}routers/me_more.py GET /v1/tools/career-switch; {WEB}explore/career-switch",
      "built", "-", "Explore + Career Intelligence agent", "none", ("content",)),
    F("partner-credentials", "practise", "Partner-issued credentials (public verify shows no holder details)", "R-second",
      f"{API}routers/me_more.py /v1/org-admin/credentials*, /v1/credentials/verify/{{code}}; {WEB}build/credentials", "built", "-",
      "Practise (records only; issuing is hosted, deferred)", "none", ("people",)),
    F("llm-providers", "core", "Companion providers: Anthropic, Gemini, Groq, OpenRouter (LLM_PROVIDER)", "R-second",
      f"{API}services/llm.py", "built", "AURA model router (same providers + local Ollama)", "Reuse AURA's router (no second client)", "none",
      ("provider",), "", "AURA already routes to these providers; Samarthya's client is not copied."),

    # ---------------- blueprint round ----------------
    F("seven-destinations", "core", "Seven destinations (Learn, Explore, Practise, Grow, Live, Connect, My Journey)", "R-blueprint",
      f"{WEB}../lib/destinations.ts; {WEB}grow, journey", "built", "-", "Samarthya environment with seven sections", "partial", (),
      f"{T}test_parity.py", "Samarthya screen with all seven destinations; each shows what works today from this matrix. Connect stays empty until real people join."),
    F("ctc-calc", "live", "CTC to in-hand calculator (tax typed by the user, never estimated)", "R-blueprint",
      f"{API}services/calc.py ctc(); POST /v1/calc/ctc", "built", "-", "Live / Grow", "partial", (), f"{T}test_tools.py"),
    F("offer-compare", "grow", "Two-offer comparison", "R-blueprint", f"{API}services/calc.py offer_compare(); POST /v1/calc/offers", "built", "-",
      "Grow / Live", "partial", (), f"{T}test_tools.py"),
    F("growth-plans", "grow", "Growth plan sections: 30-60-90, KPIs/OKRs, promotion check, six-month review, leadership log", "R-blueprint",
      f"{API}routers/me_build.py master sections (meta.MASTER_SECTIONS); {WEB}build/growth", "built", "-", "Grow", "partial", (), f"{T}test_records.py",
      "All master sections are accepted as entries; the guided growth-plan views are not ported."),
    F("support-directory", "live", "Support directory (anti-ragging, SHe-Box, NALSA, consumer, women helpline)", "R-blueprint",
      "content/imports/wellness_resources.csv", "built", "-", "Live", "partial", ("review",), f"{T}test_catalogue.py",
      "Loaded as drafts; numbers and hours must be re-checked by a person before approval."),
    F("ui-sounds", "core", "Interface sounds (browser tones, off switch)", "R-blueprint", "apps/web/lib/sound.ts; components/SoundSwitch.tsx",
      "built_client", "AURA synthesised sound system (PR #2)", "Use AURA's sound system", "none", ()),

    # ---------------- final round ----------------
    F("resume-gaps", "journey", "Resume gap analysis vs a job description or role (never says qualified/not)", "R-final",
      f"{API}routers/me_build.py GET /v1/me/resumes/{{id}}/gaps; services/resume.py", "built", "-", "My Journey + Resume agent", "partial",
      ("shared_layer",), f"{T}test_fit_resume.py", "Ported unchanged; POST /api/v1/samarthya/resume/gaps (stateless, nothing stored). Saved resumes come with personal records."),
    F("resume-defence-modes", "practise", "Resume defence: 5 levels, study/practice/simulation, 6 qualitative checks, adaptive follow-up", "R-final",
      f"{API}routers/me_build.py /v1/me/defence/*; services/resume.py", "built", "-", "Practise + Interview Coach", "partial", (), f"{T}test_fit_resume.py",
      "Questions, levels, modes and the six shown/not-yet-shown checks ported unchanged; POST /api/v1/samarthya/resume/defence and /defence/check. Saved answers and readiness need personal records."),
    F("learning-plan", "learn", "Learning plan and capability profile (bands, no overall score)", "R-final",
      f"{API}routers/me_more.py GET /v1/me/capability; {WEB}learn/plan", "built", "-", "Learn + Learning Planner", "partial", (), f"{T}test_records.py",
      "Learning plan items on the Learn screen. Capability bands not ported."),
    F("promotion-record", "grow", "Promotion readiness record (8-item checklist; predicts nothing)", "R-final", f"{WEB}build/growth (GrowthSummary)",
      "built", "-", "Grow", "none", ()),
    F("connect-dots", "explore", "Connect the dots (briefs joined by editor-given topics)", "R-final", f"{API}routers/content.py /v1/impact-map; {WEB}world/map",
      "built", "Market track event graph (planned)", "Explore", "none", ("content", "review")),
    F("team-strengths", "connect", "Team strengths map (browser only, nothing saved)", "R-final", f"{WEB}connect/team-strengths", "built_client", "-",
      "Connect", "none", ()),

    # ---------------- closing round ----------------
    F("tools-directory", "practise", "Practical tools directory (official pricing pages only)", "R-closing",
      f"{API}routers/me_more.py GET /v1/practical-tools; content/imports/practical_tools.csv; {WEB}practise/tools", "built", "-", "Practise",
      "partial", ("review",), f"{T}test_catalogue.py", "8 draft entries loaded."),
    F("pay-ranges", "explore", "Pay ranges (k>=10) and pay-report form", "R-closing", f"{API}routers/me_more.py /v1/salary-ranges, /v1/me/salary-reports*; {WEB}explore/pay",
      "built", "-", "Explore (hosted aggregate; deferred)", "none", ("people", "shared_layer"), "",
      "Needs many reporters; a single-user AURA cannot reach k>=10, so ranges stay hidden."),
    F("peer-feedback", "connect", "Peer feedback requests (anonymous, shown at 3+ replies)", "R-closing",
      f"{API}routers/me_more.py /v1/me/feedback-*; {WEB}connect/feedback", "built", "-", "Connect", "none", ("people",)),
    F("company-resume-copy", "journey", "Company-specific resume copy", "R-closing", f"{API}routers/me_build.py POST /v1/me/resumes/{{id}}/company-copy",
      "built", "-", "My Journey", "none", ()),
    F("role-radar", "grow", "Role radar", "R-closing", f"{API}routers/me_more.py GET /v1/me/radar/{{role_slug}}; components/build/Radar.tsx", "built",
      "-", "Grow", "none", ("content",)),
    F("presence-checklists", "live", "Presence checklists", "R-closing", f"{WEB}live/presence", "built_client", "-", "Live", "none", ()),
    F("exam-guide", "explore", "Which exam fits me guide", "R-closing", f"{WEB}explore/exams", "built_client", "-", "Explore", "none",
      ("content",), "", "Routes users to official notifications; does not match eligibility."),
    F("history-explorer", "practise", "History explorer (timeline)", "R-closing", f"{API}routers/content.py /v1/timeline; {WEB}world/timeline", "built",
      "-", "Explore / Practise", "none", ("content", "review")),
    F("thinker-conflict-types", "practise", "Global Thinker Challenge and Team conflict simulator scenario types", "R-closing",
      f"{API}meta.py SCENARIO_PILLARS thinker/conflict; services/scenario.py", "partial", "-", "Practise", "partial", ("content", "review"),
      f"{T}test_workflow.py", "Scenario types and validator exist; authored scenarios do not."),
    F("elocution-programme", "learn", "Speaking programme: six steps plus four unrecorded simulators", "R-closing", f"{WEB}learn/elocution",
      "built_client", "AURA voice", "Learn", "none", ("legal",)),
    F("ai-era-map", "learn", "AI-era capability map (8 general areas)", "R-closing", f"{WEB}learn/ai-era", "built_client", "-", "Learn", "none",
      (), "", "General map only; the named-role map is not built."),
    F("study-abroad-costs", "explore", "Study-abroad cost planner", "R-closing", f"{WEB}explore/study-abroad (uses POST /v1/calc/emi)", "built", "-",
      "Explore + Study-Abroad Research agent", "partial", (), f"{T}test_tools.py", "Its EMI arithmetic is ported; the planner screen is not."),

    # ---------------- other built pieces found in the code ----------------
    F("content-workflow", "core", "Editorial workflow: draft, submit, independent review, publish, audit", "README",
      f"{API}services/curation.py; routers/admin.py; {WEB}admin", "built", "Research evidence auditor (PR #1, different scope)",
      "backend/samarthya/workflow.py + shared.py on the shared Evidence layer", "partial", (), f"{T}test_shared.py",
      "Rules ported (four-eyes, provenance gate, placeholder block, per-kind checks, AI never submits or reviews) and running on the shared Evidence layer with its audit log, via /api/v1/samarthya/content and the Editorial desk screen."),
    F("staleness", "core", "180-day stale flag and stale list", "README", f"{API}services/provenance.py, curation.stale_items; GET /v1/admin/stale",
      "built", "-", "Shared Evidence layer (samarthya = 180 days)", "partial", (), f"{T}test_shared.py",
      "Stale items stay visible with the 'may be out of date' flag, as in Samarthya; GET /api/v1/samarthya/stale. No screen yet."),
    F("ask", "core", "Ask: retrieval-only sourced answers, refusal when unsourced, 50-question eval set", "README",
      f"{API}services/ask.py; routers/public.py POST /v1/ask; tests/eval_ask_set.py", "built", "AURA chat (generative)",
      "AURA Core chat, 'Samarthya sourced' mode", "partial", ("content", "review"), f"{T}test_shared.py",
      "Engine and the full 50-question eval set ported; answers from published shared-layer items only (tested end to end). Nothing is published yet, so it refuses. Wired into AURA chat: messages naming Samarthya get strict sourced answers (never the model); ordinary career questions are answered only when reviewed content covers them."),
    F("unanswered", "core", "Unanswered questions list (text only, no identity)", "README", f"{API}services/ask.py record_unanswered; GET /v1/admin/unanswered",
      "built", "-", "Shared Evidence layer", "partial", (), f"{T}test_shared.py",
      "Recorded in the shared layer's identity-free unanswered list (ev_questions); GET /api/v1/samarthya/unanswered, listed on the Editorial desk."),
    F("fit-engine", "explore", "Four separate fit answers (eligibility, compatibility, readiness, hiring pages)", "README",
      f"{API}services/fit.py; POST /v1/fit, GET /v1/me/fit", "built", "-", "Explore + Career Intelligence agent", "partial",
      ("content", "review"), f"{T}test_fit_resume.py",
      "Ported with Samarthya's tests; POST /api/v1/samarthya/fit reads published shared-layer roles only. Empty until roles are reviewed. Never one score."),
    F("export-delete", "core", "Full data export and account deletion", "README", f"{API}routers/me.py GET /v1/me/export, DELETE /v1/me",
      "built", "Backups (whole database); shared consent export/delete", "Shared consent layer: per-domain export and delete", "partial", (),
      f"{T}test_shared.py", "Samarthya registered with the consent model: export (content, sources, consent history) and typed delete that also revokes grants. Personal records come later."),
    F("anonymous-use", "core", "Anonymous on-device use, optional account", "README", "apps/web/lib/student.tsx (local profile)", "built",
      "AURA is local and account-free", "AURA (already local; no account needed)", "none", (), "",
      "AURA has no accounts, so personal use is anonymous to any server by default."),
    F("draft-catalogue", "core", "Draft content imports (UGC degrees, pathways brief, NCO roles, ISIC sectors, helplines...)", "R-latest",
      "content/imports/*.csv", "built", "-", "backend/samarthya/seed -> shared Evidence layer as drafts", "partial", ("review", "content"),
      f"{T}test_shared.py", "906 draft rows, byte-identical to Samarthya, importable (idempotent) as drafts via POST /api/v1/samarthya/content/import; 565 qualification rows still cite a placeholder source and cannot be submitted."),
    F("a11y-budget", "core", "Accessibility (axe WCAG 2.2 AA) and low-data budget checks, contrast-checked tokens", "README",
      "apps/web/scripts/a11y_check.py, budget_check.py, design/tokens.json", "built", "AURA reduced-effects mode", "Samarthya screens in AURA",
      "none", (), "", "Not re-run on newer Samarthya pages either."),
    F("hero-3d", "core", "Hybrid 3D hero with plain fallback", "README", "apps/web/components/home/StoryScene.tsx", "partial",
      "AURA immersive system (PR #2)", "Seven Samarthya 3D environments", "none", ("specialist",), "", "Placeholder scene; needs a 3D artist."),
    F("email-signin", "core", "Email-code sign-in", "README", f"{API}routers/auth.py, services/otp.py", "built", "Local API token",
      "Not needed in local AURA", "none", (), "", "Only relevant to a future hosted edition."),

    # ---------------- still not built in Samarthya (BUILD_STATUS lists) ----------------
    F("company-resume-sets", "journey", "Company-specific resume sets beyond the copy workflow", "not-built", "-", "not_built", "-", "My Journey"),
    F("debate-arena", "practise", "Debate arena (beyond the 'debate' community board)", "not-built", f"{API}meta.py BOARDS['debate'] only", "partial", "-",
      "Practise", "none", ("content",)),
    F("thinker-content", "practise", "Global Thinker Challenge authored content", "not-built", "-", "not_built", "-", "Practise", "none",
      ("content", "review")),
    F("named-role-ai-map", "learn", "AI-era capability map for named roles", "not-built", "-", "not_built", "-", "Learn", "none",
      ("content", "review")),
    F("jugaad-sourced-data", "practise", "Jugaad Lab sourced practical tools data (beyond 8 drafts)", "not-built", "content/imports/practical_tools.csv (8)",
      "partial", "-", "Practise", "none", ("content", "review")),
    F("retrospectives", "connect", "Retrospectives", "not-built", "-", "not_built", "-", "Connect"),
    F("team-marketplace", "connect", "Build-your-own-team marketplace", "not-built", "-", "not_built", "-", "Connect", "none", ("people",)),
    F("conflict-extended", "practise", "Conflict simulations beyond the existing scenarios", "not-built", "-", "not_built", "-", "Practise", "none",
      ("content", "review")),
    F("outfit-guide", "live", "Grooming outfit guide and occasion checklists", "not-built", "-", "not_built", "-", "Live", "none", ("content", "review")),
    F("recording-coach", "learn", "Recorded elocution simulators / recording coach", "not-built", "-", "not_built", "AURA local STT", "Learn",
      "none", ("legal",)),
    F("salary-intel", "explore", "Salary intelligence", "not-built", "-", "not_built", "-", "Explore", "none", ("provider", "content"),
      "", "Never invent salary figures."),
    F("career-radar", "explore", "Career relevance radar (sourced, sampled data)", "not-built", "-", "not_built", "-", "Explore", "none",
      ("provider", "content")),
    F("govt-exam-matching", "explore", "Government exam matching", "not-built", f"{WEB}explore/exams (guide only)", "partial", "-", "Explore",
      "none", ("content", "review")),
    F("scholarship-finder", "explore", "Scholarship and loan finder", "not-built", "content/imports/opportunities.csv (NSP listing only)",
      "not_built", "Research Intelligence", "Explore + Study-Abroad Research agent", "none", ("provider", "content", "review"),
      "", "Never fabricate scholarships, deadlines or eligibility."),
    F("uni-shortlist", "explore", "Study-abroad university shortlisting", "not-built", "-", "not_built", "Research Intelligence",
      "Explore + Study-Abroad Research agent", "none", ("provider", "content", "review")),
    F("immersive-scenes", "core", "Interactive 3D ecosystem and journey scenes", "not-built", "plain fallback only", "not_built",
      "AURA immersive system (PR #2)", "Seven Samarthya environments", "none", ("specialist",)),
    F("real-people", "connect", "Real mentors, institutions, reviewers; legal review; deployment", "not-built", "-", "human_only", "-",
      "People, not code", "none", ("people", "review", "legal")),
    F("noto-pdf", "journey", "Indic-script PDF export (bundled Noto font)", "not-built", f"{API}services/resume.py PDF", "partial", "-",
      "My Journey", "none", ()),
    F("redis-limits", "core", "Shared rate limiter / companion counter (Redis)", "not-built", f"{API}deps.py", "partial", "-",
      "Not needed in single-process local AURA", "none", ()),
]

MANDATE_AGENTS = ["Education Research Agent", "Career Intelligence Agent", "Resume Agent", "Interview Coach", "Learning Planner",
                  "Opportunity Research Agent", "Company Intelligence Agent", "Global Affairs Research Agent",
                  "Study-Abroad Research Agent", "Personal Growth Agent", "Wellness Resource Agent",
                  "Mentorship and Community Agent", "Venture Development Agent"]


def validate() -> list[str]:
    errs, seen = [], set()
    for f in FEATURES:
        if f.id in seen:
            errs.append(f"duplicate id {f.id}")
        seen.add(f.id)
        if f.destination not in DESTINATIONS:
            errs.append(f"{f.id}: bad destination")
        if f.samarthya_status not in SAM_STATUS:
            errs.append(f"{f.id}: bad samarthya_status")
        if f.integration not in INTEGRATION:
            errs.append(f"{f.id}: bad integration")
        if set(f.needs) - NEEDS:
            errs.append(f"{f.id}: bad needs")
        if f.integration != "none" and not f.test:
            errs.append(f"{f.id}: marked {f.integration} without a test")
        if f.integration == "integrated" or f.release_ready or f.verified_windows:
            errs.append(f"{f.id}: nothing may be marked integrated, Windows-verified or release-ready in this increment")
    return errs


def summary() -> dict:
    from collections import Counter

    return {
        "features": len(FEATURES),
        "pillars": sum(1 for f in FEATURES if f.origin.startswith("P")),
        "by_integration": dict(Counter(f.integration for f in FEATURES)),
        "by_samarthya_status": dict(Counter(f.samarthya_status for f in FEATURES)),
        "by_destination": dict(Counter(f.destination for f in FEATURES)),
        "verified_windows": 0, "release_ready": 0,
    }
