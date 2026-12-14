# Samarthya integration roadmap

Follows the mandate's phases, adjusted for two things decided on 9 December 2026: AURA builds one shared Evidence & Source
layer and one shared profile and consent model first (platform track), and capability comes before 3D polish.
Gujarati stays deferred project-wide. Every phase ends with tests in CI; nothing is called complete because a screen renders.

| Phase | Scope | Depends on | Done when |
|---|---|---|---|
| 0. Dual audit | Read both repos; parity matrix | - | **Done** (this PR) |
| 1. Architecture + first increment | Domain package, rules, tools, Ask, draft catalogue, five docs | - | **Done** (this PR) |
| 2. Content on shared Evidence | Importer into the shared layer and the editorial workspace API (submit, review, publish, stale, audit); published content feeds Ask. **API and Editorial desk screen done** (a named reviewer publishes a sourced item and Ask cites it, tested). Left: field editing in the screen | Shared Evidence layer (built) | Screen lets Devanshi and a reviewer do the same without the API |
| 3. Identity and profile | Samarthya sections in AURA's profile; scopes and grants; export and delete with real records | Shared consent model | **Done in increment 3**: records under the scopes, consent-gated agent reads, export and delete tested |
| 4. Learn + Explore | Qualifications explorer (pathways), sectors, roles, fit engine (four answers), skills, library, lessons, opportunities + application tracker + .ics, briefs and countries, career switch, interest explorer, study-abroad cost planner | 2, 3 | Fit never shows one score; deadlines only from sources |
| 5. Practise + Grow | Resumes (versions, gaps, company copies, DOCX/PDF), resume defence (5 levels, 3 modes, 6 checks), mock interview on AURA voice, drills, cases, scenarios, assessments (internal badges labelled), growth log and plans, promotion checklist, venture tracker, role radar | 3, voice | Defence and gap analysis never give a qualified/not verdict |
| 6. Live | Calculators screen, scam checker screen, wellness resources and crisis box, encrypted journal (sensitive scope), presence checklists. **Done: calculators, scam check, encrypted journal.** Left: reviewed helplines, crisis box, presence | 3 | Journal never leaves local models; helplines shown only when reviewed |
| 7. My Journey + agents and missions | Unified journey timeline; agent capabilities on career, learning, opportunity, research, founder, personal; cross-domain missions (goal to learning plan, JD to gap analysis to practice, interview to plan update, study-abroad research, venture to Market and Research) | 4 to 6, Mission Engine 2.0 | Each workflow runs on real data with approvals |
| 8. Environments | Seven Samarthya 3D environments and sound identities on the immersive system, 2D fallbacks, reduced motion | immersive track | Accessibility and reduced-motion checks pass |
| 9. Verification | Migration and rollback tests, accessibility, security, Windows checks on the laptop | all | Rows move to "Verified on Windows" one by one |
| Later (hosted edition) | Community, mentors, group sessions, employers, institutions, pay ranges, peer feedback, parent link | commercial track | Real people and legal review exist |

## Content and people work (not code, runs in parallel)

- Replace the 565 placeholder qualification sources with real pages; fill eligibility, duration, recognition and official
  links per qualification; re-check every helpline number and timing.
- Name the reviewers (founder as editor, faculty mentor as independent reviewer, professionals, a lawyer).
- Author prep packs, scenarios (Global Thinker, conflict), lessons, the named-role AI-era map, the grooming guide.
- Sourced data still needed before building: scholarships and loans, university requirements, salary intelligence,
  career relevance radar, government exam eligibility.

## Next increment (recommended)

Increment 3 (13 December 2026) added personal records, the encrypted journal and the Samarthya screen. Next: Windows
checks of the screen and journal key on the laptop, then the reviewed content work above (nothing in Learn or Explore
answers until a person reviews and publishes it), then agent and mission use of records (Phase 7) through the
consent-gated reader. The 3D environments (Phase 8) wait for the immersive track.
