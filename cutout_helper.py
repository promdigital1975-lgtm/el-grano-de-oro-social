#!/usr/bin/env python3
"""
Extractor de alta precisión de fondo blanco transparente para el logo y todos los envases de Betel Colores.

Mejoras de precisión en bordes (tapa superior, base inferior y asas):
  1. Flood-fill estricto desde los bordes (puro blanco >=245, sat<=10) para NUNCA morder
     tapas blancas plásticas ni franjas blancas de etiquetas.
  2. Relleno geométrico de concavidades en tapa superior (repara brillos especulares blancos
     en la tapa que puedan haber tocado el borde superior del envase).
  3. Eliminación quirúrgica desde el exterior de sombras grises/blancas de estudio en la base
     inferior (último 16% del envase) sin cortar el aro metálico/plástico real del fondo.
  4. Limpieza de huecos blancos atrapados entre las asas metálicas y el cuerpo del envase.
  5. Limpieza de píxeles aislados, anti-halo (choke 0.5px + feather suave) y descontaminación
     de color de borde para integración impecable sobre fondos OSCUROS y CLAROS.
"""

from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def _border_bfs(mask: np.ndarray, seeds: list[tuple[int, int]] | None = None) -> np.ndarray:
    """BFS rápido sobre una máscara booleana (True = transitable)."""
    h, w = mask.shape
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    if seeds is None:
        for x in range(w):
            if mask[0, x] and not visited[0, x]:
                visited[0, x] = True
                q.append((0, x))
            if mask[h - 1, x] and not visited[h - 1, x]:
                visited[h - 1, x] = True
                q.append((h - 1, x))
        for y in range(h):
            if mask[y, 0] and not visited[y, 0]:
                visited[y, 0] = True
                q.append((y, 0))
            if mask[y, w - 1] and not visited[y, w - 1]:
                visited[y, w - 1] = True
                q.append((y, w - 1))
    else:
        for sy, sx in seeds:
            if 0 <= sy < h and 0 <= sx < w and mask[sy, sx] and not visited[sy, sx]:
                visited[sy, sx] = True
                q.append((sy, sx))

    while q:
        cy, cx = q.popleft()
        if cy > 0 and not visited[cy - 1, cx] and mask[cy - 1, cx]:
            visited[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and not visited[cy + 1, cx] and mask[cy + 1, cx]:
            visited[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and not visited[cy, cx - 1] and mask[cy, cx - 1]:
            visited[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and not visited[cy, cx + 1] and mask[cy, cx + 1]:
            visited[cy, cx + 1] = True
            q.append((cy, cx + 1))
    return visited


def _keep_largest_components(fg: np.ndarray, min_ratio: float = 0.015) -> np.ndarray:
    """Elimina motas/píxeles fantasma flotantes desconectados del envase (p. ej. restos de sombra inferior)."""
    h, w = fg.shape
    visited = np.zeros((h, w), dtype=bool)
    comps: list[list[tuple[int, int]]] = []
    ys, xs = np.where(fg)
    for y, x in zip(ys.tolist(), xs.tolist()):
        if visited[y, x]:
            continue
        comp: list[tuple[int, int]] = []
        q = deque([(y, x)])
        visited[y, x] = True
        while q:
            cy, cx = q.popleft()
            comp.append((cy, cx))
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
        comps.append(comp)

    if not comps:
        return fg
    max_sz = max(len(c) for c in comps)
    keep = np.zeros((h, w), dtype=bool)
    for c in comps:
        if len(c) >= max(40, int(max_sz * min_ratio)):
            for cy, cx in c:
                keep[cy, cx] = True
    return keep


def remove_white_bg(
    in_path: Path,
    out_path: Path,
    threshold: int = 245,
    feather: int = 20,
    clean_handles: bool = True,
    clean_bottom_reflection: bool = True,
) -> Path:
    img = Image.open(in_path).convert("RGBA")
    arr = np.array(img)
    h, w, _ = arr.shape
    alpha0 = arr[:, :, 3]

    # Si el archivo ya viene con transparencia nativa real, solo recortar y guardar
    if np.mean(alpha0 < 20) > 0.08:
        bbox = img.getbbox()
        if bbox:
            img = img.crop(bbox)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path, "PNG", optimize=True)
        return out_path

    rgb = arr[:, :, :3].astype(np.int16)
    max_c = rgb.max(axis=2)
    min_c = rgb.min(axis=2)
    sat = max_c - min_c
    lum = (rgb[:, :, 0] + rgb[:, :, 1] + rgb[:, :, 2]) / 3.0

    # 1. Flood-fill ESTRICTO desde el perímetro exterior (blanco puro de estudio)
    #    Evita morder tapas plásticas blancas (que suelen estar entre 220..244)
    strict_bg_cand = (min_c >= threshold) & (sat <= 12)
    bg = _border_bfs(strict_bg_cand)
    fg = ~bg

    # 2. Localizar el cuerpo del envase y reparar mordidas en la tapa superior (brillos especulares blancos)
    ys, xs = np.where(fg)
    if len(xs) > 100 and len(ys) > 100:
        bx0, bx1 = int(xs.min()), int(xs.max())
        by0, by1 = int(ys.min()), int(ys.max())
        bw = max(1, bx1 - bx0)
        bh = max(1, by1 - by0)

        # 2a. Reparar huecos horizontales dentro del 12% superior (brillo blanco en el borde de la tapa)
        top_zone_end = min(h, by0 + int(bh * 0.14))
        for y in range(by0, top_zone_end):
            row_xs = np.where(fg[y, bx0 : bx1 + 1])[0]
            if len(row_xs) >= 10:
                lx = bx0 + int(row_xs[0])
                rx = bx0 + int(row_xs[-1])
                # Si la fila ya cubre al menos el 55% del ancho del envase, es el perfil sólido de la tapa:
                # rellenar cualquier mordida interna causada por reflejo blanco especular
                if (rx - lx) >= int(bw * 0.55):
                    fg[y, lx : rx + 1] = True

        # 2b. Relleno vertical corto en el borde superior: si justo debajo hay tapa sólida y a izquierda/derecha
        #     hay tapa sólida en un radio corto, cerrar pequeñas muescas de 1-14px en el borde de la tapa
        for y in range(max(1, by0), min(h - 2, by0 + int(bh * 0.08))):
            row_xs = np.where(fg[y, bx0 : bx1 + 1])[0]
            if len(row_xs) >= 10:
                lx = bx0 + int(row_xs[0])
                rx = bx0 + int(row_xs[-1])
                if (rx - lx) >= int(bw * 0.45):
                    fg[y, lx : rx + 1] = True

        # 3. Eliminación quirúrgica de sombra gris/blanca de estudio en la base inferior (último 18%)
        #    y bordes exteriores muy claros (solo avanzando DESDE el fondo transparente hacia adentro)
        if clean_bottom_reflection:
            # Recalcular bbox tras reparar tapa
            ys, xs = np.where(fg)
            by0, by1 = int(ys.min()), int(ys.max())
            bh = max(1, by1 - by0)
            y_bot_start = by0 + int(bh * 0.80)

            # En el 20% inferior, permitir que el fondo avance a través de sombra de estudio gris/blanca suave
            # (lum >= 168, sat <= 20) que NO sea borde metálico contrastado
            soft_shadow_cand = np.zeros((h, w), dtype=bool)
            soft_shadow_cand |= ~fg
            # Sombra exterior muy clara en cualquier borde lateral (halo JPEG 230..244)
            outer_halo_cand = (min_c >= 232) & (sat <= 16)
            # Evitar que el halo lateral penetre al núcleo central del envase
            prot_x0 = bx0 + int(bw * 0.06)
            prot_x1 = bx1 - int(bw * 0.06)
            prot_y0 = by0 + int(bh * 0.04)
            prot_y1 = by1 - int(bh * 0.16)
            outer_halo_cand[prot_y0:prot_y1, prot_x0:prot_x1] = False
            soft_shadow_cand |= outer_halo_cand

            # Sombra de piso en la base inferior (y >= y_bot_start):
            # Las sombras de piso son gris neutro claro (lum >= 172, sat <= 18) o blanco suave fuera del aro oscuro
            bot_shadow = np.zeros((h, w), dtype=bool)
            bot_shadow[y_bot_start:, :] = (lum[y_bot_start:, :] >= 172) & (sat[y_bot_start:, :] <= 18)
            soft_shadow_cand |= bot_shadow

            bg2 = _border_bfs(soft_shadow_cand)
            fg = ~bg2

            # Además, eliminar la franja más baja de sombra difusa si la base real tiene un aro metálico/oscuro encima:
            # Barrer de abajo hacia arriba en las últimas filas: si una fila tiene píxeles muy claros/grises
            # desconectados o muy estrechos por debajo del aro real, limpiar motas aisladas
            fg = _keep_largest_components(fg, min_ratio=0.015)

        # 4. Limpiar huecos blancos encerrados entre el alambre/asa metálica y el cuerpo del envase
        if clean_handles:
            ys, xs = np.where(fg)
            if len(xs) > 50 and len(ys) > 50:
                bx0, bx1 = int(xs.min()), int(xs.max())
                by0, by1 = int(ys.min()), int(ys.max())
                bw = max(1, bx1 - bx0)
                bh = max(1, by1 - by0)
                left_limit = bx0 + int(bw * 0.145)
                right_limit = bx1 - int(bw * 0.145)
                y_min = by0 + int(bh * 0.08)
                y_max = by0 + int(bh * 0.65)

                is_hw = fg & (min_c >= 224) & (sat <= 20)
                seen_hole = np.zeros((h, w), dtype=bool)
                for sy in range(y_min, y_max):
                    for sx in list(range(bx0, left_limit)) + list(range(right_limit, bx1)):
                        if seen_hole[sy, sx] or not is_hw[sy, sx]:
                            continue
                        comp = []
                        hq = deque([(sy, sx)])
                        seen_hole[sy, sx] = True
                        touches_inner = False
                        while hq:
                            hy, hx = hq.popleft()
                            comp.append((hy, hx))
                            if left_limit < hx < right_limit or hy < y_min or hy > y_max:
                                touches_inner = True
                            for ny, nx in ((hy - 1, hx), (hy + 1, hx), (hy, hx - 1), (hy, hx + 1)):
                                if 0 <= ny < h and 0 <= nx < w and not seen_hole[ny, nx] and is_hw[ny, nx]:
                                    seen_hole[ny, nx] = True
                                    hq.append((ny, nx))
                        if not touches_inner and 8 <= len(comp) <= int(bw * bh * 0.035):
                            for hy, hx in comp:
                                fg[hy, hx] = False

    # 5. Suavizado profesional del contorno (choke sutil anti-halo blanco + feather 0.7px)
    mask_im = Image.fromarray(np.where(fg, 255, 0).astype(np.uint8), mode="L")
    # Erosión mínima de 1px SOLO en píxeles de borde que todavía sean muy blancos/grises claros
    eroded = np.array(mask_im.filter(ImageFilter.MinFilter(size=3))) > 128
    border_ring = fg & (~eroded)
    white_fringe = border_ring & (lum >= 210) & (sat <= 20)
    fg[white_fringe] = False

    # Segundo anillo suave para transición anti-aliasing limpia sobre fondos oscuros
    mask_im = Image.fromarray(np.where(fg, 255, 0).astype(np.uint8), mode="L")
    eroded2 = np.array(mask_im.filter(ImageFilter.MinFilter(size=3))) > 128
    border_ring2 = fg & (~eroded2)

    alpha_arr = np.where(fg, 255, 0).astype(np.float32)
    # Descontaminación sutil del borde: atenuar píxeles blanquecinos pegados al perímetro externo
    soft_edge = border_ring2 & (lum >= 220) & (sat <= 18)
    alpha_arr[soft_edge] = np.clip((255.0 - lum[soft_edge]) * 5.0, 0.0, 210.0)

    # Suavizado ligero de 0.6px para borde fotográfico continuo sin dientes de sierra
    alpha_im = Image.fromarray(np.clip(alpha_arr, 0, 255).astype(np.uint8), mode="L")
    alpha_smooth = alpha_im.filter(ImageFilter.GaussianBlur(radius=0.6))
    # Mantener opacidad sólida 255 en todo el interior del producto
    alpha_final = np.where(eroded2, 255, np.array(alpha_smooth)).astype(np.uint8)

    out_arr = arr.copy()
    out_arr[:, :, 3] = alpha_final
    out_im = Image.fromarray(out_arr, mode="RGBA")
    bbox = out_im.getbbox()
    if bbox:
        pad = 4
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(w, bbox[2] + pad)
        y1 = min(h, bbox[3] + pad)
        out_im = out_im.crop((x0, y0, x1, y1))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(out_path, "PNG", optimize=True)
    return out_path
