"""Contexto del cliente (IP real + geolocalizacion Cloudflare), firma HMAC, Origin Lockdown y Turnstile.

- Extrae la IP real en orden: CF-Connecting-IP -> ultimo salto de X-Forwarded-For -> host de la conexion.
- Firma el contexto con HMAC-SHA256 usando PUBLIC_API_TOKEN para que platform confie en el origen sin spoofing.
- Origin Lockdown opcional (EDGE_SHARED_SECRET): exige X-Fadwa-Edge en /api/* (nunca en /health).
- Cloudflare Turnstile opcional (TURNSTILE_SITE_KEY / TURNSTILE_SECRET_KEY).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Mapping

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


@dataclass(frozen=True)
class ContextoCliente:
    ip: str
    country: str = ""
    region: str = ""
    city: str = ""


def _limpiar(valor: str | None, max_len: int) -> str:
    if not valor:
        return ""
    limpio = _CONTROL_RE.sub("", str(valor)).strip()
    return limpio[:max_len]


def _get_header(headers: Mapping[str, str] | None, nombre: str) -> str | None:
    if headers is None:
        return None
    val = headers.get(nombre)
    if val is not None:
        return val
    objetivo = nombre.lower()
    for k, v in headers.items():
        if k.lower() == objetivo:
            return v
    return None


def extraer_ip(headers: Mapping[str, str] | None, direccion: str) -> str:
    """Orden estricto: CF-Connecting-IP (si viene) -> ultimo salto de X-Forwarded-For -> direccion."""
    cf_ip = _limpiar(_get_header(headers, "CF-Connecting-IP"), 64)
    if cf_ip:
        return cf_ip
    xff = _get_header(headers, "X-Forwarded-For")
    if xff:
        ultimo = _limpiar(xff.split(",")[-1], 64)
        if ultimo:
            return ultimo
    return _limpiar(direccion, 64) or "unknown"


def extraer(headers: Mapping[str, str] | None, direccion: str) -> ContextoCliente:
    ip = extraer_ip(headers, direccion)
    raw_country = _limpiar(_get_header(headers, "CF-IPCountry"), 8).upper()
    country = raw_country if _COUNTRY_RE.match(raw_country) else ""
    region = _limpiar(_get_header(headers, "CF-Region"), 80)
    city = _limpiar(_get_header(headers, "CF-IPCity"), 80)
    return ContextoCliente(ip=ip, country=country, region=region, city=city)


def cabeceras_firmadas(
    ctx: ContextoCliente,
    *,
    token: str | None = None,
    ahora: float | None = None,
) -> dict[str, str]:
    """Genera las cabeceras X-Fadwa-Client-* firmadas con HMAC-SHA256 (identico a fadwa-platform)
    y reenvia X-Fadwa-Edge si EDGE_SHARED_SECRET esta configurado."""
    salida: dict[str, str] = {}
    secreto_token = (os.environ.get("PUBLIC_API_TOKEN") if token is None else token) or ""
    secreto_token = secreto_token.strip()
    if secreto_token:
        ts = str(int(time.time() if ahora is None else ahora))
        mensaje = f"{ts}|{ctx.ip}|{ctx.country}|{ctx.region}|{ctx.city}".encode("utf-8")
        sig = hmac.new(secreto_token.encode("utf-8"), mensaje, hashlib.sha256).hexdigest()
        salida.update({
            "X-Fadwa-Client-IP": ctx.ip,
            "X-Fadwa-Client-Country": ctx.country,
            "X-Fadwa-Client-Region": ctx.region,
            "X-Fadwa-Client-City": ctx.city,
            "X-Fadwa-Client-Ts": ts,
            "X-Fadwa-Client-Sig": sig,
        })
    edge_secret = (os.environ.get("EDGE_SHARED_SECRET") or "").strip()
    if edge_secret:
        salida["X-Fadwa-Edge"] = edge_secret
    return salida


def edge_autorizado(headers: Mapping[str, str] | None) -> bool:
    """Origin Lockdown opcional: si EDGE_SHARED_SECRET esta definido, exige X-Fadwa-Edge igual en tiempo constante."""
    secreto = (os.environ.get("EDGE_SHARED_SECRET") or "").strip()
    if not secreto:
        return True
    recibido = (_get_header(headers, "X-Fadwa-Edge") or "").strip()
    return bool(recibido) and hmac.compare_digest(recibido, secreto)


def turnstile_site_key() -> str:
    return (os.environ.get("TURNSTILE_SITE_KEY") or "").strip()


def turnstile_activo() -> bool:
    return bool((os.environ.get("TURNSTILE_SECRET_KEY") or "").strip())


def verificar_turnstile(token: object, remote_ip: str | None = None) -> bool:
    """Verifica el token de Cloudflare Turnstile si TURNSTILE_SECRET_KEY esta configurado."""
    secret = (os.environ.get("TURNSTILE_SECRET_KEY") or "").strip()
    if not secret:
        return True
    if not isinstance(token, str) or not token.strip() or len(token) > 4096:
        return False
    campos = {"secret": secret, "response": token.strip()}
    if remote_ip:
        campos["remoteip"] = _limpiar(remote_ip, 64)
    body = urllib.parse.urlencode(campos).encode("utf-8")
    req = urllib.request.Request(
        TURNSTILE_VERIFY_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "FadwaLanding/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            datos = json.loads(resp.read(16384).decode("utf-8"))
        return bool(isinstance(datos, dict) and datos.get("success") is True)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False
