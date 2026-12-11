<!-- See CONTRIBUTING.md and .claude/skills/eos-mcp-dev/SKILL.md for the full workflow. -->

## What & why

<!-- One or two sentences: what this changes and the reason. -->

## Changes

<!-- Bullet the notable changes. -->

## Testing

- [ ] `pytest -q` passes
- [ ] `ruff check .` clean
- [ ] Verified live on Nomad (describe what + what you observed), or N/A
- [ ] Manual-test doc added/updated (`docs/manual-tests/phase-NN.md`), if a phase
- [ ] `PROGRESS.md` updated, if a phase moved

## OSC claims

<!-- Did you conclude anything "can't be done over OSC"? If so, cite the receipts
(ETC docs / staff / a live probe) per the standing rule. If unverified, say so —
"haven't found a way yet", not "impossible". Delete this section if N/A. -->

## Safety

- [ ] No new path writes to a show cue list outside `promote_sandbox_cues`
- [ ] Offline-programming-only assumptions preserved
