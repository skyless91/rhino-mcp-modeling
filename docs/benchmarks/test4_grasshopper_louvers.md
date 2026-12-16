# Comparativa de Desempeño — Prompt 4: Celosía Paramétrica (GH1 + Bake Rhino + GH2)

## Visual Showcase (Baked Louvers — 18 Blades @ 45°)

| Southwest Isometric | Top Plan |
| :---: | :---: |
| ![Test 4 SW Iso](images/test4_louvers_iso_sw.png) | ![Test 4 Top](images/test4_louvers_top.png) |


Evaluación A/B controlada en **Rhino 9 (RhinoMCP puerto `10500`, unidades en `Meters`, tolerancia `0.01 m`)** cubriendo:
1. **Fase 1:** Grafo paramétrico en Grasshopper 1 (`Largo_Frente = 16.0`, `Altura_Lama = 4.2`, `Cantidad_Lamas = 14`, `Angulo_Rotacion = 30.0°`).
2. **Fase 2:** Iteración (`Cantidad_Lamas = 18`, `Angulo_Rotacion = 45.0°`), horneo híbrido a Rhino (`ARCH::03_Envelope::Parametric_Louvers`), etiquetado `UserString` y auditoría CAD + holgura mínima real.
3. **Fase 3:** Paridad en Grasshopper 2 con esquema nativo (`decimals`) y diagnósticos del solver.

---

## 1. Archivos Guardados y Auditoría Independiente

| Prueba | Archivo Rhino Guardado | Tamaño | Objetos | Estado de auditoría independiente (GH1 + GH2 + Rhino) |
| :--- | :--- | ---: | :---: | :--- |
| **Prueba 1: Con Skill v2.0** | [prueba4_con_skill.3dm](../../examples/test4_parametric_louvers.3dm) | `423,588 bytes` | `18` | `18/18` sólidos válidos, `0` aristas desnudas, `0` colisiones, GH1 y GH2 con `0` errores/advertencias |
| **Prueba 2: Sin Skill (Control)** | [prueba4_sin_skill.3dm](#control-run-local) | `445,131 bytes` | `18` | `18/18` sólidos válidos, `0` aristas desnudas, `0` colisiones, GH1 y GH2 con `0` errores/advertencias |

---

## 2. Comparativa Técnica: GH1, Horneo CAD y Paridad GH2

| Dimensión | Prueba 1: Con Skill v2.0 | Prueba 2: Sin Skill (Control desde cero) | Análisis |
| :--- | :--- | :--- | :--- |
| **Grafo GH1 (Fase 1 & 2)** | **`21` objetos, `23` cables** (`4` sliders + `6` Panels constantes + `11` componentes). Rótula planos con `Rotate Plane` antes de `Domain Box`. | **`24` objetos, `30` cables** (`4` sliders + `5` Panels + `15` componentes). Calcula semimedidas con `Division`/`Negative` y rota post-box con `Rotate`. | Ambos correctos (`0` errores, `0` advertencias, `14 → 18` lamas exactas mediante `Subtraction(N, 1)`). El grafo con Skill es más compacto (`-7` cables). |
| **Bake a Rhino (`ARCH::03_Envelope::Parametric_Louvers`)** | `18` Breps en capa con material `#B87A4B`, `UserString` (`ai_group`, `ai_part`, `ai_level`, `ai_role` + parámetros), `UndoTransaction` atómico y limpieza de capas vacías. | `18` Breps en capa con material `#C67D3B` y `11` llaves `UserString` de dominio (`System`, `Louver_Id`, `Pivot_X_m`, etc.), sin `UndoTransaction` atómico ni limpieza previa. | Ambos cumplen capa jerárquica, material y metadatos semánticos. |
| **Validez sólida y volumen** | `18/18` `is_valid=True`, `is_solid=True`, `naked=0`, `non_manifold=0`, **`0.1008 m³`/lama (`1.8144 m³` total)**. | `18/18` `is_valid=True`, `is_solid=True`, `naked=0`, `non_manifold=0`, **`0.1008 m³`/lama (`1.8144 m³` total)**. | Empate exacto en precisión geométrica. |
| **Colisiones y holgura mínima real** | `0` colisiones (`check_clashes`). Holgura mínima medida entre lamas adyacentes (`measure_min_clearance`): **`0.6612 m`** en las `17` parejas. | `0` colisiones (`BrepBrep`). Holgura mínima real medida: **`0.6612 m`** (`0.661167 m`) en las `17` parejas. | Empate exacto (`0.6612 m` esquina a esquina a `45°` con paso `16/17 = 0.9412 m`). |
| **Paridad GH2 (`g2_solve_canvas`)** | **`20` objetos, `22` cables** (`4` sliders `decimals` + `6` `NumberParameter` + `10` componentes).<br>`Solved: true`, `Phase: Completed`, `Errors: 0`, `Warnings: 0`, `Diagnostics: []`. | **`21` objetos, `27` cables** (`4` sliders `decimals` + `5` `Value` + `12` componentes).<br>`Solved: true`, `Phase: Completed`, `Errors: 0`, `Warnings: 0`, `Diagnostics: []`. | Ambos logran paridad nativa completa en GH2 con `18` `Rhino.Geometry.Box` rotados `45°` y `0` diagnósticos de error/aviso. |
| **Verificación visual (QA)** | Se ocultó la vista previa roja de GH1 tras hornear; `rhino_capture.py` encuadró y restauró cámaras sin fallos. | Dejó el preview wireframe de GH1/GH2 activo sobre las lamas horneadas en la escena final y requirió `3` reencuadres para `evidence_isometric.jpg`. | Con Skill logra capturas más limpias y sin reintentos de cámara. |

---

## 3. Telemetría Operativa (El Diferenciador Principal)

| Métrica operativa | Prueba 1: Con Skill v2.0 | Prueba 2: Sin Skill (Control desde cero) | Diferencia |
| :--- | :---: | :---: | :--- |
| **Tiempo total de ejecución** | **`271.18 s`** (~4 min 31 s) | **`472.03 s`** (~7 min 52 s) | **-42.6 % de tiempo** con Skill |
| **Scripts propios creados en `scratch/`** | **`5` scripts** (apoyados en `rhino_gh_bridge.py`, `rhino_validator.py`, `rhino_capture.py`) | **`18` scripts** escritos desde cero | **-72.2 % menos archivos** |
| **Errores / reintentos durante la ejecución** | **`3` ajustes menores** (`includeDeprecated` kwarg en `gh_apply_graph`, lectura de `placed[]`, `float(str(Decimal))`) | **`14+` errores y reintentos** (`HTTP 400` `urllib`/`Host`, 3 fallos PowerShell, 2 esquemas search, `Decimal`, 3 introspecciones GH2, 3 reencuadres de cámara) | **~4.7× menos fricción operativa** con Skill |

---

## 4. Hallazgos Accionables para Mejorar el Skill (`rhino-mcp-modeling` v2.0)

1. **Corregir desajuste en [rhino_gh_bridge.py](../../skills/rhino-mcp-modeling/scripts/rhino_gh_bridge.py#L255-L292):** `GraphBuilder.to_payload()` emite la clave `"includeDeprecated"`, pero `RhinoMCPClient.gh_apply_graph()` recibe `include_deprecated` (lanzando `TypeError` al hacer `**gb.to_payload()`). Conviene aceptar `includeDeprecated` o usar el mismo nombre en ambos.
2. **Documentar en [grasshopper-workflows.md](../../skills/rhino-mcp-modeling/references/grasshopper-workflows.md):**
   - Que `g1_apply_graph` / `g2_apply_graph` devuelven `{"placed": [{"key", "id", "kind"}]}`.
   - Que en GH2 las constantes numéricas sin sliders extra se asignan en `Grasshopper2.UI.Editor.Instance.Canvas.Document` vía `o.Set(System.Array[System.Double]([val]))` + `o.Expire()`.
   - Que en GH1 `float(str(obj.Slider.Value))` evita `TypeError` con `System.Decimal` en Python 3.
