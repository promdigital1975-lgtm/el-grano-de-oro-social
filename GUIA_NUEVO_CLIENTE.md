# Guía Rápida: Lanzar un Nuevo Cliente en 15 Minutos

Este repositorio ya funciona como **Plantilla Maestra Multi-Cliente**. Toda la identidad de la marca vive en `brand.json`, así que no necesitas reescribir el motor ni gastar créditos creando todo desde cero.

## Paso 1: Duplicar el repositorio para el nuevo cliente
1. Crea un repositorio nuevo en GitHub (por ejemplo: `cliente-x-social`).
   - *Tip de ahorro:* en tu cuenta gratis de GitHub caben **3 a 4 clientes** (2,000 min/mes). A partir del 4.º cliente, crea el repo en la cuenta de GitHub del cliente y agrégalo como colaborador.
2. Clona este repositorio y súbelo al repositorio del nuevo cliente.

## Paso 2: Configurar `brand.json`
1. Copia `brand.example.json` sobre `brand.json` y rellena:
   - Nombre, eslogan, RIF, dirección, WhatsApp y dominio web.
   - `instagram_id`, `facebook_page_id`, `instagram_handle` y `tiktok_handle`.
   - `woocommerce_store_api` (si tiene tienda WooCommerce) o carga los productos en `data/catalog.json`.
   - `avatar_role_label` (ej. `EJECUTIVA DE VENTAS`, `ASESOR COMERCIAL`, etc.).
2. Reemplaza los archivos de imagen del cliente:
   - Logos en `assets/brand/`
   - Avatar (si usa) en `assets/avatar/`
3. Ejecuta en terminal (o pídelo en un chat nuevo):
   ```bash
   python3 setup_new_client.py --reset-state --check
   python3 sync_catalog.py
   ```

## Paso 3: Conectar redes (Secrets en GitHub)
En el repositorio del nuevo cliente entra a **Settings → Secrets and variables → Actions** y agrega:
- `META_ACCESS_TOKEN`: Token de Meta Graph API de la cuenta del cliente (Instagram + Facebook).
- `BUFFER_API_KEY`: Llave de Buffer Free con el TikTok del cliente conectado (hasta 3 cuentas de TikTok gratis por cuenta de Buffer).
- *(Opcional)* `BUFFER_TIKTOK_CHANNEL_ID`: solo si tienes varias cuentas de TikTok en el mismo Buffer y quieres fijar una exacta.

## Paso 4: Verificar sin publicar
En GitHub → **Actions → Auto-Publish → Run workflow**:
- Ejecuta `slot = tiktok_check` para confirmar que TikTok responde `"ok": true` sin publicar nada.

¡Listo! Desde ese momento el nuevo cliente corre en piloto automático gastando **0 créditos de Antigravity**.
