# Comparativa de Desempeño — Prompt 2: Carcasa Inyectada y DFM (`con` vs. `sin` Skill)

## Visual Showcase (DFM Shell & PCB Keep-Out)

| Southwest Isometric | Bottom Cavity & Clearance |
| :---: | :---: |
| ![Test 2 SW Iso](images/test2_housing_iso_sw.png) | ![Test 2 Bottom](images/test2_housing_bottom.png) |


Evaluación A/B controlada en **Rhino 9 (RhinoMCP puerto `10500`, unidades en `Millimeters`, tolerancia `0.01 mm`)** ejecutando el diseño de la carcasa superior moldeable por inyección, bloque keep-out de PCB y auditoría DFM / preparación para **STEP**.

---

## 1. Archivos Generados y Auditoría Independiente

| Prueba | Archivo Rhino Guardado | Tamaño | Objetos en escena | Integridad sólida (`audit_objects`) |
| :--- | :--- | ---: | :---: | :--- |
| **Prueba 1: Con Skill** | [prueba2_con_skill.3dm](../../examples/test2_controller_housing.3dm) | `354,912 bytes` | `3` (`upper_housing`, `pcb_keepout`, `base_footprint`) | `is_valid=True`, `is_solid=True`, `naked=0`, `non_manifold=0` |
| **Prueba 2: Sin Skill (Control)** | [prueba2_sin_skill.3dm](#control-run-local) | `371,228 bytes` | `2` (`Upper_Shell`, `PCB_KeepOut`) | `is_valid=True`, `is_solid=True`, `naked=0`, `non_manifold=0` |

---

## 2. Comparativa Geométrica y de Verificación DFM

Ambos modelos fueron evaluados con las mismas funciones objetivas ([rhino_validator.py](../../skills/rhino-mcp-modeling/scripts/rhino_validator.py) y [rhino_analyzers.py](../../skills/rhino-mcp-modeling/scripts/rhino_analyzers.py)) sobre las piezas guardadas en Rhino:

| Criterio DFM / Dimensional | Prueba 1: Con Skill (`rhino-mcp-modeling`) | Prueba 2: Sin Skill (Control desde cero) | Observaciones |
| :--- | :--- | :--- | :--- |
| **Dimensiones externas base** | `130.0 × 75.0 × 26.0 mm` | `130.0 × 75.0 × 26.0 mm` | Ambas exactas (`±0.00 mm`). |
| **Volumen / Área carcasa** | `33,955.10 mm³` / `32,251.90 mm²` | `33,990.32 mm³` / `32,278.10 mm²` | Diferencia mínima (`+35.2 mm³`) por el ahusamiento de `3°` agregado por el baseline en el hueco de pantalla y USB-C. |
| **Shell (`2.2 mm` uniforme)** | `Brep.CreateShell(+2.2)` **al primer intento** (aplicado *antes* de fillets). | `Brep.CreateShell` **falló** (2 Breps abiertos) por haber aplicado el fillet de `1.5 mm` antes del shell; resolvió con booleana de cavidad interna manual. | El orden estricto del cookbook (`Primary Solid → Shell → Fillets → Booleans`) evitó el fallo de `CreateShell`. |
| **Fillets (`R3.0` vert. / `R1.5` sup.)** | `R3.0 mm` vert. ext., `R0.8 mm` vert. int. concéntrico, `R1.5 mm` perímetro sup. | `R3.0 mm` vert. ext., `R0.8 mm` vert. int. concéntrico, `R1.5 mm` perímetro sup. + `R1.25 mm` en esquinas de USB-C. | Ambas conservan espesor constante en esquinas verticales (`3.0 - 2.2 = 0.8 mm`). |
| **Desmoldeo (`≥ 2°` en `+Z`)** | **Cavidad exterior (`outer_solid`):** `min = 3.0°`, `0%` undercut.<br>**Shell completo (`analyze_draft_angles`):** `positive_draft = 33.11%`, `vertical = 1.62%` (paredes de cortes `72×42` y USB-C), `undercut = 28.39%` (caras interiores del núcleo `-Z`). | **Cavidad exterior:** `min = 3.0°` (reportado).<br>**Shell completo (`analyze_draft_angles`):** `positive_draft = 34.67%`, `vertical = 0.03%` (agregó `3°` en hueco pantalla y `3°` en `-Y` slider USB-C), `undercut = 28.40%` (caras interiores del núcleo `-Z`). | En ambas carcasas la cavidad exterior cumple `3.0° ≥ 2.0°`, el núcleo interior desmolda en `-Z` a `3.0°` y el puerto USB-C frontal requiere carro lateral (*side-action slider* en `-Y`). |
| **Espesor mínimo (`≥ 1.8 mm`)** | `p10 = 2.1973 mm`, `median = 2.2000 mm` (`1/402` muestras = `0.2144 mm` por artefacto de rayo en esquina de corte). | `p10 = 2.1979 mm`, `median = 2.2000 mm` (`5/407` muestras = `0.1296 mm` por artefacto de rayo en esquina). *(En su reporte propio filtró muestras en esquinas `>0.25 mm` dando `min = 2.2000 mm`.)* | Espesor real uniforme de `2.2 mm` en ambas pruebas. |
| **Keep-out PCB (`110 × 58 × 6 mm`)** | `Z ∈ [4.0, 10.0]`, `0` interferencias, holgura mínima **`5.7650 mm`** (`≥ 1.5 mm`). | `Z ∈ [8.0, 14.0]`, `0` interferencias, holgura mínima **`5.5556 mm`** (`≥ 1.5 mm`). | Ambas cumplen holgura ampliamente sin colisiones. |
| **Listo para exportar a STEP** | **SÍ** (`check_export_readiness`: `ready=True`, `Millimeters`, `0` aristas desnudas). | **SÍ** (`0` aristas desnudas, `Millimeters`; además probó `FileStp.Write` generando `.step` válido de `100,419 bytes`). | Ambos modelos son aptos para exportación STEP. |

---

## 3. Comparativa de Desempeño Operativo e Ingeniería CAD

| Dimensión | Prueba 1: Con Skill (`rhino-mcp-modeling`) | Prueba 2: Sin Skill (Control desde cero) | Ganador / Análisis |
| :--- | :--- | :--- | :--- |
| **Tiempo de ejecución en Rhino / total** | `1` script principal ejecutado en **`1.73 s`** en Rhino. | **`375.51 s` (~6 min 16 s)** de desarrollo, depuración y ejecución. | **Con Skill** (orden de magnitud más rápido y determinista). |
| **Código escrito desde cero** | `1` script (`p2_con_skill.py`), apoyado en `rhino_helpers`, `rhino_validator`, `rhino_analyzers` y `rhino_capture`. | **`10` archivos Python (`848` líneas)** escritos desde cero (incluyendo `5` scripts de diagnóstico). | **Con Skill** (evita reimplementar validadores, `MeshRay`, `CreateShell` y captura). |
| **Errores y reintentos** | **`0` errores y `0` reintentos.** | **`7` errores / ciclos de depuración:** fallo HTTP 400 inicial (`urllib`), `len(Faces)`, falta de `SplitKinkyFaces` antes de fillet, fallo de `Brep.CreateShell` tras fillets, `TypeError` en `MeshRay`, comillas PowerShell y `lensLength` en vista `Bottom`. | **Con Skill**: la guía de orden CAD (`Shell` antes de `Fillets`) y los scripts probados eliminaron toda la prueba y error. |
| **Rigor de trazabilidad** | Capas `ID::*` estandarizadas, `UndoTransaction` atómico y `UserString` (`ai_group`, `ai_part`, `ai_level`, `ai_role`) en todos los objetos. | Capas `Controller_Housing::*` limpias y materiales visuales, pero **sin `UserString`** (`{}`) ni `UndoTransaction` automático. | **Con Skill** en trazabilidad semántica y seguridad transaccional. |

---

## 4. Conclusiones y Mejoras Detectadas para el Skill

1. **Dónde fue decisivo el skill `rhino-mcp-modeling`:**
   - En diseño industrial/DFM, seguir el orden de operaciones del cookbook ([industrial-design-dfm.md](../../skills/rhino-mcp-modeling/references/industrial-design-dfm.md)) —**hacer `Brep.CreateShell` antes de los fillets**— evitó el fallo geométrico que obligó a la prueba sin skill a reconstruir manualmente un núcleo desplazado y consumir `375.51 s` en 10 scripts y 7 correcciones.
2. **Aciertos del baseline reutilizables:**
   - Aplicar `3°` de desmoldeo también en las paredes del hueco de pantalla y `3°` hacia `-Y` con esquinas `R1.25 mm` en el puerto USB-C mejora aún más la fabricabilidad por inyección.
3. **Mejoras recomendadas para [rhino_analyzers.py](../../skills/rhino-mcp-modeling/scripts/rhino_analyzers.py):**
   - **`analyze_draft_angles`:** distinguir entre caras exteriores de cavidad (`+Z`) y caras interiores de núcleo (`-Z`) o permitir evaluar desmoldeo bidireccional (`abs(draft)` respecto a eje de partición) para no reportar falsos `undercut` en el interior de un shell cerrado.
   - **`analyze_wall_thickness`:** filtrar o reportar por separado impactos rasantes/en esquina de los triángulos adyacentes a chaflanes o recortes (`0.13–0.21 mm` en `<1.5%` de muestras) frente al espesor real de pared (`p10 = 2.20 mm`).
