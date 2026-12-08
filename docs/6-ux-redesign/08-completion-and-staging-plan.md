# Phase 6+ UX/UI Redesign Completion & Staging Acceptance Tracker

**Branch:** `feat/pirivoice-clean-workspace`  
**Code baseline:** `367019c`  
**Authorization:** Owner approved Batches 1–5 and staging-only deployment and fixture creation. Project #1 (`แสตน 69`) remains read-only.

## Batch status

- [x] **Batch 1** — Stand tokens, project cards, actionable dashboard, and rehearsal separation.
- [x] **Batch 2** — Unified song creation, analytics tabs, and plain-Thai copy updates.
- [x] **Batch 3** — Default and Advanced Stand Studio, cue editor, inspector, asset bin, and wave modal.
- [x] **Batch 4** — Pixel workspace grouped navigation, settings, overview modal, and configurator heading.
- [x] **Batch 5** — Safe Clean Workspace flag wiring, staging isolation and deployment, isolated QA fixture, and staging checks.

## Staging fixture and evidence

Created on `pixelstand_staging` with the staging backend services:

- Project **QA UX Redesign Preview**, ID `2`, lifecycle `preparation`.
- Layout ID `3`, `9×33` = `297` seats.
- Draft song ID `4`, with equipment assigned across 297 seats and front/back colors, lyrics, two main cues, and a Studio v1 overlay track.
- Project #1, `แสตน 69`, was confirmed by read-only query as `lockdown` and untouched.

Staging verification evidence provided at deployment tag `IMAGE_TAG=367019c`:

- API `/health`: HTTP 200; staging frontend available at `https://pixel-test.pirivoice.com/`.
- Deployed Studio chunk contains the Clean Workspace UI string `เพิ่มคิว`.
- Unauthenticated load redirects to PIRIvoice SSO and produced zero console/page errors. No SSO bypass was attempted.
- Authenticated Studio walkthrough remains for the owner to perform after signing in through PIRIvoice SSO.

## Performance disposition

The strict `< 16 ms` cue-switch/numeric-edit target remains unmet at 297 and 500 seats; measured misses, including `20.40 ms > 16 ms`, remain in [07-phase-6-verification.md](07-phase-6-verification.md). The owner approved a temporary exception and explicitly deferred that strict target. The 150-seat pass and all original benchmark tables are preserved there.

## Owner acceptance steps

1. Open `https://pixel-test.pirivoice.com/` and complete the normal PIRIvoice SSO sign-in.
2. Open **QA UX Redesign Preview** (project 2), inspect the 9×33 layout, equipment assignments, and draft song.
3. Open the song in Stand Studio and inspect the main cues, lyrics, and overlay track.
4. Review default and advanced Studio modes, then report any acceptance issues.

The repository/production default for `VITE_STAND_CLEAN_WORKSPACE` remains `false`; production was not part of this staging acceptance.
