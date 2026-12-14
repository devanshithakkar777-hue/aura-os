# Samarthya feature-parity matrix

Generated from `backend/samarthya/parity.py` by `python scripts/samarthya_parity.py`. Do not edit by hand;
`tests/samarthya/test_parity.py` fails if this file and the data disagree. The same data is served at
`GET /api/v1/samarthya/capabilities`.

Source of truth: Samarthya `BUILD_STATUS.md` and code at commit `0fb06f0` (27 November 2026), read file by file.
Every feature BUILD_STATUS names has a row: the 22 original pillars, blueprint pillars 23 to 27, every later
round, both "still not built" lists, plus built pieces found only in the code or README.

## Summary

- Features tracked: **103** (27 blueprint pillars plus 76 further rows).
- In Samarthya: Built 72, Built (browser only) 9, Needs people 1, Not built 13, Partly built 8.
- In AURA: Not yet 71, Partial 32. **Nothing is marked integrated**: "Partial" means the domain logic is ported into `backend/samarthya` and pinned by
  tests (the editorial workflow, Ask, export and delete also run on AURA's shared Evidence and consent layers through
  `/api/v1/samarthya`), but there is no AURA screen and no agent use yet.
- Verified on Windows: 0. Release ready: 0.
- Content: every one of the 906 imported content rows is an unreviewed draft. Samarthya has never published anything.

## Legend

| Column | Meaning |
|---|---|
| In Samarthya | Built = works end to end (its content may be empty or draft). Browser only = no API, nothing stored. Partly built / Not built as BUILD_STATUS and the code show. |
| In AURA today | What AURA already has that overlaps. `-` = nothing. |
| Integration | Not yet / Partial (logic ported + tested) / Integrated (UI + storage + tests; none yet). |
| Content, Review, Provider | Needs sourced content authored / second-person or professional review / an external data source or service. |
| Other needs | people (real mentors, employers, institutions), legal, specialist (3D artist etc.), shared layer (AURA Evidence or consent layer). |
| CI test | AURA test file covering the ported logic. |
| Win / Release | Verified on Windows / release ready. All `-` until the laptop checks run. |

## Learn

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p01-library` | Academic Intelligence and E-Library (link-only, licence basis per item) | Pillar 1 | `apps/api/app/routers/content.py GET /v1/library, /v1/library/{slug}; apps/web/app/library` | Built | - | backend/samarthya (library kind) + Learn environment | **Partial** | yes | yes | - | legal, shared layer | `test_workflow.py` | - | - | Library publish check (https link, licence status + note) ported. 9 draft items in seed. No copies hosted. |
| `p02-academy` | Foundational Intelligence Academy (lessons, per-learner progress) | Pillar 2 | `apps/api/app/routers/content.py /v1/lessons; me_learn.py /v1/me/progress; apps/web/app/academy` | Built | learning agent profile only | Learn | **Partial** | yes | yes | - | shared layer | `test_workflow.py` | - | - | Lesson publish check ported; 2 draft lessons. |
| `p06-skills` | Skills and Learning Resources | Pillar 6 | `apps/api/app/routers/public.py /v1/skills/{slug}; content.py /v1/skills; apps/web/app/skills` | Built | profile.skills (free text) | Learn | Not yet | yes | yes | - | - | - | - | - | - |
| `p11-ai-era` | AI-Era Employability (lesson pillar) | Pillar 11 | `apps/web/app/academy?pillar=ai-era` | Built | - | Learn | Not yet | yes | yes | - | - | - | - | - | - |
| `p14-social` | Social and Leadership (lesson pillar) | Pillar 14 | `apps/web/app/academy?pillar=social` | Built | - | Learn | Not yet | yes | yes | - | - | - | - | - | - |
| `p19-learning-engine` | Personalised Learning Engine (recommendations, planner, decks) | Pillar 19 | `apps/api/app/routers/me_learn.py /v1/me/recommendations, /v1/me/study*, /v1/me/decks*; services/srs.py; apps/web/app/for-you, study` | Built | learning agent profile; tasks | Learn + Learning Planner | Not yet | - | - | - | shared layer | - | - | - | - |
| `p25-elocution` | Communication, Elocution and Confidence Academy | Pillar 25 | `apps/web/app/learn/speaking, learn/elocution` | Built (browser only) | AURA voice pipeline (faster-whisper, Piper) | Learn + Practise, using AURA's local voice | Not yet | - | - | - | legal, specialist | - | - | - | Simulators are unrecorded; a recording coach needs legal review. |
| `citation-helper` | Citation helper | Latest round | `apps/web/app/learn/cite (components/learn/Cite.tsx)` | Built (browser only) | Research Intelligence citation verification (PR #1) | Learn, backed by Research Intelligence | Not yet | - | - | - | - | - | - | - | - |
| `speaking` | Speaking practice (browser speech recognition, disclosed) | Latest round | `apps/web/app/learn/speaking` | Built (browser only) | AURA local STT | Learn, on AURA's local voice | Not yet | - | - | - | - | - | - | - | - |
| `library-search` | Library multi-word search | Latest round | `apps/api/app/routers/content.py /v1/library` | Built | - | Learn | Not yet | - | - | - | - | - | - | - | - |
| `library-notes` | Library notes and highlights (own words; no book text stored) | Second round | `apps/api/app/routers/me_more.py /v1/me/library-notes/*; apps/web/app/learn/notes` | Built | Memory / Knowledge | Learn | Not yet | - | - | - | shared layer | - | - | - | - |
| `concept-maps` | Concept maps | Second round | `apps/api/app/routers/me_more.py /v1/me/concept-maps*; apps/web/app/learn/concept-maps` | Built | - | Learn | Not yet | - | - | - | - | - | - | - | - |
| `study-assistant` | Study assistant (sourced pages + own notes; AI when a key is set) | Second round | `apps/api/app/routers/me_more.py POST /v1/me/study-assistant; services/ask.py top_passages; apps/web/app/learn/study-assistant` | Built | AURA chat + model routing | Learn + Study assistance in AURA Core | Not yet | - | - | yes | shared layer | - | - | - | - |
| `learning-plan` | Learning plan and capability profile (bands, no overall score) | Final round | `apps/api/app/routers/me_more.py GET /v1/me/capability; apps/web/app/learn/plan` | Built | - | Learn + Learning Planner | **Partial** | - | - | - | - | `test_records.py` | - | - | Learning plan items on the Learn screen. Capability bands not ported. |
| `elocution-programme` | Speaking programme: six steps plus four unrecorded simulators | Closing round | `apps/web/app/learn/elocution` | Built (browser only) | AURA voice | Learn | Not yet | - | - | - | legal | - | - | - | - |
| `ai-era-map` | AI-era capability map (8 general areas) | Closing round | `apps/web/app/learn/ai-era` | Built (browser only) | - | Learn | Not yet | - | - | - | - | - | - | - | General map only; the named-role map is not built. |
| `named-role-ai-map` | AI-era capability map for named roles | Still not built | - | Not built | - | Learn | Not yet | yes | yes | - | - | - | - | - | - |
| `recording-coach` | Recorded elocution simulators / recording coach | Still not built | - | Not built | AURA local STT | Learn | Not yet | - | - | - | legal | - | - | - | - |

## Explore

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p04-careers` | Career Intelligence (sectors, roles, pathways) | Pillar 4 | `apps/api/app/routers/public.py /v1/sectors, /v1/roles, /v1/pathways; services/fit.py; apps/web/app/explore, roles, pathways` | Built | career agent profile (keywords only) | Explore + Career Intelligence agent | **Partial** | yes | yes | - | shared layer | `test_catalogue.py` | - | - | 22 sectors and 127 NCO role groups loaded as drafts. Fit engine not ported yet. |
| `p05-companies` | Company Intelligence (company pages with sources) | Pillar 5 | `apps/api/app/routers/public.py /v1/companies; apps/web/app/companies` | Built | - | Explore + Company Intelligence agent | Not yet | yes | yes | - | - | - | - | - | - |
| `p10-global` | Global Intelligence (briefs, country guides, map) | Pillar 10 | `apps/api/app/routers/content.py /v1/briefs, /v1/countries, /v1/impact-map; apps/web/app/world` | Built | Market & World Intelligence track (news, events) | Explore, sharing the Market track's evidence layer | Not yet | yes | yes | - | shared layer | - | - | - | - |
| `p15-opportunities` | Opportunities Marketplace (listings, match, tracker, reminders, .ics) | Pillar 15 | `apps/api/app/routers/content.py /v1/opportunities; me_life.py /v1/me/applications*, /v1/me/opportunities/matches; apps/web/app/opportunities, applications` | Built | opportunity agent profile; calendar .ics connector; Research Intelligence | Explore + Opportunity Research agent | **Partial** | yes | yes | - | - | `test_records.py` | - | - | Opportunity publish check (official https link, deadline or rolling) ported; 5 drafts with no deadlines on purpose. Application tracker with official-link check and .ics deadline reminders ported; listings and matching wait for reviewed content. |
| `interest-explorer` | Interest explorer | Latest round | `apps/api/app/services/interests.py; routers/tools.py /v1/tools/interests; apps/web/app/explore/discover` | Built | - | Explore | Not yet | - | - | - | - | - | - | - | - |
| `daily-briefing` | Daily briefing / weekly briefing | Latest round | `apps/api/app/routers/public.py /v1/briefing; apps/web/app/world/daily, briefing` | Built | Market track daily brief (planned) | Explore + AURA daily brief | Not yet | yes | yes | - | shared layer | - | - | - | - |
| `prep-packs` | Company preparation packs (lessons/questions tagged prep-<company>) | Second round | `apps/api/app/routers/me_more.py GET /v1/companies/{slug}/prep; apps/web/app/companies/[slug]/prep` | Built | - | Explore + Company Intelligence agent | Not yet | yes | yes | - | - | - | - | - | Empty until editors write them. |
| `career-switch` | Career-switch roadmap | Second round | `apps/api/app/routers/me_more.py GET /v1/tools/career-switch; apps/web/app/explore/career-switch` | Built | - | Explore + Career Intelligence agent | Not yet | yes | - | - | - | - | - | - | - |
| `connect-dots` | Connect the dots (briefs joined by editor-given topics) | Final round | `apps/api/app/routers/content.py /v1/impact-map; apps/web/app/world/map` | Built | Market track event graph (planned) | Explore | Not yet | yes | yes | - | - | - | - | - | - |
| `pay-ranges` | Pay ranges (k>=10) and pay-report form | Closing round | `apps/api/app/routers/me_more.py /v1/salary-ranges, /v1/me/salary-reports*; apps/web/app/explore/pay` | Built | - | Explore (hosted aggregate; deferred) | Not yet | - | - | - | people, shared layer | - | - | - | Needs many reporters; a single-user AURA cannot reach k>=10, so ranges stay hidden. |
| `exam-guide` | Which exam fits me guide | Closing round | `apps/web/app/explore/exams` | Built (browser only) | - | Explore | Not yet | yes | - | - | - | - | - | - | Routes users to official notifications; does not match eligibility. |
| `study-abroad-costs` | Study-abroad cost planner | Closing round | `apps/web/app/explore/study-abroad (uses POST /v1/calc/emi)` | Built | - | Explore + Study-Abroad Research agent | **Partial** | - | - | - | - | `test_tools.py` | - | - | Its EMI arithmetic is ported; the planner screen is not. |
| `fit-engine` | Four separate fit answers (eligibility, compatibility, readiness, hiring pages) | README / code | `apps/api/app/services/fit.py; POST /v1/fit, GET /v1/me/fit` | Built | - | Explore + Career Intelligence agent | **Partial** | yes | yes | - | - | `test_fit_resume.py` | - | - | Ported with Samarthya's tests; POST /api/v1/samarthya/fit reads published shared-layer roles only. Empty until roles are reviewed. Never one score. |
| `salary-intel` | Salary intelligence | Still not built | - | Not built | - | Explore | Not yet | yes | - | yes | - | - | - | - | Never invent salary figures. |
| `career-radar` | Career relevance radar (sourced, sampled data) | Still not built | - | Not built | - | Explore | Not yet | yes | - | yes | - | - | - | - | - |
| `govt-exam-matching` | Government exam matching | Still not built | `apps/web/app/explore/exams (guide only)` | Partly built | - | Explore | Not yet | yes | yes | - | - | - | - | - | - |
| `scholarship-finder` | Scholarship and loan finder | Still not built | `content/imports/opportunities.csv (NSP listing only)` | Not built | Research Intelligence | Explore + Study-Abroad Research agent | Not yet | yes | yes | yes | - | - | - | - | Never fabricate scholarships, deadlines or eligibility. |
| `uni-shortlist` | Study-abroad university shortlisting | Still not built | - | Not built | Research Intelligence | Explore + Study-Abroad Research agent | Not yet | yes | yes | yes | - | - | - | - | - |

## Practise

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p03-jugaad` | Practical Intelligence / Jugaad Lab (drills, open practice) | Pillar 3 | `apps/api/app/routers/me_learn.py /v1/me/practice/*; apps/web/app/practise, practise/open, practise/drill` | Built | - | Practise | Not yet | yes | yes | - | - | - | - | - | - |
| `p09-cases` | Cases and Situational Readiness (cases, scenarios) | Pillar 9 | `apps/api/app/routers/content.py /v1/scenarios; me_learn.py /v1/me/scenarios/*; services/scenario.py; apps/web/app/practise/cases` | Built | Simulation Lab (different purpose) | Practise | **Partial** | yes | yes | - | - | `test_workflow.py` | - | - | Scenario validator ported (publish check). |
| `p20-gamification` | Gamification (private streaks, internal badges, no leaderboards) | Pillar 20 | `apps/api/app/services/badges.py; apps/web/app/progress` | Built | - | My Journey (private progress only) | Not yet | - | - | - | - | - | - | - | Mandate forbids manipulative streaks; AURA will keep progress private and opt-in, no leaderboards. |
| `p21-assessments` | Assessment and Certification (internal badges, not accredited) | Pillar 21 | `apps/api/app/routers/content.py /v1/assessments; me_learn.py /v1/me/assessments/*, /v1/me/transcript.pdf; apps/web/app/practise/assessments` | Built | - | Practise | **Partial** | yes | yes | - | - | `test_workflow.py` | - | - | Credential-type check ported. |
| `mock-interview` | Mock interviewer (typed or dictated; rule-based or AI feedback) | Second round | `apps/api/app/routers/me_more.py /v1/me/mock-interview*; apps/web/app/practise/mock-interview` | Built | AURA voice | Practise + Interview Coach | Not yet | - | - | yes | - | - | - | - | Video is not recorded. |
| `partner-credentials` | Partner-issued credentials (public verify shows no holder details) | Second round | `apps/api/app/routers/me_more.py /v1/org-admin/credentials*, /v1/credentials/verify/{code}; apps/web/app/build/credentials` | Built | - | Practise (records only; issuing is hosted, deferred) | Not yet | - | - | - | people | - | - | - | - |
| `resume-defence-modes` | Resume defence: 5 levels, study/practice/simulation, 6 qualitative checks, adaptive follow-up | Final round | `apps/api/app/routers/me_build.py /v1/me/defence/*; services/resume.py` | Built | - | Practise + Interview Coach | **Partial** | - | - | - | - | `test_fit_resume.py` | - | - | Questions, levels, modes and the six shown/not-yet-shown checks ported unchanged; POST /api/v1/samarthya/resume/defence and /defence/check. Saved answers and readiness need personal records. |
| `tools-directory` | Practical tools directory (official pricing pages only) | Closing round | `apps/api/app/routers/me_more.py GET /v1/practical-tools; content/imports/practical_tools.csv; apps/web/app/practise/tools` | Built | - | Practise | **Partial** | - | yes | - | - | `test_catalogue.py` | - | - | 8 draft entries loaded. |
| `history-explorer` | History explorer (timeline) | Closing round | `apps/api/app/routers/content.py /v1/timeline; apps/web/app/world/timeline` | Built | - | Explore / Practise | Not yet | yes | yes | - | - | - | - | - | - |
| `thinker-conflict-types` | Global Thinker Challenge and Team conflict simulator scenario types | Closing round | `apps/api/app/meta.py SCENARIO_PILLARS thinker/conflict; services/scenario.py` | Partly built | - | Practise | **Partial** | yes | yes | - | - | `test_workflow.py` | - | - | Scenario types and validator exist; authored scenarios do not. |
| `debate-arena` | Debate arena (beyond the 'debate' community board) | Still not built | `apps/api/app/meta.py BOARDS['debate'] only` | Partly built | - | Practise | Not yet | yes | - | - | - | - | - | - | - |
| `thinker-content` | Global Thinker Challenge authored content | Still not built | - | Not built | - | Practise | Not yet | yes | yes | - | - | - | - | - | - |
| `jugaad-sourced-data` | Jugaad Lab sourced practical tools data (beyond 8 drafts) | Still not built | `content/imports/practical_tools.csv (8)` | Partly built | - | Practise | Not yet | yes | yes | - | - | - | - | - | - |
| `conflict-extended` | Conflict simulations beyond the existing scenarios | Still not built | - | Not built | - | Practise | Not yet | yes | yes | - | - | - | - | - | - |

## Grow

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p26-growth` | Career Growth and Workplace Excellence | Pillar 26 | `apps/api/app/routers/me_more.py /v1/me/growth-summary; apps/web/app/build/growth, grow` | Built | - | Grow + Personal Growth agent | **Partial** | - | - | - | - | `test_records.py` | - | - | Private growth log on the Grow screen. Growth summary not ported. |
| `p27-venture` | Entrepreneurship, Venture and Independent Work | Pillar 27 | `apps/api/app/routers/me_more.py /v1/me/ventures*; apps/web/app/build/venture` | Built | founder agent profile; Workspaces | Grow + Venture Development agent | **Partial** | - | - | - | - | `test_records.py` | - | - | Venture tracker records only; lessons need content. |
| `growth-log` | Private growth log | Latest round | `apps/api/app/routers/me_build.py /v1/me/master (growth sections); apps/web/app/build/growth` | Built | - | Grow | Not yet | - | - | - | shared layer | - | - | - | - |
| `venture-tracker` | Entrepreneur venture tracker | Second round | `apps/api/app/routers/me_more.py /v1/me/ventures*; apps/web/app/build/venture` | Built | founder agent; Workspaces | Grow + Venture Development agent | **Partial** | - | - | - | - | `test_records.py` | - | - | Saved under samarthya.ventures, Grow screen. |
| `offer-compare` | Two-offer comparison | Blueprint round | `apps/api/app/services/calc.py offer_compare(); POST /v1/calc/offers` | Built | - | Grow / Live | **Partial** | - | - | - | - | `test_tools.py` | - | - | - |
| `growth-plans` | Growth plan sections: 30-60-90, KPIs/OKRs, promotion check, six-month review, leadership log | Blueprint round | `apps/api/app/routers/me_build.py master sections (meta.MASTER_SECTIONS); apps/web/app/build/growth` | Built | - | Grow | **Partial** | - | - | - | - | `test_records.py` | - | - | All master sections are accepted as entries; the guided growth-plan views are not ported. |
| `promotion-record` | Promotion readiness record (8-item checklist; predicts nothing) | Final round | `apps/web/app/build/growth (GrowthSummary)` | Built | - | Grow | Not yet | - | - | - | - | - | - | - | - |
| `role-radar` | Role radar | Closing round | `apps/api/app/routers/me_more.py GET /v1/me/radar/{role_slug}; components/build/Radar.tsx` | Built | - | Grow | Not yet | yes | - | - | - | - | - | - | - |

## Live

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p12-life` | Life Skills (calculators) | Pillar 12 | `apps/api/app/services/calc.py, routers/content.py POST /v1/calc/{name}; apps/web/app/live` | Built | - | Live (backend/samarthya/calc.py) | **Partial** | - | - | - | - | `test_tools.py` | - | - | Calculators ported unchanged at /api/v1/samarthya/calc/{name}; six of seven on the Live screen (offer comparison is API only). |
| `p13-wellness` | Wellness (crisis box, resources, encrypted journal, no diagnosis) | Pillar 13 | `apps/api/app/routers/content.py /v1/crisis, /v1/wellness/resources; me_life.py /v1/me/journal*; services/crypto.py; apps/web/app/live/wellness` | Built | - | Live + Wellness Resource agent (no diagnosis) | **Partial** | - | yes | - | legal, shared layer | `test_workflow.py` | - | - | Wellness publish check ported; 11 draft resources (helplines need human re-check). Journal ported: AES-GCM encrypted, key in Credential Manager, sensitive scope (wildcards never cover it), refuses to write without a keychain. Crisis box needs reviewed helplines. |
| `p24-grooming` | Personal Grooming and Professional Presence | Pillar 24 | `apps/web/app/academy?pillar=grooming, live/presence (components/live/Presence.tsx)` | Partly built | - | Live / Grow | Not yet | yes | yes | - | - | - | - | - | Presence checklists built (browser only). Outfit guide not built. |
| `scam-check` | Scam checker (rule-based, never says an offer is genuine) | Latest round | `apps/api/app/services/scam.py; routers/tools.py POST /v1/tools/scam-check; apps/web/app/live/scam-check` | Built | - | Live (backend/samarthya/scam.py) | **Partial** | - | - | - | - | `test_tools.py` | - | - | Ported unchanged; nothing pasted is stored. On the Live screen. |
| `ctc-calc` | CTC to in-hand calculator (tax typed by the user, never estimated) | Blueprint round | `apps/api/app/services/calc.py ctc(); POST /v1/calc/ctc` | Built | - | Live / Grow | **Partial** | - | - | - | - | `test_tools.py` | - | - | - |
| `support-directory` | Support directory (anti-ragging, SHe-Box, NALSA, consumer, women helpline) | Blueprint round | `content/imports/wellness_resources.csv` | Built | - | Live | **Partial** | - | yes | - | - | `test_catalogue.py` | - | - | Loaded as drafts; numbers and hours must be re-checked by a person before approval. |
| `presence-checklists` | Presence checklists | Closing round | `apps/web/app/live/presence` | Built (browser only) | - | Live | Not yet | - | - | - | - | - | - | - | - |
| `outfit-guide` | Grooming outfit guide and occasion checklists | Still not built | - | Not built | - | Live | Not yet | yes | yes | - | - | - | - | - | - |

## Connect

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p16-community` | Community and Mentorship (moderated boards, reports, mentor requests) | Pillar 16 | `apps/api/app/routers/connect.py /v1/community/*, /v1/mentors/*, /v1/moderation/*; apps/web/app/connect` | Built | - | Connect (needs a server; AURA is local-first) | Not yet | - | yes | - | people, legal | - | - | - | Multi-user by nature; needs a hosted service, which is deferred with AURA's commercial work. |
| `p22-institution` | Institution Ecosystem (join code, consent, aggregates k>=10) | Pillar 22 | `apps/api/app/routers/institution.py; apps/web/app/institution` | Built | - | Connect (hosted, deferred) | Not yet | - | - | - | people, legal, shared layer | - | - | - | - |
| `p23-teamwork` | Teamwork, Collaboration and Leadership Academy | Pillar 23 | `apps/web/app/academy?pillar=teamwork` | Built | - | Connect / Learn | Not yet | yes | yes | - | - | - | - | - | - |
| `events` | Events page | Latest round | `apps/web/app/connect/events` | Built | - | Connect | Not yet | yes | - | - | people | - | - | - | - |
| `inst-aggregates` | Extra institution aggregates (k>=10 kept) | Latest round | `apps/api/app/routers/institution.py /v1/institution/{slug}/overview` | Built | - | Connect (hosted, deferred) | Not yet | - | - | - | people, shared layer | - | - | - | - |
| `group-sessions` | Group mentoring sessions (mentor adds own link) | Second round | `apps/api/app/routers/me_more.py /v1/mentor-sessions*; apps/web/app/connect/sessions` | Built | - | Connect (hosted, deferred) | Not yet | - | - | - | people | - | - | - | - |
| `mentor-dashboard` | Mentor dashboard | Second round | `apps/api/app/routers/me_more.py /v1/professional/dashboard; apps/web/app/connect/mentor-dashboard` | Built | - | Connect (hosted, deferred) | Not yet | - | - | - | people | - | - | - | - |
| `employer-dashboard` | Employer dashboard (drafts only; counts hidden under 10) | Second round | `apps/api/app/routers/me_more.py /v1/employer/*, /v1/org-admin/employers; apps/web/app/connect/employer` | Built | - | Connect (hosted, deferred) | Not yet | - | - | - | people | - | - | - | No admin screen for creating employers (API only). |
| `team-strengths` | Team strengths map (browser only, nothing saved) | Final round | `apps/web/app/connect/team-strengths` | Built (browser only) | - | Connect | Not yet | - | - | - | - | - | - | - | - |
| `peer-feedback` | Peer feedback requests (anonymous, shown at 3+ replies) | Closing round | `apps/api/app/routers/me_more.py /v1/me/feedback-*; apps/web/app/connect/feedback` | Built | - | Connect | Not yet | - | - | - | people | - | - | - | - |
| `retrospectives` | Retrospectives | Still not built | - | Not built | - | Connect | Not yet | - | - | - | - | - | - | - | - |
| `team-marketplace` | Build-your-own-team marketplace | Still not built | - | Not built | - | Connect | Not yet | - | - | - | people | - | - | - | - |
| `real-people` | Real mentors, institutions, reviewers; legal review; deployment | Still not built | - | Needs people | - | People, not code | Not yet | - | yes | - | people, legal | - | - | - | - |

## My Journey

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p07-resume` | Resume and Personal Branding (versions, check, DOCX/PDF export, opt-in portfolio) | Pillar 7 | `apps/api/app/routers/me_build.py /v1/me/resumes*, /v1/me/portfolio, /v1/me/branding; services/resume.py; apps/web/app/build/resumes, build/portfolio` | Built | - | My Journey + Resume agent | **Partial** | - | - | - | - | `test_records.py` | - | - | Resume versions and master entries saved under samarthya.resume with a My Journey screen and gap check. DOCX/PDF export and portfolio not ported; PDF export cannot render Indic scripts without a Noto font. |
| `p08-defence` | Resume Defence / Interview (question bank, answers, readiness) | Pillar 8 | `apps/api/app/routers/me_build.py /v1/me/resumes/{id}/defence, /v1/me/defence/*; apps/web/app/build/defence` | Built | - | Practise + Interview Coach | Not yet | yes | - | - | - | - | - | - | - |
| `p17-profile` | Unified Student Profile (master profile feeding resumes and portfolio) | Pillar 17 | `apps/api/app/routers/me.py /v1/me/profile; me_build.py /v1/me/master*; apps/web/app/build, journey` | Built | backend/profile.py (Personal Intelligence Profile) | Shared AURA profile + Samarthya scopes | **Partial** | - | - | - | - | `test_records.py` | - | - | Anonymous profile (name optional) and master entries under samarthya.profile / samarthya.resume, used by My fit and the gap check. Portfolio not ported. |
| `p18-companion` | AI Companion (rule-based default; optional LLM behind guardrails) | Pillar 18 | `apps/api/app/routers/me_learn.py /v1/me/companion*; services/llm.py, services/safety.py; apps/web/app/companion` | Built | AURA chat, model router, persona | AURA Core chat with a Samarthya 'sourced' mode | Not yet | - | yes | yes | - | - | - | - | Never tested with a real model in Samarthya. |
| `parent-link` | Opt-in read-only parent link (revocable, no-store) | Latest round | `apps/api/app/routers/me_family.py; apps/web/app/parent/[token]` | Built | - | Not planned for personal AURA (single adult user) | Not yet | - | - | - | - | - | - | - | Kept documented; revisit for the commercial edition. |
| `resume-gaps` | Resume gap analysis vs a job description or role (never says qualified/not) | Final round | `apps/api/app/routers/me_build.py GET /v1/me/resumes/{id}/gaps; services/resume.py` | Built | - | My Journey + Resume agent | **Partial** | - | - | - | shared layer | `test_fit_resume.py` | - | - | Ported unchanged; POST /api/v1/samarthya/resume/gaps (stateless, nothing stored). Saved resumes come with personal records. |
| `company-resume-copy` | Company-specific resume copy | Closing round | `apps/api/app/routers/me_build.py POST /v1/me/resumes/{id}/company-copy` | Built | - | My Journey | Not yet | - | - | - | - | - | - | - | - |
| `company-resume-sets` | Company-specific resume sets beyond the copy workflow | Still not built | - | Not built | - | My Journey | Not yet | - | - | - | - | - | - | - | - |
| `noto-pdf` | Indic-script PDF export (bundled Noto font) | Still not built | `apps/api/app/services/resume.py PDF` | Partly built | - | My Journey | Not yet | - | - | - | - | - | - | - | - |

## Samarthya core (cross-cutting)

| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `llm-providers` | Companion providers: Anthropic, Gemini, Groq, OpenRouter (LLM_PROVIDER) | Second round | `apps/api/app/services/llm.py` | Built | AURA model router (same providers + local Ollama) | Reuse AURA's router (no second client) | Not yet | - | - | yes | - | - | - | - | AURA already routes to these providers; Samarthya's client is not copied. |
| `seven-destinations` | Seven destinations (Learn, Explore, Practise, Grow, Live, Connect, My Journey) | Blueprint round | `apps/web/app/../lib/destinations.ts; apps/web/app/grow, journey` | Built | - | Samarthya environment with seven sections | **Partial** | - | - | - | - | `test_parity.py` | - | - | Samarthya screen with all seven destinations; each shows what works today from this matrix. Connect stays empty until real people join. |
| `ui-sounds` | Interface sounds (browser tones, off switch) | Blueprint round | `apps/web/lib/sound.ts; components/SoundSwitch.tsx` | Built (browser only) | AURA synthesised sound system (PR #2) | Use AURA's sound system | Not yet | - | - | - | - | - | - | - | - |
| `content-workflow` | Editorial workflow: draft, submit, independent review, publish, audit | README / code | `apps/api/app/services/curation.py; routers/admin.py; apps/web/app/admin` | Built | Research evidence auditor (PR #1, different scope) | backend/samarthya/workflow.py + shared.py on the shared Evidence layer | **Partial** | - | - | - | - | `test_shared.py` | - | - | Rules ported (four-eyes, provenance gate, placeholder block, per-kind checks, AI never submits or reviews) and running on the shared Evidence layer with its audit log, via /api/v1/samarthya/content and the Editorial desk screen. |
| `staleness` | 180-day stale flag and stale list | README / code | `apps/api/app/services/provenance.py, curation.stale_items; GET /v1/admin/stale` | Built | - | Shared Evidence layer (samarthya = 180 days) | **Partial** | - | - | - | - | `test_shared.py` | - | - | Stale items stay visible with the 'may be out of date' flag, as in Samarthya; GET /api/v1/samarthya/stale. No screen yet. |
| `ask` | Ask: retrieval-only sourced answers, refusal when unsourced, 50-question eval set | README / code | `apps/api/app/services/ask.py; routers/public.py POST /v1/ask; tests/eval_ask_set.py` | Built | AURA chat (generative) | AURA Core chat, 'Samarthya sourced' mode | **Partial** | yes | yes | - | - | `test_shared.py` | - | - | Engine and the full 50-question eval set ported; answers from published shared-layer items only (tested end to end). Nothing is published yet, so it refuses. Wired into AURA chat: messages naming Samarthya get strict sourced answers (never the model); ordinary career questions are answered only when reviewed content covers them. |
| `unanswered` | Unanswered questions list (text only, no identity) | README / code | `apps/api/app/services/ask.py record_unanswered; GET /v1/admin/unanswered` | Built | - | Shared Evidence layer | **Partial** | - | - | - | - | `test_shared.py` | - | - | Recorded in the shared layer's identity-free unanswered list (ev_questions); GET /api/v1/samarthya/unanswered, listed on the Editorial desk. |
| `export-delete` | Full data export and account deletion | README / code | `apps/api/app/routers/me.py GET /v1/me/export, DELETE /v1/me` | Built | Backups (whole database); shared consent export/delete | Shared consent layer: per-domain export and delete | **Partial** | - | - | - | - | `test_shared.py` | - | - | Samarthya registered with the consent model: export (content, sources, consent history) and typed delete that also revokes grants. Personal records come later. |
| `anonymous-use` | Anonymous on-device use, optional account | README / code | `apps/web/lib/student.tsx (local profile)` | Built | AURA is local and account-free | AURA (already local; no account needed) | Not yet | - | - | - | - | - | - | - | AURA has no accounts, so personal use is anonymous to any server by default. |
| `draft-catalogue` | Draft content imports (UGC degrees, pathways brief, NCO roles, ISIC sectors, helplines...) | Latest round | `content/imports/*.csv` | Built | - | backend/samarthya/seed -> shared Evidence layer as drafts | **Partial** | yes | yes | - | - | `test_shared.py` | - | - | 906 draft rows, byte-identical to Samarthya, importable (idempotent) as drafts via POST /api/v1/samarthya/content/import; 565 qualification rows still cite a placeholder source and cannot be submitted. |
| `a11y-budget` | Accessibility (axe WCAG 2.2 AA) and low-data budget checks, contrast-checked tokens | README / code | `apps/web/scripts/a11y_check.py, budget_check.py, design/tokens.json` | Built | AURA reduced-effects mode | Samarthya screens in AURA | Not yet | - | - | - | - | - | - | - | Not re-run on newer Samarthya pages either. |
| `hero-3d` | Hybrid 3D hero with plain fallback | README / code | `apps/web/components/home/StoryScene.tsx` | Partly built | AURA immersive system (PR #2) | Seven Samarthya 3D environments | Not yet | - | - | - | specialist | - | - | - | Placeholder scene; needs a 3D artist. |
| `email-signin` | Email-code sign-in | README / code | `apps/api/app/routers/auth.py, services/otp.py` | Built | Local API token | Not needed in local AURA | Not yet | - | - | - | - | - | - | - | Only relevant to a future hosted edition. |
| `immersive-scenes` | Interactive 3D ecosystem and journey scenes | Still not built | `plain fallback only` | Not built | AURA immersive system (PR #2) | Seven Samarthya environments | Not yet | - | - | - | specialist | - | - | - | - |
| `redis-limits` | Shared rate limiter / companion counter (Redis) | Still not built | `apps/api/app/deps.py` | Partly built | - | Not needed in single-process local AURA | Not yet | - | - | - | - | - | - | - | - |

## Mandate agents and where they come from

AURA extends its existing agent profiles (career, learning, opportunity, research, founder, personal) with these
capabilities rather than adding disconnected systems. None is wired yet.

- Education Research Agent
- Career Intelligence Agent
- Resume Agent
- Interview Coach
- Learning Planner
- Opportunity Research Agent
- Company Intelligence Agent
- Global Affairs Research Agent
- Study-Abroad Research Agent
- Personal Growth Agent
- Wellness Resource Agent
- Mentorship and Community Agent
- Venture Development Agent
