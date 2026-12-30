# 🎨 Betel Colores — Motor Diario de Redes Sociales

Sistema automatizado para generar cada día el paquete completo de contenido de **Betel Colores** (`https://betelcolores.com/`) optimizado para **Instagram**, **Facebook Fan Page** y **TikTok**:

- **3 Flyers diarios (1080×1350, 4:5)** con fotos oficiales extraídas en vivo de la tienda online, logo de la marca y 3 diseños editoriales distintos.
- **3 Historias diarias (1080×1920, 9:16)** con zonas seguras, texto interactivo de encuestas y llamados directos al **WhatsApp (+58 414-297-2056 — Asesoría GRATIS)** y a **`betelcolores.com`**.
- **1 Video vertical diario (1080×1920, 30 fps, MP4 con voz neural venezolana + música ambiental libre de derechos)** de un **producto aleatorio para el hogar** explicando paso a paso su uso práctico, garantizando que **nunca se repita el producto del día anterior**.
- **Copys de ventas listos para copiar/pegar** con emojis, hashtags de tendencia, links directos de WhatsApp y cronograma en horas pico de Venezuela (VET).

## Uso rápido

```bash
# Generar el paquete del día (sincronizando productos nuevos si hace falta)
python3 generate_daily_pack.py

# Forzar actualización del catálogo y precios/fotos desde betelcolores.com
python3 generate_daily_pack.py --sync

# Generar el paquete para una fecha futura (ej. programar toda la semana)
python3 generate_daily_pack.py --date 2026-12-18
```

## Estructura del proyecto

- `sync_catalog.py` — Conecta con `https://betelcolores.com/wp-json/wc/store/v1/products` y descarga fichas y fotos reales.
- `rotation_manager.py` — Selecciona 1 producto aleatorio de hogar para el video (sin repetir días consecutivos) y 3 productos variados para flyers/historias.
- `copywriter.py` — Genera copys comerciales optimizados para Instagram, Facebook, Historias y TikTok + horarios pico VET.
- `design_renderer.py` — Renderiza flyers, historias y escenas de video en PNG con Chromium.
- `video_generator.py` — Sintetiza voz en español venezolano (`edge-tts`) y ensambla el MP4 final con `ffmpeg`.
- `publish_social.py` — Conector listo para Meta Graph API (IG/FB) y TikTok una vez configurados los tokens.
- `output/YYYY-MM-DD/` — Carpeta diaria con todos los archivos listos para publicar.
