# Referencia de Dirección Cinematográfica, Movimientos Naturales y VFX

## 1. Matriz de Comandos Aplicables a Videos con Fotos vs Motor 3D/Veo

| Comando | Aplicable sobre fotos (FFmpeg/Python) | Implementación exacta | Uso recomendado |
| :--- | :---: | :--- | :--- |
| **Dolly In + Speed Ramp** | ✅ Sí | `z = 1 + 0.11*(1 - (1-p)^3)` + micro-sway | Gancho inicial (Escena 1) |
| **Product Hero Push-In** | ✅ Sí | `z = 1.02 + 0.10*ease` enfocado en la etiqueta | Revelación del producto (Escena 2) |
| **Tracking Pan** | ✅ Sí | Desplazamiento X/Y suavizado con `ease` | Paso 1 de preparación (Escena 3) |
| **Macro Close-Up / Focus** | ✅ Sí | Zoom dinámico `1.04 -> 1.16` hacia textura/rodillo | Paso 2 de aplicación (Escena 4) |
| **Drone Reveal (Pull-Out)** | ✅ Sí | `z = 1.15 - 0.15*ease` elevando encuadre `y` | Resultado final amplio (Escena 5) |
| **Zoom Transition** | ✅ Sí | `xfade=transition=zoomin:duration=0.38` | Entrada dinámica hacia producto Hero |
| **Whip Pan** | ✅ Sí | `xfade=transition=smoothleft:duration=0.35` | Cambio rápido de interior a tienda |
| **Flash Transition** | ✅ Sí | `xfade=transition=fadewhite:duration=0.35` | Revelación comercial y pase a Outro |
| **Match Cut / Wipe** | ✅ Sí | `xfade=transition=wiperight:duration=0.55` | Antes y después en locación bloqueada |
| **Morph Dissolve** | ✅ Sí | `xfade=transition=dissolve:duration=0.65` | Transformación gradual antes -> acabado |
| **Cinematic Lens Flare** | ✅ Sí | Barrido anamórfico diagonal `overlay=x='-w+t*580'` | Destello limpio sobre envase/brillo |
| **Volumetric Lighting + Glow** | ✅ Sí | Rayos solares diagonales suaves `overlay=x='-240+t*26'` | Clímax / resultado final arquitectónico |
| **Orbit Shot 360°** | ⚠️ Solo 3D / Veo 3 | No simular en 2D plano (no existe cara trasera) | Reservar para clips de Google Flow/Veo |
| **Floating / Explosion Particles** | ❌ Evitar | Puntos circulares distraen del acabado arquitectónico | Usar siempre Volumetric Lighting + Glow |

## 2. Plantilla de Continuidad Hiperrealista (Prompts de Imagen)

Al encadenar escenas en la misma locación (Paso 1 -> Paso 2 -> Resultado Final):
1. Pasar siempre el fotograma anterior como **Referencia #1**, el rostro/hoja del avatar como **Referencia #2** y el recorte PNG transparente del envase como **Referencia #3**.
2. Incluir explícitamente:
   - `STRICT LOCATION CONTINUITY: Keep the EXACT same walls, background, sky, lighting, and camera framing as Reference 1.`
   - `STRICT SUBJECT CONTINUITY: Same hairstyle, same uniform, same logo embroidery, authentic skin texture.`
   - `STRICT PRODUCT CONTINUITY: Same container scale, crisp readable label, realistic ground contact shadow, NO white box, zero text overlays.`

## 3. Reglas de Audio y Música del Repositorio (`assets/music/`)

- **Formatos aceptados:** `.mp3`, `.wav`, `.m4a`, `.aac`, `.ogg`.
- **Dónde agregar música de tendencia:** subir archivos directamente a `assets/music/` en el repositorio; `music_manager.py` prioriza pistas personalizadas sobre las 4 pistas base y evita repeticiones consecutivas.
- **Cadena FFmpeg estándar (Auto-Ducking + Loudnorm):**
  ```text
  [0:a]asplit=2[vo_main][vo_sc];
  [1:a]atrim=0:DUR,afade=t=in:st=0:d=0.6,afade=t=out:st=FADE_OUT:d=1.4,volume=0.28,aresample=48000[bg_raw];
  [bg_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=6:attack=40:release=320[bg_ducked];
  [bg_ducked]apad[bg_pad];
  [vo_main]volume=1.18[vo_boost];
  [vo_boost][bg_pad]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-15:TP=-1.5:LRA=11[aout]
  ```
