<#
.SYNOPSIS
    Installer for rhino-mcp-modeling across Claude Code, OpenAI Codex, and Antigravity.

.PARAMETER Target
    Comma-separated or array of targets: claude, codex, antigravity, or all (default: claude,codex).

.PARAMETER Project
    Optional project root directory for workspace-local installation (.claude/skills, .agents/skills).

.PARAMETER WithRules
    Also upsert managed rules block from rules/AGENTS.md into CLAUDE.md / AGENTS.md.

.PARAMETER Uninstall
    Remove installed skill directories and managed rules blocks for the selected targets.

.EXAMPLE
    .\install.ps1 -Target claude,codex -WithRules
    .\install.ps1 -Target all -Project C:\path\to\repo -WithRules
    .\install.ps1 -Target claude,codex -Uninstall
#>
[CmdletBinding()]
param(
    [string[]]$Target = @("claude", "codex"),
    [string]$Project = "",
    [switch]$WithRules,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillSrc = Join-Path $RepoRoot "skills\rhino-mcp-modeling"
$RulesSrc = Join-Path $RepoRoot "rules\AGENTS.md"

if (-not (Test-Path $SkillSrc)) {
    throw "Skill source directory not found: $SkillSrc"
}

# Normalize comma-separated targets
$Expanded = @()
foreach ($t in $Target) {
    foreach ($part in ($t -split ",")) {
        $clean = $part.Trim().ToLowerInvariant()
        if ($clean) { $Expanded += $clean }
    }
}
if ($Expanded -contains "all") {
    $Expanded = @("claude", "codex", "antigravity")
}
$ValidTargets = @("claude", "codex", "antigravity")
foreach ($t in $Expanded) {
    if ($ValidTargets -notcontains $t) {
        throw "Unsupported target '$t'. Valid targets: claude, codex, antigravity, all."
    }
}
$Expanded = $Expanded | Select-Object -Unique

function Copy-CleanDir {
    param([string]$Src, [string]$Dst)
    if (Test-Path $Dst) {
        Remove-Item -Path $Dst -Recurse -Force
    }
    New-Item -ItemType Directory -Path $Dst -Force | Out-Null
    Get-ChildItem -Path $Src -Force | ForEach-Object {
        if ($_.Name -eq "__pycache__" -or $_.Name -like "*.pyc" -or $_.Name -like "*.pyo") {
            return
        }
        $targetPath = Join-Path $Dst $_.Name
        if ($_.PSIsContainer) {
            Copy-CleanDir -Src $_.FullName -Dst $targetPath
        } else {
            Copy-Item -Path $_.FullName -Destination $targetPath -Force
        }
    }
}

function Upsert-ManagedBlock {
    param([string]$FilePath, [string]$BlockContent)
    $beginMarker = "<!-- BEGIN rhino-mcp-modeling -->"
    $endMarker = "<!-- END rhino-mcp-modeling -->"
    $wrapped = "$beginMarker`r`n$($BlockContent.Trim())`r`n$endMarker"

    $parent = Split-Path -Parent $FilePath
    if ($parent -and -not (Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }

    if (Test-Path $FilePath) {
        $existing = Get-Content -Path $FilePath -Raw -Encoding UTF8
        $pattern = "(?s)$([regex]::Escape($beginMarker)).*?$([regex]::Escape($endMarker))"
        if ($existing -match $pattern) {
            $updated = [regex]::Replace($existing, $pattern, $wrapped)
        } else {
            $sep = if ($existing.Trim().Length -gt 0) { "`r`n`r`n" } else { "" }
            $updated = $existing.TrimEnd() + $sep + $wrapped + "`r`n"
        }
        Set-Content -Path $FilePath -Value $updated -Encoding UTF8 -NoNewline
    } else {
        Set-Content -Path $FilePath -Value ($wrapped + "`r`n") -Encoding UTF8 -NoNewline
    }
}

function Remove-ManagedBlock {
    param([string]$FilePath)
    if (-not (Test-Path $FilePath)) { return }
    $beginMarker = "<!-- BEGIN rhino-mcp-modeling -->"
    $endMarker = "<!-- END rhino-mcp-modeling -->"
    $existing = Get-Content -Path $FilePath -Raw -Encoding UTF8
    $pattern = "(?s)\r?\n*$([regex]::Escape($beginMarker)).*?$([regex]::Escape($endMarker))\r?\n*"
    if ($existing -match $pattern) {
        $cleaned = ([regex]::Replace($existing, $pattern, "`r`n")).Trim()
        if ($cleaned.Length -eq 0) {
            Remove-Item -Path $FilePath -Force
        } else {
            Set-Content -Path $FilePath -Value ($cleaned + "`r`n") -Encoding UTF8 -NoNewline
        }
    }
}

$UserHome = $env:USERPROFILE
$RulesText = if (Test-Path $RulesSrc) { Get-Content -Path $RulesSrc -Raw -Encoding UTF8 } else { "" }

foreach ($t in $Expanded) {
    if ($t -eq "claude") {
        $skillDst = if ($Project) {
            Join-Path $Project ".claude\skills\rhino-mcp-modeling"
        } else {
            Join-Path $UserHome ".claude\skills\rhino-mcp-modeling"
        }
        $rulesDst = if ($Project) {
            Join-Path $Project "CLAUDE.md"
        } else {
            Join-Path $UserHome ".claude\CLAUDE.md"
        }
        if ($Uninstall) {
            if (Test-Path $skillDst) { Remove-Item -Path $skillDst -Recurse -Force }
            Remove-ManagedBlock -FilePath $rulesDst
            Write-Host "[claude] Uninstalled from $skillDst"
        } else {
            Copy-CleanDir -Src $SkillSrc -Dst $skillDst
            Write-Host "[claude] Installed skill -> $skillDst"
            if ($WithRules -and $RulesText) {
                Upsert-ManagedBlock -FilePath $rulesDst -BlockContent $RulesText
                Write-Host "[claude] Updated rules   -> $rulesDst"
            }
        }
    }
    elseif ($t -eq "codex") {
        $skillDst = if ($Project) {
            Join-Path $Project ".agents\skills\rhino-mcp-modeling"
        } else {
            Join-Path $UserHome ".agents\skills\rhino-mcp-modeling"
        }
        $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $UserHome ".codex" }
        $rulesDst = if ($Project) {
            Join-Path $Project "AGENTS.md"
        } else {
            Join-Path $codexHome "AGENTS.md"
        }
        if ($Uninstall) {
            if (Test-Path $skillDst) { Remove-Item -Path $skillDst -Recurse -Force }
            Remove-ManagedBlock -FilePath $rulesDst
            Write-Host "[codex] Uninstalled from $skillDst"
        } else {
            Copy-CleanDir -Src $SkillSrc -Dst $skillDst
            Write-Host "[codex] Installed skill  -> $skillDst"
            if ($WithRules -and $RulesText) {
                Upsert-ManagedBlock -FilePath $rulesDst -BlockContent $RulesText
                Write-Host "[codex] Updated rules    -> $rulesDst"
            }
        }
    }
    elseif ($t -eq "antigravity") {
        if ($Project) {
            $skillDst = Join-Path $Project ".agents\skills\rhino-mcp-modeling"
            if ($Uninstall) {
                if (Test-Path $skillDst) { Remove-Item -Path $skillDst -Recurse -Force }
                Write-Host "[antigravity] Uninstalled project skill from $skillDst"
            } else {
                Copy-CleanDir -Src $SkillSrc -Dst $skillDst
                Write-Host "[antigravity] Installed project skill -> $skillDst"
            }
        } else {
            $pluginDst = Join-Path $UserHome ".gemini\config\plugins\rhino-mcp-modeling"
            if ($Uninstall) {
                if ((Resolve-Path $pluginDst -ErrorAction SilentlyContinue).Path -eq (Resolve-Path $RepoRoot).Path) {
                    Write-Host "[antigravity] Skipping uninstall of active repo root $pluginDst"
                } elseif (Test-Path $pluginDst) {
                    Remove-Item -Path $pluginDst -Recurse -Force
                    Write-Host "[antigravity] Uninstalled plugin from $pluginDst"
                }
            } else {
                if ((Test-Path $pluginDst) -and ((Resolve-Path $pluginDst).Path -eq (Resolve-Path $RepoRoot).Path)) {
                    Write-Host "[antigravity] Plugin already in place at $pluginDst"
                } else {
                    Copy-CleanDir -Src $RepoRoot -Dst $pluginDst
                    Write-Host "[antigravity] Installed plugin -> $pluginDst"
                }
            }
        }
    }
}

if (-not $Uninstall) {
    Write-Host ""
    Write-Host "Done. Verify Rhino 9 MCP connection with:"
    Write-Host "  python `"$SkillSrc\scripts\rhino_gh_bridge.py`" --port 10500 context"
}
