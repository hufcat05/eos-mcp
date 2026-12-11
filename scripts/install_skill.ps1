<#
.SYNOPSIS
    Installs (or refreshes) the eos-mcp Claude skills under ~/.claude/skills/.
.DESCRIPTION
    Copies the skills from this repo's skill/ directory:
      - eos-control : the natural-language console-programming workflow
      - eos-effects : the effects library (chases/rainbows/movement) reference
      - eos-syntax  : the Eos command-line / OSC syntax reference
      - eos-onboard : the one-time theater commissioning (venue setup) flow
    into ~/.claude/skills/<name>/SKILL.md so Claude Code surfaces them. Run
    after editing a SKILL.md to push changes to your local skills directory.
#>
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$skillsRoot = Join-Path $repoRoot "skill"
$dstRoot = Join-Path $env:USERPROFILE ".claude\skills"

foreach ($name in @("eos-control", "eos-effects", "eos-syntax", "eos-onboard")) {
    $src = Join-Path $skillsRoot "$name\SKILL.md"
    if (-not (Test-Path $src)) {
        throw "skill not found: $src"
    }
    $dstDir = Join-Path $dstRoot $name
    New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
    Copy-Item -Path $src -Destination (Join-Path $dstDir "SKILL.md") -Force
    Write-Host "Installed $name skill -> $dstDir\SKILL.md"
}
