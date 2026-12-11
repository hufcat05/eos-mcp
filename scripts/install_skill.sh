#!/usr/bin/env bash
# Install (or refresh) the eos-mcp Claude skills under ~/.claude/skills/.
#
# Copies the skills from this repo's skill/ directory:
#   - eos-control : the natural-language console-programming workflow
#   - eos-effects : the effects library (chases/rainbows/movement) reference
#   - eos-syntax  : the Eos command-line / OSC syntax reference
#   - eos-onboard : the one-time theater commissioning (venue setup) flow
# Run after editing a SKILL.md to push changes to your local skills dir.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dst_root="${HOME}/.claude/skills"

for name in eos-control eos-effects eos-syntax eos-onboard; do
    src="${repo_root}/skill/${name}/SKILL.md"
    if [[ ! -f "$src" ]]; then
        echo "skill not found: $src" >&2
        exit 1
    fi
    dst_dir="${dst_root}/${name}"
    mkdir -p "$dst_dir"
    cp -f "$src" "${dst_dir}/SKILL.md"
    echo "Installed ${name} skill -> ${dst_dir}/SKILL.md"
done
