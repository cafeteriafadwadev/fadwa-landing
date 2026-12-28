"""Pedidos publicos: el borde solo reenvia a platform (RF-050, RF-004).

- No guarda pedidos, no calcula montos y no inventa respuesta: si platform no responde,
  el cliente recibe 503 y no queda nada local.
- La credencial de servicio vive solo aqui (PUBLIC_API_TOKEN); nunca llega al navegador.
- Apagado por defecto: ORDERS_ENABLED=1 lo activa (decision explicita por ambiente).
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

MAX_BODY = 4096
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_INTERNAL_CODE_RE = re.compile(r"\b(?:RF|ADR)-\d+\b", re.IGNORECASE)
_INTERNAL_LEAK_RE = re.compile(
    r"(traceback|psycopg|exception|\bsql\b|\bselect\s+|\binsert\s+|\bupdate\s+|\bdelete\s+|file\s+\"/)" ,
    re.IGNORECASE,
)
MENSAJES = {404: "no encontrado", 409: "conflicto con el estado del pedido o de la mesa", 422: "pedido no valido",
            429: "demasiados intentos"}
CODIGOS = {409: ("clave_reutilizada", "mesa_ocupada", "qr_cerrado"), 422: ("pedido_invalido", "qr_invalido", "pin_incorrecto"),
           429: ("mesa_bloqueada", "limite_tasa")}
UNAVAILABLE = (503, {"error": "los pedidos no estan disponibles ahora; no se guardo nada"})


def enabled() -> bool:
    return (os.environ.get("ORDERS_ENABLED") or "").strip() == "1"


def _base() -> str:
    return (os.environ.get("PLATFORM_PUBLIC_URL") or os.environ.get("BACKEND_URL") or "http://127.0.0.1:8000").rstrip("/")


def _safe_detalle(raw: object) -> str | None:
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        raw = raw[0].get("msg")
    if not isinstance(raw, str):
        return None
    limpio = _CONTROL_RE.sub(" ", raw)
    limpio = _INTERNAL_CODE_RE.sub("", limpio)
    limpio = " ".join(limpio.split()).strip(" .:-")
    if not limpio or _INTERNAL_LEAK_RE.search(limpio):
        return None
    return limpio[:160]


def _call(method: str, path: str, headers: dict[str, str], body: bytes | None = None) -> tuple[int, dict]:
    token = (os.environ.get("PUBLIC_API_TOKEN") or "").strip()
    if not token:
        return UNAVAILABLE
    request = urllib.request.Request(
        _base() + path,
        data=body,
        method=method,
        headers={"Accept": "application/json", "User-Agent": "FadwaLanding/1.0",
                 "Authorization": f"Bearer {token}", **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return response.status, json.loads(response.read(MAX_BODY * 8).decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code >= 500:
            return UNAVAILABLE
        try:
            detail = json.loads(error.read(MAX_BODY * 8).decode("utf-8"))
        except ValueError:
            detail = {}
        # Solo pasan codigos de negocio conocidos; en 422 se reenvia ademas un detalle saneado y seguro para el cliente.
        if error.code in MENSAJES:
            raw_detail = detail.get("detail")
            codigo = raw_detail.get("codigo") if isinstance(raw_detail, dict) else None
            if codigo not in CODIGOS.get(error.code, ()):
                codigo = None
            payload: dict = {"error": MENSAJES[error.code], "codigo": codigo}
            if error.code == 422 and codigo in (None, "pedido_invalido"):
                raw_msg = raw_detail.get("detalle") if isinstance(raw_detail, dict) else raw_detail
                detalle = _safe_detalle(raw_msg)
                if detalle:
                    payload["detalle"] = detalle
            return error.code, payload
        return UNAVAILABLE
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return UNAVAILABLE


def create_order(raw_body: bytes, idempotency_key: str | None) -> tuple[int, dict]:
    if not idempotency_key or not KEY_RE.match(idempotency_key):
        return 400, {"error": "falta una Idempotency-Key valida"}
    if len(raw_body) > MAX_BODY:
        return 413, {"error": "pedido demasiado grande"}
    try:
        parsed = json.loads(raw_body.decode("utf-8"))
    except ValueError:
        return 400, {"error": "JSON invalido"}
    if not isinstance(parsed, dict):
        return 400, {"error": "JSON invalido"}
    return _call("POST", "/api/v1/public/orders",
                 {"Content-Type": "application/json", "Idempotency-Key": idempotency_key}, raw_body)


def get_pickup_qr(token: str) -> tuple[int, bytes | dict]:
    """SVG del QR del codigo de retiro. Se pide a platform con la credencial de servicio; el borde no genera ni guarda nada."""
    if not TOKEN_RE.match(token):
        return 404, {"error": "no encontrado"}
    clave = (os.environ.get("PUBLIC_API_TOKEN") or "").strip()
    if not clave:
        return UNAVAILABLE
    request = urllib.request.Request(_base() + f"/api/v1/public/orders/{token}/pickup-qr", method="GET",
                                     headers={"Accept": "image/svg+xml", "User-Agent": "FadwaLanding/1.0", "Authorization": f"Bearer {clave}"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            datos = response.read(200_000)
            if "svg" not in (response.headers.get("Content-Type") or "") or not datos.lstrip().startswith((b"<?xml", b"<svg")):
                return UNAVAILABLE
            return 200, datos
    except urllib.error.HTTPError as error:
        return (404, {"error": "no encontrado"}) if error.code == 404 else UNAVAILABLE
    except (urllib.error.URLError, TimeoutError, OSError):
        return UNAVAILABLE


def get_order(token: str) -> tuple[int, dict]:
    if not TOKEN_RE.match(token):
        return 404, {"error": "no encontrado"}
    return _call("GET", f"/api/v1/public/orders/{token}", {})
