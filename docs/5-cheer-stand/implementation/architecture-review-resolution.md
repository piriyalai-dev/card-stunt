# Architecture Review Resolution Matrix — Stand Studio Redesign v2.1

> **Source Review:** `pirivoice-stand-studio-redesign-architecture-review.md` (Codex Independent Architecture Review on `feat/stand-rehearsal` @ `8935cae9d1539aab67426441d61ac7891cb70dd4`, Verdict: `BLOCK IMPLEMENTATION`)
> **Review record:** The initial resolution used ADR-018. The targeted re-review (`pirivoice-stand-studio-redesign-architecture-re-review.md`) found remaining gaps. [ADR-019](../DECISIONS.md) and §3 record the final specification decisions.
> **Status:** Phase 1 planning is ready. Findings #1 and #3–#16 are closed at specification level. The Phase 1 portion of #2 is closed, with open-overview revalidation when following live cues gated in Phase 5. Findings #17–#18 retain their deferred gates. Both new High findings from re-review are closed at specification level.
>
> **⚠️ Important Scope Distinction:** This resolution pass modified **documentation only**. No runtime source code, database migrations, or tests have been implemented yet. Every runtime defect identified in the review remains **Pending Implementation** until its required implementation tests pass in the target phase below.

---

## 1. Current disposition and authority

[ROADMAP](../ROADMAP.md) owns the implementation gates. [ADR-019](../DECISIONS.md) records the corrections after the targeted re-review. §3 lists their disposition and acceptance evidence. The 030 baseline is the implementation currently in the repository. Redesign runtime, migration and deployment verification belong to the target phases.

## 2. ADR-018 review record (Findings #1–#18)

This section records the initial remediation and proposed tests for traceability. Apply §3 and the canonical contracts where the re-review changed an earlier decision.

### Mandatory Findings (`#1`–`#16`)

#### Finding #1 — Student overview and lifecycle authorization conflict
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `rehearsal_service.py:658-724` and `test_stand_rehearsal.py:30-48`: preserved shipped per-song `overview_enabled` opt-in (`default = FALSE`) explicitly as a controlled exception with strict audience/lifecycle rules (`rehearsal`/`showcase` + active seat in song's layout + `viewer_access_start/end`) and explicit field allowlist `{release_id, published_version, rows, cols, row_direction, col_direction, frames, my_seat}` (zero `sheet`, `equipment`, other seats' moves, roster, or drafts).
  - Tightened zero-seat `GET /review/{slug}` to return **`403 ERR-STAND-FORBIDDEN`** instead of returning empty `200` with `project.name`.
  - Published one unified **Role × Lifecycle Write Matrix** covering every existing and new mutation (`equipment`, `songs`, `publish`, `overview`, `import-green`, `patterns`, `roster`/`swaps`, `live`, `layouts`/`zones`/`props`/`actions`): `staff` is read+`STAND_LIVE` only in `lockdown` (`403` on edits); `showcase` writes/live are `head`/`system_admin` only; enforced centrally in server-side `_workspace()`.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #6), `SPEC.md` (§6, `FR-VIEWER-1`, `FR-SEC-1/2/3/4`, §10, §11.1 #4), `API-SPEC.md` (§2.2, §4.14, §5.1–5.2).
- **Required Implementation Tests:** Role × Lifecycle matrix test across all 4 lifecycles × 4 roles × all mutation endpoints (including `overview`, `import-green`, `assignment`, `live`); default `/review/{slug}/{song}` anti-leak test; `overview_enabled=true` allowlist + immediate revocation test; zero-seat `/review/{slug}` returns `403` without `project.name`.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → Implementation & Tests in **Phase 1**.
- **Remaining Risks / Open Decisions:** None (user approved preserving `overview_enabled` opt-in and denying zero-seat callers with `403`). Runtime enforcement is pending Phase 1.

#### Finding #2 — Cache revocation is incomplete and scheduled too late
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `SeatReview.vue:47-106` and `stores/auth.ts:70-74`: pulled the entire cache security fix forward from Phase 5 to a **Phase 1 Rollout Prerequisite (Frontend Security Patch)** shipped before or with Phase 1.
  - Defined full revocation contract: purge legacy `stand:review:v1:*` keys on boot; migrate to `stand:review:v2:u{userId}:{slug}:*` + `stand:active-user-id`; bind in-flight request generations to `userId` (discard late responses after logout/account switch); enforce Hard TTL `12h` on both read and render/playback; fallback to cache ONLY on Network Error (`status === undefined`) or `5xx`; immediately clear storage + reactive `home`/`sheet`/`overview` + stop playback on `401`/`403`/`404`/logout/account switch; revalidate online on `visibilitychange`, `online`, song switch, and every `60s` while practicing; phrase offline lockdown honestly (`effective at next online authorization check OR local 12h Hard TTL expiry`).
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #6), `SPEC.md` (`FR-VIEWER-6`, `NFR-OFFLINE-1`, §11.1 #7), `ARCHITECTURE.md` (§6, §11), `API-SPEC.md` (§6), `UI-SPEC.md` (§12), `ROADMAP.md` (Phase 1 Prerequisite, §3).
- **Required Implementation Tests:** Vitest & Playwright tests covering: shared-device account switch, `v1` key purge, persistent `401`/`403`/`404` clearing storage + UI + playback, delayed in-flight response discarded after logout/switch, open tab online revalidation revoking seat/overview, and `12h` TTL expiry while open.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → Implementation & Tests in **Phase 1 Rollout Prerequisite (FE Security Patch)**.
- **Remaining Risks / Open Decisions:** Physical offline limitation remains (browser cannot receive server push while disconnected; mitigated by `12h` TTL and operational guidance to enable `lockdown` ahead of show day). Runtime fix pending Phase 1.

#### Finding #3 — The millisecond rule cannot deliver the claimed parity
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `backend/core/stand/timing.py:10` (Python banker's rounding `312ms` at 1 beat / 192 BPM) and `SeatReview.vue:146` (unrounded float `312.5ms`): replaced ambiguous `round()` in compiled timelines with exact **integer half-up boundary math** from `beat = 0`: `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm` (`Math.floor((b * 60_000 + Math.floor(bpm / 2)) / bpm)` in TS), deriving `duration_ms = beat_to_ms(end_beat) - beat_to_ms(start_beat)` and `pre_roll_ms = beat_to_ms(count_in_beats, bpm)`.
  - Guarantees identical integers across Python & TS and split/overlay/auto-chunk end-time invariance (`3 beats @ 180 BPM = 1,000ms = 333 + 334 + 333`). Preserved legacy `timing.py` for legacy `024`/import reports and explicitly documented the conversion boundary.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #1), `TIMELINE-SPEC.md` (§1.2, §1.3, §5.1, §8 #2–3), `DATA-MODEL.md` (§10), `SPEC.md` (`FR-SONG-7`, §9 #1, §11.1 #3), `UI-SPEC.md` (§12).
- **Required Implementation Tests:** Golden fixtures in `stand_timeline_golden.json` verified in Python (Phase 1) and TypeScript (Phase 2): exact half-ms ties (`1 beat @ 192 BPM = 313ms`), split/auto-chunk invariance (`3 beats @ 180 BPM = 1,000ms`), `6/8` meter, and `count_in_beats` pre-roll.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Python) & **Phase 2** (TS parity + `metronome.ts`).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1–2.

#### Finding #4 — Timeline output is under-specified even with shared fixtures
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Closed every ambiguity in `TIMELINE-SPEC.md`: exact cut sources (`0`, `total_beats`, `BaseStateClip`, unmuted expanded `OverlayClip`, `LyricTimelineBlock`; `SongSectionMarker` explicitly non-slicing), initial/end state (`held = {}` before beat 0, no trailing cue after `total_beats`), `LyricTimelineBlock` non-overlap (`LYRIC_OVERLAP` error) + signal precedence/tails, integer `center_out`/`edges_in` wave axis (`abs(2 * vx - (min_vx + max_vx))`) + dense sparse-target grouping + `EMPTY_TARGET` warning, mutually exclusive `TargetSelector` validation + UI-only `OverlayTrack.default_target`, `(order_index, id)` track tie-break winner, muted (`TRACK_MUTED` warning) vs truncated (`CLIP_TRUNCATED` warning) vs fully out-of-range (`CLIP_OUT_OF_RANGE` error blocking publish), and explicit `CompiledIssue` / `CompiledCue` / `CompiledTimeline` schemas + canonical key-sorted JSON comparison.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #2), `TIMELINE-SPEC.md` (§3, §5.1–§5.7, §8).
- **Required Implementation Tests:** Golden fixtures #9–#14 in `stand_timeline_golden.json` (collisions, sparse & reversed waves, equal-`order_index` tied tracks, lyric overlap/tails, muted/truncated/out-of-range clips) + Pydantic selector validation unit tests.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Python) & **Phase 2** (TS parity).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1–2.

#### Finding #5 — Movement normalization can drop real instructions or restore the wrong state
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `backend/core/stand/rehearsal.py:100-143, 178-197`: defined explicit two-register reducer (`base_held` + `effective_held`) in `TIMELINE-SPEC.md` §4.
  - Authored action-only (`item == ""`), distinct-action, and `retrigger=True` moves are NEVER suppressed; Delta Normalization applies ONLY to redundant persistent-state copies (`item != ""`, same `(item, state, appearance, visible)` and `action`, `retrigger == False`).
  - Added `is_continuation: bool = False` on `OverlayClip` so splitting a `retrigger=True` overlay does not double-fire at the split boundary.
  - Specified exact `"สองมือ"` restoration when a single-hand overlay ends, direct diff on overlay-to-overlay boundaries (no spurious base restoration), suppression of base `targets` mismatch only on overlay-covered seats, `Merge` move-collapse confirmation warning, and `Bake Wave` allocation across minimum non-overlapping `OverlayTrack` lanes (`<= 16` tracks).
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #2), `TIMELINE-SPEC.md` (§3, §4.1–§4.2, §5.5, §8 #1, #4–8), `UI-SPEC.md` (§11 Phase 4).
- **Required Implementation Tests:** Golden fixtures & unit tests for repeated action-only moves, `retrigger=True` overlay split, `"สองมือ"` interruption & restoration, overlay-to-overlay boundary, base `targets` under active overlay, `Merge` event collapse, and `Bake Wave` track creation + `> 16` track block.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Python), **Phase 2** (TS), **Phase 3–4** (Studio UI).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1–4.

#### Finding #6 — Hydration and legacy writes have no lossless boundary
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `rehearsal_schemas.py:37-64` and `green_import.py:43-66`: specified `GET /layouts/{layout}/songs/{song}` as a **pure read-time projection** (`is_timeline_persisted = False`) with deterministic IDs (`legacy-clip-{song_id}-{i}`) until the first OCC-protected NLE `PUT`.
  - Guarded **any** persisted `timeline_meta.schema_version == 1` song against legacy `PUT` (`409 ERR-STAND-TIMELINE-UPGRADED`) and **removed `downgrade_to_legacy` from v1**.
  - Defined explicit oversized legacy fallback: pre-existing `030` songs above v1 limits remain 100% readable/editable on the legacy `030` path (`timeline_meta == {}`); Studio displays a limit banner and rejects NLE save with `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` until trimmed.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #3), `TIMELINE-SPEC.md` (§6, §8 #1), `API-SPEC.md` (§3, §4.14), `UI-SPEC.md` (§11), `IMPORT-AND-MIGRATION.md` (header).
- **Required Implementation Tests:** `GET` does not write DB & returns identical IDs across calls; `409 ERR-STAND-TIMELINE-UPGRADED` on any persisted v1 song (even with empty `overlay_tracks`); oversized `030` song stays editable on legacy path and returns `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` on NLE upgrade; round-trip fixtures for repeated actions, distinct signals on identical grids, `movement_confirmed=False`, and null/default beats.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend) & **Phase 3** (Studio banner/real-backend round-trip).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1 & 3.

#### Finding #7 — An additive DB migration is unsafe with old writers still running
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `docker-compose.app.yml:38-49` (`order: start-first`, `failure_action: rollback`) and `rehearsal_service.py:117-149, 350-378`: added the **Expand-Activate Writer-Compatibility Gate** (`STAND_STUDIO_V1_WRITES_ENABLED=false` during `030 → 031` rolling deploy; rollback to `030` image allowed ONLY while flag is OFF / before first `031`-format write; after `030` replicas are 100% drained and flag activated, only `031`-compatible forward-fix images are allowed).
  - Added mandatory seeded `030 → 031` PostgreSQL upgrade + idempotent rerun + mixed-version test to Phase 1 exit gate.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #4), `ARCHITECTURE.md` (§10), `SPEC.md` (§11.1 #1), `ROADMAP.md` (Phase 1, §3).
- **Required Implementation Tests:** Real PostgreSQL test starting at Migration `030` with seeded drafts, published `030` releases, roster, and assignments → apply `031` → rerun `031` → assert all data preserved & `030` releases backfilled with UUIDv4 `release_id`; test `STAND_STUDIO_V1_WRITES_ENABLED=false` rejects `031`-only writes and preserves `030` compatibility.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1**.
- **Remaining Risks / Open Decisions:** Operational discipline required during Swarm deploy (must verify zero `030` tasks before flipping `STAND_STUDIO_V1_WRITES_ENABLED=true`). Runtime implementation pending Phase 1.

#### Finding #8 — Mutation and dependency versions do not cover the draft lifecycle
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `rehearsal_service.py:44-60, 299-339, 772-778` and `layouts_service.py:507-583`:
    - Unified lock order: ALL layout/zone/equipment/song/live/pattern mutations acquire **`FOR UPDATE OF l` on `stand.layouts` first** (including `layouts_service.py::update_zone`/`delete_zone`/`resize`/`blocked_seats`).
    - Added `layouts.zones_version` in Migration `031`; Studio local crash-recovery draft tracks `{baseSongVersion, baseEquipmentVersion, baseZonesVersion}` and warns when equipment/zones drifted.
    - Specified explicit `version` OCC & atomic version bump for `PUT`, `PATCH .../meta`, `DELETE`, and `POST .../restore`.
    - Defined soft-delete to clear `release = NULL, status = 'draft', overview_enabled = FALSE` (and stop `live_state`), and `POST .../restore` to revalidate and recover **draft only** (requiring explicit re-`publish`).
    - Fixed `creation_key` retry on tombstones (`409 ERR-STAND-DUPLICATE-DRAFT`, never return deleted ID) and `import-green` deleted-song collision reporting.
    - Separated hard `422` validation from recoverable `CompiledIssue`s.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #5), `DATA-MODEL.md` (§4.1–§4.2, §6.1), `API-SPEC.md` (§1, §4.14), `TIMELINE-SPEC.md` (§7.1), `ARCHITECTURE.md` (§6, §7.1), `UI-SPEC.md` (§11), `IMPORT-AND-MIGRATION.md` (header).
- **Required Implementation Tests:** OCC conflict (`409`) tests for `PUT`, `PATCH .../meta`, `DELETE`, `POST .../restore`; `creation_key` tombstone retry returns `409`; soft-delete clears `release` & `restore` revalidates draft after zone/seat change; concurrent DB test for `update_zone`/`delete_zone` vs `save_song`; Studio draft recovery test when `equipment_version` or `zones_version` changed.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend/DB) & **Phase 3** (Studio draft recovery).
- **Remaining Risks / Open Decisions:** None (user approved clearing `release` on soft-delete and draft-only restore). Runtime implementation pending Phase 1 & 3.

#### Finding #9 — Release compatibility and publication rules are incomplete
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `rehearsal_service.py:152-176, 350-378`, `rehearsal.py:178-201`, and `SeatReview.vue:373-385`:
    - Added one-time `031` backfill giving all existing `030` releases a UUIDv4 `release_id`, while preserving top-level `rows, cols, row_direction, col_direction` alongside `layout_meta` & `count_in_beats` so `SeatReview` overview rendering remains 100% compatible.
    - Returned `release_id` on both `GET /review/{slug}` (per song) and `GET /review/{slug}/{song}` (`seat_sheet`).
    - Expanded `has_unpublished_changes` to detect `song.version`, `equipment_version`, `zones_version`, and `layout.updated_at > release.layout_updated_at`.
    - Standardized publish validation on `POST /layouts/{layout}/songs/{song}/publish`: blocks only empty cues or `CompiledIssue(severity="error")`; bar-alignment (`% beats_per_bar`) emits non-blocking `BAR_ALIGNMENT_WARNING` (removing the conflicting inactive `PATCH /songs/{id}` `force` claim); authoritative server compilation preserves prior `release` on any failure.
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #6), `DATA-MODEL.md` (§6.1, §13 #6), `API-SPEC.md` (§4.4, §4.14), `SPEC.md` (`FR-SONG-2`, §9 #2, §11.1 #4), `TIMELINE-SPEC.md` (§5.5).
- **Required Implementation Tests:** Seeded `030` release readable via `/review/{slug}`, `/review/{slug}/{song}`, and `?overview=true` with backfilled `release_id`; `has_unpublished_changes` flips true on layout label/direction/zone/equipment edits; `BAR_ALIGNMENT_WARNING` does not block publish while `severity="error"` blocks and preserves prior `release`.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1**.
- **Remaining Risks / Open Decisions:** None (user approved non-blocking `BAR_ALIGNMENT_WARNING`). Runtime implementation pending Phase 1.

#### Finding #10 — Live locking does not pin the release the conductor used
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `026_stand_roster.py:108-118` and `rehearsal_service.py:44-60, 687-732`:
    - Serialized ALL live, heartbeat, publish, and delete operations via **`FOR UPDATE OF l` on `stand.layouts` first**, then locking/upserting `stand.live_state`.
    - Required `expected_release_id` on `PUT /live` (`409 ERR-STAND-LIVE-RELEASE-MISMATCH`) and `POST /live/heartbeat` (preventing stale heartbeat from reviving a superseded release); validated `0 <= frame_index < len(release["frames"])`; heartbeat updates `heartbeat_at` **without incrementing `seq`**.
    - Defined default inactive `GET /layouts/{layout}/live` payload when no row exists, reconnect cue sync even when `seq` is unchanged, and reloading **`GET /review/{slug}/{song}`** on `release_id` mismatch before applying `frame_index` (after confirming `(layout_id, song_id, release_id)` match).
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #5), `DATA-MODEL.md` (§7.4), `API-SPEC.md` (§3, §4.9), `ARCHITECTURE.md` (§5, §11), `UI-SPEC.md` (§5.4, §12), `SPEC.md` (`FR-LIVE-3..5`, §11.1 #6), `ROADMAP.md` (Phase 1 & 5).
- **Required Implementation Tests:** Real DB concurrency tests (first activation vs publish, stale takeover vs publish, stale heartbeat vs republish); `409 ERR-STAND-LIVE-RELEASE-MISMATCH`; heartbeat preserves `seq`; frontend tests for reconnect with unchanged `seq` and `/review/{slug}/{song}` reload on `release_id` mismatch.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend/DB) & **Phase 5** (LiveConductor + SeatReview).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1 & 5.

#### Finding #11 — Student live scope and the project-wide choreography exception are undefined
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `rehearsal_service.py:663-716` and `rehearsal_router.py:125-140`:
    - Scoped student polling to **`GET /review/{slug}/live?layout_id={id}`** (optional `layout_id` returns a layout-keyed map of ONLY the student's active assigned layouts; explicit `layout_id` denies unauthorized layout with `403`).
    - Mandated declaring `@router.get("/review/{slug}/live")` **strictly before** `@router.get("/review/{slug}/{song:int}")` using `:int` converter so `/live` is never shadowed.
    - Reused identical repeatable-read assignment/lifecycle/window auth as `get_student_review`, included `my_seat_key` in response so client discards stale sheet/live state on seat swap or unassignment, and restricted Phase 1–5 live/rehearsal strictly to layout-bound published songs (deferring project-wide `layout_id IS NULL` choreography live).
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #5), `DATA-MODEL.md` (§7.4, §13 #7), `API-SPEC.md` (§4.9, §4.14), `ARCHITECTURE.md` (§5), `UI-SPEC.md` (§12), `SPEC.md` (`FR-LIVE-3..4`, §11.1 #5), `ROADMAP.md` (Phase 1, 5, §4).
- **Required Implementation Tests:** Multi-layout student polling test (2 concurrent layouts, wrong `layout_id` returns `403`), `/review/{slug}/live` route resolution (never hits `{song:int}`), seat swap / membership loss discarding stale live & sheet state, and rejection of `layout_id IS NULL` song in `PUT /live`.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend) & **Phase 5** (SeatReview).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1 & 5.

#### Finding #12 — Request limits do not bound compilation or polling cost
- **Severity:** High · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `backend/main.py:97-110` and `rehearsal.py:95-143`:
    - Specified actual received byte guard (`<= 2 MB` → `413`, covering chunked transfer encoding) for Stand write endpoints.
    - Added explicit pre-materialization compiler bounds in `TIMELINE-SPEC.md` §7.2: `max_compiled_slices <= 1,024`, `max_seat_slice_ops <= 250,000`, `max_issues_returned <= 200` (+ `truncated_issues_count`), `max_release_bytes <= 4 MB`.
    - Added dedicated Live rate limits (`180 req/min/user/layout` for conductor `PUT /live` + heartbeat; `60 req/min/user` for student `/review/{slug}/live`) compatible with `500ms` coalesced writes and `2s` polling.
    - Reconciled `SPEC.md` `NFR-PERF-4` and Acceptance #6 from `< 1s` to **latest-wins coalescing with p95 ≤ `2.5s`** (avg ~`1.0s` at `2s` poll; rapid sub-1s cues driven locally in Practice Mode).
- **Canonical Files & Sections Updated:** `DECISIONS.md` (`ADR-018` #7), `TIMELINE-SPEC.md` (§7.2), `API-SPEC.md` (§1, §3, §6), `SPEC.md` (`NFR-PERF-3`, `NFR-PERF-4`, §11.1 #6, #8), `ARCHITECTURE.md` (§5), `ROADMAP.md` (Phase 1, 5, 6, §3).
- **Required Implementation Tests:** Chunked & Content-Length `> 2 MB` request returns `413`; worst-case wave/global expansion exceeding `1,024` slices or `250,000` ops returns `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` before frame materialization; `> 200` issues truncated cleanly; sustained conductor (`500ms`) + student (`2s`) rate-limit & latency tests.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend limits) & **Phase 5–6** (Sustained poll verification).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1 & 5–6.

#### Finding #13 — The active API has missing contracts and competing write paths
- **Severity:** Medium · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Marked inactive v1 tables (`API-SPEC.md` §4.4–§4.8, §4.10–§4.11) explicitly as **`⏸️ Deferred / Not Mounted in Studio v1`**, confirming §4.14 (`rehearsal_router.py`) is the single active write path and direct per-frame writes are disabled for `TimelineSourceDoc v1` songs.
  - Closed all 5 missing consumer contracts before their UI phases:
    1. `GET /layouts/{layout}/songs/trash` (Phase 1 → Phase 2 Trash drawer)
    2. `GET /layouts/{layout}/swap-history` (Phase 1 → Phase 2 `BadgesView`)
    3. `GET /layouts/{layout}/row-sheet?source=published|draft` (default `published`, full response schema; Phase 1 → Phase 5 `GalleryView` 3-mode print)
    4. `SavedPattern` schema & **Copy-on-Apply (Snapshot Stamp)** semantics (`GET/PUT /layouts/{layout}/patterns`; Phase 1 → Phase 4 Studio)
    5. `PATCH .../meta` lyrics deletion/reorder contract (`422 ERR-STAND-LYRIC-LINE-IN-USE`, `lyric_line_map`, `clear_orphan_line_refs`; Phase 1 → Phase 2 `SongbookView`)
- **Canonical Files & Sections Updated:** `API-SPEC.md` (§3, §4.4–§4.11, §4.14), `TIMELINE-SPEC.md` (§3, §6 #5), `DATA-MODEL.md` (§4.1), `UI-SPEC.md` (§6, §7, §9, §11), `ROADMAP.md` (Phase 1, 2, 4, 5).
- **Required Implementation Tests:** Contract & RBAC tests for `songs/trash`, `swap-history`, `row-sheet` (`published` vs `draft`), `patterns` OCC & copy-on-apply, and `PATCH .../meta` lyrics shrink/remap/orphan-clear.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend endpoints) & **Phase 2–5** (UI consumers).
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1–5.

#### Finding #14 — Green import and running order are misreported
- **Severity:** Medium · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `green_import.py:62-72` and `rehearsal_service.py:161, 693, 783, 866`: corrected docs to report that **`order_index` (tie-broken by `id`)** is the canonical saved running order (updated by drag-reorder) and `show_code` is a mutable display label / import seed.
  - Reported honestly that `030` `green_import.py` extracts only numeric `order_index` (does not persist `show_code` yet), scheduled persisting raw `show_code` + clean soft-deleted collision reporting (`deleted_song_exists`) in Phase 1 with `order_index + 1` UI fallback for existing nulls, fixed `DATA-MODEL.md` §13 #6 uniqueness to `(project_id, code)` only, and separated rehearsal `import-green` from deferred batch `stand.import_batches`.
- **Canonical Files & Sections Updated:** `IMPORT-AND-MIGRATION.md` (header), `DATA-MODEL.md` (§6.1, §13 #6), `SPEC.md` (`FR-SONG-1`, §9 #5), `API-SPEC.md` (§4.14), `ROADMAP.md` (Phase 1).
- **Required Implementation Tests:** Synthetic Green import persists raw `show_code` & `order_index`, drag-reorder preserves `order_index` independently of `show_code`, reusable `title`/`show_code` accepted, and re-importing a soft-deleted Green song reports `deleted_song_exists` cleanly.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1**.
- **Remaining Risks / Open Decisions:** None. Runtime implementation pending Phase 1.

#### Finding #15 — Stand/Pixel separation exists, with enforcement gaps
- **Severity:** Medium · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `rehearsal_service.py:50` (`FOR update OF l`), `test_stand_boundary.py:9-73`, and `frontend/eslint.config.ts:40-64`:
    - Documented `frontend/src/components/stand/SeatMapEditor.vue` explicitly as a **Pixel-only legacy exception** (`CLAUDE.md` Rule 7, used by `StandConfigurator.vue`, forbidden for Stand imports).
    - Specified Phase 1 `test_stand_boundary.py` positive & negative test requirements: AST alias/relative imports, case-insensitive SQL scanner catching lowercase `from events`/`update stands` while allowing `FOR UPDATE OF`/`DO UPDATE SET`/CTE `WITH`, `031` migration DDL schema check, and OpenAPI negative check asserting removed Pixel cheering paths stay absent outside `/api/v1/stand`.
    - Specified Phase 2 `eslint.config.ts` expansion (`src/lib/stand/**`, `src/composables/stand/**`, relative paths, `SeatMapEditor.vue` block) active immediately when those directories enter the tree.
- **Canonical Files & Sections Updated:** `ARCHITECTURE.md` (§7.1–§7.2), `ROADMAP.md` (Phase 1, 2, §3).
- **Required Implementation Tests:** Positive & negative `test_stand_boundary.py` cases (alias/relative imports, lowercase SQL, CTE/`FOR UPDATE`/`DO UPDATE`, `031` DDL, OpenAPI negative check) in Phase 1; ESLint negative fixture verification in Phase 2.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → **Phase 1** (Backend) & **Phase 2** (Frontend ESLint).
- **Remaining Risks / Open Decisions:** Moving `SeatMapEditor.vue` out of `components/stand/` remains a future Pixel cleanup task (isolated safely by ESLint rule in the meantime).

#### Finding #16 — Phase gates can pass while the real handoffs fail
- **Severity:** Medium · **Disposition:** `Accepted`
- **Resolution & Rationale:**
  - Verified against `conftest.py:50-83`, `test_stand_rehearsal.py:103-135`, `docker-compose.test.yml`, and `stand-review.spec.ts:62-101`:
    - Reopened **Phase 0** (`🔄 In Review — Blocking Phase 1`) until Independent Re-review passes.
    - Upgraded **Phase 1 Gate** with seeded `030 → 031` DB upgrade, mixed-version flag test, real DB concurrency tests, always-run synthetic Green 10×15 fixture, and Phase 1 FE Cache Security Patch.
    - Upgraded **Phase 2 Gate** to explicitly update `e2e/stand-review.spec.ts` for `LegacyCueSheetDrawer.vue` and activate dual-runtime compiler parity starting in Phase 2 (`implementation/README.md` §3.1).
    - Upgraded **Phase 3 Gate** to require a **real-backend legacy round-trip integration test** (verifying student sees prior release until publish) before removing `LegacyCueSheetDrawer.vue`.
    - Split `SPEC.md` §11 & `ROADMAP.md` cleanly into **Phase 6 Stand Studio Redesign Sign-Off** (shipped scope only) vs **Post-Redesign / Deferred Gate**.
- **Canonical Files & Sections Updated:** `ROADMAP.md` (Phase 0–6, §3–§4), `SPEC.md` (§11.1–§11.2), `README.md` (header, §2), `implementation/README.md` (§3.1).
- **Required Implementation Tests:** All phase-specific integration/E2E/upgrade gates listed in `ROADMAP.md` Phases 1–6.
- **Target Phase:** Pre-Implementation Spec Closure (`✅`) → Enforced across **Phases 1–6**.
- **Remaining Risks / Open Decisions:** None.

---

### Deferred Findings (`#17`–`#18`)

#### Finding #17 — Clean up historical implementation and rollback references
- **Severity:** Low · **Disposition:** `Deferred` (per Codex recommendation)
- **Resolution & Rationale:** Deferred so this pass stays tightly focused on closing Phase 1–6 Studio Redesign blockers; Phase 1 application rollout/rollback safety is already fully closed under Finding `#7` (`ARCHITECTURE.md` §10).
- **Canonical Files & Sections Updated:** Recorded re-entry gate in `ROADMAP.md` (§4) and `IMPORT-AND-MIGRATION.md` (header).
- **Required Implementation Tests:** Documentation link & test-harness consistency check (`_STAND_TABLES` in `conftest.py`, removed Pixel file refs in `README.md` §6, cutover rollback wording in `IMPORT-AND-MIGRATION.md` §7–§8).
- **Target Phase / Re-entry Condition:** **Must be resolved BEFORE starting the Post-Redesign Full Legacy Import / `public.*` Cutover phase.**
- **Remaining Risks / Open Decisions:** Historical links in `README.md` §6 and legacy UI rollback text in `IMPORT-AND-MIGRATION.md` §8 remain untouched until that cutover phase begins.

#### Finding #18 — Deferred exports carry conflicting access and source rules
- **Severity:** Medium · **Disposition:** `Deferred` (per Codex recommendation)
- **Resolution & Rationale:** Deferred because ARQ Worker 5-family exports are outside Stand Studio Redesign Phases 1–6. Browser A4 printing in Phase 5 uses the reconciled `GET /layouts/{layout}/row-sheet?source=published|draft` and Role × Lifecycle authorization contracts closed under Findings `#1` and `#13`.
- **Canonical Files & Sections Updated:** Recorded re-entry gate in `ROADMAP.md` (§4), `API-SPEC.md` (§4.11), and `SPEC.md` (§11.2 D2).
- **Required Implementation Tests:** Watermark lifecycle enforcement test (disallow `include_watermark=false` before `showcase`) + ARQ builder tests reading `equipment` and compiled `release`/`frames`.
- **Target Phase / Re-entry Condition:** **Must be resolved BEFORE starting the Post-Redesign ARQ Worker Export phase.**
- **Remaining Risks / Open Decisions:** `EXPORTS.md` worker formulas (`pattern_id`/`grid_*`) and `include_watermark=false` conflict remain unedited until the ARQ Worker Export phase is scheduled.

---

## 3. ADR-019 disposition after targeted re-review

| Finding | Specification disposition | Required implementation evidence |
|---|---|---|
| #1 | Closed at spec level. Shared project-scoped policy and lock ordering, with opt-in overview retained. [API §2.3](../API-SPEC.md#23-การตรวจ) | Phase 1 role × lifecycle and overlap tests across layout and project-scoped write paths, plus seat/overview authorization. |
| #2 | Phase 1 cache prerequisite closed at spec level. Rechecking an open overview during live following is deferred to Phase 5. [Architecture §6](../ARCHITECTURE.md#6-frontend-integration) | Phase 1 Vitest and Playwright validate isolation, denial, expiry and delayed requests. Phase 5 Playwright revokes an open overview while live polls still succeed and verifies clearance on recheck. |
| #3 | Closed in re-review. Integer beat boundary timing stands. | Phase 1 Python goldens, Phase 2 TS parity. |
| #4 | Closed at spec level. Discard empty wave intervals before slicing and return empty deterministic previews for lyric/in-track overlap. [Timeline §5](../TIMELINE-SPEC.md#5-อัลกอริทึมคอมไพล์แบบกำหนดแน่นอน-deterministic-compiler-contract) | Shared fixture cases in Phase 1 Python and Phase 2 TS. |
| #5 | Closed at spec level. Emitted transitions replay to the desired held state. Unsafe Merge is rejected. [Timeline §4](../TIMELINE-SPEC.md#4-two-register-reducer-และกฎป้องกันคำสั่งซ้ำ--คืนค่าที่ถูกต้อง-adr-018) | Hand restoration and edge-preservation fixtures in Phases 1–2. Editor Merge/Split verification when introduced in Phases 3–4. |
| #6 | Closed at spec level. Preserve each 030 authored edge and retain the legacy read/edit/publish path when NLE conversion is unsafe or oversized. [Timeline §6](../TIMELINE-SPEC.md) | Phase 1 wire/DB compatibility and oversized data tests; Phase 3 real-backend round-trip plus reachable fallback. |
| #7 + new High (release ID loss) | Closed at spec level. Schema expansion, post-drain reconciliation during a mutation pause, then controlled activation. [Architecture §10](../ARCHITECTURE.md#10-deploy--writer-compatibility-rollout-gate-adr-019) | Phase 1 publish from 030 after expansion, idempotent repair, activation fencing, stable IDs, new IDs on all publishes and rollback compatibility. |
| #8 | Closed at spec level. Reviewed v1 dependency revisions gate publication. Draft consumers resolve current inputs. [Data model §6.1](../DATA-MODEL.md) | Phase 1 concurrent mutation and stale preview/publish tests, Phase 3 recovery drift UI test. |
| #9 | Closed at spec level. Snapshot fallback and conservative dirty detection for historical releases. [Data model §6.1](../DATA-MODEL.md) | Phase 1 verify old release reads/geometry, missing revision handling and immutable snapshot on rejected publish. |
| #10 | Closed at spec level. Published snapshot endpoint and both heartbeat preconditions. [API §4.9](../API-SPEC.md#49-live-sync-adaptive-http-polling--adr-017-adr-018) | Phase 1 concurrency/token tests and draft vs published snapshot contract. Phase 5 conductor and reconnect verification. |
| #11 | Closed in re-review. Layout-scoped student authorization and route precedence stand. | Phase 1 HTTP and Phase 5 browser tests for two layouts and assignment changes. |
| #12 | Closed at spec level. Bound candidate and interval work before materialization. Preserve the blocking decision across issue truncation. [Timeline §7.2](../TIMELINE-SPEC.md) | Phase 1 actual byte, expansion and issue-cap tests. Phase 5–6 sustained latest-wins polling checks. |
| #13 + new High (typed response compatibility) | Closed at spec level. Preserve the 030 request/response contract and require explicit lyric mapping for changed references. [API §4.14](../API-SPEC.md) | Phase 1 shipped 030 frontend against real 031 backend, response-model assertions, lyric remap and endpoint tests. |
| #14 | Closed in re-review. Running order and Green display-code policy stand. | Phase 1 synthetic Green and reorder tests. |
| #15 | Closed in re-review. Boundary coverage and Pixel-only exception stand. | Phase 1 AST/SQL/DDL/OpenAPI checks and Phase 2 ESLint checks. |
| #16 | Closed at spec level. Explicit real-backend and Playwright gates, with a permanent fallback for unconverted songs. [Roadmap](../ROADMAP.md) | Phase 1 upgrade and cache/browser gates. Phase 3 converted and non-convertible legacy scenarios. Phase 6 shipped-scope sign-off. |
| #17 | Deferred to full legacy import/`public.*` cutover. | Before that phase, reconcile historical links, test harness references and rollback wording with the actual cutover. |
| #18 | Deferred to ARQ worker exports. | Before that phase, reconcile lifecycle watermark policy and compiled snapshot sources; prove both in worker tests. |
