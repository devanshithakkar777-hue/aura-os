# ADR-17: A small durable state machine for missions instead of LangGraph

Status: accepted (Milestone 3, 2026-12-07)

## Context
Missions need: an ordered plan, a checkpoint after every step, resume after a crash or reboot,
approval gates that can wait for hours, cancel, bounded retries, a pause on the emergency stop,
and a receipt. The earlier plan named LangGraph for v0.2.

## Decision
Use a custom engine (`backend/missions/engine.py`, ~400 lines) on the existing SQLite database:
`missions`, `mission_steps`, `mission_events` (migration 0004). Every state change is committed
before the next step starts. One worker thread per running mission. Approval gates use the
existing approval broker; the broker notifies listeners after any decision (desktop, voice,
expiry), which resumes or blocks the mission.

## Why not LangGraph now
- Plans are linear with gates; we do not need graph branching yet.
- LangGraph's durable checkpointing needs its own checkpointer store and adds LangChain
  dependencies (~100 MB with the PyInstaller bundle) for behaviour we get in a few hundred lines.
- Approval and permission rules must stay in AURA's broker, not in a framework's interrupt model.
- Easier to test deterministically (the engine runs inline in tests).

## Consequences
- Branching or parallel steps need new code (planned with Workspaces in Milestone 5); the
  plan schema (`MissionPlan`) is the seam if LangGraph is adopted later.
- Steps only write Markdown deliverables in `profiles/<id>/missions/<mission_id>/`. Tool
  execution (browser, files, terminal) arrives in Milestone 4 behind the broker.
