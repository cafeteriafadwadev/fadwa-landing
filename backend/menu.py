"""Proyeccion de solo lectura del menu publico vigente.

No guarda precios, no escribe la carta y no reenvia la administracion.
"""
from __future__ import annotations

import json
import urllib.request

DEFAULT_UPSTREAM = "https://www.cafeteriafadwa.com/api/menu"
MAX_BYTES = 2_000_000
CATEGORY_KEYS = {"id", "title", "subtitle", "note", "extra", "items"}
ITEM_KEYS = {"id", "title", "description", "price", "note", "variants", "active", "categoryId"}
VARIANT_KEYS = {"name", "price"}


def project_public(payload: dict) -> dict:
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
        projected["items"] = items
        categories.append(projected)
    return {"categories": categories, "source": "public-menu-upstream", "writable": False}


def fetch_public_menu(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "FadwaLanding/1.0"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("el menu publico supera el tamano admitido")
    return project_public(json.loads(raw.decode("utf-8")))
