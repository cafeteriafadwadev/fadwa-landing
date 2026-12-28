"""Límite de envíos por IP (ADR-0020, capa C). Ventana deslizante en memoria, sin dependencias.

Es una defensa de borde contra abuso y adivinar PIN; platform aplica además su propio bloqueo por mesa.
En memoria: se pierde al reiniciar y no se comparte entre réplicas (suficiente para el borde de una sola instancia).
"""
from __future__ import annotations

import math
import os
import re
import threading
import time
from collections import defaultdict, deque

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


class Ventana:
    def __init__(self, maximo: int, segundos: float, reloj=time.monotonic):
        self.maximo, self.segundos, self.reloj = maximo, segundos, reloj
        self._eventos: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def permitir_con_espera(self, clave: str) -> tuple[bool, int]:
        ahora = self.reloj()
        with self._lock:
            cola = self._eventos[clave]
            while cola and ahora - cola[0] >= self.segundos:
                cola.popleft()
            if len(cola) >= self.maximo:
                restante = max(1, int(math.ceil(self.segundos - (ahora - cola[0]))))
                return False, restante
            cola.append(ahora)
            if len(self._eventos) > 10000:  # acota la memoria: descarta claves sin actividad reciente
                for k in [k for k, v in self._eventos.items() if not v or ahora - v[-1] >= self.segundos]:
                    del self._eventos[k]
            return True, 0

    def permitir(self, clave: str) -> bool:
        ok, _ = self.permitir_con_espera(clave)
        return ok


def ip_cliente(direccion: str, cabecera_xff: str | None, cabecera_cf: str | None = None) -> str:
    """IP del visitante.
    1) CF-Connecting-IP cuando viene presente.
    2) Detrás de un proxy de confianza (Railway o CONFIAR_PROXY=1), último salto de X-Forwarded-For.
    3) Par de la conexión.
    """
    if cabecera_cf:
        cf = _CONTROL_RE.sub("", cabecera_cf).strip()
        if cf:
            return cf[:64]
    if cabecera_xff and (os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("CONFIAR_PROXY") == "1"):
        ultimo = _CONTROL_RE.sub("", cabecera_xff.split(",")[-1]).strip()
        if ultimo:
            return ultimo[:64]
    return direccion


def desde_entorno() -> Ventana:
    try:
        maximo = int(os.environ.get("ORDERS_RATE_MAX") or 10)
    except ValueError:
        maximo = 10
    return Ventana(max(1, maximo), 60.0)


def menu_desde_entorno() -> Ventana:
    try:
        maximo = int(os.environ.get("MENU_RATE_MAX") or 60)
    except ValueError:
        maximo = 60
    return Ventana(max(1, maximo), 60.0)
