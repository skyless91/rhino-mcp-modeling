# `rhino-mcp-modeling` (v2.2.0) — Rhino 9 + Grasshopper 1 & 2 Skill & Plugin

[![Rhino 9](https://img.shields.io/badge/Rhino-9_MCP-1f4e79.svg)](https://www.rhino3d.com/)
[![Agents](https://img.shields.io/badge/Agents-Claude_Code_%7C_Codex_%7C_Antigravity-6f42c1.svg)](#installation--quick-start)
[![Python](https://img.shields.io/badge/Python-3.x_(_CPython_&_RhinoCommon_)-3776ab.svg)](https://www.python.org/)
[![Grasshopper](https://img.shields.io/badge/Grasshopper-1_%26_2_Unified-2e7d32.svg)](./skills/rhino-mcp-modeling/references/grasshopper-workflows.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)

A production-oriented **Agent Skill & Plugin** for **Rhino 9 MCP** (`RhinoCommon 9`, `CPython 3`, **Grasshopper 1**, and **Grasshopper 2**) compatible with **Claude Code**, **OpenAI Codex**, and **Antigravity**. It turns your coding agent into a disciplined CAD/BIM/DFM operator with transactional `Undo`, semantic `UserString` memory, automated geometric auditing, multi-view visual QA, and a unified GH1/GH2 parametric bridge.

---

## Visual Showcase

| Test 1 — Stepped Massing & Semantic Iteration | Test 2 — Injection-Molded Enclosure & DFM |
| :---: | :---: |
| ![Stepped Massing SW Iso](docs/benchmarks/images/test1_p2_iso_sw.png) | ![Controller Housing SW Iso](docs/benchmarks/images/test2_housing_iso_sw.png) |
| *5-level stepped massing + 2.5 m South cantilever (`1,602 → 1,692 m²` GFA)* | *130 × 75 × 26 mm, 3° draft, 2.2 mm shell, PCB keep-out (`5.765 mm` min clearance)* |

| Test 3 — Organic NURBS / Loft Pavilion | Test 4 — Parametric Louvers (GH1 + Bake + GH2) |
| :---: | :---: |
| ![Organic Pavilion SW Iso](docs/benchmarks/images/test3_pavilion_iso_sw.png) | ![Parametric Louvers SW Iso](docs/benchmarks/images/test4_louvers_iso_sw.png) |
| *Degree-3 lofted canopy (`0.35 m` thick), 6 inclined columns, `1.5 m` slab overhang* | *18 louvers @ 45° (`0.1008 m³` each), `0.6612 m` min clearance, GH1/GH2 parity* |

---

## Controlled A/B Benchmarks (With vs. Without Skill)

Each benchmark compared the agent **with `rhino-mcp-modeling`** against an isolated **no-skill control agent** solving the identical prompt from scratch against live Rhino 9 MCP:

| Benchmark | Key Outcome (With Skill vs. No-Skill Control) | Report & Model |
| :--- | :--- | :--- |
| **Test 1 — Architectural Massing + Semantic Edit** | Eliminated **`644` lines** of boilerplate and **`3` misframed captures**; preserved `podium`, `L03`, and `core` GUIDs via `UserString` + `UndoTransaction` (`1,602 → 1,692 m²` GFA, `COS 0.6648`, `FAR 2.2756 → 2.4034`). | [Report](docs/benchmarks/test1_architecture_massing.md) · [3DM](examples/test1_stepped_massing.3dm) |
| **Test 2 — Injection-Molded Enclosure (DFM + STEP)** | **`1.73 s` & `0` errors** vs. **`375.51 s`, `10` scripts (`848` lines) & `7` errors**; strict `Solid → Shell → Fillets → Cutouts` order prevented `Brep.CreateShell` failure. | [Report](docs/benchmarks/test2_industrial_dfm.md) · [3DM](examples/test2_controller_housing.3dm) |
| **Test 3 — Organic NURBS / Loft Entrance Pavilion** | `8/8` watertight solids (`0` naked edges, `0` stray curves), 6 inclined columns trimmed flush to underside (`0.0 m³` overlap, `≥ 0.3587 m` below top surface), 7 QA views verified. | [3DM](examples/test3_organic_pavilion.3dm) |
| **Test 4 — Parametric Louvers (GH1 → Bake → GH2)** | **`-42.6%` time** (`271.18 s` vs `472.03 s`), **`-72.2%` scripts** (`5` vs `18`), **`~4.7×` fewer retries** (`3` vs `14+`), `18/18` solids (`0.6612 m` min clearance), GH2 `Solved: true, Errors: 0`. | [Report](docs/benchmarks/test4_grasshopper_louvers.md) · [3DM](examples/test4_parametric_louvers.3dm) |

---

## Installation & Quick Start

### Prerequisites
- **Rhino 9** with the native HTTP **RhinoMCP** server running (default port `10500`). *(Note: this skill targets Rhino 9's built-in HTTP JSON-RPC MCP server on port `10500`, not external Rhino 7/8 TCP socket servers on port `1999`.)*
- **Python 3** (standard library only for `rhino_gh_bridge.py`; `RhinoCommon` runs inside Rhino's embedded CPython 3).

### Option 1 — Claude Code & OpenAI Codex (Global or Project-Local)

Clone the repository and run the cross-agent installer (`install.ps1` on Windows, `install.sh` on macOS/Linux):

**Windows (PowerShell):**
```powershell
git clone https://github.com/skyless91/rhino-mcp-modeling.git
cd rhino-mcp-modeling

# Install global skills for Claude Code (~/.claude/skills) & Codex (~/.agents/skills)
# Add -WithRules to also inject the managed rules block into CLAUDE.md and AGENTS.md
.\install.ps1 -Target claude,codex -WithRules
```

**macOS / Linux (Bash):**
```bash
git clone https://github.com/skyless91/rhino-mcp-modeling.git
cd rhino-mcp-modeling
chmod +x install.sh

./install.sh --target claude,codex --with-rules
```

**Workspace-Local Install or Uninstall:**
```powershell
# Install only into a specific project folder
.\install.ps1 -Target claude,codex -Project C:\path\to\your\project -WithRules

# Clean uninstall
.\install.ps1 -Target claude,codex -Uninstall
```

### Option 2 — Antigravity Plugin

Clone directly into Antigravity's plugins directory (or run `.\install.ps1 -Target antigravity`):

```powershell
git clone https://github.com/skyless91/rhino-mcp-modeling.git "$env:USERPROFILE\.gemini\config\plugins\rhino-mcp-modeling"
```

*(On macOS/Linux: `~/.gemini/config/plugins/rhino-mcp-modeling`.)*

### Verify Live Connection to Rhino 9 MCP

```bash
python skills/rhino-mcp-modeling/scripts/rhino_gh_bridge.py --port 10500 context
```

---

## Repository Structure

```text
rhino-mcp-modeling/
├── install.ps1                                  # Windows installer (Claude Code, Codex, Antigravity)
├── install.sh                                   # macOS/Linux installer (Claude Code, Codex, Antigravity)
├── plugin.json                                  # Antigravity plugin manifest (v2.1.0)
├── README.md
├── LICENSE                                      # MIT License
├── .gitignore
├── rules/
│   └── AGENTS.md                                # Always-on modeling & GH1/GH2 rules
├── docs/
│   └── benchmarks/                              # A/B benchmark reports & visual QA renders
├── examples/                                    # Verified Rhino 9 (.3dm) deliverables
└── skills/
    └── rhino-mcp-modeling/
        ├── SKILL.md                             # Execution contract & discipline routing
        ├── references/
        │   ├── rhinocommon-cookbook.md          # RhinoCommon 9, __rhino_doc__, pythonnet, NURBS
        │   ├── architecture-workflows.md        # ARCH::* layers, GFA/COS/FAR, orientation, Make2D
        │   ├── industrial-design-dfm.md         # ID::* layers, Solid→Shell→Fillet→Cutout, DFM, STEP
        │   └── grasshopper-workflows.md         # Unified GH1 (g1_*) & GH2 (g2_*) graphs & Bake
        └── scripts/
            ├── rhino_helpers.py                 # UndoTransaction, ensure_layer, UserString, GUID replace, Loft
            ├── rhino_validator.py               # audit_objects, audit_curves, check_clashes, measure_min_clearance
            ├── rhino_capture.py                 # Multi-view & multi-mode ViewCapture QA
            ├── rhino_analyzers.py               # slice_floor_plates, analyze_massing, draft, wall thickness, STEP
            └── rhino_gh_bridge.py               # RhinoMCPClient, GraphBuilder (GH1/GH2), gh_audit, gh_auto_layout
```

---

## License

Released under the [MIT License](./LICENSE).
