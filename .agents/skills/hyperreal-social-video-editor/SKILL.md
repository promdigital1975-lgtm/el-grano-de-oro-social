---
name: hyperreal-social-video-editor
description: Producción y edición de videos hiperrealistas para redes sociales (Instagram Reels, Facebook Reels y TikTok) con movimientos naturales de cámara (micro-respiración orgánica + speed ramping), voz natural de estudio con masterización vocal cálida, continuidad visual escena-a-escena, transiciones comerciales sin pantallas negras, VFX sutiles y música de tendencia del repositorio con auto-ducking profesional. Activar al crear, mejorar o automatizar videos/Reels/TikToks comerciales o educativos con productos reales o influencers virtuales.
---

# 🎬 Hyperreal Social Video Editor (Reels, TikTok & Facebook)

Skill especializado en transformar productos reales de tiendas online y avatares/influencers virtuales en **videos verticales 9:16 hiperrealistas de calidad de agencia**, evitando el efecto rígido de "presentación con fotos estáticas" y las voces robóticas aceleradas.

---

## 1. Principios de Diseño Hiperrealista (Reglas Obligatorias)

1. **Cero cajas blancas ni recortes artificiales:**
   - Extraer siempre el fondo blanco del envase y del logotipo antes de componer o generar escenas (`cutout_helper.py` -> PNG transparente sin halo).
   - Integrar el envase físicamente dentro de un **ambiente fotorrealista acorde al uso real del producto** (sala recién pintada, terraza impermeabilizada con gotas repelidas, fachada soleada, herrería recién protegida), respetando **escala física real** (galón vs cuñete de 5 galones), iluminación natural y sombras de contacto reales.
2. **Continuidad visual escena-a-escena (Image-to-Image Chaining):**
   - Nunca generar escenas consecutivas del mismo lugar desde cero por separado.
   - Usar la **Escena N como Imagen de Referencia #1** al generar la **Escena N+1** exigiendo explícitamente: *misma pared/terraza, mismo cielo/fondo, misma luz, mismo peinado, mismo uniforme y misma posición del envase*. Solo cambia la acción (Preparación -> Aplicación -> Resultado final).
3. **Preservación estricta de marca y logotipo:**
   - Usar el logotipo transparente oficial con **borde blanco nítido de 3 px** siguiendo su silueta (`assets/brand/logo-betel-white-border.png`) ubicado **arriba a la izquierda** en todas las escenas del cuerpo del video.
   - Nunca distorsionar ni inventar textos en las etiquetas del producto; validar visualmente cada fotograma clave antes de ensamblar.
4. **Tipografía plana y zonas seguras de Reels/TikTok:**
   - Subtítulos con fuente geométrica plana (`Inter`, `700`, `34px` en base 1080×1920), fondo oscuro translúcido plano (`rgba(15, 23, 42, 0.78)`), **cero sombras 3D pesadas ni bordes recargados**.
   - Respetar zonas seguras: logo y badge arriba por encima del rostro (`padding-top: 72px`), subtítulo limpio debajo del producto (`padding-bottom: 150px`), sin tapar rostro, etiqueta ni botones de interfaz de TikTok/IG.
5. **Cero fotograma negro inicial y Portada Personalizada (`cover_url`):**
   - Nunca aplicar `fade=t=in` desde negro en la Escena 1 (`00:00` debe arrancar luminoso y nítido).
   - Enviar siempre una **portada personalizada 9:16** (`cover_url`) al publicar Reels para mantener la cuadrícula de Instagram impecable.

---

## 2. Coreografía de Movimientos Naturales y VFX (Sin Fotos Aburridas)

Seguir siempre la regla de dirección: **1 movimiento natural de cámara + máximo 1 VFX sutil + 1 transición intencional por escena**. Consultar el catálogo completo en [references/cinema_motion_and_vfx.md](./references/cinema_motion_and_vfx.md).

### Física de movimiento natural (obligatoria en FFmpeg `zoompan`)
- **Curva cúbica de Speed Ramping:** `ease = 1 - pow(1 - on/frames, 3)` (arranque ágil + deriva suave).
- **Micro-respiración orgánica de gimbal/handheld:** sumar `3.5*sin(on/22)` en `x` y `2.5*cos(on/29)` en `y` con margen de zoom `>= 1.03` y clamp seguro (`max(0,min(...))`) para simular un operador real con cámara estabilizada desde el cuadro 0.

### Guión visual estándar de 5 escenas + Outro animado (~48–56 s)
1. **Escena 1 — Gancho / Problema en el hogar:** `dolly_in_ramp` + contraste editorial → **Zoom Transition** (`xfade=zoomin`, `0.38s`) para entrada dinámica de comercial.
2. **Escena 2 — Product Hero Reveal (Envase protagonista):** `hero_push_in` + **Cinematic Lens Flare / Light Sweep** (barrido anamórfico de luz diagonal) → **Flash Transition** (`xfade=fadewhite`, `0.35s`).
3. **Escena 3 — Paso 1 (Preparación en locación bloqueada):** `tracking_pan_prep` → **Match Cut Wipe Antes/Después** (`xfade=wiperight`, `0.55s`).
4. **Escena 4 — Paso 2 (Aplicación en la MISMA locación):** `macro_focus_apply` → **Morph Dissolve** (`xfade=dissolve`, `0.65s`).
5. **Escena 5 — Resultado Final & Beneficio:** `drone_reveal` (pull-out revelando el espacio transformado) + **Volumetric Lighting** (rayos de luz solar cinematográficos diagonales + resplandor cálido de hora dorada, **NUNCA puntos/partículas circulares**) → **Flash Transition** (`xfade=fadewhite`, `0.40s`).
6. **Escena 6 — Cierre de Marca:** Outro oficial animado (`assets/brand/outro_oficial_betel.mp4`) + barra inferior plana con **WhatsApp Asesoría GRATIS** y oferta web.

---

## 3. Voz Profesional de Estudio, Música de Tendencia y Mezcla Broadcast

1. **Voz comercial profesional (`voice_engine.py`, detalle en [references/natural_voice_direction.md](./references/natural_voice_direction.md)):**
   - **Tono ejecutivo/comercial sobrio y seguro:** velocidad equilibrada (`+4%`), tono más firme y cálido (`-2Hz`), redacción profesional (evitar muletillas informales como "súper fácil").
   - **Humanización automática del guion:** convertir URLs (`betelcolores punto com`), porcentajes (`cien por ciento`, `veinte por ciento de descuento`) y limpiar emojis/markdown antes de sintetizar.
   - **Presets gratuitos seleccionables (`BETEL_VOICE_PRESET`):**
     - `venezuela_profesional` *(defecto)*: `es-VE-PaolaNeural` (`+4%`, `-2Hz`) — locución comercial venezolana profesional de TV/agencia.
     - `venezuela_natural`: `es-VE-PaolaNeural` (`+3%`, `-1Hz`) — tono cercano y pausado.
     - `conversational_hd`: `en-US-AvaMultilingualNeural` (`+2%`, `0Hz`) — motor Microsoft *Conversation* expresivo.
     - Si el usuario configura opcionalmente `ELEVENLABS_API_KEY`, se activa automáticamente `eleven_multilingual_v2`.
   - **Masterización broadcast de cabina (FFmpeg):** `highpass=90` + calidez `185 Hz (+2.4 dB)` + articulación `2.8 kHz (+2.0 dB)` + de-esser `6.8 kHz (-2.8 dB)` + `acompressor` (`ratio=3.0`) + cabina seca `14 ms` (`0.03`) + `loudnorm -16 LUFS`.
2. **Carpeta oficial de música (`assets/music/`) y pista continua de inicio a fin (`music_manager.py`):**
   - **Una sola pista musical para todo el video (`00:00` hasta el último cuadro del outro):** silenciar siempre el audio original del outro animado (`outro_oficial_betel.mp4` con `anullsrc`) para que la misma canción de tendencia continúe sin cortes durante todo el cierre y haga un *fade-out* limpio en los últimos `1.5 s`.
   - Si el usuario sube sus propios `.mp3`, `.wav` o `.m4a` de tendencia en `assets/music/`, el gestor los **detecta y prioriza automáticamente** sin repetir la pista del video anterior (`data/music_rotation.json`).
   - Si no hay pistas personalizadas, rota entre las 4 pistas comerciales libres de derechos del repositorio (`pop_groove`, `luxury_chill`, `energetic_ad`, `holiday_warm`).
3. **Auto-Ducking profesional (`sidechaincompress`) + Whoosh SFX + Normalización `loudnorm`:**
   - Normalizar todos los canales a `48 kHz` estéreo (`aformat`), sumar un *whoosh SFX* cinematográfico suave en cada corte `xfade` y aplicar `sidechaincompress=threshold=0.03:ratio=6:attack=40:release=320` para que la música baje al hablar la locutora y suba de nuevo con energía durante el outro silenciado, cerrando con `loudnorm=I=-15:TP=-1.5:LRA=11`.


---

## 4. Especificación Técnica de Exportación y Verificación QA

Exportar siempre en un único flujo uniforme (nunca `-c copy` entre streams distintos):
- **Resolución:** `720x1280` (9:16 vertical, ~5–8 MB para subida rápida a `rupload.facebook.com` y TikTok).
- **Video:** `30 fps`, `libx264`, `-profile:v main -level 3.1`, `yuv420p`, `-crf 23`, `-movflags +faststart`.
- **Audio:** `AAC`, `48000 Hz`, estéreo (`2 ch`), `128k`.
- **Duración máxima:** `<= 59.5 s` (óptimo para Instagram Reels, Facebook Reels y TikTok).

### Checklist QA obligatorio antes de publicar
- [ ] Frame `00:00` luminoso (cero pantalla negra).
- [ ] Misma locación, iluminación y peinado en todas las escenas consecutivas del tutorial.
- [ ] Logo con borde blanco de 3 px visible arriba a la izquierda sin tapar el rostro.
- [ ] Subtítulos planos `34px` 100% legibles sin cubrir la etiqueta del envase.
- [ ] Audio claro: voz venezolana al frente, música de tendencia del repositorio con ducking suave y sin cortes bruscos antes del outro.
- [ ] Portada personalizada 9:16 lista para `cover_url`.
