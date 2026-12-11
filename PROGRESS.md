# Eos MCP — Progress

Last updated: 2026-11-04

## Phase status

- [x] Phase 0: Bootstrap repo and GitHub setup — completed 2026-06-05 (commit 74f3a13)
- [x] Phase 1: Skeleton + OSC connect — signed off 2026-06-05 (commits 74f3a13..b458943)
- [x] Phase 2: Patch + groups read — signed off 2026-06-06 (commits bf656ca..7d916bf)
- [x] Phase 3: USITT ASCII parser — signed off 2026-06-06 (commits afe350e..ce5558e)
- [x] Phase 4: YAML area-map schema + loader — signed off 2026-06-06 (commits bdec967..b7eb157)
- [x] Phase 5: Spatial resolver (YAML + focus-palette inference) — signed off 2026-06-07 (commits e5aa230..7bbaab1)
- [x] Phase 6: Fixture capability model — signed off 2026-06-07 (commits 49175d2..8fde243). eos_caps derives color model / focus / params; list_capabilities, fixtures_with, show://capabilities; area-map auto-load. Live-verified "color fixtures in USR" → MAC Auras.
- [x] Phase 7: Direct channel commands (capability-aware) — signed off 2026-06-07 (commits 05615ae..c9e30c6). set_channels emits separate commands (color as its own), color via native Hue/Saturation (cross-fixture; /eos/colorhs is a no-op), capability-aware warnings. Verified live across dimmers/LED/MAC Auras/strips.
- [x] Phase 8: Sandbox cue list lifecycle (record / fire / promote) — signed off 2026-06-08 (commits ..07b635c). eos_cmd cue builders, eos_sandbox.Sandbox (record/list/fire/clear/promote), MCP tools + sandbox://current. Verified full lifecycle live. Key findings: cue delete confirm is a double `#` in ONE command (separate `#` doesn't confirm); whole-list delete is a range, not `Delete Cuelist`; Record/channel-sets require the Live display (fixed via `EosClient.go_live()`).
- [x] Phase 9: Natural-language scene tool ("sunset in E3") — signed off 2026-06-08. eos_scene (capability-aware Scene->ChannelSet split: color only on color-capable fixtures, intensity on all), create_scene_in_sandbox tool (resolve areas -> filter -> blackout-first -> record one sandbox cue), build_scene + cue_review prompts. Live-verified end-to-end via scripts.smoke_phase9: "Sunset E3" resolved E3->[5,10]/Cyc->[21,22,23], intensities confirmed (85/85/40), colors confirmed via /eos/out/color/hs (amber ~29.6, orange ~12).
- [~] Phase 10: Script-to-cues parser — DEFERRED INDEFINITELY to stretch goal (2026-06-08). Theater/director-dependent; kept out of the generic core. See plan stretch goals.
- [x] Phase 11: Streamable HTTP + OAuth + Cloudflare Tunnel — code complete + live-verified (HTTP/auth layer); **PARKED / deprioritized 2026-06-08** (manual tunnel + connector sign-off deferred). Remote access is NOT needed for live-theater testing: Claude Code on the Mac talks to the local MCP over stdio -> OSC -> the real board. Revisit when remote/phone access matters (and reconsider topology per the architecture discussion: thin outbound agent + cloud control plane for any commercial path). **Resume only AFTER the real-board test (Phase 13) is signed off.** When resumed, Phase 11 also involves theater-network work outside our code: confirming outbound 443 for cloudflared (the tunnel dials OUT, so it avoids inbound firewall/port-forward changes), handling any venue proxy / captive portal, and the venue's own LAN access auth (802.1x/RADIUS — separate from our app's bearer/OAuth). Our app-auth layer (bearer + OAuth + password-gated approval) is already built and verified. 11a: Streamable HTTP transport + static bearer (StaticTokenVerifier) for Claude Code. 11b: OAuth 2.1 + PKCE provider (EosOAuthProvider) with DCR, password-gated approval page, opaque server-stored tokens, refresh rotation, revoke — for the Claude.ai connector; same provider also honors the bearer (FastMCP allows one auth object). 11c: docs/cloudflare-tunnel.md, config/server.env.example, scripts/smoke_phase11.py. Verified live under uvicorn: discovery metadata, full OAuth dance (register->authorize->approve->code->token->/mcp), bearer + no-auth gating, PKCE rejection. docs
- [x] Phase 12: Skill polish + install docs — **signed off 2026-06-12** (owner-driven dual-Claude dry run on Nomad, post-PR-#7/#8; see Manual test sign-off). NEW eos-control workflow skill (connect -> understand rig -> build/preview scene -> review -> promote; safety + recipes); eos-syntax cheatsheet moved to its own dir + colorhs/color-separate fixes; docs/install.md (stdio + LAN-HTTP topologies, board OSC setup, first-run checklist); cross-platform skill installers; test_skill.py guards frontmatter + that referenced tools exist. Skills installed + verified locally.
- [x] Phase 13: Real-board acceptance test — **SIGNED OFF 2026-09-19** by the owner on the 2026-08-01 real-console session (in-the-round venue; see Manual test sign-off for scope: the skill-driven session + safety boundary held on hardware; the automated harness `scripts/acceptance.py` has run on Nomad only). scripts/acceptance.py: rig-agnostic end-to-end with SAFETY assertions (show list untouched before AND after promote; promotes only into a scratch list); docs/manual-tests/phase-13.md (pre-flight backup, automated harness, skill-driven session, safety confirmation). Verified live on Nomad: RESULT PASS, show list 1 stayed 0 throughout, scratch list gained exactly 2 on explicit promote, cleanup restored all.

> **Architecture decision 2026-06-07 (see plan):** the MCP *knows* the rig (loads per-fixture capabilities/color model so it can identify and reason about instruments) and Eos *drives* the rig (color/parameters executed via Eos's native engine — `colorhs`/Color category — never reimplementing Eos's fixture library or color math). This split is why Phase 6 (capability model) was inserted ahead of finishing direct control.

## Phase 14+ roadmap — PLANNED 2026-06-11 (rev. 2026-06-12), NOT STARTED (awaiting owner go-ahead)

From the 2026-06-11 project scan: code review (2 agents), skills/docs audit, and
sourced research on the Eos 3.x OSC surface (high-value gaps + pitfalls now in
`docs/eos-osc-findings.md`). Revised 2026-06-12 per the owner: inserted
**Phase 15 (rig evolution)** — designers add instruments mid-production and the
system must detect, surface, and integrate that — under an **OFFLINE model**
(detect by snapshot-and-diff, never by console push/subscribe; the rig may
change while the MCP isn't even running). Ordering rationale: reliability
substrate first (it fixes known races AND a real human-in-the-loop hazard),
then rig evolution (correctness of everything capability/area-based depends on
the patch being current), then presets, then cue-polish features in rising
order of syntax risk. Phase 15 does NOT depend on Phase 14 and can be pulled
first if priorities change. **Every keyword marked UNVERIFIED goes through a
`scripts/probe_*.py` live verification (rule 5) before being encoded in a
tool.** Each phase ships under the standard quality gate (unit + functional
tests, manual-test doc, PROGRESS update, sign-off).

- [x] **Phase 14: `/eos/user` isolation + verify-correlation + connection races**
  — **SIGNED OFF 2026-06-12** by the owner after the human-at-the-desk
  co-typing test (the half-typed command survived MCP traffic; the session
  also surfaced and got fixes for the shared-console judgment bug, the
  missing update_sandbox_cue tool, and the Go-To-Cue preview-timing bug —
  PRs #13-#15). Code live-verified (scripts/verify_phase14.py: PASS 8/8).
  Shipped: (a) probed per-user newcmd/echo/keys/display (findings: sticky
  per-connection user; per-user display context; implicit output follows the
  OSC user; softkeys bound to the console user — step-effect create borrows
  `/eos/user/-1` briefly); (b) `EOS_MCP_OSC_USER` (default 2) + ALL command/
  key traffic routed via EosClient.newcmd()/press_key(); (c) verify correlates
  on the per-user echo AND raises on pending-confirm + silent REINTERPRETATION
  (live finding: `Frobnicate 12 #` ran as `Chan 12 #` with no error — echo
  first-keyword check catches it); (d) connect()/close() serialized on the
  reconnect lock, stale-client teardown, no zombie link after close;
  (e) suffixless direct-get patch sub-chunks parsed (live notes/Augment3D XYZ
  readback now works — confirmed Position 2/3/8 round-trip); (f) FakeEosServer
  per-user echo mirroring + newcmds() helper, new unit tests.
- [x] **Phase 15: Rig evolution — the patch is living data (OFFLINE model)**
  — **SIGNED OFF 2026-06-13** by the owner (skill-driven "I hung a new mover"
  session; the same testing surfaced the patch-vs-level and bundled-map
  fixes, PRs #18/#19). Code live-verified (scripts/smoke_phase15.py: PASS
  10/10). Shipped: eos_rig module (fingerprint/diff/snapshot/impact/
  conflicts), per-endpoint snapshots in ~/.eos-mcp (EOS_MCP_SNAPSHOT_DIR),
  load_show rig_changes diff incl. cross-session, staleness probe on
  set_channels/create_scene/create_effect_cue (live cache reloads + re-diffs;
  ASCII cache warns), patch_fixture address-collision pre-flight + unmapped
  nudge, update_area_map tool (persists YAML, creates areas, offline), the
  eos-control "rigs change mid-production" section. Original task list:
  (a) **Persisted rig snapshot + diff on load**: `load_show` stores a patch
  fingerprint (channel → type/address/label) on disk and reports the delta vs
  the previous load — added / removed / retyped / readdressed channels —
  including across sessions ("what changed since Tuesday").
  (b) **Staleness check before capability-dependent writes**: before
  create_scene/fixtures_with-driven actions, one cheap live probe (patch count
  + spot-check of consulted channels) vs the cache; on mismatch warn "rig
  changed since load", reload, re-diff, THEN act. No subscriptions — pay one
  query exactly when correctness matters.
  (c) **Safe patching**: `patch_fixture` pre-flights the requested address
  range against existing fixtures' footprints (footprint from patch data);
  warn on collision + suggest the next free address.
  (d) **Area integration**: surface unmapped channels everywhere relevant
  ("chan 24 is in NO area — area-based looks will never include it") + new
  `update_area_map` tool (add/remove channels in an area, persist the YAML) so
  integrating a new instrument is one conversational step, not a file edit.
  (e) **Impact analysis**: report which existing cues (ASCII import + sandbox
  list) predate a fixture — it is dark in all of them — and offer to revisit
  those looks; lean on by-type palette inheritance (a new mover of an existing
  type picks up by-type focus/color palettes automatically — verified).
  (f) **Skill: "rigs change mid-production"** section in eos-control: reload-
  and-diff at session start; treat "I hung two more movers" as a trigger
  (reload → diff → ASK which areas the new instruments cover → update_area_map
  → offer to fold them into existing looks); never reason from an hours-old
  patch without the (b) check.
- [~] **Phase 16: Presets + ASCII cue-read fixes** (split into 16a + 16b).
  - [x] **16a Presets** — **SIGNED OFF 2026-06-16** by the owner (skill-driven
    manual test on Nomad). Code complete + live-verified 2026-06-13
    (scripts/smoke_phase16a.py: PASS 5/5; 392 tests). All keywords probed
    live first (scripts/probe_presets.py): (a) `list_presets` via
    `/eos/get/preset/*` (4-chunk base/channels/byType/fx — confirmed);
    (b) `record_preset` via `Record_Only Preset N # #` (Record_Only IS a
    real keyword; overwrite needs `# #` — confirmed) with label as its own
    command; (c) `apply_preset` (`<sel> Preset N #` — recall confirmed);
    Preset model + parse_preset_messages + ShowLoader.load_presets +
    show://presets; eos_console builders; skill preset workflow.
  - [x] **16b ASCII cue-read fixes** — **SIGNED OFF 2026-06-18** by the owner;
    code complete + **live-verified on Nomad 3.3.8**. The manual gate (real export of
    `scripts/setup_phase16b`) corrected two things the crafted unit tests had
    WRONG, now fixed: (a) `Chan` carries the FULL level state (moved channels
    appear in it too), so move/tracked must reconcile per channel —
    `_merge_cue_levels` (a duplicate previously shadowed the move); (b) block/
    assert/null/release flags live on **`$$Param <chan> <param>@<flag><value>`**,
    NOT on `Chan`/`$$ChanMove` — `_apply_cue_params` (`b`/`c` keep level + block;
    `a`/`n`/`r`/`k` drop). Live-confirmed on the export: move-vs-tracked dedup,
    custom `$$TimeUp/Down` + delay, use-default→`None`, `$$Follow` vs `$$Hang`,
    block (`$$Param 3 1@b255`) and assert (`$$Param 1 1@a255`). Null/Release have
    no direct channel command on this build (Syntax Error when probed) → covered
    by unit test vs the USITT banner format, not a live export. Permanent
    regression fixture `tests/fixtures/phase16b_cues.asc` + functional test
    `test_phase16b_real_export_every_form`; setup automated in
    `scripts/setup_phase16b.py` (only the ASCII export stays manual). Findings in
    `docs/eos-osc-findings.md`. 414 tests pass.
- [~] **Phase 17: Update-in-place + Cue Only / Track / Trace.** Code complete +
  **live-verified on Nomad 3.3.8** (scripts/smoke_phase17.py: cue_only keeps the
  change in-cue, track/trace track forward). **The `update_cue` tool stands and
  is reused** (it's the "save" op the tracking diagnostic offers), but the wider
  *tracking* approach it was part of was **reframed** — see the Tracking
  diagnostic phase below. Per the owner (2026-07-02): treat the tracking work as
  NOT signed off; the diagnostic is where tracking now lives.
  Shipped: (a) rule-5 probes (`probe_update_scope.py`, `probe_cue_only.py`) —
  cracked the long-standing "Cue Only" unknown: it is the **`cueonly` KEY**
  pressed mid-command, NOT a typed keyword (`Cue_Only #` → Syntax Error);
  `Track`/`Trace` ARE keywords (findings updated); (b) `eos_cmd`
  update_cue_command/update_cue_base + `update_cue(num, scope, list_num?)` tool
  — scope REQUIRED (Track/Cue-Only setup setting flips a bare Update), cue_only
  presses the key and CONFIRMS it registered via the per-user cmd echo before
  Enter (aborts rather than silently tracking), defaults to the sandbox list;
  (c) verification via the per-user echo + the live-level smoke; (d) eos-control
  skill maps NL intent → scope. Tests: 4 builder unit + 5 functional. Manual
  doc `docs/manual-tests/phase-17.md`, setup `scripts/setup_phase17.py`.
- [x] **Tracking diagnostic — opt-in "why is this light on?"** — **SIGNED OFF
  2026-07-09** by the owner (utterance-first manual test, attempt 2, after the
  same-day active-cue incident below was fixed). (Owner-directed
  reframe 2026-07-02; supersedes the abandoned proactive "Phase 17b"). A
  reactive diagnostic the user invokes when confused about a lit channel; it
  reads + reasons only (NEVER changes a level, NEVER records a cue), and the one
  step that flickers the stage (replaying cues to find the tracking origin) is
  two-phase + consent-gated. **Code complete + live-verified on Nomad 3.3.8**
  (scripts/smoke_diagnose.py: RESULT PASS — steady/tracking warned, trace finds
  origin + restores the starting cue, set-here vs tracking discriminated,
  not-lit short-circuits). Awaiting manual test + sign-off. Shipped:
  (a) rule-5 probe of the active-cue stream (`probe_active_cue{,2,3}.py`) —
  `/eos/out/active/cue/<list>/<num>` pushes on change AND on the initial
  subscribe after a fresh connect; no on-demand query exists (findings updated);
  (b) `EosClient.active_cue` cache (persistent handler, warmed at connect,
  survives reconnect); (c) `eos_diagnose.trace_origin` — pure backward-walk
  origin logic (exhaustive unit tests incl. inconclusive/unreadable cases);
  (d) `go_to_cue(time=)` for instant walk-back jumps; (e) `diagnose_channel`
  tool (module-level `_run_diagnose_channel`): symptom → movement → active cue →
  consent-gated backward trace → plain-language explanation + offered fix, honest
  about submaster/park/manual blind spots; (f) shared `_sample_channel` helper
  (inspect_channels refactored onto it); (g) eos-control skill "why is this light
  on?" section (plain-language, consent gate, live≠stored). Tests: 13 trace-logic
  unit + 4 functional + active-cue + go_to_cue builder. Manual doc
  `docs/manual-tests/tracking-diagnostic.md`, setup `scripts/setup_diagnose.py`.
  **2026-07-09 — first owner manual test FAILED; root causes found + fixed +
  live re-verified (smoke RESULT: PASS on the real user sequence).** The
  diagnostic claimed "no cue is running" on a console parked on 99/2. Three
  stacked wrong assumptions, all "verified" on 07-02 by a flawed probe and
  enshrined by crafted tests + the fake: (1) live `load_show` reported a false
  `cues: 0` (live loads never read cues → now `cues: null` + note); (2) the
  active-cue model was wrong — the console dumps state on TCP CONNECT (not on
  subscribe), and the bare `/eos/out/active/cue` is a completion-percent tick
  (NOT "no cue") that clobbered the freshly-warmed cache; (3) the cue stream is
  per-OSC-USER context — our first user-2 command re-emits user 2's EMPTY
  playback context over the desk's truth, and the connection stops seeing desk
  playback moves. Fixes: text-form-authoritative parser, new
  `EosClient.read_console_active_cue()` (throwaway listen-only connection reads
  the desk's cue from its connect dump — the only reliable on-demand read),
  diagnostic reads the desk on demand, unit test + FakeEosServer now replay
  CAPTURED traffic (incl. the per-user re-emission), smoke restructured to the
  real sequence (fresh session against a board someone else parked + honest
  no-cue branch). Probes `probe_active_cue4/5/6`; findings doc section
  rewritten; dev-skill rule 5 extended ("our own records are hypotheses —
  probes replicate the consumer's sequence; fixtures are captured, not
  crafted"). Still awaiting the owner utterance-first manual test + sign-off.
- [x] **Phase 18: Discrete timing + cue attributes** — **SIGNED OFF
  2026-07-11** by the owner (utterance-first manual test on Nomad, attempt 3
  after the two 2026-07-10 scene/operator fixes below). Code complete +
  **live-verified on Nomad 3.3.8** (scripts/smoke_phase18.py: RESULT PASS,
  13/13 — attributes land + read back, allfade state semantics, category
  reset, and BOTH whole-cue color time and the discrete color delay
  OBSERVABLY play back). Manual doc `docs/manual-tests/phase-18.md`, setup
  `scripts/setup_phase18.py`.
  Manual-test findings so far (both fixed same day): 2026-07-10 run 1 — the
  operator gated a stored-cue edit on the dark stage (skill + tool rule
  added: cue references resolve via list_sandbox_cues, never the stage);
  run 2 — the scene's color time was invisible because the cue held the same
  color the rig was parked on (a cue's color time shows only on a color
  MOVE) — scene redesigned to a guaranteed stored blue→amber move, smoke
  gained the whole-cue observable check that was missing.
  Branch `feat/phase18-timing`. Shipped:
  (a) rule-5 probes `probe_phase18{,b,c}` mapped every attribute by
  single-mutation chunk-diff — per-category Time/Delay keywords → args
  3/4 (Intensity, up; Delay is up-ONLY), 7/8 (Focus), 9/10 (Color), 11/12
  (Beam); bare `<Cat> Time #` RESETS; `Record ... Color Delay 8 # #` works
  inline; AllFade is a TOGGLE (arg 22); Scene → arg 28 / Notes → arg 27
  (spaces verbatim, terminal clauses); Link `Cue L/N Link Cue L/T #` → arg
  19, Loop → arg 23; `Chan N Color Time 4 Delay 3 #` accepted (stored
  per-channel, header-invisible). Findings appended.
  (b) eos_cmd builders (category time/delay, hang, link, loop,
  allfade_toggle, scene, notes, chan_category_time) + Cue model/parser
  extended to the full arg map (unit fixtures REPLAY the captured probe
  chunks).
  (c) Sandbox.update_attributes + update_sandbox_cue tool: category_times/
  category_delays (None = reset), up_delay, hang, link, loop, allfade as a
  TARGET STATE (read-toggle-verify — a blind toggle could invert intent),
  scene, notes; full readback in the result.
  (d) set_channels category_times/category_delays → discrete per-channel
  timing on the manual values (echo-verified), honest note that it's
  playback-only and unreadable over OSC; smoke verifies it OBSERVABLY
  (color wheels still moving in the delay window, landing on target).
  (e) eos-control skill: "designed timing" guidance + recipes (plain-language
  mapping; follow-vs-hang by the user's words).
  Remaining/deferred in-phase: cue-level block/assert setters (Block verified
  earlier; not yet exposed as a tool arg), cross-list link (unverified),
  scene-layer timing pass-through (create_scene_in_sandbox) — evaluate after
  the manual test.
- [x] **Phase 19: Cue hygiene — Record_Only / Sneak / Mark** — **SIGNED OFF
  2026-07-16** by the owner (utterance-first manual test on Nomad; step 4
  answered the premark open question: executes under desk GO after an
  AutoMark flip — findings updated). Code complete +
  **live-verified on Nomad 3.3.8** (scripts/smoke_phase19.py: RESULT PASS,
  12/12 — record_only keeps a sub-sourced level OUT of the cue while the
  hand-set level lands, both sneak forms observably restore, mark
  set/idempotent/clear read back). Manual test
  `docs/manual-tests/phase-19.md`, setup `scripts/setup_phase19.py` (run
  verified on Nomad). Branch `feat/phase19-cue-hygiene`. Shipped:
  (a) rule-5 probes `probe_phase19{,b,c,d}`: `Record_Only Cue # #` is real
  for cues; captures MANUAL data from ALL users (desk incl. — desk-safe) and
  EXCLUDES playback- and sub-sourced levels (deconfounded: fired in a fresh
  single-cue list; firing inside a populated list shows TRACKED state and
  proves nothing). Sneak verified in all four forms (targeted/bare ×
  timed/default); restores to the active cue's value, else out. Mark flag =
  cue GET arg 16 ('' ↔ 'm'), a TOGGLE like AllFade; reference form accepted
  (either operand order, flags the SUBJECT cue; target unreadable).
  (b) probes `probe_phase19{e,f,g,h,i,j}` on the premark: **no premark was
  observable under OSC-driven playback in six scenarios** (flag placement ×
  owned-zero × fire-address/Go_To_Cue × textbook lit→dark→returns) — open
  question whether it executes under desk-driven GO; the manual test's
  step 4 has the owner answer it at the desk. HAZARD found: `/eos/key/go_0`
  acts on the CONSOLE user's playback (never drive GO remotely). Stability:
  four transient OSC-service drops (~15-20 s self-recovery), trigger
  unidentified — findings note + tester guidance.
  (c) eos_cmd: `record_cue(record_only=)`, `sneak_command`,
  `cue_mark_toggle`; Cue model/parser: `mark` + raw `mark_flag` (arg 16).
  (d) Sandbox: `record_current(record_only=)`; `update_attributes(mark=)` as
  a TARGET STATE (read-toggle-verify, like allfade).
  (e) tools: `record_sandbox_cue(record_only=)` (default False — the
  fire-then-tweak loop records the stage AS-IS; the desk's manual data IS
  kept by record_only, verified), `update_sandbox_cue(mark=)` (honest
  description: flag verified, execution is the console's), new `sneak`
  tool (channels/area/time), `list_sandbox_cues` shows the mark flag.
  (f) eos-control skill: sneak in the preview loop ("end a preview politely"),
  record_only recipe, mark guidance that never claims the crawl is fixed
  until the user sees it; eos-syntax Sneak/Record_Only/Mark forms.
  Tests: 5 builder/parser unit + 4 functional (mark toggle state machine,
  Record_Only command, sneak tool forms) on captured chunks. Original task
  list: (a) record_only recording; (b) sneak as the polite preview-restore;
  (c) mark flag + AutoMark awareness.

## 2026-08-01 live-test backlog (in-the-round venue, real console)

The owner ran a full live session at a real theater in the round (first
real-board work beyond Nomad). Multicell strips, magic-sheet geometry,
decimal sub-groups, and venue-frame spatial language all surfaced as gaps;
findings captured in `docs/eos-osc-findings.md` (2026-08-01 sections;
venue-identifying details stay in user-local memory, per the same
directive that keeps venue files out of the repo). Tasks, in
recommended order (each ships as its own branch + PR under the standard
gate; UNVERIFIED console behavior goes through a rule-5 probe first):

- [~] **#6 Memorialize learnings + session artifacts** — findings/skill
  updates + parse_magic_sheet.py, probe_magic_sheet.py, backlog doc, and
  `docs/venue-setup.md` (per-venue setup guide). Owner directive during
  review: **venue-specific files (real magic-sheet exports, finished venue
  maps) never enter the repo** — they live under `~/.eos-mcp/`; the guide
  replaces them. **Merged** (PR #26; venue-reference scrub followed in
  PR #28).
- [~] **#5 Decimal sub-group loader fix** — code complete + **live-verified
  on Nomad 3.3.8** (probe re-run post-fix: loader returns all 8 groups incl.
  97.1/97.21/97.31; console restored to baseline). Awaiting manual test +
  sign-off. Shipped: (a) rule-5 probe `probe_decimal_groups.py` (decimal
  groups creatable/labelable over OSC; index enumeration serves them with
  the decimal verbatim in the reply address, same 2-chunk shape; direct get
  works; verbatim capture -> tests/fixtures/decimal_groups_capture.json);
  (b) `_GROUP_ADDR` widened + group numbers parse from the ADDRESS as float
  (the args-are-typed/address-is-authoritative rule from cues), Group.num /
  Show.group() / Area.groups / schema retyped, list_groups renders whole
  numbers as ints; (c) ASCII `$Group` accepts decimals; (d) 6 unit +
  functional tests REPLAYING the captured chunks; (e) manual doc
  `docs/manual-tests/decimal-groups.md`, setup `setup_decimal_groups.py`
  (run + cleanup verified live). Branch `fix/decimal-groups`.
- [~] **#2 Venue config in AreaMap schema** — code complete, awaiting
  manual test + sign-off. Shipped: (a) `VenueConfig` on `AreaMap` — `form`
  (proscenium/thrust/round, validated), `orientation` (plain-language plan
  anchor), `plan_edges` (top/bottom/left/right → what lies that way, in
  the same normalized frame as bbox/polygon), `vantages` (named viewpoints
  with `looks_toward`); all optional, existing maps stay valid; JSON
  schema updated. (b) `update_area_map` PRESERVES venue_config across
  rewrites (functional test proves it — the durable home for facts that
  used to die as comments), description updated. (c) `list_areas` /
  `load_area_map` / `show://areas` serve the frame + a plain `summary()`;
  a map with no venue_config gets a warning that directional language is
  unanchored. (d) eos-control sweep guidance reads the frame as DATA and
  asks "left as seen from where?" in non-proscenium rooms with no vantage.
  (e) example map gains a proscenium block (incl. the house-left =
  actors'-stage-right trap, documented); venue-setup.md step 4 rewritten
  onto the real fields. Tests: 8 model/round-trip units + 2 functional;
  479 total pass. Manual doc `docs/manual-tests/venue-config.md`, setup
  `scripts/setup_venue_config.py` (pure file setup; run verified). Branch
  `feat/venue-config`. Pure-software phase — no OSC claims, no probe
  needed (rule 5 not triggered).
- [~] **#3 Magic sheet XML → geometry importer** — code complete +
  validated against a REAL venue export via the actual tool path (26
  areas with geometry matching the hand-curated original; 93 decimal
  sub-segments — the generic parent rule found quadrant sub-groups the
  old hardcoded filter missed; persistence + honest warnings verified;
  venue data stays local). Shipped: (a) `eos_magic_sheet` module (pure
  parse/build/apply functions, largest-shape + legend-chip guard,
  map-derived group→area mapping); (b) `import_magic_sheet` MCP tool on
  the shared `_persist_area_map` path (bundled-template redirect +
  venue_config preservation inherited); CLI script now a thin wrapper;
  (c) rule-5 probes: magic sheet CREATE/LABEL/DELETE work over OSC
  (`Magic_Sheet N #` — "UI-only" narrowed again); item placement has no
  command form found — drawing + export stay the only manual steps;
  (d) 6 pure-geometry unit tests + capture-replay tests that SKIP loudly
  until the fixture lands; (e) manual doc + setup script (groups incl.
  decimal 98.1 + empty sheet 95 created over OSC, run verified).
  **Deferred to task #10** (owner, 2026-08-02): the generic Nomad fixture
  capture (2-min draw + export) that activates the replay tests. Branch
  `feat/magic-sheet-import`.
- [x] **#4 Key/display MCP tool** — **SIGNED OFF 2026-08-02** by the owner
  (utterance-first manual test on Nomad: stuck-screen recovery, patch/
  color-picker requests incl. the honesty path on OSC-silent tabs,
  own-context isolation, no-playback spot-check). Code complete +
  live-verified on Nomad 3.3.8. Shipped: (a) rule-5 probes
  `probe_key_display{,2,3,4,5}.py` (round 1 accidentally ran as the
  CONSOLE user — EosClient defaults user=None, only mcp_server passes 2;
  kept as a replicate-the-consumer lesson). Findings: display prefix
  echoes on the per-user cmd address ON CHANGE ONLY ('LIVE: '/'BLIND: '/
  'Patch Channel: '; idempotent presses silent; no passive query found);
  `Tab N #` silently REINTERPRETED as `Chan N #` (and evades
  newcmd-verify when the reinterpreted keyword collides with a recent
  command — blind spot recorded in Outstanding issues); tabs open via the
  held-[Tab]+digits gesture and focus lands on the CONSOLE's visible
  screen regardless of sending OSC user (only Patch/tab 12 announces
  itself; tab 27 is OSC-silent); /eos/user/-1 key live|blind moves the
  desk, observable on the un-prefixed cmd echo. (b) `EosClient.
  set_display()` (live/blind/patch; own context by default,
  console_screen=True for the desk; echo-verified tri-state — None means
  "no change observed", never success) + `EosClient.open_tab()` (held-tab
  gesture; honest None for OSC-silent tabs) + `_console_key()`; display
  names validated so GO can NEVER be sent. (c) MCP tools `set_display` +
  `open_tab` (operator-screen scope stated in results; honest notes).
  (d) FakeEosServer `emulate_displays()` replaying the CAPTURED echoes;
  12 unit/functional tests (novice-utterance framing), 506 total pass.
  (e) eos-control "Console screens and tabs" section (whose display,
  verified-only claims, ask-the-human for silent tabs, never fire
  playback to fix a display); eos-syntax tab-gesture + Tab-is-not-a-
  keyword trap. (f) manual doc `docs/manual-tests/key-display.md`, setup
  `scripts/setup_key_display.py` (dogfoods the new methods; run verified
  live). Branch `feat/key-display-tool`.
- [x] **#1 Multicell cell-aware tooling** — **SIGNED OFF 2026-08-02** by
  the owner (utterance-first manual test on Nomad: half-stuck-on bar
  diagnosed per-cell, cell color sets, latching guidance, cleanup). Code
  complete + live-verified on Nomad 3.3.8 (scripts/smoke_multicell.py
  through the REAL tool surface: RESULT PASS 12/12). Shipped:
  (a) rule-5 probes `probe_multicell{,2,3}.py` — **DISPROVED the recorded
  "no per-cell readback" fact** (rule 5 / verified-facts-are-hypotheses in
  action): selecting a cell streams THAT cell's params on the implicit
  output (active/wheel + color/hs; active/chan text flips to the
  `Fixture_Internal_Parts ..._Pixel` part); a nonexistent cell — incl.
  Cell 1 on any non-multicell channel — errors `Channel List is Empty`,
  so probing doubles as DETECTION and count discovery; `Cell 0` = master;
  `Chan 96.3` aliases Cell 3; the Cell clause spans multi-channel
  selections; Hue/Sat works on cells; master Intens is an INDEPENDENT
  param (the lies-at-0 trap reproduced + refined); fresh cells home at
  100; the venue personality resolves from the Nomad library. Verbatim
  captures → tests/fixtures/multicell_capture{,2,3}.json. (b)
  `set_channels(cells=)` via ChannelSet.cells + format_cell_selection
  (color rides the cell clause; latching note in the result). (c)
  cell-aware `inspect_channels`: auto-detects multicell, walks cells
  (carrying wheel state — the stream emits changes only), reports
  per-cell intensity/color + cell_count + the master-readback warning;
  `cells=false` opt-out, `cells=[...]` targeted. `_sample_cells` helper.
  (d) FakeEosServer `emulate_multicell()` replaying the captured shapes
  (change-only emission, rejection, master independence); 11 unit/
  functional tests (utterance-first: "why does the bar look half stuck
  on?"). (e) eos-control multicell section rewritten onto the tools;
  eos-syntax per-cell readback facts; findings "Per-cell readback FOUND"
  section. (f) fix: patch_fixture readback normalizes underscores vs the
  console's spaced names (false `patched: False` on multi-word models).
  (g) manual doc `docs/manual-tests/multicell.md`, setup
  `scripts/setup_multicell.py` (+ --cleanup; run verified live). Branch
  `feat/multicell-tooling`.
- [~] **#7 Theater onboarding** — code complete, awaiting manual test +
  sign-off (unblocked by #2 + #3 + #9, all merged). Per the owner's
  onboarding-reshape directive: a NEW fourth product skill,
  **eos-onboard** — a one-time guided commissioning CONVERSATION (never
  a document to follow, nothing to pre-write or copy) that takes a
  fresh install + unfamiliar venue to the complete local kit. Shipped:
  (a) `skill/eos-onboard/SKILL.md` — ground rules (owner is the sensor;
  never expect pre-organization; everything revisitable; plain language;
  facts-not-design for house rules; offline consent) + the 8-phase flow:
  preconditions (venue_guidance absence = the new-venue signal) →
  exhaustive discovery (console contents seed the questions; groups are
  gold) → areas/geometry via the spatial ladder (magic-sheet import
  preferred, described placement honest fallback; bundled-example map
  treated as unconfigured) → venue frame Q&A → tags/contexts Q&A →
  house rules Q&A → derived rig tests (warn + consent, light each area,
  owner reports, correct + re-test, sneak politely) → wrap-up; rerun
  EXTENDS never clobbers (rig_changes diff leads). (b) installers ship
  the fourth skill (both platforms; run verified — installed locally);
  (c) test_skill.py guards eos-onboard (frontmatter + all 22 referenced
  tools exist + are named in the skill; 10 pass); (d) README owner path
  rewritten around "say: help me set up my theater"; install.md first
  run points new venues at onboarding; venue-setup.md marked as the
  reference behind the guided path. (e) manual doc
  `docs/manual-tests/onboarding.md` (owner-roleplay commissioning incl.
  the deliberate-wrong-answer correction check), setup
  `scripts/setup_onboarding.py` (stash/restore the venue kit
  non-destructively; run verified). Pure skill/docs phase — every tool
  it drives was verified in earlier phases (no new OSC claims). Branch
  `feat/onboarding`.
- [x] **#11 Area semantics — tags + programming contexts** (added
  2026-08-02 after the clean-room wave experiment: a context-free agent
  excluded the venue's LED strips from a C→A wave as "audience-wall
  scenery" — unlabeled semantics produce confident wrong guesses).
  **Merged 2026-08-02** (PR #32) after the owner's facts-not-design
  ruling below. Shipped: Area.tags (free venue vocabulary) +
  Area.geometry_source (spatial-knowledge-ladder provenance:
  magic_sheet/augment3d/described); VenueConfig.contexts (venue-named
  rules over tags: include_all/include_tags/exclude_tags/
  include_untagged) + default_context (validated, auto-activates on load
  AND on declaration); set_programming_context tool; context annotations
  everywhere (list_areas in_context per area; resolve_area/set_channels/
  create_scene/apply_effect/create_effect_cue warn-not-block when a NAMED
  area is out of context — explicit naming always wins, nothing silent);
  update_area_map extended (tags/aliases/coarse center-or-bbox geometry
  with "described" provenance) + new update_venue_config tool — the
  persistence layer onboarding (#7) answers flow through; schema, example
  map, eos-control (ladder: magic sheets PREFERRED, described placement
  helps especially in vantage language, always revisitable; context
  behavior; ask-don't-assume + offer-to-save), venue-setup.md. Tests: 9
  semantics unit/functional (494 total pass). Acceptance re-run of the
  wave experiment on a tagged map: house/perimeter exclusions now
  DATA-grounded (cited the context, not a guess), no role hallucination
  on the strips (surfaced them as a design option instead) — but with
  questions forbidden by the experiment prompt, automatic strip inclusion
  did not occur — and the owner RULED (2026-08-02, the facts-not-design
  principle): the system's job is complete faithful facts (the area
  asked for, its instruments, their capabilities, their geometry,
  presented well); participation in a look is a PER-LOOK design decision
  that stays with the designer. The question with facts in hand IS the
  end-state; no auto-include preferences anywhere (#9 guidance and #12
  membership carry operational facts only, never standing creative
  selections). Skill updated accordingly. Branch `feat/area-semantics`.
- [~] **#9 Per-theater skill customization** (added 2026-08-02, owner
  directive) — theaters vary beyond anything we can encode; devise the
  mechanism for THEATER OWNERS (the setup people, not designers) to write
  venue-specific guidance that the skills PRIORITIZE over our generalities
  whenever the two conflict, stated prominently in the README and the main
  skills. Owner content lives outside our skill files (survives updates;
  same venue-files-stay-local rule). Extends the venue-agnostic principle
  from DATA (area map, #2) to GUIDANCE. Feeds #7.
  **SIGNED OFF 2026-08-02** by the owner (utterance-first manual test:
  fresh-venue offer, capture, the restart PRIORITY test, removal, the
  creative-selection refusal; the doc's cleanup command was cmd.exe
  syntax in a PowerShell world — fixed, cleanup done manually). Cold-start design
  (owner question 2026-08-02): there is deliberately NO template to copy
  — the read/write MECHANISM ships here, absence is self-announcing
  (connect_console surfaces "no venue guidance — offer to capture house
  rules"), and the guided creation ceremony belongs to onboarding (#7).
  Shipped: (a) `eos_guidance` module — dated one-line rule bullets under
  a self-describing header (facts-not-design guard stated in the file);
  add/remove/read pure file ops; (b) `settings.resolve_guidance_path()`
  (`EOS_MCP_GUIDANCE_PATH`, default `<snapshot_dir>/venue-guidance.md` —
  venue files stay local); (c) `update_venue_guidance` tool (add /
  remove_containing — "remember for this theater…" / "forget the rule
  about…"), works offline; (d) served EVERYWHERE a session starts:
  `connect_console` result carries `venue_guidance` (full content +
  "these OVERRIDE the skills' generalities" note, or the explicit
  new-venue absence note) + `venue://guidance` resource; (e) eos-control
  gains the prominent "THIS theater's house rules override this skill"
  section (venue wins on conflict; absence → offer; operational facts
  ONLY, never standing creative selections — refuse kindly per
  facts-not-design) + workflow step 1 note; README owner section
  rewritten (house rules named a first-class venue file); venue-setup.md
  step 6. Tests: 5 module unit + 4 functional (utterance-first: fresh
  venue offer / remember-then-new-session-sees-it / forget-the-rule).
  Manual doc `docs/manual-tests/venue-guidance.md` (incl. the priority
  test: a fresh session must refuse sub 1 citing the venue's own rule,
  and the 1.6 creative-selection refusal), setup
  `scripts/setup_venue_guidance.py` (state/stash/restore; run verified).
  Pure-software phase — no OSC claims, no probe (rule 5 not triggered).
  Branch `feat/venue-guidance`.

**Parked/stretch additions noted during the scan** (not scheduled): multipart
cues, park/unpark (NB `/eos/addr/N=level` parks by design), Select_Active/
Select_Manual + Query, group *recording* (persist YAML areas as console
groups), show-file save after promote, Make Null/Manual/Absolute, direct
`/eos/chan` addresses as a command-line bypass for hot paths,
highlight/lowlight/channel-check, color paths, staging mode (research spike —
interacts with "Record requires Live"). `/eos/subscribe` notify feeds were
considered for rig-change detection and **rejected** (2026-06-12) in favor of
the offline snapshot-and-diff model in Phase 15 — do not resurrect push-based
detection without an explicit owner decision.

## 2026-11-04 handoff cleanup (branch `chore/handoff-cleanup`)

Owner directives 2026-11-04, after reviewing what stands between this repo
and a second theater:

- **Deployment assumption, going forward: Claude Code + eos-mcp on one
  laptop on the same network as the console, stdio transport.** The HTTP /
  OAuth / tunnel transport and the BYOD phone plan stay parked (docs
  marked accordingly; `docs/install.md` rewritten to the single topology).
- **The in-the-round venue session of 2026-08-01 IS the first real
  onboarding** (the owner's term for it). Its venue kit lives in
  `~/.eos-mcp/` on the owner's laptop (area map with magic-sheet geometry,
  the sheet export, the rig snapshot keyed by the console's address and
  port 3032); its notes are the 2026-08-01 backlog above,
  `docs/eos-osc-findings.md` "Real-console connection facts" + multicell +
  decimal-group + magic-sheet sections, and `docs/manual-tests/phase-13.md`.
  Venue-identifying details stay out of the repo (standing directive).
  The eos-onboard SKILL itself (merged after that session) has still not
  been exercised end to end; it now carries that session's lessons.
- **eos-onboard skill fixed** from the real-venue lessons: connect step
  tries port 3032 then 9000 (real consoles vs the Nomad default) instead
  of asserting 9000; the "TCP connects but no ping reply = OSC TX dropped
  by a show load" trap; same-network-laptop precondition; decimal
  sub-groups and multicell bars called out in discovery; magic-sheet
  export path spelled out.
- **Pre-publish hygiene:** `LICENSE` (MIT) added; ETC unaffiliation +
  trademark note in the README; install guide lists all four skills;
  stale attribution lines, absolute dev-machine paths, and the
  pre-import-tool "magic sheet geometry unavailable" claims cleaned up;
  README status paragraph brought up to date; `CLAUDE.md` active-focus
  section refreshed.

Still open before a second theater (unchanged by this cleanup): the
eos-onboard skill's own manual test (`docs/manual-tests/onboarding.md`,
Nomad) plus the unsigned Nomad tests for venue config, magic-sheet import,
and decimal groups; `scripts/acceptance.py` has never run on a real
console; a proscenium venue has never been mapped; packaging is
clone-and-venv (Phase 20/21 in PR #37's roadmap).

## Sub-task log

<!-- one line per commit: YYYY-MM-DD <short-sha> <conventional-msg> -->
- 2026-06-05 74f3a13 chore: scaffold eos-mcp project (Phase 0)
- 2026-06-05 87daae9 feat(osc): EosClient async TCP client with OSC 1.0 framing
- 2026-06-05 0ab8f22 feat(probe): runtime capability probe for /eos/get/* query families
- 2026-06-05 526d75d feat(mcp): FastMCP app with connect/disconnect/ping/probe tools
- 2026-06-05 a84df7f docs: phase 1 manual test walkthrough + PROGRESS update
- 2026-06-05 c2e9b35 docs(progress): record Phase 1 commit hashes
- 2026-06-05 95d85f1 fix(osc): default to port 9000 to avoid Eos native protocol on 3032
- 2026-06-05 570a737 docs: sync README, eos_osc docstrings, and PROGRESS to port 9000 default
- 2026-06-05 6f8b4c1 docs(manual-test): require OSC TX enabled; fix smoke script SyntaxWarning
- 2026-06-05 b458943 docs(manual-test): use claude mcp add CLI in step 4
- 2026-06-05 71be9ca chore(progress): sign off Phase 1 and open Phase 2
- 2026-06-05 bf656ca feat(show): typed Show model + ShowLoader for patch and groups
- 2026-06-05 ac3f07c feat(mcp): load_show / list_channels / list_groups / query_patch + resources
- 2026-06-05 3524439 docs: phase 2 manual test walkthrough + smoke_phase2
- 2026-06-05 011adf9 feat(scripts): expand phase 2 setup to also create groups
- 2026-06-05 1230c7d docs(probe): document that Type assignment over OSC is not possible
- 2026-06-05 7d916bf docs(skill,phase-02): real Eos 3.x patching UI + troubleshooting
- 2026-06-06 14ed288 docs: sign off Phase 2, Augment3D -> stretch goal, open Phase 3
- 2026-06-06 afe350e feat(ascii): USITT ASCII parser + Cue models, validated vs real export
- 2026-06-06 060880b feat(mcp): load_show(ascii_path), diff_ascii tool, show://cues resource
- 2026-06-06 ce5558e docs: phase 3 manual test + smoke_phase3
- 2026-06-06 4dfd9b9 docs(progress): sign off Phase 3, open Phase 4
- 2026-06-06 bdec967 feat(spatial): area map model, loader, and resolver (YAML/JSON)
- 2026-06-06 12a9c3e feat(mcp): area-map tools + show://areas resource + list_channels(area=)
- 2026-06-06 b7eb157 docs: phase 4 manual test + smoke_phase4
- 2026-06-06 7c23e48 chore: remove stray commit-message temp file
- 2026-06-06 e5aa230 feat(spatial): palette loading + name-inference resolver (Phase 5)
- 2026-06-06 025c443 feat(test-rig): reusable mixed-rig show file + Phase 5 setup/diagnostics
- 2026-06-06 (pending) docs: phase 5 manual test + PROGRESS
- 2026-06-07 842490c fix(sandbox): ensure Live display before record and channel sets
- 2026-06-08 (pending) feat(scene): capability-aware natural-language scene tool + prompts (Phase 9)
- 2026-06-08 1521771 feat(http): Streamable HTTP transport + static bearer auth (Phase 11a)
- 2026-06-08 20854a1 feat(http): OAuth 2.1 + PKCE provider for Claude.ai connector (Phase 11b)
- 2026-06-08 (pending) docs(phase11): Cloudflare Tunnel guide, server.env.example, smoke (Phase 11c)
- 2026-06-08 (pending) feat(skill): eos-control workflow skill + install docs + skill guards (Phase 12)
- 2026-06-08 (pending) feat(acceptance): real-board safety/acceptance harness + doc (Phase 13)
- 2026-06-09 (pending) fix(osc): auto-reconnect + honest failure (no phantom successes on a dropped link); parse cue follow time
- 2026-06-10 (pending) feat(effects): effects subsystem (built-in library 901-918) + list/apply/create_effect_cue tools + eos-effects skill
- 2026-06-10 (pending) feat(effects): create_effect over OSC (copy built-in or create typed blank) + ETC common-effect recipes in skill
- 2026-06-10 (pending) feat(effects): edit_effect over OSC (scale/rate/time/duration/attributes + parameters/actions) — corrected "edit is UI-only"
- 2026-06-10 (pending) feat(effects): step-based create over OSC via softkey; skill tries built-ins first; verified custom absolute color chase
- 2026-06-10 (pending) feat(patch): fixture-type assignment WORKS over OSC (patch_fixture/unpatch_fixture) — corrected the project's biggest wrong assumption; step chase content also works over OSC
- 2026-06-10 (pending) feat: re-tested 4 assumptions (all wrong) — Augment3D XYZ, step on-state, intensity palettes, magic sheets all reachable over OSC; added submaster + macro tools and a generic params dict on set_channels
- 2026-06-10 (pending) feat(verify): inspect_channels (the skill's eyes — live per-param values + movement) + edit_effect parameters/actions primitives + general verify-and-correct loop in the skill
- 2026-06-10 (pending) fix(robustness): codebase review (3 subagents + self) for "assume success" — command-echo verification (EosClient.newcmd raises on console rejection; routed promote/record/fire/clear/palette/macro/sub/raw through it); list_cues/_read_named_list raise on partial reads (overwrite/false-empty fixes); patch_fixture AND-match; skill verify-the-cue + color/truncation caveats + §10 contradiction fix
- 2026-06-11 (pending) fix(confirm): overwrite-confirm (`# #`) on Record Cue / Copy_To / Record Sub / Effect Copy_To — re-record & promote-onto-occupied silently no-op'd at "Please Confirm" while Label/Time mutated the stale cue (probed + fixed + live-verified 5/5 via scripts/verify_confirm_fix.py); sub record/label split (inline Label swallows the confirm `#`); label sanitize; down-only cue time (`Time Down <n>`); loader timeout guards (silence ≠ empty: get_patch/load_* raise, palette/fx skips surface as load_show warnings); patch/unpatch readback + cached-show sync; effects cache upsert + fractional read fix; record_sub verified; patch_fixture warnings list; bounded FakeEosServer teardown (pre-existing Windows teardown hang, reproduced on clean main)
- 2026-06-11 (pending) docs(skill): consistency fixes from the skills-vs-code audit (edit_effect step-content description, eos-syntax Augment3D XYZ, scene layer keys, undocumented tools, test_skill guard lists) — PR #8
- 2026-06-11 (pending) docs(findings,roadmap): externally-sourced 3.x OSC pitfalls appended to eos-osc-findings.md (to be locally verified before relied on); Phase 14-18 roadmap documented in PROGRESS (user isolation -> presets -> update/trace -> discrete timing/attributes -> cue hygiene) — NOT started, awaiting owner go-ahead
- 2026-06-12 (pending) test(probe): Phase 14 probes — per-user newcmd/echo/keys/display/implicit-output, softkey-to-console-user binding, /eos/user/-1 alias, reinterpretation hazard (Frobnicate→Chan), record-from-Blind errors
- 2026-06-12 (pending) feat(osc): dedicated OSC user routing (EOS_MCP_OSC_USER, default 2) + per-user echo verify with reinterpretation/pending-confirm detection + connect/close race fixes (Phase 14)
- 2026-06-12 (pending) fix(show): accept suffixless direct-get patch sub-chunks — live notes/Augment3D XYZ no longer dropped (Phase 14e)
- 2026-06-12 (pending) docs(phase14): manual test doc, findings, verify_phase14 (live 8/8), PROGRESS
- 2026-06-12 (pending) fix(skill): the console is SHARED — found in owner's Phase 14 manual test: the user-Claude "corrected" a level the designer set at the desk (dimmer 1 → 50) back to full before recording. Skill + record_sandbox_cue description now codify: desk changes are deliberate, verification checks YOUR action right after acting (never re-asserts stale intents), and "record this scene" records the live state AS-IS
- 2026-06-12 (pending) feat(sandbox): update_sandbox_cue — owner found "change that fade to 1 second" had no tool (assistant churned between live-fade set_channels(time=) and re-firing at the stored time); new property-edit tool (label/up/down/follow, never re-records, refuses missing cues pre-send, readback-verified) + skill guidance contrasting live time vs cue time; live-verified the exact scenario (5.0 console default → 1.0)
- 2026-06-12 (pending) feat(rig): Phase 15 — eos_rig (fingerprint/diff/snapshot/impact/conflicts) + load_show rig_changes + pre-write staleness probe with live reload + patch_fixture collision pre-flight + update_area_map + skill "rigs change mid-production"; live smoke 10/10 on Nomad
- 2026-06-13 (pending) fix(patch/level): owner found the skill conflated patch (fixture) with live level — unpatching chan 62 left it at 75% and the skill churned. unpatch_fixture now reports residual live_level + warns (patch vs level are orthogonal) + release_level option; get_patch retries the flaky bare empty-slot reply (was crashing the unpatch readback via the silence-guard); skill "patch vs level are different things" section. Live-verified 6/6 (scripts/verify_patch_vs_level.py)
- 2026-06-13 (pending) feat(presets): Phase 16a — presets over OSC (probed live: 4-chunk get, Record_Only + `# #` overwrite confirm, recall, delete). Preset model + parse_preset_messages + ShowLoader.load_presets; list_presets/record_preset/apply_preset tools + show://presets; eos_console preset builders; skill preset workflow. Live smoke 5/5 (scripts/smoke_phase16a.py)
- 2026-07-09 (pending) probe(phase18): per-category timing + cue-attribute arg map by single-mutation chunk diff (probe_phase18{,b,c})
- 2026-07-09 (pending) feat(phase18): designed timing + cue attributes — eos_cmd builders, Cue parser arg map, update_sandbox_cue category times/delays + hang/link/loop/allfade/scene/notes, set_channels discrete per-channel timing; live smoke 12/12
- 2026-07-11 (pending) docs(phase18): owner sign-off; manual-doc fixes (13 smoke checks, explicit dark-stage post-setup state)
- 2026-07-11 (pending) probe(phase19): Record_Only cue semantics (manual-only, all-users, no sub/playback bleed — deconfounded from tracking), Sneak all forms, Mark arg-16 toggle + reference form; premark NOT observable under OSC playback (6 scenarios) — desk-GO question for the manual test; /eos/key/go_0 console-user hazard; OSC-service transient drops noted
- 2026-07-11 (pending) feat(phase19): cue hygiene — record_only recording, sneak tool, mark flag as verified state; skill preview-loop + honesty guidance; smoke 12/12 live
- 2026-07-16 (pending) docs(phase19): owner sign-off 2026-07-16; premark desk-GO answer (executes after AutoMark flip) recorded in findings + manual doc + PROGRESS
- 2026-11-04 (pending) chore(handoff): MIT LICENSE, single-laptop install guide, eos-onboard real-console connect fixes, doc hygiene
- 2026-06-13 (pending) fix(area-map): update_area_map no longer clobbers the bundled example template (a session had stripped its comments + edited the repo-tracked file) — edits to the bundled map redirect to a user copy under the snapshot dir, the template is left untouched, and the result/skill relay where it saved + EOS_MCP_AREA_MAP_PATH guidance

## Outstanding issues / TODOs

- **newcmd verify blind spot (found 2026-08-02, key-display probes):** a
  silent REINTERPRETATION whose resulting first keyword collides with a
  recently sent legitimate command is classified as a stale echo and slips
  through (`Tab 12 #` → `Chan 12 #` right after `Chan 1 Label ...`).
  First-keyword granularity was chosen for late-echo tolerance; tightening
  it needs a design pass (full-text normalization vs `At`→`@`/number
  reformatting), not a quick patch. Recorded in eos-osc-findings.md.
- Confirm Eos 3.2 USITT ASCII fixture for pylux parser compatibility (Phase 3).
- Verify Claude.ai connector `/.well-known/oauth-authorization-server` expectations (Phase 10).
- ASCII parser gaps (from 2026-06-11 review, not yet fixed — scheduled in Phase 16): `$$ChanMove` cue records (intensity *moves*) unparsed; block/assert/null level prefixes (`b127`, `n0`…) parse as 0.0; `$$TimeUp/Down` "use default" flag ignored; `$$Hang` conflated with Follow. Matters for reading real shows' cues from export.
- ~~Live patch GET sub-chunk format mismatch~~ — CONFIRMED + FIXED in Phase 14 (parser accepts both suffixed and suffixless forms; live XYZ readback verified).
- ~~`newcmd(verify=True)` first-echo correlation race~~ — FIXED in Phase 14 (per-user echo correlation + reinterpretation/pending-confirm detection).
- ~~`connect()`/`close()` reconnect races~~ — FIXED in Phase 14 (serialized on the reconnect lock; no zombie link after close).

## Stretch goals (deferred)

- **Augment3D XYZ spatial reasoning** — parser + model exist and are unit-tested, but profile assignment (`+3D` fixtures) is a CIA-only UI op with no OSC path and the Augment3D editor UX is painful. Re-enable the resolver's XYZ hit-test branch when a show with real `+3D` fixtures + positions is available. See plan file "Stretch goals".
- ~~**Magic sheet shape geometry**~~ — DONE 2026-08-01 via the console's magic-sheet XML export (`import_magic_sheet`, backlog #3); OSC/ASCII still carry no geometry.

## Manual test sign-off

<!-- Phase N manual test: signed off YYYY-MM-DD (or: pending) -->

- Venue-guidance manual test (backlog #9): **signed off 2026-08-02** —
  owner drove the utterance-first session per
  `docs/manual-tests/venue-guidance.md`; the restarted-session priority
  test and the facts-not-design refusal both held. Cleanup-doc fix: the
  remove command was cmd.exe-only; now PowerShell-first.
- Multicell manual test (backlog #1): **signed off 2026-08-02** — owner
  drove the utterance-first session on Nomad per
  `docs/manual-tests/multicell.md` (smoke 12/12, half-stuck-on bar
  answered with per-cell facts not "dark", cell color sets verified
  per-cell, latching explained plainly with the explicit-zeros offer,
  cleanup).
- Key/display manual test (backlog #4): **signed off 2026-08-02** — owner
  drove the utterance-first session on Nomad per
  `docs/manual-tests/key-display.md` (stuck-screen recovery via
  set_display console_screen, open_tab patch verified / color picker
  honest-silent, per-user isolation while setting levels, playback keys
  unreachable).
- Phase 19 manual test: **signed off 2026-07-16** — owner drove the
  utterance-first session on Nomad (targeted sneak, record_only vs the
  sub-held wash, list self-check, mark flag + honesty check, cleanup).
  Step 4 desk observation: premark executed under desk GO **after flipping
  Setup > AutoMark** (initially crawled); flag-vs-AutoMark attribution
  remains open since the initial AutoMark state wasn't captured. Recorded
  in `docs/eos-osc-findings.md` "Cue hygiene".
- Phase 18 manual test: **signed off 2026-07-11** — owner drove the
  utterance-first session on Nomad (split timing, plain-language delay, hang,
  scene+notes, reset, discrete per-channel timing, cleanup). Two earlier
  attempts (2026-07-10) failed and produced same-day fixes: stored-cue edits
  gated on the dark stage (cue references now resolve via list_sandbox_cues),
  and a color time invisible without a stored color MOVE (scene redesigned
  blue→amber). Setup-verification note from the sign-off run: the setup ends
  with the stage deliberately DARK (cues are stored data) — the manual doc
  now states the expected post-setup state explicitly so a dark rig isn't
  read as a failed setup.
- Tracking diagnostic manual test: **signed off 2026-07-09** — attempt 1 the
  same day FAILED (the diagnostic claimed "no cue is running" on a parked
  console) and was root-caused to three stacked wrong "verified" assumptions
  (false live cue count; connect-dump/bare-tick active-cue model; per-OSC-user
  cue context) — all fixed, re-verified live (smoke 9/9 on the REAL user
  sequence), and the owner's utterance-first session then passed. See the
  phase entry and `docs/eos-osc-findings.md` "Reading the ACTIVE cue".
- Phase 0 manual test: N/A (no runtime artifacts yet)
- Phase 1 manual test: signed off 2026-06-05
- Phase 2 manual test: signed off 2026-06-06 (verified live via MCP tools: 9 channels, 3 groups, labels + channel-lists correct, query_patch found/not-found both correct). Augment3D XYZ deferred to stretch goal.
- Phase 3 manual test: signed off 2026-06-06. Parser verified correct three ways — ASCII export, live OSC query, and the bundled fixtures all agree. (Note: the show's channels are genuinely all Generic Dimmer profiles; "Lustr"/"Mover" are labels only, since fixture-type assignment needs the {Type} softkey UI we can't drive over OSC. The parser correctly reads real personalities when present — see test_cues_fixture_personalities.)
- Phase 4 manual test: signed off 2026-06-06. (Pure-software phase. Resolver verified end-to-end against the real show: USR→[10,11,12], E3→[1,5,10,20].)
- Phase 5 manual test: signed off 2026-06-07. (Imported a custom mixed rig with movers, recorded focus/color palettes over OSC, and palette-name inference resolved DSC/USR/E3 to mover channels. Reusable `config/test_theater.asc` provides movers+LED for any theater.)
- Phase 6 manual test: signed off 2026-06-07.
- Phase 7 manual test: signed off 2026-06-07.
- Phase 8 manual test: signed off 2026-06-08 — see `docs/manual-tests/phase-08.md`.
- Phase 9 manual test: signed off 2026-06-08 — see `docs/manual-tests/phase-09.md`. (Incl. overwrite fix: cue count read no longer returns false 0 on timeout, so scenes append reliably.)
- Phase 16a manual test: **signed off 2026-06-16** — owner verified the preset workflow (list / record / apply; the preset lands at the requested number) skill-driven on Nomad. (Surfaced a stale-server gotcha: a long-lived stdio MCP process keeps its startup tool set until a FULL restart — the editable install reloads from src only on process start, not on reconnect/`/clear`. A run before the restart fell back to a bare `Record Preset` and Eos auto-assigned the next free slot.)
- Phase 15 manual test: **signed off 2026-06-13** — owner ran the skill-driven rig-evolution session; the same testing surfaced (and got fixes for) the patch-vs-level confusion (#18) and the bundled-area-map clobber (#19).
- Phase 14 manual test: **signed off 2026-06-12** — owner ran the co-typing check during a dual-Claude session: the half-typed desk command survived MCP traffic (operator isolation held). The same session battle-tested the day's fixes end to end (re-record, fade-time edit via update_sandbox_cue, fire-at-cue-time preview).
- Phase 12 manual test: **signed off 2026-06-12** — owner-driven dual-Claude session on Nomad ("worked flawlessly"): a separate Claude Code instance acting as the end user drove the installed eos-control/eos-effects skills through connect → rig understanding (areas/capabilities) → scene build + preview → iterate (re-record same cue, deeper orange; down-only fade) → rainbow chase + searchlight (picked Circle/Figure 8, not Ballyhoo) → promote on explicit approval incl. replace-occupied-cue → verify list 1 → cleanup. Exercised the PR #7 confirm/down-time fixes end-to-end through natural language. Run with the post-PR-#8 corrected skills.
- Phase 11 manual test: pending (parked) — see `docs/manual-tests/phase-11.md`.
- Phase 13 manual test (REAL BOARD): **signed off 2026-09-19** by the owner,
  on the record of the **2026-08-01 session at a real in-the-round venue**
  (first real-board work beyond Nomad; console reached over OSC TCP 3032).
  What was proven on hardware, per `docs/manual-tests/phase-13.md` §2-3:
  the venue's magic-sheet export became an area map with geometry (31 areas:
  entrances, a 4x3 acting-area grid, strip sections ringing the room, house
  banks anchoring the plan frame); plain-language SPATIAL commands drove a
  rolling color wave that crossfaded across the live stage (sandbox cues
  99/10-13, v3: overlapping 4 s fades / 2 s follows, strip cells with explicit
  zeros, thirds via decimal groups); two looks were promoted into the main
  list only on explicit request (list 1 cues 41-42, the owner's chosen
  target rather than the doc's dark scratch list) with the rest of the show
  list untouched; everything else the AI made stayed in list 99.
  **Scope limits, stated honestly:** the automated harness (`scripts/
  acceptance.py`, §1) was NOT run on the real console — its safety
  assertions have only ever run on Nomad; the venue map and sheet export
  stay local per the venue-files-never-enter-the-repo directive. The
  session's gaps became the 2026-08-01 backlog (#1-#12); still open from
  it at sign-off time: owner manual tests for #2 venue config, #3
  magic-sheet import, #5 decimal groups (Nomad docs exist); #7 onboarding
  (needs a new theater); #10 the Nomad magic-sheet capture that unskips
  two replay tests; and the planned proscenium-venue test. (Earlier
  history of this line: harness `scripts/acceptance.py` PASSes on Nomad
  with all safety assertions.) (Auth/HTTP layer live-verified via scripts.smoke_phase11; remaining manual steps are the Cloudflare Tunnel + real Claude Code / Claude.ai connector hookup, which need the user's CF account + clients.) (Scene tool live-verified end-to-end: "sunset in E3" resolves areas, capability-filters color to color-capable fixtures, blacks out first, records one sandbox cue; intensities + colors confirmed live. Key findings: `Go_To_Cue Out` blacks out the rig (At Out range does not); `/eos/out/color/hs` is the clean live color readback, on change not selection.) (Full sandbox lifecycle live-verified: record/list/fire/promote/clear. Delete-confirm quirk documented in eos-osc-findings.md. **Fixed 2026-06-07:** record/set_channels silently no-op'd when console was in Blind — Record only captures from Live. Added `EosClient.go_live()`, called from `apply_channel_set` + `Sandbox.record_current`; live-verified the fix records from Blind. See eos-osc-findings.md "Record requires LIVE".)
