# Comparativa de Desempeño: Prueba con Skill vs. Sin Skill (`rhino-mcp-modeling`)

## Visual Showcase (Phase 2 — South Cantilever)

| Southwest Isometric | East Elevation |
| :---: | :---: |
| ![Test 1 SW Iso](images/test1_p2_iso_sw.png) | ![Test 1 Right Elevation](images/test1_p2_right.png) |


Evaluación A/B controlada en **Rhino 9 (RhinoMCP puerto `10500`, unidades en `Meters`, tolerancia `0.01 m`)** ejecutando exactamente el mismo flujo de 2 fases (volumetría escalonada de 5 niveles con patio pasante y núcleo + iteración de voladizo Sur de `+2.5 m` en niveles 4 y 5).

---

## 1. Archivos Generados y Auditoría Independiente

| Prueba | Archivo Rhino Guardado | Tamaño | Objetos en escena | Estado de validación independiente |
| :--- | :--- | ---: | :---: | :--- |
| **Prueba 1: Con Skill** | [prueba_con_skill.3dm](../../examples/test1_stepped_massing.3dm) | `185,589 bytes` | `7` (`4` sólidos + `2` curvas + `1` void oculto) | 4/4 sólidos cerrados, `0` aristas desnudas, `0` colisiones núcleo/patio |
| **Prueba 2: Sin Skill (Control)** | [prueba_sin_skill.3dm](#control-run-local) | `263,791 bytes` | `6` (`5` sólidos + `1` curva de predio) | 5/5 sólidos cerrados, `0` aristas desnudas, `0` colisiones núcleo/patio |

---

## 2. Comparativa de Métricas Arquitectónicas (Verificadas con Geometría Real)

Ambas pruebas alcanzaron **exactitud numérica idéntica** respecto al modelo analítico real (validado independientemente sobre `prueba_sin_skill.3dm` con `rhino_analyzers.py`):

| Métrica | Fase 1 (Con = Sin Skill) | Fase 2 (Con = Sin Skill) | Variación (`Δ`) |
| :--- | ---: | ---: | ---: |
| **GFA Nivel 1 / 2 / 3** | `468.0` / `468.0` / `222.0 m²` | `468.0` / `468.0` / `222.0 m²` | `0.0 m²` |
| **GFA Nivel 4 / 5** | `222.0` / `222.0 m²` | `267.0` / `267.0 m²` | `+45.0` / `+45.0 m²` |
| **GFA Total** | **`1,602.0 m²`** | **`1,692.0 m²`** | **`+90.0 m²`** |
| **COS** (`footprint / 704 m²`) | **`0.6648`** (`66.48 %`) | **`0.6648`** (`66.48 %`) | `0.0000` |
| **FAR / CUS** | **`2.2756`** | **`2.4034`** | **`+0.1278`** |
| **Volumen total** | `5,767.2 m³` | `6,091.2 m³` | `+324.0 m³` |
| **Superficie total / expuesta** | `2,498.4` / `2,030.4 m²` | `2,624.4` / `2,156.4 m²` | `+126.0 m²` |
| **Relación `S/V` (total / expuesta)** | `0.433208` / `0.352060 m⁻¹` | `0.430851` / `0.354019 m⁻¹` | `-0.002357` / `+0.001959` |
| **Fachada Norte (`+Y`)** | `446.4 m²` | `446.4 m²` | `0.0 m²` |
| **Fachada Sur (`-Y`)** | `446.4 m²` | **`446.4 m²`** *(sin cambio)* | `0.0 m²` |
| **Fachada Este (`+X`) / Oeste (`-X`)** | `334.8` / `334.8 m²` | `352.8` / `352.8 m²` | `+18.0` / `+18.0 m²` |
| **Azotea (`+Z`)** | `468.0 m²` | `513.0 m²` | `+45.0 m²` |
| **Sofito en voladizo (`-Z`, `Z=10.8`)** | `0.0 m²` | `45.0 m²` | `+45.0 m²` |

> Ninguna de las dos pruebas cometió errores de doble conteo de caras internas entre niveles ni duplicó el núcleo dentro del GFA/volumen.

---

## 3. Comparativa de Desempeño Operativo e Ingeniería CAD

| Dimensión | Prueba 1: Con Skill (`rhino-mcp-modeling`) | Prueba 2: Sin Skill (Control desde cero) | Ganador / Análisis |
| :--- | :--- | :--- | :--- |
| **Código boilerplate desde cero** | Reutiliza `rhino_helpers.py`, `rhino_validator.py`, `rhino_analyzers.py` y `rhino_capture.py` (probados y estables). | Escribió **`644` líneas** desde cero en 3 scripts (`mcp_helper.py`, `run_phase1.py`, `run_phase2.py`) + 4 comandos inline (~`5 min 07 s` totales). | **Con Skill**: elimina reimplementación de utilidades geométricas y de captura. |
| **Fricción y reintentos** | `0` fallos de captura o conexión en Fase 1; `1` ajuste menor en Fase 2 por capa oculta (`ARCH::99_Analysis`). | Fallo HTTP 400 inicial con `urllib.request`, **3 capturas iniciales fuera de encuadre** tras cambiar a vista `Top`, y desfase de 1 frame al alternar `displayMode`. | **Con Skill**: `ViewCapture` + `_compute_framing_bbox` encuadró y restauró la cámara al primer intento. |
| **Atomicidad y Undo** | `UndoTransaction` (`BeginUndoRecord`/`EndUndoRecord`) con rollback automático ante excepciones. | Sin `BeginUndoRecord`/`EndUndoRecord` ni rollback transaccional automático. | **Con Skill**: mayor seguridad ante fallos parciales en el documento activo. |
| **Memoria semántica (`UserString`)** | Etiquetado completo (`ai_group`, `ai_part`, `ai_level`, `ai_role`, `cantilever_south_m`) en todos los objetos; independiente de nombre o capa. | **Sin `UserString`** (`{}` en los 6 objetos); localización dependiente de `ObjectAttributes.Name`. | **Con Skill**: robusto frente a renombrado manual por el usuario. |
| **Preservación de GUIDs en Fase 2** | Preservó `podium`, `tower_L03` y `vertical_core`; borró y recreó `tower_L04_L05` (nuevo GUID). | Usó `doc.Objects.Replace(guid, new_brep)` en `Tower_Level_04` y `Tower_Level_05`, preservando **6 de 6 GUIDs**. | **Sin Skill** en este detalle específico (`Objects.Replace` preserva el GUID incluso en el objeto editado). |
| **Modelado físico del núcleo** | Núcleo `5 × 4 m` superpuesto dentro de podio/torre (ligero z-fighting en `Z = 18.0` en `Shaded`). | Núcleo `4 × 5 m` sustraído de podio/torre (`0.0 m³` de traslape sólido-sólido y **cero z-fighting** en `Z = 18.0`), aunque genera contacto de caras adyacentes. | **Sin Skill** en acabado visual en `Z = 18.0`; **Con Skill** mantiene masas puras separadas por disciplina sin fragmentar losas conceptuales. |
| **Contexto arquitectónico** | Incluye flecha de Norte (`+Y`) en `ARCH::00_Site` y sólido de referencia `courtyard_void` en `ARCH::99_Analysis` (oculta). | Incluye solo el polígono del predio; eliminó las capas vacías `Layer 01..05` y aplicó materiales de capa (`set_layer_material`). | Complementario: ambos ordenan limpio, con mejor convención de análisis persistente en el Skill. |

---

## 4. Conclusiones y Mejoras Detectadas

1. **Dónde aporta mayor valor el skill `rhino-mcp-modeling`:**
   - **Velocidad y fiabilidad de QA visual:** `rhino_capture.py` evita por completo los errores de encuadre y desfase de `displayMode` que sufrió el agente sin skill con `set_camera` / `get_viewport_image`.
   - **Seguridad transaccional y memoria semántica real:** `UndoTransaction` + `UserString` garantizan rollback atómico e independencia respecto a nombres visibles en Rhino.
   - **Cero reescritura de análisis CAD:** `analyze_massing`, `slice_floor_plates`, `audit_objects` y `check_clashes` evitan escribir ~300–400 líneas de código propenso a errores (como olvidar `MergeCoplanarFaces` o contar losas internas).
2. **Mejora concreta detectada para el propio skill:**
   - Corregir `find_by_tag` en [rhino_helpers.py](../../skills/rhino-mcp-modeling/scripts/rhino_helpers.py#L177-L188) para usar `doc.Objects.GetObjectList(ObjectEnumeratorSettings)` con `HiddenObjects = True`, evitando que falle al buscar referencias guardadas en capas ocultas como `ARCH::99_Analysis`.
   - Adoptar opcionalmente `doc.Objects.Replace(guid, new_brep)` en ediciones in-place para conservar también el GUID del elemento modificado.
