#!/usr/bin/env python3
"""
Ejecutor automático por bloque horario para Betel Colores (Hora Venezuela — VET).
Diseñado para correr sin intervención humana (en cron o GitHub Actions 24/7):
  - --slot 1     -> 11:00 AM VET (Flyer 1 + Historia 1)
  - --slot 2     ->  3:00 PM VET (Flyer 2 + Historia 2)
  - --slot 3     ->  8:00 PM VET (Flyer 3 + Historia 3)
  - --slot video ->  6:30 PM VET Lunes, Miércoles y Sábado (Video Explicativo Reel)

Regla estricta de rotación:
  - Extrae productos de https://betelcolores.com/shop/ sin repetir productos el mismo día
    ni repetir ningún producto hasta completar los 53 productos y reiniciar el ciclo.
"""

import argparse
import json
import os
import random
import urllib.request
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

from copywriter import build_flyer_package, build_video_package, get_season_theme
from cutout_helper import remove_white_bg
from design_renderer import build_flyer_html, build_story_html, render_html_batch
from publish_social import publish_live_flyer, publish_live_reel
from rotation_manager import (
    MIN_GAP_DAYS,
    audit_live_ig_recent_products,
    load_state,
    next_grid_polarity,
    next_video_use_avatar,
    pick_exclusive_flyer_design,
    pick_product_smart_rotation,
    record_flyer_design_usage,
    save_state,
)
from sync_catalog import sync as sync_catalog

BASE_DIR = Path(__file__).resolve().parent
CATALOG_FILE = BASE_DIR / "data" / "catalog.json"
QUEUE_DIR = BASE_DIR / "output" / "queue"
VET = timezone(timedelta(hours=-4))


def load_catalog() -> list[dict]:
    if not CATALOG_FILE.exists():
        return sync_catalog(download_images=True)
    return json.loads(CATALOG_FILE.read_text(encoding="utf-8"))


def resolve_repo_path(raw: str | Path, fallback_dir: Path | None = None) -> Path:
    """Resuelve rutas relativas o absolutas antiguas de otra máquina hacia BASE_DIR."""
    p = Path(raw)
    if not p.is_absolute():
        return BASE_DIR / p
    if p.exists():
        return p
    norm = str(raw).replace("\\", "/")
    if "/assets/" in norm:
        return BASE_DIR / "assets" / norm.split("/assets/", 1)[1]
    if "/output/" in norm:
        return BASE_DIR / "output" / norm.split("/output/", 1)[1]
    if fallback_dir is not None:
        return fallback_dir / p.name
    return p


def ensure_product_image(prod: dict) -> Path:
    """Garantiza que la foto oficial del producto exista localmente dentro de BASE_DIR/assets/products."""
    products_dir = BASE_DIR / "assets" / "products"
    if prod.get("local_images"):
        src_img = resolve_repo_path(prod["local_images"][0], fallback_dir=products_dir)
    else:
        src_img = products_dir / f"{prod['id']}.jpg"
    if not src_img.exists() and prod.get("image_urls"):
        from sync_catalog import fetch_bytes

        src_img.parent.mkdir(parents=True, exist_ok=True)
        src_img.write_bytes(fetch_bytes(prod["image_urls"][0]))
    return src_img


def _today_blocked_ids(state: dict, today_str: str) -> set:
    today_flyers = {
        x["id"]
        for h in state.get("history", [])
        if h.get("date") == today_str
        for x in (h.get("flyer_products") or [])
    }
    today_videos = {
        h["video_product"]["id"]
        for h in state.get("history", [])
        if h.get("date") == today_str and h.get("video_product")
    }
    today_carousels = {
        h["carousel_product"]["id"]
        for h in state.get("history", [])
        if h.get("date") == today_str and h.get("carousel_product")
    }
    return today_flyers | today_videos | today_carousels


def pick_next_flyer_product(catalog: list[dict], today_str: str) -> tuple[dict, dict, str, str, str]:
    """
    Elige el próximo producto para Flyer auditando las publicaciones recientes de IG + historial:
      - Evita repeticiones continuas (últimos 3 días / últimas 9 publicaciones visibles en cuadrícula).
      - Alterna polaridad 'dark' <-> 'light' para efecto ajedrez en la cuadrícula de 3 columnas.
      - Asigna escena CGI de alto impacto y diseño 3D exclusivo acorde a categoría y temporada.
    """
    state = load_state()
    today_ids = {
        x["id"]
        for h in state.get("history", [])
        if h.get("date") == today_str
        for x in (h.get("flyer_products") or [])
    }
    by_id = {p["id"]: p for p in catalog}
    today_cats = {
        (by_id[pid]["categories"][0] if by_id.get(pid, {}).get("categories") else "General")
        for pid in today_ids
    }
    live_ig_recent = audit_live_ig_recent_products(catalog, limit=9)
    chosen, cycle_reset = pick_product_smart_rotation(
        catalog,
        state,
        today_str,
        mode="flyer",
        gap_days=MIN_GAP_DAYS,
        home_only=False,
        extra_blocked_ids=live_ig_recent,
        prefer_diff_category_from=today_cats,
    )
    season = get_season_theme()
    target_polarity = next_grid_polarity(state, check_live=True)
    template_id, scene_rel, polarity = pick_exclusive_flyer_design(
        chosen, state, polarity=target_polarity, season_id=season.get("id")
    )

    used = set() if cycle_reset else set(state.get("flyer_cycle_used", []))
    used.add(chosen["id"])
    state["flyer_cycle_used"] = sorted(used)
    state["last_flyer_product_ids"] = sorted(today_ids | {chosen["id"]})
    record_flyer_design_usage(state, chosen["id"], template_id, scene_rel, polarity=polarity)
    state.setdefault("history", []).append(
        {
            "date": today_str,
            "mode": "auto_slot",
            "grid_polarity": polarity,
            "design_template": template_id,
            "design_env": scene_rel,
            "flyer_products": [{"id": chosen["id"], "name": chosen["name"]}],
        }
    )
    return chosen, state, template_id, scene_rel, polarity


# Pausa temporal de videos/Reels de la línea de impermeabilizantes hasta recibir
# la guía técnica de aplicación y sistema de productos de la tercera persona.
PAUSE_WATERPROOFING_VIDEOS = True
WATERPROOFING_KEYWORDS = (
    "IMPERMEAB",
    "BETELFLEX",
    "BLINDA-GRIETAS",
    "INYECT-100",
    "MORTEROFLEX",
    "IMPLASTIC",
    "ANTIGOTEO",
    "MALLA DE REFUERZO",
)


def is_waterproofing_product(prod: dict) -> bool:
    cats = " ".join(prod.get("categories") or []).upper()
    name = (prod.get("name") or "").upper()
    if "IMPERMEAB" in cats:
        return True
    return any(k in name for k in WATERPROOFING_KEYWORDS)


def pick_next_video_product(catalog: list[dict], today_str: str) -> tuple[dict, dict]:
    """Selecciona el próximo producto del hogar para Reel auditando IG y alternando polaridad de cuadrícula."""
    state = load_state()
    live_ig_recent = audit_live_ig_recent_products(catalog, limit=9)
    extra_block = set(live_ig_recent)
    if state.get("last_video_product_id"):
        extra_block.add(state["last_video_product_id"])
    if PAUSE_WATERPROOFING_VIDEOS:
        for p in catalog:
            if is_waterproofing_product(p):
                extra_block.add(p["id"])
    chosen, cycle_reset = pick_product_smart_rotation(
        catalog,
        state,
        today_str,
        mode="video",
        gap_days=MIN_GAP_DAYS,
        home_only=True,
        extra_blocked_ids=extra_block,
    )
    polarity = next_grid_polarity(state, check_live=True)
    use_avatar = next_video_use_avatar(state)
    used_video = set() if cycle_reset else set(state.get("video_cycle_used", []))
    used_video.add(chosen["id"])
    state["last_video_product_id"] = chosen["id"]
    state["last_video_had_avatar"] = use_avatar
    state["video_cycle_used"] = sorted(used_video)
    state["last_grid_polarity"] = polarity
    state.setdefault("history", []).append(
        {
            "date": today_str,
            "mode": "auto_video_slot",
            "video_style": "hyperreal_cinema",
            "use_avatar": use_avatar,
            "grid_polarity": polarity,
            "video_product": {"id": chosen["id"], "name": chosen["name"]},
        }
    )
    return chosen, state


def run_flyer_slot(slot_num: int, dry_run: bool = False) -> dict:
    now_vet = datetime.now(VET)
    today_str = now_vet.date().isoformat()
    catalog = load_catalog()

    # 1. Revisar si existe un activo luxury pre-generado en output/queue/
    queue_file = QUEUE_DIR / f"slot_{slot_num}.json"
    if queue_file.exists():
        item = json.loads(queue_file.read_text(encoding="utf-8"))
        flyer_jpg = resolve_repo_path(item["flyer_jpg"], fallback_dir=QUEUE_DIR)
        story_jpg = resolve_repo_path(item["story_jpg"], fallback_dir=QUEUE_DIR) if item.get("story_jpg") else None
        fb_cap = resolve_repo_path(item["fb_caption_file"], fallback_dir=QUEUE_DIR).read_text(encoding="utf-8")
        ig_cap = resolve_repo_path(item["ig_caption_file"], fallback_dir=QUEUE_DIR).read_text(encoding="utf-8")
        if dry_run:
            return {"mode": "queue_dry_run", "item": item}
        res = publish_live_flyer(flyer_jpg, fb_cap, ig_cap, story_jpg=story_jpg)
        if item.get("product_id"):
            st = load_state()
            used = set(st.get("flyer_cycle_used", []))
            used.add(item["product_id"])
            st["flyer_cycle_used"] = sorted(used)
            st["last_grid_polarity"] = item.get("grid_polarity") or next_grid_polarity(st)
            st.setdefault("history", []).append(
                {
                    "date": today_str,
                    "mode": "queue_luxury_slot",
                    "grid_polarity": st["last_grid_polarity"],
                    "flyer_products": [{"id": item["product_id"], "name": item.get("product_name", "")}],
                }
            )
            save_state(st)
        queue_file.unlink(missing_ok=True)
        return res

    # 2. Generación automática desde betelcolores.com/shop/ (efecto ajedrez + CGI + 3D exclusivo)
    prod, next_state, template_id, scene_rel, polarity = pick_next_flyer_product(catalog, today_str)
    src_img = ensure_product_image(prod)
    cutout_path = BASE_DIR / "assets" / "cutouts" / f"{prod['id']}_{prod['slug']}.png"
    if not cutout_path.exists():
        remove_white_bg(src_img, cutout_path)
    prod["local_images"] = [str(cutout_path)]

    pkg = build_flyer_package(prod, slot_num)
    pkg["design_template"] = template_id
    pkg["design_env"] = scene_rel
    pkg["grid_polarity"] = polarity
    out_dir = BASE_DIR / "output" / today_str
    flyer_jpg = out_dir / f"auto_flyer_{slot_num}_{template_id}_{prod['slug'][:30]}.jpg"
    story_jpg = out_dir / f"auto_story_{slot_num}_{template_id}_{prod['slug'][:30]}.jpg"

    render_html_batch(
        [
            {"html": build_flyer_html(pkg), "out_path": flyer_jpg, "width": 1080, "height": 1350},
            {"html": build_story_html(pkg), "out_path": story_jpg, "width": 1080, "height": 1920},
        ]
    )

    if dry_run:
        return {
            "mode": "auto_dry_run",
            "product": prod["name"],
            "product_id": prod["id"],
            "grid_polarity": polarity,
            "design_template": template_id,
            "design_env": scene_rel,
            "flyer": str(flyer_jpg),
            "story": str(story_jpg),
        }

    res = publish_live_flyer(
        flyer_jpg,
        pkg["facebook_caption"],
        pkg["instagram_caption"],
        story_jpg=story_jpg,
    )
    next_state["history"][-1]["fb_link"] = (res.get("facebook_post") or {}).get("link")
    next_state["history"][-1]["ig_link"] = (res.get("instagram_post") or {}).get("ig_permalink")
    save_state(next_state)
    from terabox_backup import backup_files_to_terabox

    tb = backup_files_to_terabox([f for f in (flyer_jpg, story_jpg) if f], today_str, subfolder=f"flyer_{slot_num}")
    if tb:
        res["terabox_backup"] = tb
    return res


def send_to_tiktok_webhook(
    video_mp4: Path,
    tiktok_caption: str,
    title: str,
    product_name: str,
    date_str: str,
) -> dict | None:
    """Si MAKE_TIKTOK_WEBHOOK_URL está configurado, envía el video MP4 y su copy a Make.com -> TikTok."""
    webhook_url = (os.environ.get("MAKE_TIKTOK_WEBHOOK_URL") or "").strip()
    if not webhook_url or not video_mp4.exists():
        return None
    boundary = f"----BetelTikTok{uuid.uuid4().hex}"
    fields = {
        "title": title,
        "caption": tiktok_caption,
        "product_name": product_name,
        "date": date_str,
        "filename": video_mp4.name,
    }
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode())
        body.extend(str(v).encode("utf-8"))
        body.extend(b"\r\n")
    body.extend(f"--{boundary}\r\n".encode())
    body.extend(
        f'Content-Disposition: form-data; name="video"; filename="{video_mp4.name}"\r\n'
        f"Content-Type: video/mp4\r\n\r\n".encode()
    )
    body.extend(video_mp4.read_bytes())
    body.extend(f"\r\n--{boundary}--\r\n".encode())

    req = urllib.request.Request(
        webhook_url,
        data=bytes(body),
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "BetelColoresBot/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return {"status": resp.status, "response": resp.read().decode("utf-8", errors="ignore")[:300]}
    except Exception as exc:
        return {"error": str(exc)}


def publish_to_tiktok(
    video_mp4: Path,
    tiktok_caption: str,
    title: str,
    product_name: str,
    date_str: str,
) -> dict | None:
    """Publica el Reel en TikTok (@betel_colores): usa Buffer API directo si BUFFER_API_KEY existe; si no, webhook legacy."""
    if (os.environ.get("BUFFER_API_KEY") or "").strip():
        from tiktok_buffer_publisher import publish_video_to_tiktok_buffer

        return publish_video_to_tiktok_buffer(video_mp4, tiktok_caption)
    return send_to_tiktok_webhook(video_mp4, tiktok_caption, title, product_name, date_str)


def run_video_slot(dry_run: bool = False) -> dict:
    today_str = datetime.now(VET).date().isoformat()
    queue_file = QUEUE_DIR / "next_video.json"
    if queue_file.exists():
        item = json.loads(queue_file.read_text(encoding="utf-8"))
        if dry_run:
            return {"mode": "video_queue_dry_run", "item": item}
        video_path = resolve_repo_path(item["video_mp4"], fallback_dir=QUEUE_DIR)
        ig_cap = resolve_repo_path(item["ig_caption_file"], fallback_dir=QUEUE_DIR).read_text(encoding="utf-8")
        tt_cap_path = (
            resolve_repo_path(item["tiktok_caption_file"], fallback_dir=QUEUE_DIR)
            if item.get("tiktok_caption_file")
            else None
        )
        tt_cap = tt_cap_path.read_text(encoding="utf-8") if tt_cap_path and tt_cap_path.exists() else ig_cap
        cover_path = resolve_repo_path(item["cover_jpg"], fallback_dir=QUEUE_DIR) if item.get("cover_jpg") else None
        res = publish_live_reel(
            video_path,
            resolve_repo_path(item["fb_caption_file"], fallback_dir=QUEUE_DIR).read_text(encoding="utf-8"),
            ig_cap,
            title=item.get("title", ""),
            cover_jpg=cover_path,
        )
        tt_res = publish_to_tiktok(video_path, tt_cap, item.get("title", ""), item.get("product_name", ""), today_str)
        if tt_res is not None:
            res["tiktok"] = tt_res
        queue_file.unlink(missing_ok=True)
        return res

    # Motor automático Hiperrealista de Cine (WebGL2 3D depth-parallax + alternancia Avatar 1 SÍ / 1 NO + audio limpio)
    from copywriter import build_video_package
    from reel3d_studio.hyperreal_reel_builder import build_hyperreal_cinema_reel

    catalog = load_catalog()
    prod, next_state = pick_next_video_product(catalog, today_str)
    use_avatar = bool(next_state.get("last_video_had_avatar", False))
    grid_polarity = str(next_state.get("last_grid_polarity") or "dark").lower()

    src_img = ensure_product_image(prod)
    prod["local_images"] = [str(src_img)]

    vpkg = build_video_package(prod)
    work_dir = BASE_DIR / "output" / today_str / f"_auto_reel_{prod['id']}_{'avatar' if use_avatar else 'cinema'}"
    work_dir.mkdir(parents=True, exist_ok=True)
    cover_jpg = work_dir / "reel_cover.jpg"
    out_mp4 = BASE_DIR / "output" / today_str / f"auto_reel_{prod['slug'][:35]}.mp4"

    render_meta = build_hyperreal_cinema_reel(
        prod=prod,
        out_mp4=out_mp4,
        cover_jpg=cover_jpg,
        work_dir=work_dir,
        use_avatar=use_avatar,
        grid_polarity=grid_polarity,
        fps=30,
        workers=4,
        scale_factor=1.5,
    )
    if dry_run:
        return {
            "mode": "video_auto_dry_run",
            "video_style": "hyperreal_cinema",
            "use_avatar": use_avatar,
            "grid_polarity": grid_polarity,
            "world": render_meta["world"],
            "product": prod["name"],
            "product_id": prod["id"],
            "duration": render_meta["duration"],
            "size_mb": render_meta["size_mb"],
            "music_track": render_meta["music_track"],
            "video": str(out_mp4),
            "cover": str(cover_jpg),
        }
    res = publish_live_reel(
        out_mp4,
        vpkg["facebook_reels_caption"],
        vpkg["reels_caption"],
        title=f"{prod['name']} | Betel Colores",
        cover_jpg=cover_jpg,
    )
    tt_res = publish_to_tiktok(
        out_mp4,
        vpkg.get("tiktok_caption") or vpkg["reels_caption"],
        f"{prod['name']} | Betel Colores",
        prod["name"],
        today_str,
    )
    if tt_res is not None:
        res["tiktok"] = tt_res
    next_state["history"][-1]["fb_link"] = (res.get("facebook_video") or {}).get("link")
    next_state["history"][-1]["ig_link"] = (res.get("instagram_reel") or {}).get("ig_reel_permalink")
    if isinstance(tt_res, dict) and tt_res.get("post_id"):
        next_state["history"][-1]["tiktok_buffer_post_id"] = tt_res["post_id"]
    save_state(next_state)
    from terabox_backup import backup_files_to_terabox

    tb = backup_files_to_terabox([out_mp4, cover_jpg], today_str, subfolder="reels")
    if tb:
        res["terabox_backup"] = tb
    return res


def run_carousel_slot(dry_run: bool = False) -> dict:
    """Genera y publica un Carrusel profesional de 6-8 láminas 4:5 (Martes, Jueves y Domingos 6:30 PM VET)."""
    from carousel_builder import build_carousel_package
    from publish_social import publish_live_carousel

    now_vet = datetime.now(VET)
    today_str = now_vet.date().isoformat()
    catalog = load_catalog()
    state = load_state()

    live_ig_recent = audit_live_ig_recent_products(catalog, limit=9)
    prod, cycle_reset = pick_product_smart_rotation(
        catalog,
        state,
        today_str,
        mode="carousel",
        gap_days=MIN_GAP_DAYS,
        home_only=False,
        extra_blocked_ids=live_ig_recent,
    )
    polarity = next_grid_polarity(state, check_live=True)
    out_dir = BASE_DIR / "output" / today_str / f"auto_carousel_{prod['slug'][:30]}"
    cpkg = build_carousel_package(prod, out_dir, cover_polarity=polarity)

    if dry_run:
        return {
            "mode": "carousel_dry_run",
            "product": prod["name"],
            "product_id": prod["id"],
            "grid_polarity": polarity,
            "slides": cpkg["slides"],
        }

    res = publish_live_carousel(
        [Path(s) for s in cpkg["slides"]],
        cpkg["facebook_caption"],
        cpkg["instagram_caption"],
    )

    used_carousel = set() if cycle_reset else set(state.get("carousel_cycle_used", []))
    used_carousel.add(prod["id"])
    state["carousel_cycle_used"] = sorted(used_carousel)
    state["last_carousel_product_id"] = prod["id"]
    state["last_grid_polarity"] = polarity
    state.setdefault("history", []).append(
        {
            "date": today_str,
            "mode": "auto_carousel_slot",
            "grid_polarity": polarity,
            "carousel_product": {"id": prod["id"], "name": prod["name"]},
            "fb_link": (res.get("facebook_carousel") or {}).get("link"),
            "ig_link": (res.get("instagram_carousel") or {}).get("ig_carousel_permalink"),
        }
    )
    save_state(state)
    from terabox_backup import backup_files_to_terabox

    tb = backup_files_to_terabox([Path(s) for s in cpkg["slides"]], today_str, subfolder="carousels")
    if tb:
        res["terabox_backup"] = tb
    return res


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publicador automático por bloque horario VET para Betel Colores")
    parser.add_argument("--slot", required=True, choices=["1", "2", "3", "video", "carousel"])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.slot == "video":
        out = run_video_slot(dry_run=args.dry_run)
    elif args.slot == "carousel":
        out = run_carousel_slot(dry_run=args.dry_run)
    else:
        out = run_flyer_slot(int(args.slot), dry_run=args.dry_run)
    print(json.dumps(out, ensure_ascii=False, indent=2))
