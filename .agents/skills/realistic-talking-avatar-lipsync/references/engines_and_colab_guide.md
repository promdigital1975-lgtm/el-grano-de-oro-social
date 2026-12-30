# 🎥 Guía de Motores de Movimiento Corporal + Lip-Sync (2026)

## Opción A — 100% Automática vía API: ByteDance OmniHuman (`fal.ai`)
- **Modelo:** `fal-ai/bytedance/omnihuman/v1.5` (o `v2` configurable con `FAL_OMNIHUMAN_MODEL`).
- **Capacidades:** Anima cuerpo superior, postura, brazos, gestos de manos, parpadeo y sincronización labial exacta en español a partir de **1 sola foto + 1 archivo de audio** (hasta 60 s en `720p`).
- **Activación en este proyecto:**
  1. Crear cuenta en https://fal.ai y generar una API Key (`FAL_KEY`).
  2. Guardar `FAL_KEY` en tus secretos de entorno / GitHub Actions Secrets (`Settings -> Secrets and variables -> Actions -> FAL_KEY`).
  3. `avatar_animator.py` detecta `FAL_KEY` automáticamente y anima las escenas sin cambiar una línea de código.
- **Truco de ahorro:** marcar `"animate_avatar": True` solo en Escena 1 (Gancho) y Escena 2 (Hero) y `"animate_avatar": False` en Escenas 3–5 para gastar menos de \$2 por Reel manteniendo impacto máximo en los primeros 14 segundos.

---

## Opción B — 100% Gratis con GPU en la Nube: Google Colab T4 + EchoMimicV3 / InfiniteTalk
Ideal si quieres **\$0 de gasto adicional** usando la GPU NVIDIA T4 gratuita de Google Colab:
1. Abre https://colab.research.google.com y selecciona **Entorno de ejecución -> Cambiar tipo de entorno de ejecución -> GPU T4**.
2. Clona el repositorio oficial open-source (licencia comercial Apache 2.0 / MIT):
   - **EchoMimicV3** (cuerpo + manos + labios desde foto + audio + prompt, funciona en 12 GB VRAM) o **InfiniteTalk** (movimiento corporal natural en 480p/720p).
3. Sube a Colab:
   - La foto 9:16 generada por nosotros (ej. `vid_esmalt_s2_hero.jpg`).
   - El audio maestro generado por `voice_engine.py` (`s2_vo.mp3`).
4. Descarga el `.mp4` resultante y pásalo en `scene["video"]` dentro de `influencer_video_builder.py` (o súbelo al chat para que el agente lo ensamble con logo, subtítulos, música y outro).

---

## Opción C — Con tu Plan Actual de Google: Google Flow (Veo 3)
1. Sube las fotos encadenadas generadas (Escenas 1 a 5) a **Google Flow** como *First Frame*.
2. Indica el movimiento corporal y el diálogo exacto en español en cada escena.
3. Sube los clips `.mp4` resultantes aquí o guárdalos en `output/flow_clips/` y ejecuta el ensamblador: el motor les coloca automáticamente el logo con borde blanco de 3 px, subtítulos planos, música de tendencia con auto-ducking y el outro oficial de Betel Colores.
