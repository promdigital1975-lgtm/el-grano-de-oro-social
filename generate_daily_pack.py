#!/usr/bin/env python3
"""
Generador del Paquete Diario Completo para Betel Colores.
Ejecuta con un solo comando:
    python3 generate_daily_pack.py [--date YYYY-MM-DD] [--sync]

Produce en output/YYYY-MM-DD/:
  - 3 Flyers profesionales (1080x1350) con fotos reales de betelcolores.com
  - 3 Historias verticales (1080x1920) con zonas seguras y stickers sugeridos
  - 1 Video vertical MP4 (1080x1920) con narración en español explicando el uso de
    1 producto aleatorio del catálogo para soluciones del hogar (sin repetir el día anterior)
  - plan_del_dia.md: copys optimizados para Instagram, Facebook Fan Page, Historias y TikTok,
    emojis, hashtags de tendencia, links directos de WhatsApp (Asesoría GRATIS) y horarios pico.
  - pack_metadata.json: metadatos estructurados listos para publicación automática vía API.
"""

import argparse
import json
import re
from datetime import date
from pathlib import Path

from copywriter import BRAND, build_flyer_package, build_video_package
from design_renderer import (
    build_flyer_html,
    build_story_html,
    build_video_scene_html,
    render_html_batch,
)
from rotation_manager import pick_daily_products
from sync_catalog import sync as sync_catalog
from video_generator import build_daily_video

BASE_DIR = Path(__file__).resolve().parent
CATALOG_FILE = BASE_DIR / "data" / "catalog.json"
OUTPUT_ROOT = BASE_DIR / "output"


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return s[:40] or "producto"


def build_daily_markdown(day_str: str, flyer_pkgs: list[dict], video_pkg: dict, files: dict, video_meta: dict) -> str:
    lines = [
        f"# 🎨 Plan Diario de Contenido — {BRAND['name']} ({day_str})",
        "",
        f"> **Marca:** {BRAND['name']} — *{BRAND['tagline']}*  ",
        f"> **Tienda Online:** {BRAND['website']}  ",
        f"> **WhatsApp (Asesoría GRATIS):** {BRAND['whatsapp_display']}  ",
        f"> **Redes:** Instagram `{BRAND['instagram']}` • TikTok `{BRAND['tiktok']}` • [Facebook Fan Page]({BRAND['facebook']})",
        "",
        "---",
        "",
        "## ⏰ Cronograma de Publicación en Horas de Mayor Tráfico (Hora Venezuela — VET)",
        "",
        "| Hora (VET) | Pieza | Producto | Plataformas | Archivo |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]

    for idx, pkg in enumerate(flyer_pkgs, start=1):
        pname = pkg["product"]["name"]
        lines.append(
            f"| **{pkg['schedule_flyer']['time_vet']}** | Flyer {idx} (4:5) | {pname} | Instagram Feed + Facebook Fan Page | `{Path(files['flyers'][idx-1]).name}` |"
        )
        lines.append(
            f"| **{pkg['schedule_story']['time_vet']}** | Historia {idx} (9:16) | {pname} | IG Stories + FB Stories | `{Path(files['stories'][idx-1]).name}` |"
        )

    vprod = video_pkg["product"]
    lines.append(
        f"| **{video_pkg['schedule']['time_vet']}** | 🎬 Video Diario ({video_meta['duration_seconds']}s) | **{vprod['name']}** *(aleatorio sin repetición)* | TikTok + IG Reels + FB Reels | `{Path(files['video']).name}` |"
    )

    lines += ["", "---", "", "## 🖼️ Los 3 Flyers y 3 Historias del Día", ""]

    for idx, pkg in enumerate(flyer_pkgs, start=1):
        p = pkg["product"]
        st = pkg["story"]
        lines += [
            f"### 📌 Bloque {idx} — {p['name']}",
            f"- **Producto en tienda:** {p['permalink']}",
            f"- **Horario Flyer:** {pkg['schedule_flyer']['time_vet']} ({pkg['schedule_flyer']['why']})",
            f"- **Archivo Flyer:** `{files['flyers'][idx-1]}`",
            f"- **Horario Historia:** {pkg['schedule_story']['time_vet']}",
            f"- **Archivo Historia:** `{files['stories'][idx-1]}`",
            f"- **Link directo WhatsApp (Asesoría GRATIS):** {pkg['whatsapp_url']}",
            "",
            "#### 📸 Copy para Instagram (Feed)",
            "```text",
            pkg["instagram_caption"],
            "```",
            "",
            "#### 📘 Copy para Facebook Fan Page",
            "```text",
            pkg["facebook_caption"],
            "```",
            "",
            "#### 📱 Configuración de Historia (IG & FB Stories)",
            f"- **Instrucción de Stickers:** {st['caption_note']}",
            f"- **Link Principal (WhatsApp):** `{st['sticker_url']}`",
            f"- **Link Alternativo (Producto Web):** `{st['secondary_url']}`",
            "",
            "---",
            "",
        ]

    lines += [
        f"## 🎬 Video Diario de Soluciones para el Hogar — {vprod['name']}",
        f"- **Producto seleccionado aleatoriamente (sin repetir al día siguiente):** [{vprod['name']}]({vprod['permalink']})",
        f"- **Enfoque:** Explicar el uso práctico paso a paso para solucionar *{vprod['home_problem']['problem_title'].lower()}* en hogares.",
        f"- **Archivo MP4 listo para subir:** `{files['video']}`",
        f"- **Especificaciones:** {video_meta['resolution']} • {video_meta['fps']} fps • {video_meta['duration_seconds']} seg • Voz neural `{video_meta['voice']}`",
        f"- **Horario Estelar:** {video_pkg['schedule']['time_vet']}",
        "",
        "### 🎵 Copy para TikTok",
        "```text",
        video_pkg["tiktok_caption"],
        "```",
        "",
        "### 🎞️ Copy para Instagram Reels",
        "```text",
        video_pkg["reels_caption"],
        "```",
        "",
        "### 📘 Copy para Facebook Reels",
        "```text",
        video_pkg["facebook_reels_caption"],
        "```",
        "",
        "### 🗣️ Guión Narrado del Video (5 Escenas)",
    ]
    for sc in video_pkg["scenes"]:
        lines.append(f"- **Escena {sc['id']} ({sc['tag']}):** {sc['voiceover']}")

    return "\n".join(lines) + "\n"


def generate_pack(target_date: str | None = None, force_sync: bool = False, seed: int | None = None) -> dict:
    if force_sync or not CATALOG_FILE.exists():
        catalog = sync_catalog(download_images=True)
    else:
        catalog = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))

    day_str = target_date or date.today().isoformat()
    selection = pick_daily_products(catalog, target_date=day_str, seed=seed)

    out_dir = OUTPUT_ROOT / day_str
    work_dir = out_dir / "_video_work"
    out_dir.mkdir(parents=True, exist_ok=True)

    flyer_pkgs = [build_flyer_package(p, idx) for idx, p in enumerate(selection["flyer_products"], start=1)]
    video_pkg = build_video_package(selection["video_product"])

    # Preparar todos los trabajos gráficos en un solo lote de Chromium
    render_jobs = []
    flyer_paths = []
    story_paths = []
    scene_paths = []

    for idx, pkg in enumerate(flyer_pkgs, start=1):
        pslug = slugify(pkg["product"]["name"])
        fpath = out_dir / f"flyer_{idx}_{pslug}.png"
        spath = out_dir / f"historia_{idx}_{pslug}.png"
        flyer_paths.append(fpath)
        story_paths.append(spath)
        render_jobs.append({"html": build_flyer_html(pkg), "out_path": fpath, "width": 1080, "height": 1350})
        render_jobs.append({"html": build_story_html(pkg), "out_path": spath, "width": 1080, "height": 1920})

    for scene in video_pkg["scenes"]:
        sc_path = work_dir / f"scene_{scene['id']}.png"
        scene_paths.append(sc_path)
        render_jobs.append(
            {
                "html": build_video_scene_html(video_pkg, scene),
                "out_path": sc_path,
                "width": 1080,
                "height": 1920,
            }
        )

    print(f"Renderizando {len(render_jobs)} piezas gráficas (3 flyers, 3 historias, 5 escenas de video)...")
    render_html_batch(render_jobs)

    vslug = slugify(video_pkg["product"]["name"])
    video_out = out_dir / f"video_diario_{vslug}.mp4"
    print(f"Produciendo video vertical narrado para '{video_pkg['product']['name']}'...")
    video_meta = build_daily_video(video_pkg, scene_paths, video_out, work_dir)

    files_summary = {
        "flyers": [str(p) for p in flyer_paths],
        "stories": [str(p) for p in story_paths],
        "video": str(video_out),
    }

    md_content = build_daily_markdown(day_str, flyer_pkgs, video_pkg, files_summary, video_meta)
    plan_md = out_dir / "plan_del_dia.md"
    plan_md.write_text(md_content, encoding="utf-8")

    meta_out = {
        "date": day_str,
        "brand": BRAND,
        "files": files_summary,
        "plan_markdown": str(plan_md),
        "video_meta": video_meta,
        "flyers": [
            {
                "slot": pkg["slot_index"],
                "product_id": pkg["product"]["id"],
                "product_name": pkg["product"]["name"],
                "product_url": pkg["product"]["permalink"],
                "schedule_flyer": pkg["schedule_flyer"],
                "schedule_story": pkg["schedule_story"],
                "whatsapp_url": pkg["whatsapp_url"],
                "instagram_caption": pkg["instagram_caption"],
                "facebook_caption": pkg["facebook_caption"],
                "story": pkg["story"],
            }
            for pkg in flyer_pkgs
        ],
        "video": {
            "product_id": video_pkg["product"]["id"],
            "product_name": video_pkg["product"]["name"],
            "product_url": video_pkg["product"]["permalink"],
            "schedule": video_pkg["schedule"],
            "whatsapp_url": video_pkg["whatsapp_url"],
            "tiktok_caption": video_pkg["tiktok_caption"],
            "reels_caption": video_pkg["reels_caption"],
            "facebook_reels_caption": video_pkg["facebook_reels_caption"],
        },
    }
    meta_file = out_dir / "pack_metadata.json"
    meta_file.write_text(json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n✅ Paquete diario generado con éxito en: {out_dir}")
    print(f"   - 3 Flyers: {[p.name for p in flyer_paths]}")
    print(f"   - 3 Historias: {[p.name for p in story_paths]}")
    print(f"   - 1 Video ({video_meta['duration_seconds']}s): {video_out.name}")
    print(f"   - Plan y Copys: {plan_md.name}")
    return meta_out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generador diario de redes sociales para Betel Colores")
    parser.add_argument("--date", help="Fecha del paquete (YYYY-MM-DD)", default=None)
    parser.add_argument("--sync", action="store_true", help="Forzar resincronización del catálogo online")
    parser.add_argument("--seed", type=int, default=None, help="Semilla opcional para reproducibilidad")
    args = parser.parse_args()
    generate_pack(target_date=args.date, force_sync=args.sync, seed=args.seed)
