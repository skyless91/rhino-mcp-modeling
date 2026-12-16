#!/usr/bin/env bash
set -euo pipefail

TARGETS="claude,codex"
PROJECT=""
WITH_RULES=0
UNINSTALL=0

usage() {
  cat <<'EOF'
Installer for rhino-mcp-modeling across Claude Code, OpenAI Codex, and Antigravity.

Usage:
  ./install.sh [--target claude,codex|all|antigravity] [--project DIR] [--with-rules] [--uninstall]

Options:
  --target      Comma-separated targets: claude, codex, antigravity, or all (default: claude,codex)
  --project     Install workspace-locally into <DIR>/.claude/skills and <DIR>/.agents/skills
  --with-rules  Upsert managed rules block from rules/AGENTS.md into CLAUDE.md / AGENTS.md
  --uninstall   Remove installed skill folders and managed rules blocks
  -h, --help    Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGETS="$2"; shift 2 ;;
    --project)
      PROJECT="$2"; shift 2 ;;
    --with-rules)
      WITH_RULES=1; shift ;;
    --uninstall)
      UNINSTALL=1; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="$SCRIPT_DIR/skills/rhino-mcp-modeling"
RULES_SRC="$SCRIPT_DIR/rules/AGENTS.md"

if [[ ! -d "$SKILL_SRC" ]]; then
  echo "Skill source directory not found: $SKILL_SRC" >&2
  exit 1
fi

if [[ "$TARGETS" == *"all"* ]]; then
  TARGETS="claude,codex,antigravity"
fi

copy_clean_dir() {
  local src="$1"
  local dst="$2"
  rm -rf "$dst"
  mkdir -p "$dst"
  tar -C "$src" --exclude='__pycache__' --exclude='*.pyc' --exclude='*.pyo' -cf - . | tar -C "$dst" -xf -
}

upsert_managed_block() {
  local target_file="$1"
  local rules_file="$2"
  mkdir -p "$(dirname "$target_file")"
  python3 - "$target_file" "$rules_file" <<'PY'
import os, re, sys
target_path, rules_path = sys.argv[1], sys.argv[2]
begin_m = "<!-- BEGIN rhino-mcp-modeling -->"
end_m = "<!-- END rhino-mcp-modeling -->"
rules_txt = open(rules_path, "r", encoding="utf-8").read().strip()
wrapped = f"{begin_m}\n{rules_txt}\n{end_m}"
if os.path.exists(target_path):
    existing = open(target_path, "r", encoding="utf-8").read()
    pat = re.compile(re.escape(begin_m) + r".*?" + re.escape(end_m), re.S)
    if pat.search(existing):
        updated = pat.sub(wrapped, existing)
    else:
        sep = "\n\n" if existing.strip() else ""
        updated = existing.rstrip() + sep + wrapped + "\n"
else:
    updated = wrapped + "\n"
open(target_path, "w", encoding="utf-8").write(updated)
PY
}

remove_managed_block() {
  local target_file="$1"
  [[ -f "$target_file" ]] || return 0
  python3 - "$target_file" <<'PY'
import os, re, sys
target_path = sys.argv[1]
begin_m = "<!-- BEGIN rhino-mcp-modeling -->"
end_m = "<!-- END rhino-mcp-modeling -->"
existing = open(target_path, "r", encoding="utf-8").read()
pat = re.compile(r"\n*" + re.escape(begin_m) + r".*?" + re.escape(end_m) + r"\n*", re.S)
if pat.search(existing):
    cleaned = pat.sub("\n", existing).strip()
    if cleaned:
        open(target_path, "w", encoding="utf-8").write(cleaned + "\n")
    else:
        os.remove(target_path)
PY
}

IFS=',' read -ra TARGET_ARR <<< "$TARGETS"
for raw_t in "${TARGET_ARR[@]}"; do
  t="$(echo "$raw_t" | tr '[:upper:]' '[:lower:]' | xargs)"
  [[ -z "$t" ]] && continue
  case "$t" in
    claude)
      if [[ -n "$PROJECT" ]]; then
        skill_dst="$PROJECT/.claude/skills/rhino-mcp-modeling"
        rules_dst="$PROJECT/CLAUDE.md"
      else
        skill_dst="$HOME/.claude/skills/rhino-mcp-modeling"
        rules_dst="$HOME/.claude/CLAUDE.md"
      fi
      if [[ $UNINSTALL -eq 1 ]]; then
        rm -rf "$skill_dst"
        remove_managed_block "$rules_dst"
        echo "[claude] Uninstalled from $skill_dst"
      else
        copy_clean_dir "$SKILL_SRC" "$skill_dst"
        echo "[claude] Installed skill -> $skill_dst"
        if [[ $WITH_RULES -eq 1 && -f "$RULES_SRC" ]]; then
          upsert_managed_block "$rules_dst" "$RULES_SRC"
          echo "[claude] Updated rules   -> $rules_dst"
        fi
      fi
      ;;
    codex)
      codex_home="${CODEX_HOME:-$HOME/.codex}"
      if [[ -n "$PROJECT" ]]; then
        skill_dst="$PROJECT/.agents/skills/rhino-mcp-modeling"
        rules_dst="$PROJECT/AGENTS.md"
      else
        skill_dst="$HOME/.agents/skills/rhino-mcp-modeling"
        rules_dst="$codex_home/AGENTS.md"
      fi
      if [[ $UNINSTALL -eq 1 ]]; then
        rm -rf "$skill_dst"
        remove_managed_block "$rules_dst"
        echo "[codex] Uninstalled from $skill_dst"
      else
        copy_clean_dir "$SKILL_SRC" "$skill_dst"
        echo "[codex] Installed skill  -> $skill_dst"
        if [[ $WITH_RULES -eq 1 && -f "$RULES_SRC" ]]; then
          upsert_managed_block "$rules_dst" "$RULES_SRC"
          echo "[codex] Updated rules    -> $rules_dst"
        fi
      fi
      ;;
    antigravity)
      if [[ -n "$PROJECT" ]]; then
        skill_dst="$PROJECT/.agents/skills/rhino-mcp-modeling"
        if [[ $UNINSTALL -eq 1 ]]; then
          rm -rf "$skill_dst"
          echo "[antigravity] Uninstalled project skill from $skill_dst"
        else
          copy_clean_dir "$SKILL_SRC" "$skill_dst"
          echo "[antigravity] Installed project skill -> $skill_dst"
        fi
      else
        plugin_dst="$HOME/.gemini/config/plugins/rhino-mcp-modeling"
        if [[ $UNINSTALL -eq 1 ]]; then
          if [[ "$plugin_dst" == "$SCRIPT_DIR" ]]; then
            echo "[antigravity] Skipping uninstall of active repo root $plugin_dst"
          else
            rm -rf "$plugin_dst"
            echo "[antigravity] Uninstalled plugin from $plugin_dst"
          fi
        else
          if [[ "$plugin_dst" == "$SCRIPT_DIR" ]]; then
            echo "[antigravity] Plugin already in place at $plugin_dst"
          else
            copy_clean_dir "$SCRIPT_DIR" "$plugin_dst"
            echo "[antigravity] Installed plugin -> $plugin_dst"
          fi
        fi
      fi
      ;;
    *)
      echo "Unsupported target: $t" >&2
      exit 1
      ;;
  esac
done

if [[ $UNINSTALL -eq 0 ]]; then
  echo ""
  echo "Done. Verify Rhino 9 MCP connection with:"
  echo "  python3 \"$SKILL_SRC/scripts/rhino_gh_bridge.py\" --port 10500 context"
fi
