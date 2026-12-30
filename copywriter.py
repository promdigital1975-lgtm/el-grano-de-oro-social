#!/usr/bin/env python3
"""
Motor de Copywriting de Ventas para Betel Colores.
Genera copys optimizados para Instagram, Facebook Fan Page, Historias y TikTok,
extraídos directamente de las fichas reales de https://betelcolores.com/,
con emojis, hashtags de tendencia, llamado a la web y WhatsApp (Asesoría GRATIS).
"""

import re
import urllib.parse

from brand_config import get_copywriter_brand_dict

_BC = get_copywriter_brand_dict()
BRAND = {
    "name": _BC["name"],
    "tagline": _BC["tagline"],
    "website": _BC["website"],
    "website_domain": _BC["website_domain"],
    "whatsapp_display": _BC["whatsapp_display"],
    "whatsapp_number": _BC["whatsapp_e164"],
    "location": _BC["location"],
    "instagram": _BC["instagram"],
    "tiktok": _BC["tiktok"],
    "facebook": "https://www.facebook.com/profile.php?id=61595184123170",
}

# Horarios de mayor tráfico en Venezuela (VET / UTC-4) alineados con IG, FB y TikTok
PEAK_SCHEDULE = {
    "flyer_1": {
        "time_vet": "11:00 AM (Hora Venezuela)",
        "slot": "Bloque Mañana — Alto Alcance",
        "why": "Pico de planificación de compras y remodelación (coincide con el horario clave de Betel Colores).",
    },
    "story_1": {
        "time_vet": "11:15 AM (Hora Venezuela)",
        "slot": "Historia Mañana — Encuesta + Tráfico a WhatsApp",
        "why": "Refuerza el Flyer 1 y captura consultas inmediatas antes del mediodía.",
    },
    "flyer_2": {
        "time_vet": "3:00 PM (Hora Venezuela)",
        "slot": "Bloque Tarde — Descubrimiento y Guardados",
        "why": "Hora de pausa laboral con alta tasa de guardados y compartidos en IG/FB.",
    },
    "story_2": {
        "time_vet": "3:30 PM (Hora Venezuela)",
        "slot": "Historia Tarde — Solución Rápida + Link Tienda",
        "why": "Empuja tráfico directo a https://betelcolores.com/ y cotizaciones rápidas.",
    },
    "video_diario": {
        "time_vet": "6:30 PM – 7:00 PM (Hora Venezuela) — Lunes, Miércoles y Sábado",
        "slot": "Hora Estelar — Video Explicativo (TikTok + IG Reels + FB Reels)",
        "why": "Máxima retención de video corto en Venezuela los lunes, miércoles y sábados al regresar a casa.",
    },
    "flyer_3": {
        "time_vet": "8:00 PM (Hora Venezuela)",
        "slot": "Bloque Noche — Cierre de Ventas",
        "why": "Segundo pico de oro de Betel Colores: parejas y familias deciden compras y escriben al WhatsApp.",
    },
    "story_3": {
        "time_vet": "8:15 PM (Hora Venezuela)",
        "slot": "Historia Noche — Último Llamado a Asesoría GRATIS",
        "why": "Convierte espectadores nocturnos en mensajes directos para cotizar al día siguiente.",
    },
}


def get_season_theme(month: int | None = None, day: int | None = None) -> dict:
    """Devuelve tema estacional automático para Venezuela (copy, badge, hashtags y acentos visuales)."""
    from datetime import date

    today = date.today()
    m = month or today.month
    d = day or today.day
    if m in (11, 12):
        return {
            "id": "navidad",
            "badge": "🎄 ESPECIAL NAVIDAD • RENUEVA TU HOGAR",
            "kicker": "★ ESPECIAL NAVIDAD Y FIN DE AÑO • MARACAY ★",
            "hook_prefix": "🎄✨ ¡Aún estás a tiempo de estrenar hogar esta Navidad!",
            "seasonal_cta": "🎁 Recibe el Año Nuevo estrenando espacios renovados y protegidos.",
            "hashtags": ["#NavidadVenezuela", "#HogarEnNavidad", "#FinDeAño2026", "#EstrenaHogar"],
            "accent_gold": "#F5C542",
            "accent_secondary": "#16A34A",
        }
    if m == 1 and d <= 15:
        return {
            "id": "ano_nuevo",
            "badge": "✨ AÑO NUEVO • ESTRENA HOGAR",
            "kicker": "★ COMIENZA EL AÑO RENOVANDO TUS ESPACIOS ★",
            "hook_prefix": "✨🥂 ¡Arranca el Año Nuevo estrenando paredes y espacios impecables!",
            "seasonal_cta": "🌟 Haz realidad tus proyectos de remodelación este nuevo año.",
            "hashtags": ["#AñoNuevo2027", "#HogarRenovado", "#ProyectosDeHogar", "#EstrenaHogar"],
            "accent_gold": "#F5D061",
            "accent_secondary": "#D97706",
        }
    if m in (1, 2, 3, 4):
        return {
            "id": "verano_seco",
            "badge": "☀️ TEMPORADA SECA • PROTEGE TU HOGAR",
            "kicker": "★ TEMPORADA IDEAL PARA PINTAR E IMPERMEABILIZAR ★",
            "hook_prefix": "☀️🏠 ¡Aprovecha la temporada seca antes de las lluvias!",
            "seasonal_cta": "🛡️ Protege hoy tus techos y fachadas con máxima durabilidad.",
            "hashtags": ["#TemporadaSeca", "#ImpermeabilizaATiempo", "#RenuevaTuCasa", "#TendenciasHogar"],
            "accent_gold": "#FFD000",
            "accent_secondary": "#2E9E1E",
        }
    return {
        "id": "lluvias",
        "badge": "🌧️ TEMPORADA DE LLUVIAS • CERO FILTRACIONES",
        "kicker": "★ PROTECCIÓN TOTAL CONTRA LLUVIA Y HUMEDAD ★",
        "hook_prefix": "🌧️🛡️ ¡Que las lluvias no dañen las paredes ni techos de tu casa!",
        "seasonal_cta": "💧 Protege tu inversión hoy mismo con soluciones de alto desempeño.",
        "hashtags": ["#TemporadaDeLluvias", "#AdiosGoteras", "#AdiosHumedad", "#HogarProtegido"],
        "accent_gold": "#FFD000",
        "accent_secondary": "#0EA5E9",
    }


def whatsapp_link(message: str) -> str:
    return f"https://wa.me/{BRAND['whatsapp_number']}?text={urllib.parse.quote(message)}"


def _clean_bullet(text: str, max_len: int = 125) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"^[^\wáéíóúñÁÉÍÓÚÑ]+", "", t).strip()
    if len(t) <= max_len:
        return t
    # Cortar en el último punto o coma razonable antes de max_len
    cut = t[:max_len]
    for sep in (". ", "; ", ", "):
        pos = cut.rfind(sep)
        if pos >= int(max_len * 0.55):
            return cut[:pos].rstrip(" .,;:") + "."
    cut = cut.rsplit(" ", 1)[0].rstrip(" .,;:")
    # Quitar artículos/preposiciones colgantes al final
    dangling = {"de", "del", "la", "el", "los", "las", "un", "una", "a", "y", "o", "en", "con", "para", "por", "su", "que"}
    words = cut.split()
    while words and words[-1].lower() in dangling:
        words.pop()
    return " ".join(words) + "."


def pick_short_benefits(product: dict, count: int = 3) -> list[str]:
    raw = [b for b in product.get("benefits", []) if len(b) > 12]
    if not raw and product.get("summary"):
        raw = [s.strip() for s in re.split(r"[.;]\s+", product["summary"]) if len(s.strip()) > 18]
    cleaned = [_clean_bullet(x, 125) for x in raw[:count]]
    fallbacks = [
        "Fórmula de alto desempeño diseñada para el clima venezolano.",
        "Excelente rendimiento, adherencia y durabilidad garantizada.",
        "Asesoría técnica personalizada sin costo en Betel Colores.",
    ]
    while len(cleaned) < count:
        cleaned.append(fallbacks[len(cleaned) % len(fallbacks)])
    return cleaned[:count]


def pick_usage_steps(product: dict) -> list[dict]:
    """Construye 3 pasos claros de uso para el hogar extraídos de la ficha real del producto."""
    app_lines = [a for a in product.get("application", []) if len(a) > 15]
    rec_lines = [r for r in product.get("recommendations", []) if len(r) > 15]
    yield_lines = [y for y in product.get("yield", []) if len(y) > 10]

    step1 = "Limpia muy bien la superficie: libre de polvo, grasa, humedad suelta o pintura deteriorada."
    for line in app_lines + rec_lines:
        if any(k in line.lower() for k in ("limpia", "superficie", "prepar", "seca", "polvo")):
            step1 = _clean_bullet(line, 110)
            break

    step2 = "Aplica de manera uniforme con brocha, rodillo o llana siguiendo las indicaciones de tu asesor Betel."
    for line in app_lines:
        if any(k in line.lower() for k in ("aplica", "brocha", "rodillo", "llana", "inyect", "mezcl", "capa", "mano")):
            if _clean_bullet(line, 110) != step1:
                step2 = _clean_bullet(line, 110)
                break

    step3 = "Deja secar el tiempo recomendado y disfruta una protección duradera y un acabado profesional en tu hogar."
    for line in app_lines + yield_lines:
        if any(k in line.lower() for k in ("secado", "segunda mano", "curado", "hora", "m²", "rendimiento")):
            if _clean_bullet(line, 110) not in (step1, step2):
                step3 = _clean_bullet(line, 110)
                break

    return [
        {"num": "01", "title": "PREPARA LA SUPERFICIE", "detail": step1},
        {"num": "02", "title": "APLICA EL PRODUCTO", "detail": step2},
        {"num": "03", "title": "SECADO Y RESULTADO", "detail": step3},
    ]


def category_hashtags(product: dict, platform: str = "instagram") -> list[str]:
    season = get_season_theme()
    cats = " ".join(product.get("categories", [])).lower() + " " + product["name"].lower()
    base = [
        "#BetelColores",
        "#Maracay",
        "#Aragua",
        "#Venezuela",
        "#RemodelacionHogar",
        "#SolucionesParaElHogar",
        "#PinturasVenezuela",
    ]
    if any(k in cats for k in ("impermeabiliz", "humedad", "gotera", "grieta", "inyect", "betelflex", "implastic")):
        niche = ["#Impermeabilizacion", "#AdiosGoteras", "#AdiosHumedad", "#TechosSeguros", "#ProtegeTuHogar"]
    elif any(k in cats for k in ("primer", "antialcalino", "sellador")):
        niche = ["#ParedesInteriores", "#PrimerAcrilico", "#PintarCasa", "#DecoracionInteriores", "#DrywallVenezuela"]
    elif any(k in cats for k in ("microcemento", "estuco", "epox", "preparación", "pasta")):
        niche = ["#Microcemento", "#AcabadosModernos", "#RenuevaTuCasa", "#DisenoDeInteriores", "#PisosYParedes"]
    elif any(k in cats for k in ("esmalte", "herreria", "anticorrosivo", "fondo herreria", "alquídic")):
        niche = ["#Herreria", "#ProteccionAnticorrosiva", "#MantenimientoHogar", "#RenovacionTotal"]
    else:
        niche = ["#PinturaDeCaucho", "#ColorParaTuHogar", "#DecoracionHogar", "#PinturasMaracay", "#HogarRenovado"]

    if platform == "tiktok":
        return ["#TikTokVenezuela", "#HogarVenezuela", "#TipsDeHogar", "#BetelColores", "#Maracay"] + season["hashtags"][:2] + niche[:2]
    if platform == "facebook":
        return base[:4] + season["hashtags"][:2] + niche[:3]
    return base + season["hashtags"][:3] + niche + ["#DeliveryGratisMaracay", "#AsesoriaGratis"]


def build_flyer_package(product: dict, index: int) -> dict:
    """Genera copy de alto impacto para IG Feed, FB Fan Page y Story asociada con tema de temporada."""
    season = get_season_theme()
    name = product["name"]
    cat = product["categories"][0] if product.get("categories") else "Soluciones Betel"
    hp = product["home_problem"]
    benefits = pick_short_benefits(product, 3)
    wa_msg = f"Hola Betel Colores! Vi {name} en sus redes y quiero mi ASESORÍA GRATIS y cotización."
    wa_url = whatsapp_link(wa_msg)

    # Títulos cortos para el diseño gráfico del Flyer (3 estilos distintos + acento de temporada)
    if index == 1:
        headline = hp["hook"]
        sub_badge = season["badge"]
        cta_banner = "ESCRÍBENOS AL WHATSAPP • ASESORÍA 100% GRATIS"
    elif index == 2:
        headline = f"TRANSFORMA TUS ESPACIOS CON {name.upper()}"
        if len(headline) > 52:
            headline = f"CALIDAD QUE SE NOTA: {name.upper()}"
        sub_badge = season["badge"]
        cta_banner = "DELIVERY GRATIS EN MARACAY • COTIZA HOY"
    else:
        headline = "¡NO GASTES DOBLE! INVIERTE EN CALIDAD REAL"
        sub_badge = season["badge"]
        cta_banner = "PIDE TU ASESORÍA GRATIS POR WHATSAPP"

    bullets_txt = "\n".join(f"✅ {b}" for b in benefits)
    summary_short = _clean_bullet(product.get("summary") or hp["solution_angle"], 190)

    ig_tags = " ".join(category_hashtags(product, "instagram"))
    fb_tags = " ".join(category_hashtags(product, "facebook"))

    instagram_caption = (
        f"{season['hook_prefix']}\n"
        f"🔥 {hp['hook']}\n\n"
        f"Conoce {name} de Betel Colores 🎨✨ — {hp['solution_angle']}.\n\n"
        f"💡 ¿Por qué elegirlo para tu proyecto?\n"
        f"{bullets_txt}\n\n"
        f"📌 Ideal para: {hp['home_zone']}.\n"
        f"{season['seasonal_cta']}\n"
        f"🚚 ¡Delivery GRATIS en todo Maracay!\n\n"
        f"💬 ¿No sabes cuántos litros o galones necesitas? Escríbenos ahora al WhatsApp {BRAND['whatsapp_display']} "
        f"(link en nuestra bio) y recibe ASESORÍA TÉCNICA 100% GRATIS 📲👇\n"
        f"🌐 Visita nuestra tienda online: betelcolores.com\n\n"
        f"💾 ¡Guarda este post y compártelo con quien está renovando su hogar!\n\n"
        f"{ig_tags}"
    )

    facebook_caption = (
        f"{season['hook_prefix']}\n"
        f"🏠✨ {hp['hook']}\n\n"
        f"En Betel Colores tenemos la solución exacta para tu hogar o proyecto: {name} ({cat}).\n"
        f"{summary_short}\n\n"
        f"Lo que obtienes con este producto:\n"
        f"{bullets_txt}\n\n"
        f"{season['seasonal_cta']}\n\n"
        f"🎁 ASESORÍA COMPLETAMENTE GRATIS por WhatsApp para elegir el producto exacto y calcular tu rendimiento sin gastar de más:\n"
        f"👉 Escríbenos directo aquí: {wa_url}\n"
        f"📞 WhatsApp: {BRAND['whatsapp_display']}\n\n"
        f"🛒 Ver ficha técnica y comprar online:\n"
        f"👉 {product['permalink']}\n"
        f"🌐 Tienda completa: {BRAND['website']}\n\n"
        f"📍 Visítanos en {BRAND['location']} — ¡Contamos con delivery GRATIS en Maracay! 🚚🎨\n\n"
        f"{fb_tags}"
    )

    # Copy para la Historia correspondiente (IG Stories & FB Stories)
    prob_clean = re.sub(r"\s+en\s+casa$", "", hp["problem_title"], flags=re.I).lower()
    story_questions = [
        f"¿Tienes {prob_clean} en tu hogar? 👀",
        f"¿List@ para renovar {hp['home_zone'].lower()}? 🎨✨",
        "¿Quieres cotizar con asesoría experta GRATIS? 📲",
    ]
    story_polls = [
        ("¡Sí, urgente! 🙋‍♂️", "Quiero asesoría 💬"),
        ("¡Me encanta! 🔥", "Envíenme info 📲"),
        ("Escribir al WhatsApp 🟢", "Ver tienda web 🌐"),
    ]

    story_data = {
        "headline": hp["problem_title"].upper() if index == 1 else name.upper(),
        "question": story_questions[(index - 1) % 3],
        "poll_options": story_polls[(index - 1) % 3],
        "sticker_cta": "TOCA AQUÍ 👉 ASESORÍA GRATIS POR WHATSAPP",
        "sticker_url": wa_url,
        "secondary_url": product["permalink"],
        "benefit_highlight": benefits[0],
        "caption_note": (
            f"Colocar Sticker de ENLACE apuntando a {wa_url} con texto '💬 Asesoría GRATIS WhatsApp' "
            f"y Sticker de ENCUESTA: '{story_questions[(index - 1) % 3]}' ({story_polls[(index - 1) % 3][0]} / {story_polls[(index - 1) % 3][1]})."
        ),
    }

    return {
        "slot_index": index,
        "season": season,
        "product": product,
        "schedule_flyer": PEAK_SCHEDULE[f"flyer_{index}"],
        "schedule_story": PEAK_SCHEDULE[f"story_{index}"],
        "flyer_design_copy": {
            "sub_badge": sub_badge,
            "headline": headline,
            "product_name": name,
            "category": cat,
            "benefits": benefits,
            "cta_banner": cta_banner,
            "whatsapp": BRAND["whatsapp_display"],
            "website": "betelcolores.com",
        },
        "instagram_caption": instagram_caption,
        "facebook_caption": facebook_caption,
        "story": story_data,
        "whatsapp_url": wa_url,
    }


def build_video_package(product: dict) -> dict:
    """Genera guión, escenas visuales y copys para el Video Diario (soluciones para el hogar)."""
    name = product["name"]
    hp = product["home_problem"]
    benefits = pick_short_benefits(product, 3)
    steps = pick_usage_steps(product)
    wa_msg = f"Hola Betel Colores! Vi el video de {name} y quiero mi ASESORÍA GRATIS para mi hogar."
    wa_url = whatsapp_link(wa_msg)

    # Guión ágil (~30-38 seg) para máxima retención en TikTok e Instagram Reels
    scenes = [
        {
            "id": 1,
            "tag": "PROBLEMA EN EL HOGAR",
            "title": hp["hook"],
            "subtitle": f"Solución real para {hp['home_zone'].lower()}",
            "voiceover": f"{hp['hook']} Mira esta solución real para tu hogar.",
            "caption": hp["hook"],
        },
        {
            "id": 2,
            "tag": "LA SOLUCIÓN BETEL COLORES",
            "title": name,
            "subtitle": hp["solution_angle"],
            "voiceover": f"Conoce {name} de Betel Colores: {hp['solution_angle']}.",
            "caption": f"Conoce {name} ✨ {hp['solution_angle']}",
        },
        {
            "id": 3,
            "tag": "¿CÓMO SE USA EN CASA?",
            "title": "APLICACIÓN EN 3 PASOS",
            "steps": steps,
            "voiceover": (
                f"¿Cómo se aplica? Muy fácil: "
                f"Paso uno, {steps[0]['detail']} "
                f"Paso dos, {steps[1]['detail']} "
                f"Y paso tres, {steps[2]['detail']}"
            ),
            "caption": "Paso 1: Prepara • Paso 2: Aplica • Paso 3: Protege",
        },
        {
            "id": 4,
            "tag": "RESULTADOS PARA TU HOGAR",
            "title": "VENTAJAS QUE MARCAN LA DIFERENCIA",
            "benefits": benefits,
            "voiceover": f"Tendrás {benefits[0].lower()} y máxima durabilidad para tu casa.",
            "caption": f"✅ {benefits[0]}",
        },
        {
            "id": 5,
            "tag": "ASESORÍA TÉCNICA GRATIS",
            "title": "¡ESCRÍBENOS HOY AL WHATSAPP!",
            "subtitle": "Te guiamos gratis para que compres exacto lo que tu hogar necesita",
            "voiceover": (
                "Escríbenos al WhatsApp para tu asesoría cien por ciento gratis "
                "o visita betelcolores punto com. ¡Delivery gratis en Maracay!"
            ),
            "caption": "📲 WhatsApp +58 414-297-2056 (Asesoría GRATIS) • 🌐 betelcolores.com",
        },
    ]

    tk_tags = " ".join(category_hashtags(product, "tiktok"))
    ig_tags = " ".join(category_hashtags(product, "instagram"))

    tiktok_caption = (
        f"🏠 {hp['hook']} Mira cómo usar {name} paso a paso para solucionarlo en tu hogar ✨🛠️\n\n"
        f"💬 ¿Dudas con tu pared, techo o piso? Escríbenos al WhatsApp {BRAND['whatsapp_display']} "
        f"— ¡La asesoría es 100% GRATIS! 🟢📲\n"
        f"🎁 Suscríbete en betelcolores.com y obtén de 10% a 20% OFF (Delivery gratis en Maracay 🚚)\n\n"
        f"{tk_tags}"
    )

    reels_caption = (
        f"🎬 {hp['hook']}\n\n"
        f"En nuestra guía práctica de soluciones para tu hogar te mostramos paso a paso cómo usar {name} de Betel Colores 🎨🛠️\n\n"
        f"📌 Paso a paso:\n"
        f"1️⃣ {steps[0]['title']}: {steps[0]['detail']}\n"
        f"2️⃣ {steps[1]['title']}: {steps[1]['detail']}\n"
        f"3️⃣ {steps[2]['title']}: {steps[2]['detail']}\n\n"
        f"🟢 ¿Necesitas calcular cuánto producto lleva tu proyecto? Escríbenos al WhatsApp {BRAND['whatsapp_display']} "
        f"y recibe ASESORÍA 100% GRATIS de nuestros expertos 💬✨\n"
        f"🎁 Suscríbete en betelcolores.com y obtén de 10% a 20% OFF 🌐\n"
        f"🚚 Delivery GRATIS en Maracay.\n\n"
        f"{ig_tags}"
    )

    facebook_reels_caption = (
        f"🏠🛠️ {hp['hook']} Mira esta guía práctica de cómo usar {name} en tu hogar.\n\n"
        f"💬 Recibe ASESORÍA TÉCNICA 100% GRATIS directo por WhatsApp aquí 👉 {wa_url}\n"
        f"🎁 Ver producto y suscribirte para 10% a 20% OFF 👉 {product['permalink']}\n"
        f"🚚 Delivery gratis en todo Maracay — {BRAND['name']}, {BRAND['tagline']}.\n\n"
        f"{' '.join(category_hashtags(product, 'facebook'))}"
    )

    return {
        "product": product,
        "schedule": PEAK_SCHEDULE["video_diario"],
        "scenes": scenes,
        "steps": steps,
        "benefits": benefits,
        "tiktok_caption": tiktok_caption,
        "reels_caption": reels_caption,
        "facebook_reels_caption": facebook_reels_caption,
        "whatsapp_url": wa_url,
    }
