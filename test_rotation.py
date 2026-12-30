#!/usr/bin/env python3
"""
Pruebas automáticas de rotación para Betel Colores:
  1. Auditoría de captions de Instagram + rotación inteligente sin bloqueo rígido de 15 días.
  2. Alternancia estricta de efecto ajedrez ('dark' <-> 'light') en la cuadrícula de 3 columnas.
  3. Selección de escenas CGI existentes en assets/cgi_scenes/dark y light.
  4. Exclusividad de plantillas (sin repetir plantilla en el mismo producto ni en los últimos 4 posts).
"""

import json
import random
import tempfile
from datetime import date, timedelta
from pathlib import Path

import rotation_manager


def test_checkerboard_and_smart_rotation():
    catalog = json.loads((Path(__file__).parent / "data" / "catalog.json").read_text(encoding="utf-8"))
    orig_state_file = rotation_manager.STATE_FILE
    try:
        # 1. Verificar que existan las 12 escenas CGI en el repositorio
        for rel in rotation_manager.DARK_CGI_SCENES + rotation_manager.LIGHT_CGI_SCENES:
            p = Path(__file__).parent / "assets" / rel
            assert p.exists(), f"Falta escena CGI: {p}"

        # 2. Auditoría de captions reales
        m1 = rotation_manager.match_products_in_caption(
            "Te presentamos ESMALT-BET DELUXE SECADO RÁPIDO de Betel Colores para tus rejas y portones",
            catalog,
        )
        assert 552 in m1

        # 3. Simulación de 25 días (100 publicaciones): 0 repeticiones continuas (<3 días) y ajedrez perfecto
        rng = random.Random(42)
        with tempfile.TemporaryDirectory() as tmp:
            rotation_manager.STATE_FILE = Path(tmp) / "state.json"
            state = rotation_manager.load_state()
            start = date(2026, 1, 1)
            last_seen: dict[int, date] = {}
            prev_pol = state["last_grid_polarity"]
            for d in range(25):
                day = start + timedelta(days=d)
                day_str = day.isoformat()
                for slot_mode in ("flyer", "flyer", "flyer", "video" if d % 2 == 0 else "carousel"):
                    prod, _ = rotation_manager.pick_product_smart_rotation(
                        catalog, state, day_str, mode=slot_mode, gap_days=3, home_only=(slot_mode == "video"), rng=rng
                    )
                    pid = prod["id"]
                    if pid in last_seen:
                        assert (day - last_seen[pid]).days >= 3, f"Repetición continua de {pid}"
                    last_seen[pid] = day

                    if slot_mode == "flyer":
                        tpl, scene, pol = rotation_manager.pick_exclusive_flyer_design(prod, state, season_id="navidad", rng=rng)
                        assert pol != prev_pol, f"Se rompió el efecto ajedrez: {prev_pol} -> {pol}"
                        assert (pol == "dark" and tpl.startswith("dark_")) or (pol == "light" and tpl.startswith("light_"))
                        rotation_manager.record_flyer_design_usage(state, pid, tpl, scene, polarity=pol)
                        prev_pol = pol
                        state["history"].append({"date": day_str, "grid_polarity": pol, "flyer_products": [{"id": pid, "name": prod["name"]}]})
                    else:
                        pol = rotation_manager.next_grid_polarity(state)
                        assert pol != prev_pol
                        state["last_grid_polarity"] = pol
                        prev_pol = pol
                        key = "video_product" if slot_mode == "video" else "carousel_product"
                        state["history"].append({"date": day_str, "grid_polarity": pol, key: {"id": pid, "name": prod["name"]}})

            # 4. Verificar que un mismo producto recibe las 4 plantillas oscuras + 4 luminosas (8 distintas) sin repetir
            target_prod = catalog[0]
            st_single = rotation_manager.load_state()
            st_single["product_design_history"] = {}
            st_single["recent_design_templates"] = []
            seen_templates = set()
            for _ in range(8):
                tpl, scene, pol = rotation_manager.pick_exclusive_flyer_design(target_prod, st_single, season_id="navidad", rng=rng)
                assert tpl not in seen_templates, f"El producto repitió diseño: {tpl}"
                seen_templates.add(tpl)
                rotation_manager.record_flyer_design_usage(st_single, target_prod["id"], tpl, scene, polarity=pol)

            # 5. Verificar banco de placas Hiperrealista de Cine + alternancia estricta de Avatar (1 SÍ -> 1 NO) + pausa impermeabilizantes
            plates_dir = Path(__file__).parent / "assets" / "cinema_plates"
            required_plates = [
                "p1_before.jpg", "p1_before_depth.png",
                "p2_roller.jpg", "p2_roller_depth.png", "p2_roller_water.png",
                "p3_pedestal.jpg", "p3_pedestal_depth.png", "p3_pedestal_sway.png",
                "p4_washable.jpg", "p4_washable_depth.png", "p4_washable_water.png", "p4_washable_sway.png",
                "p5_after.jpg", "p5_after_depth.png",
                "ext_facade.jpg", "ext_facade_depth.png", "ext_facade_sway.png",
                "metal_gate.jpg", "metal_gate_depth.png",
                "avatar_presenter.jpg", "avatar_presenter_depth.png",
                "avatar_paint_roller.jpg", "avatar_paint_roller_depth.png", "avatar_paint_roller_water.png",
                "avatar_paint_brush.jpg", "avatar_paint_brush_depth.png",
                "avatar_clean_surface.jpg", "avatar_clean_surface_depth.png",
                "contact_shadow.png",
            ]
            for fn in required_plates:
                assert (plates_dir / fn).exists(), f"Falta placa hiperrealista de cine: {plates_dir / fn}"

            import auto_publish_slot

            avatar_seq = []
            st_av = rotation_manager.load_state()
            for i in range(6):
                rotation_manager.save_state(st_av)
                prod_v, st_av = auto_publish_slot.pick_next_video_product(
                    catalog, (date(2026, 6, 1) + timedelta(days=i * 3)).isoformat()
                )
                assert not auto_publish_slot.is_waterproofing_product(prod_v), (
                    f"Producto impermeabilizante no debería salir en video pausado: {prod_v['name']}"
                )
                avatar_seq.append(bool(st_av["last_video_had_avatar"]))
            assert avatar_seq == [True, False, True, False, True, False], (
                f"Se rompió la alternancia de avatar 1 SÍ / 1 NO: {avatar_seq}"
            )

            # 6. Verificar bloqueo por familia visual (si salió ESMALT-BET Deluxe 552 esta semana, NO puede salir 557 ni 559)
            st_fam = rotation_manager.load_state()
            st_fam["history"].append({
                "date": "2026-12-18",
                "mode": "live_reel_volumetric_pro_voice",
                "video_product": {"id": 552, "name": "ESMALT-BET DELUXE SECADO RAPIDO"},
            })
            for _ in range(30):
                p_next, _ = rotation_manager.pick_product_smart_rotation(
                    catalog, st_fam, "2026-12-20", mode="video", gap_days=3, home_only=True, rng=rng
                )
                assert p_next["id"] not in {552, 557, 559}, (
                    f"Se repitió la familia ESMALT-BET en la misma semana: {p_next['name']}"
                )

        print(
            "OK: 12 escenas CGI + 29 placas Hiperrealista de Cine presentes, efecto ajedrez 100% alternado, "
            "alternancia Avatar 1 SÍ / 1 NO, bloqueo de familia visual semanal y pausa de videos impermeabilizantes activos."
        )
    finally:
        rotation_manager.STATE_FILE = orig_state_file


if __name__ == "__main__":
    test_checkerboard_and_smart_rotation()
