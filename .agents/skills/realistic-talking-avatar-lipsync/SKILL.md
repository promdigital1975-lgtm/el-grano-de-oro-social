---
name: realistic-talking-avatar-lipsync
description: Animación corporal realista (torso, brazos, gestos de manos, respiración y parpadeo natural) y sincronización labial exacta (lip-sync) para avatares e influencers virtuales a partir de una foto y audio en español. Orquesta automáticamente ByteDance OmniHuman vía fal.ai, clips pre-animados de Google Flow (Veo 3) o Google Colab gratuito con EchoMimicV3/InfiniteTalk, con sincronización a 0 ms y respaldo seguro en servidores sin GPU. Activar cuando el usuario pida que el avatar mueva el cuerpo, gesticule o hable con sincronización de labios realista.
---

# 🗣️ Realistic Talking Avatar & Lip-Sync Engine

Skill diseñado para dotar a influencers virtuales y presentadores de **movimiento corporal humano natural (respiración de hombros, gestos de manos, movimientos de cabeza, parpadeo)** y **sincronización labial exacta (lip-sync)** sobre audio en español, integrado directamente con `hyperreal-social-video-editor`.

---

## 1. Realidad Técnica (Requisito de GPU)

Los modelos de difusión capaces de animar cuerpo + brazos + labios de forma fotorrealista (`OmniHuman`, `EchoMimicV3`, `InfiniteTalk`, `Wan2.2-S2V`, `Veo 3`) requieren **GPU NVIDIA (12–24 GB VRAM)**. En servidores sin GPU (`CPU-only`, como GitHub Actions estándar), un clip de 10 s tardaría más de 1.5 horas localmente.

Por eso este skill implementa un **puente híbrido de 3 niveles (`avatar_animator.py`)** sin romper nunca la automatización 24/7:

| Nivel | Motor | Calidad Cuerpo + Labios | Costo | Automatización |
|---|---|---|---|---|
| **1. API Cloud Automática** | **ByteDance OmniHuman v1.5 / v2** (`fal.ai`, `FAL_KEY`) | ⭐⭐⭐⭐⭐ Cuerpo superior, manos, expresiones y lip-sync exacto en español | Pago por uso (~$0.105–$0.14 / seg) | 100% automático en la nube |
| **2. GPU Gratis en la Nube** | **EchoMimicV3 / InfiniteTalk** en **Google Colab T4 gratis** | ⭐⭐⭐⭐ Medio cuerpo + gestos + lip-sync (Open-Source Apache 2.0 / MIT) | **$0 (Gratis)** | Semiautomático (subir foto + audio y descargar MP4) |
| **3. Plan Google Existente** | **Google Flow (Veo 3)** | ⭐⭐⭐⭐⭐ Cuerpo completo, acción física real + diálogo hablado | Incluido en el plan de Google | Semiautomático (subir clips a `scene["video"]`) |
| **Fallback sin GPU/API** | Motor orgánico `influencer_video_builder.py` | Micro-respiración de cámara + VFX + voz profesional | **$0 (Gratis)** | 100% automático 24/7 |

---

## 2. Reglas de Dirección para Lip-Sync Hiperrealista

1. **Encuadre óptimo de la foto fuente (Image Framing):**
   - Para máxima naturalidad corporal y de labios, las escenas donde el avatar habla a cámara (Escena 1 Gancho, Escena 2 Product Hero y Escena 5 Cierre) deben usar **plano medio o medio-americano** con rostro mirando a cámara (ángulo `<= 20°`), labios cerrados o sonrisa suave natural, buena iluminación frontal y manos sin tapar la boca.
   - Mantener **un solo hablante por fotograma** y fondo limpio para evitar deformaciones.
2. **Audio maestro limpio antes de animar:**
   - Generar primero la locución con `voice_engine.py` (`venezuela_profesional`, `48 kHz`, de-esser + compresor broadcast) y pasar **ese archivo MP3 exacto** al motor de lip-sync.
   - En `influencer_video_builder.py`, cuando una escena usa video animado (`animated_clip`), el audio se acopla con **0 ms de desfase** (sin `adelay`) para que los fonemas coincidan fotograma a fotograma con los labios.
3. **Prompts de movimiento corporal natural (sin exageraciones):**
   - Usar siempre instrucciones sobrias de presentador comercial:
     > `"Natural expressive commercial presenter speaking Spanish clearly to camera, subtle realistic shoulder breathing, authentic gentle hand gestures, natural eye blink and head nods, exact lip synchronization, preserve shirt logo and product label without warping, steady camera."`
4. **Híbrido inteligente para ahorrar costos (si se usa OmniHuman API):**
   - Animar con OmniHuman solo las **escenas clave a cámara** (Escena 1 Gancho ~6s + Escena 2 Hero ~7s = ~13s totales -> ~\$1.40–\$1.80 por Reel) y mantener las escenas de demostración técnica (Escenas 3–5) con cámara orgánica + *Match-Cut Wipe* + *Volumetric Lighting*.

---

## 3. Cómo Activarlo en el Proyecto

Consultar la guía paso a paso en [references/engines_and_colab_guide.md](./references/engines_and_colab_guide.md):
- **Modo Automático (OmniHuman via `fal.ai`):** guardar `FAL_KEY` en las variables de entorno / GitHub Secrets. `avatar_animator.py` lo detecta automáticamente y anima las escenas con `animate_avatar: True`.
- **Modo Gratis (Colab EchoMimicV3 o Google Flow):** pasar la ruta de cada clip animado en `scene["video"] = Path("ruta/clip_s1.mp4")` al llamar `build_influencer_reel(...)`; el ensamblador aplicará automáticamente el logo con borde blanco de 3 px, subtítulos planos `Inter 34 px`, *Volumetric Lighting*, transiciones `xfade`, música del repositorio con auto-ducking y el outro animado oficial.
