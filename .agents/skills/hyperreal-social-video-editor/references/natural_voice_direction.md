# 🎙️ Dirección de Voz Natural de Estudio (Voiceover Hyperreal)

Guía técnica usada por `voice_engine.py` para lograr locuciones humanas, cálidas y naturales en Reels y TikToks sin efecto robótico.

## 1. Reglas de Redacción para Voz Humana
- **Cero aceleración artificial:** jamás acelerar la voz a `+12%` o `+15%`. Usar cadencia conversacional real (`+2%` a `+4%`) y tono cálido (`-1Hz`).
- **Frases respirables:** escribir frases cortas de 8 a 14 palabras con comas y signos de exclamación/interrogación reales para que el motor neural respire y entone como una persona en cámara.
- **Humanización de símbolos (`humanize_spanish_script`):**
  - `betelcolores.com` → `betelcolores punto com`
  - `100%` → `cien por ciento`
  - `10% a 20% OFF` → `diez a veinte por ciento de descuento`
  - Quitar asteriscos, viñetas (`•`) y emojis antes de sintetizar la voz.

## 2. Presets de Voz Disponibles (`BETEL_VOICE_PRESET`)
| Preset | Motor Principal | Estilo | Costo |
|---|---|---|---|
| `venezuela_profesional` *(defecto)* | `es-VE-PaolaNeural` (`+4%`, `-2Hz`) | Locución comercial venezolana sobria, firme y profesional | Gratis |
| `venezuela_natural` | `es-VE-PaolaNeural` (`+3%`, `-1Hz`) | Acento venezolano cercano y pausado | Gratis |
| `conversational_hd` | `en-US-AvaMultilingualNeural` (`+2%`, `0Hz`) | Modelo *Conversation* más expresivo y coloquial | Gratis |
| *Studio Pro (opcional)* | ElevenLabs (`eleven_multilingual_v2`) | Si existe `ELEVENLABS_API_KEY`, se activa automáticamente | Opcional |

## 3. Cadena de Masterización Vocal Broadcast (FFmpeg)
Toda locución se procesa con filtro tipo cabina de locución comercial antes de mezclarse con la música:
```text
aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,
highpass=f=90,
equalizer=f=185:t=q:w=1.2:g=2.4,
equalizer=f=2800:t=q:w=1.4:g=2.0,
equalizer=f=6800:t=q:w=2.0:g=-2.8,
acompressor=threshold=-17dB:ratio=3.0:attack=10:release=130:makeup=2.0,
aecho=0.90:0.92:14:0.03,
loudnorm=I=-16:TP=-1.5:LRA=8
```
- **185 Hz (+2.4 dB):** calidez de pecho ejecutiva (elimina el timbre delgado sintético).
- **2.8 kHz (+2.0 dB):** articulación comercial clara y firme en altavoces de celular.
- **6.8 kHz (-2.8 dB):** de-esser preciso que suaviza sibilancias metálicas (`s` / `ch`).
- **Compresor broadcast (`ratio=3.0`) + cabina seca (`14 ms`, `0.03`):** cohesión profesional de locutor en estudio.
