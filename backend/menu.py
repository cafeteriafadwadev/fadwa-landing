"""Proyeccion de solo lectura del menu publico vigente.

No guarda precios, no escribe la carta y no reenvia la administracion.
Fuente: MENU_SOURCE=legacy (proxy www) o platform (/api/v1/public/catalog).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_UPSTREAM = "https://www.cafeteriafadwa.com/api/menu"
DEFAULT_PLATFORM_URL = "http://127.0.0.1:8000"
MAX_BYTES = 2_000_000
CATEGORY_KEYS = {"id", "title", "subtitle", "note", "extra", "position", "items"}
ITEM_KEYS = {"id", "title", "description", "price", "note", "variants", "active", "categoryId", "station", "currency", "revision"}
VARIANT_KEYS = {"id", "name", "price"}
MENUS_PUBLICOS = frozenset({"carta", "interludio"})


class MenuUpstreamError(Exception):
    """La fuente de carta no respondio o respondio mal."""


def menu_source() -> str:
    valor = (os.environ.get("MENU_SOURCE") or "legacy").strip().lower()
    return valor if valor in ("legacy", "platform") else "legacy"


def normalizar_menu(menu: str | None) -> str:
    """Query param ?menu=carta|interludio. Por defecto carta; cualquier otro valor cae a carta."""
    valor = (menu or "carta").strip().lower()
    return valor if valor in MENUS_PUBLICOS else "carta"


def _texto_nota(origen: dict):
    """Nota publica del producto o categoria. Platform puede mandarla como `note` o `nota`."""
    note = origen.get("note")
    if note not in (None, ""):
        return note
    nota = origen.get("nota")
    if nota not in (None, ""):
        return nota
    if "note" in origen:
        return "" if note is None else note
    if "nota" in origen:
        return "" if nota is None else nota
    return None


def project_public(payload: dict, *, source: str = "public-menu-upstream") -> dict:
    if not isinstance(payload, dict) or not isinstance(payload.get("categories"), list):
        raise ValueError("el menu publico no trae categorias")
    categories = []
    for category in payload["categories"]:
        if not isinstance(category, dict):
            continue
        items = []
        for item in category.get("items") or []:
            if not isinstance(item, dict):
                continue
            public = {key: item[key] for key in ITEM_KEYS if key in item}
            nota = _texto_nota(item)
            if nota is not None:
                public["note"] = nota
            variants = []
            for variant in item.get("variants") or []:
                if isinstance(variant, dict):
                    variants.append({key: variant[key] for key in VARIANT_KEYS if key in variant})
            if variants:
                public["variants"] = variants
            elif "variants" in public:
                public.pop("variants")
            items.append(public)
        projected = {key: category[key] for key in CATEGORY_KEYS if key in category and key != "items"}
        nota_cat = _texto_nota(category)
        if nota_cat is not None:
            projected["note"] = nota_cat
        projected["items"] = items
        categories.append(projected)
    return {"categories": categories, "source": source, "writable": False}


def _leer_json(url: str, headers: dict[str, str], timeout: float = 8.0) -> dict:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if getattr(response, "status", 200) >= 500:
                raise MenuUpstreamError("upstream 5xx")
            raw = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code >= 500:
            raise MenuUpstreamError(f"upstream {error.code}") from error
        raise MenuUpstreamError(f"upstream {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise MenuUpstreamError("upstream no disponible") from error
    if len(raw) > MAX_BYTES:
        raise ValueError("el menu publico supera el tamano admitido")
    return json.loads(raw.decode("utf-8"))


def fetch_legacy_menu(url: str) -> dict:
    payload = _leer_json(
        url,
        {"Accept": "application/json", "User-Agent": "FadwaLanding/1.0"},
    )
    return project_public(payload, source="public-menu-upstream")


def platform_catalog_url(menu: str | None = None) -> str:
    base = (os.environ.get("PLATFORM_PUBLIC_URL") or os.environ.get("BACKEND_URL") or DEFAULT_PLATFORM_URL).rstrip("/")
    url = f"{base}/api/v1/public/catalog"
    if normalizar_menu(menu) == "interludio":
        url += "?menu=interludio"
    return url


def fetch_platform_menu(client_headers: dict[str, str] | None = None, menu: str | None = None) -> dict:
    token = (os.environ.get("PUBLIC_API_TOKEN") or "").strip()
    if not token:
        raise MenuUpstreamError("PUBLIC_API_TOKEN no configurado")
    headers = {
        **(client_headers or {}),
        "Accept": "application/json",
        "User-Agent": "FadwaLanding/1.0",
        "Authorization": f"Bearer {token}",
    }
    payload = _leer_json(platform_catalog_url(menu), headers)
    # Adaptar al shape que carta.js ya espera (categories[].items[]).
    return project_public(payload, source="platform-public-catalog")


def _no_vacio(menu: dict) -> dict:
    """Una carta sin un solo producto no se publica: se trata como fuente caida para que el cliente conserve la ultima carta buena.
    (Antes un catalogo vacio, p. ej. una plataforma sin carta publicada, borraba los productos de la pagina.)"""
    if not any(category.get("items") for category in menu.get("categories", [])):
        raise MenuUpstreamError("la carta vigente no trae productos")
    return menu


def fetch_public_menu(
    url: str | None = None,
    *,
    permitir_vacio: bool = False,
    client_headers: dict[str, str] | None = None,
    menu: str | None = None,
) -> dict:
    """`permitir_vacio` solo para menus secundarios (Interludio) que pueden estar legitimamente sin productos.

    `menu` elige la carta publica: `carta` (defecto) o `interludio`. No hay cache compartida:
    cada consulta lee su propia fuente, asi una lectura de carta nunca pisa Interludio.
    """
    menu_norm = normalizar_menu(menu)
    comprobar = (lambda m: m) if permitir_vacio else _no_vacio
    if menu_source() == "platform":
        return comprobar(fetch_platform_menu(client_headers=client_headers, menu=menu_norm))
    if not url:
        url = os.environ.get("MENU_UPSTREAM", DEFAULT_UPSTREAM)
    return comprobar(fetch_legacy_menu(url))


# Compatibilidad con imports previos
def fetch_public_menu_legacy(url: str) -> dict:
    return fetch_legacy_menu(url)
