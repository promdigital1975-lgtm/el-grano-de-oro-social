#!/usr/bin/env python3
"""
Gestor de rotación inteligente con:
  1. Auditoría en vivo de Instagram (@betelcolores) + ventana anti-repetición continua (3 días / top 9 grid)
     SIN bloqueo rígido de 15 días.
  2. Efecto Ajedrez automático en cuadrícula de 3 columnas (polaridad alternada 'dark' <-> 'light').
  3. Selección de escenas CGI de alto impacto (assets/cgi_scenes/dark y light) acordes al producto y temporada.
  4. Diseños exclusivos de Flyers (8 composiciones 3D Pop-Out / HUD / Tipografía Gigante) sin repetir
     plantilla en el mismo producto ni en los últimos 4 posts de la cuadrícula.
"""

import json
import os
import random
import re
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

from brand_config import get_social

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "data" / "rotation_state.json"
MIN_GAP_DAYS = 3
DEFAULT_IG_ID = str(get_social().get("instagram_id") or "17841428549817375")

DARK_FLYER_TEMPLATES = [
    "dark_hud_tech_blinda",
    "dark_vertical_card_popout",
    "dark_epic_cinema_storm",
    "dark_3d_perspective_burst",
    "dark_neon_showcase_grid",
]

LIGHT_FLYER_TEMPLATES = [
    "light_giant_stacked_3d",
    "light_3d_tunnel_perspective",
    "light_editorial_card_pop",
    "light_hud_clean_gallery",
    "light_minimal_atelier_frame",
]

FLYER_TEMPLATES = DARK_FLYER_TEMPLATES + LIGHT_FLYER_TEMPLATES

DARK_CGI_SCENES = [
    "cgi_scenes/dark/storm_roof.jpg",
    "cgi_scenes/dark/cracked_concrete.jpg",
    "cgi_scenes/dark/floating_droplets.jpg",
    "cgi_scenes/dark/paint_explosion.jpg",
    "cgi_scenes/dark/gold_marble.jpg",
    "cgi_scenes/dark/neon_facade.jpg",
]

LIGHT_CGI_SCENES = [
    "cgi_scenes/light/sunlit_atelier.jpg",
    "cgi_scenes/light/color_splash.jpg",
    "cgi_scenes/light/golden_facade.jpg",
    "cgi_scenes/light/water_crystal.jpg",
    "cgi_scenes/light/wood_nordic.jpg",
    "cgi_scenes/light/festive_ivory.jpg",
]


def load_state() -> dict:
    if STATE_FILE.exists():
        st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        st.setdefault("last_video_product_id", None)
        st.setdefault("last_video_had_avatar", False)
        st.setdefault("video_cycle_used", [])
        st.setdefault("last_flyer_product_ids", [])
        st.setdefault("flyer_cycle_used", [])
        st.setdefault("last_carousel_product_id", None)
        st.setdefault("carousel_cycle_used", [])
        st.setdefault("last_grid_polarity", "dark")
        st.setdefault("product_design_history", {})
        st.setdefault("recent_design_templates", [])
        st.setdefault("recent_design_envs", [])
        st.setdefault("history", [])
        return st
    return {
        "last_video_product_id": None,
        "last_video_had_avatar": False,
        "video_cycle_used": [],
        "last_flyer_product_ids": [],
        "flyer_cycle_used": [],
        "last_carousel_product_id": None,
        "carousel_cycle_used": [],
        "last_grid_polarity": "dark",
        "product_design_history": {},
        "recent_design_templates": [],
        "recent_design_envs": [],
        "history": [],
    }


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def audit_live_ig_last_polarity(luma_threshold: float = 135.0) -> str | None:
    """
    Audita visualmente la publicación MÁS RECIENTE en vivo en @betelcolores:
    mide la luminancia promedio del recorte central 4:5 (exactamente lo que se ve
    en la cuadrícula de 3 columnas) y devuelve 'dark' o 'light'.
    """
    token = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
    if not token:
        return None
    ig_id = (os.environ.get("IG_ACCOUNT_ID") or DEFAULT_IG_ID).strip()
    try:
        from io import BytesIO
        from PIL import Image, ImageStat

        q = urllib.parse.urlencode({"fields": "id,media_type,media_url,thumbnail_url", "limit": "1"})
        url = f"https://graph.facebook.com/v21.0/{ig_id}/media?{q}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            items = json.loads(resp.read().decode("utf-8")).get("data") or []
        if not items:
            return None
        img_url = items[0].get("thumbnail_url") or items[0].get("media_url")
        if not img_url:
            return None
        with urllib.request.urlopen(img_url, timeout=15) as iresp:
            im = Image.open(BytesIO(iresp.read())).convert("RGB")
        w, h = im.size
        target_h = int(w * 1.25)
        if h > target_h:
            top = (h - target_h) // 2
            im = im.crop((0, top, w, top + target_h))
        luma = ImageStat.Stat(im.convert("L")).mean[0]
        return "light" if luma >= luma_threshold else "dark"
    except Exception:
        return None


def next_grid_polarity(state: dict, check_live: bool = False) -> str:
    """
    Devuelve la polaridad opuesta a la última publicación para mantener efecto ajedrez en 3 columnas.
    Cuando check_live=True, audita visualmente el brillo real de la última foto/Reel en vivo en IG
    para auto-corregir la cuadrícula incluso tras publicaciones manuales.
    """
    live_pol = audit_live_ig_last_polarity() if check_live else None
    last = (live_pol or state.get("last_grid_polarity") or "dark").lower()
    return "light" if last == "dark" else "dark"


def next_video_use_avatar(state: dict) -> bool:
    """Alterna estrictamente 1 Reel SÍ (embajadora presentando producto) -> siguiente Reel NO."""
    return not bool(state.get("last_video_had_avatar", False))


def _norm_text(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def _parse_iso_date(date_str: str | None) -> date | None:
    if not date_str:
        return None
    try:
        return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _extract_entry_product_ids(entry: dict) -> list[int]:
    ids: list[int] = []
    for x in entry.get("flyer_products") or []:
        if isinstance(x, dict) and x.get("id") is not None:
            ids.append(int(x["id"]))
    vp = entry.get("video_product")
    if isinstance(vp, dict) and vp.get("id") is not None:
        ids.append(int(vp["id"]))
    cp = entry.get("carousel_product")
    if isinstance(cp, dict) and cp.get("id") is not None:
        ids.append(int(cp["id"]))
    return ids


def get_last_published_dates(state: dict) -> dict[int, date]:
    last_seen: dict[int, date] = {}
    for entry in state.get("history", []):
        dt = _parse_iso_date(entry.get("date"))
        if dt is None:
            continue
        for pid in _extract_entry_product_ids(entry):
            if pid not in last_seen or dt > last_seen[pid]:
                last_seen[pid] = dt
    return last_seen


def get_recent_published_product_ids(
    state: dict,
    target_date: str | date | None = None,
    gap_days: int = MIN_GAP_DAYS,
    recent_entries: int = 9,
) -> set[int]:
    ref = _parse_iso_date(str(target_date)) if target_date else date.today()
    if ref is None:
        ref = date.today()
    blocked: set[int] = set()
    last_seen = get_last_published_dates(state)
    for pid, dt in last_seen.items():
        if (ref - dt).days < gap_days:
            blocked.add(pid)
    for entry in (state.get("history") or [])[-recent_entries:]:
        blocked.update(_extract_entry_product_ids(entry))
    return blocked


def match_products_in_caption(caption: str, catalog: list[dict]) -> list[int]:
    norm_cap = _norm_text(caption)
    if not norm_cap:
        return []
    matched: list[int] = []
    ordered = sorted(catalog, key=lambda p: len(p.get("name", "")), reverse=True)
    for p in ordered:
        norm_name = _norm_text(p.get("name", ""))
        if not norm_name or len(norm_name) < 5:
            continue
        base_name = _norm_text(re.sub(r"\([^)]*\)", "", p.get("name", "")))
        if norm_name in norm_cap or (len(base_name) >= 7 and base_name in norm_cap):
            matched.append(int(p["id"]))
            break
    return matched


def audit_live_ig_recent_products(catalog: list[dict], limit: int = 9) -> set[int]:
    token = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
    if not token:
        return set()
    ig_id = (os.environ.get("IG_ACCOUNT_ID") or DEFAULT_IG_ID).strip()
    try:
        q = urllib.parse.urlencode({"fields": "caption,timestamp", "limit": str(limit)})
        url = f"https://graph.facebook.com/v21.0/{ig_id}/media?{q}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        found: set[int] = set()
        for item in data.get("data", []):
            found.update(match_products_in_caption(item.get("caption") or "", catalog))
        return found
    except Exception:
        return set()


_FAMILY_TIER_WORDS = {
    "deluxe", "premium", "clasica", "clasico", "basicopro", "basico", "pro", "ahorro",
    "tipo", "a", "b", "secado", "rapido", "100", "75", "solidos", "gl", "3k",
    "para", "interiores", "exteriores", "hidro", "exterior", "interior", "paredes", "en",
}


def product_family_key(name: str) -> str:
    """Agrupa variantes visuales de una misma línea (p. ej. ESMALT-BET Deluxe/Premium/Basicopro -> 'esmalt bet')."""
    n = _norm_text(re.sub(r"\([^)]*\)", "", str(name or "")))
    toks = [t for t in n.split() if t not in _FAMILY_TIER_WORDS]
    return " ".join(toks[:3]) if toks else n


def expand_blocked_families(blocked_ids: set[int], catalog: list[dict]) -> set[int]:
    """Expande un conjunto de IDs bloqueados para cubrir todos los productos hermanos de la misma familia visual."""
    by_id = {int(p["id"]): p for p in catalog}
    blocked_fams = {product_family_key(by_id[pid]["name"]) for pid in blocked_ids if pid in by_id}
    if not blocked_fams:
        return set(blocked_ids)
    out = set(blocked_ids)
    for p in catalog:
        if product_family_key(p["name"]) in blocked_fams:
            out.add(int(p["id"]))
    return out


def get_recent_video_product_ids(
    state: dict,
    target_date: str | date | None = None,
    gap_days: int = 7,
) -> set[int]:
    """Devuelve IDs de productos que ya tuvieron video/Reel en los últimos `gap_days` días (evita repetir línea en la misma semana)."""
    ref = _parse_iso_date(str(target_date)) if target_date else date.today()
    if ref is None:
        ref = date.today()
    out: set[int] = set()
    for entry in state.get("history", []):
        dt = _parse_iso_date(entry.get("date"))
        vp = entry.get("video_product")
        if dt is not None and isinstance(vp, dict) and vp.get("id") is not None:
            if (ref - dt).days < gap_days:
                out.add(int(vp["id"]))
    return out


def pick_product_smart_rotation(
    catalog: list[dict],
    state: dict,
    target_date: str,
    mode: str,
    gap_days: int = MIN_GAP_DAYS,
    home_only: bool = False,
    extra_blocked_ids: set[int] | None = None,
    prefer_diff_category_from: set[str] | None = None,
    rng: random.Random | None = None,
) -> tuple[dict, bool]:
    r = rng or random
    with_images = [p for p in catalog if p.get("local_images") or p.get("image_urls")]
    pool = [p for p in with_images if p.get("is_home_solution")] if home_only else with_images
    if not pool:
        pool = with_images

    recent_blocked = get_recent_published_product_ids(state, target_date, gap_days=gap_days)
    if mode == "video":
        recent_blocked |= get_recent_video_product_ids(state, target_date, gap_days=7)
    if extra_blocked_ids:
        recent_blocked |= set(extra_blocked_ids)

    # Bloqueo por familia visual (evita ESMALT-BET Basicopro si ya salió ESMALT-BET Deluxe esta semana)
    family_blocked = expand_blocked_families(recent_blocked, catalog)

    cycle_key = {
        "flyer": "flyer_cycle_used",
        "video": "video_cycle_used",
        "carousel": "carousel_cycle_used",
    }[mode]
    used_cycle = set(state.get(cycle_key, []))

    eligible = [p for p in pool if p["id"] not in family_blocked]
    if not eligible:
        eligible = [p for p in pool if p["id"] not in recent_blocked]
    if not eligible and home_only:
        eligible = [p for p in with_images if p["id"] not in family_blocked] or [
            p for p in with_images if p["id"] not in recent_blocked
        ]

    cycle_reset = False
    if eligible:
        fresh = [p for p in eligible if p["id"] not in used_cycle]
        if fresh:
            candidates = fresh
        else:
            cycle_reset = True
            candidates = eligible
    else:
        ref = _parse_iso_date(target_date) or date.today()
        last_seen = get_last_published_dates(state)
        extra_blk = set(extra_blocked_ids or set())
        fallback_pool = [p for p in pool if p["id"] not in extra_blk] or pool
        max_age = max(((ref - last_seen[p["id"]]).days if p["id"] in last_seen else 9999) for p in fallback_pool)
        candidates = [
            p
            for p in fallback_pool
            if ((ref - last_seen[p["id"]]).days if p["id"] in last_seen else 9999) >= max(0, max_age - 1)
        ]
        cycle_reset = True

    if prefer_diff_category_from:
        diff_cat = [
            p
            for p in candidates
            if (p["categories"][0] if p.get("categories") else "General") not in prefer_diff_category_from
        ]
        if diff_cat:
            candidates = diff_cat

    last_seen = get_last_published_dates(state)
    ref = _parse_iso_date(target_date) or date.today()
    scored = sorted(
        candidates,
        key=lambda p: (ref - last_seen[p["id"]]).days if p["id"] in last_seen else 9999,
        reverse=True,
    )
    top_slice = scored[: max(1, min(len(scored), max(6, len(scored) // 2)))]
    return r.choice(top_slice), cycle_reset


def preferred_cgi_scenes_for_product(product: dict, polarity: str, season_id: str | None = None) -> list[str]:
    """Devuelve las escenas CGI más impactantes para la categoría del producto, polaridad y temporada."""
    txt = _norm_text(product.get("name", "") + " " + " ".join(product.get("categories", [])))
    if polarity == "dark":
        if any(k in txt for k in ("grieta", "masilla", "mortero", "estuco", "pasta", "epox", "preparacion", "masi bet")):
            pref = ["cgi_scenes/dark/cracked_concrete.jpg", "cgi_scenes/dark/gold_marble.jpg", "cgi_scenes/dark/neon_facade.jpg"]
        elif any(k in txt for k in ("inyect", "implastic", "humedad", "antigoteo")):
            pref = ["cgi_scenes/dark/floating_droplets.jpg", "cgi_scenes/dark/storm_roof.jpg", "cgi_scenes/dark/cracked_concrete.jpg"]
        elif any(k in txt for k in ("impermeabiliz", "betelflex", "techo", "malla")):
            pref = ["cgi_scenes/dark/storm_roof.jpg", "cgi_scenes/dark/floating_droplets.jpg", "cgi_scenes/dark/neon_facade.jpg"]
        elif any(k in txt for k in ("fachad", "esmalte", "herreria", "anticorrosivo", "cromato", "exterior")):
            pref = ["cgi_scenes/dark/neon_facade.jpg", "cgi_scenes/dark/paint_explosion.jpg", "cgi_scenes/dark/gold_marble.jpg"]
        else:
            pref = ["cgi_scenes/dark/paint_explosion.jpg", "cgi_scenes/dark/gold_marble.jpg", "cgi_scenes/dark/neon_facade.jpg"]
        if season_id in ("navidad", "ano_nuevo") and "cgi_scenes/dark/gold_marble.jpg" not in pref[:2]:
            pref.insert(1, "cgi_scenes/dark/gold_marble.jpg")
        return pref

    # polarity == "light"
    if any(k in txt for k in ("impermeabiliz", "betelflex", "inyect", "implastic", "antigoteo", "humedad", "grieta", "mortero")):
        pref = ["cgi_scenes/light/water_crystal.jpg", "cgi_scenes/light/golden_facade.jpg", "cgi_scenes/light/sunlit_atelier.jpg"]
    elif any(k in txt for k in ("fachad", "exterior", "cancha", "trafico", "esmalte", "herreria")):
        pref = ["cgi_scenes/light/golden_facade.jpg", "cgi_scenes/light/color_splash.jpg", "cgi_scenes/light/sunlit_atelier.jpg"]
    elif any(k in txt for k in ("pasta", "estuco", "primer", "madera", "masilla", "epox")):
        pref = ["cgi_scenes/light/wood_nordic.jpg", "cgi_scenes/light/sunlit_atelier.jpg", "cgi_scenes/light/festive_ivory.jpg"]
    else:
        pref = ["cgi_scenes/light/color_splash.jpg", "cgi_scenes/light/sunlit_atelier.jpg", "cgi_scenes/light/festive_ivory.jpg"]
    if season_id in ("navidad", "ano_nuevo") and "cgi_scenes/light/festive_ivory.jpg" not in pref[:2]:
        pref.insert(1, "cgi_scenes/light/festive_ivory.jpg")
    return pref


def pick_exclusive_flyer_design(
    product: dict,
    state: dict,
    polarity: str | None = None,
    season_id: str | None = None,
    rng: random.Random | None = None,
) -> tuple[str, str, str]:
    """
    Elige un diseño EXCLUSIVO respetando el efecto ajedrez (polarity: 'dark' <-> 'light'):
      - Devuelve (template_id, scene_rel_path, polarity).
      - NUNCA repite una plantilla ya usada en el mismo producto (hasta completar las 4 de esa polaridad).
      - Evita repetir las últimas 4 plantillas en la cuadrícula y las últimas 2 escenas CGI.
    """
    r = rng or random
    pol = polarity or next_grid_polarity(state)
    pool = DARK_FLYER_TEMPLATES if pol == "dark" else LIGHT_FLYER_TEMPLATES

    pid_key = str(product["id"])
    used_for_product = list(state.get("product_design_history", {}).get(pid_key, []))
    used_set = set(used_for_product)
    recent_grid = list(state.get("recent_design_templates", []))[-4:]
    recent_grid_set = set(recent_grid)

    candidates = [t for t in pool if t not in used_set and t not in recent_grid_set]
    if not candidates:
        candidates = [t for t in pool if t not in used_set]
    if not candidates:
        last_for_prod = used_for_product[-1] if used_for_product else None
        candidates = [t for t in pool if t != last_for_prod and t not in recent_grid_set] or [
            t for t in pool if t != last_for_prod
        ] or pool

    chosen_template = r.choice(candidates)

    pref_scenes = preferred_cgi_scenes_for_product(product, pol, season_id=season_id)
    all_scenes = DARK_CGI_SCENES if pol == "dark" else LIGHT_CGI_SCENES
    recent_envs = set(state.get("recent_design_envs", [])[-2:])
    env_candidates = [e for e in pref_scenes if e not in recent_envs]
    if not env_candidates:
        env_candidates = [e for e in all_scenes if e not in recent_envs] or pref_scenes
    chosen_scene = r.choice(env_candidates)

    return chosen_template, chosen_scene, pol


def record_flyer_design_usage(
    state: dict,
    product_id: int,
    template_id: str,
    env_filename: str,
    polarity: str | None = None,
) -> None:
    pid_key = str(product_id)
    prod_hist = state.setdefault("product_design_history", {}).setdefault(pid_key, [])
    prod_hist.append(template_id)

    recent_t = state.setdefault("recent_design_templates", [])
    recent_t.append(template_id)
    state["recent_design_templates"] = recent_t[-12:]

    recent_e = state.setdefault("recent_design_envs", [])
    recent_e.append(env_filename)
    state["recent_design_envs"] = recent_e[-8:]

    if polarity:
        state["last_grid_polarity"] = polarity
    elif template_id.startswith("light_"):
        state["last_grid_polarity"] = "light"
    else:
        state["last_grid_polarity"] = "dark"


def pick_daily_products(catalog: list[dict], target_date: str | None = None, seed: int | None = None) -> dict:
    rng = random.Random(seed)
    state = load_state()
    day_str = target_date or date.today().isoformat()

    extra_vid_block = {state["last_video_product_id"]} if state.get("last_video_product_id") else set()
    video_product, vid_reset = pick_product_smart_rotation(
        catalog,
        state,
        day_str,
        mode="video",
        gap_days=MIN_GAP_DAYS,
        home_only=True,
        extra_blocked_ids=extra_vid_block,
        rng=rng,
    )
    used_video = set() if vid_reset else set(state.get("video_cycle_used", []))
    used_video.add(video_product["id"])

    selected_flyers: list[dict] = []
    seen_cats: set[str] = set()
    blocked_today = {video_product["id"]}
    used_flyers = set(state.get("flyer_cycle_used", []))

    for _ in range(3):
        prod, fl_reset = pick_product_smart_rotation(
            catalog,
            state,
            day_str,
            mode="flyer",
            gap_days=MIN_GAP_DAYS,
            home_only=False,
            extra_blocked_ids=blocked_today,
            prefer_diff_category_from=seen_cats,
            rng=rng,
        )
        if fl_reset:
            used_flyers = set()
        selected_flyers.append(prod)
        blocked_today.add(prod["id"])
        used_flyers.add(prod["id"])
        seen_cats.add(prod["categories"][0] if prod.get("categories") else "General")

    state["last_video_product_id"] = video_product["id"]
    state["video_cycle_used"] = sorted(used_video)
    state["last_flyer_product_ids"] = [p["id"] for p in selected_flyers]
    state["flyer_cycle_used"] = sorted(used_flyers)
    state.setdefault("history", []).append(
        {
            "date": day_str,
            "video_product": {"id": video_product["id"], "name": video_product["name"]},
            "flyer_products": [{"id": p["id"], "name": p["name"]} for p in selected_flyers],
        }
    )
    save_state(state)

    return {
        "date": day_str,
        "video_product": video_product,
        "flyer_products": selected_flyers,
    }
