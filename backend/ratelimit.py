"""Límite de envíos por IP (ADR-0020, capa C). Ventana deslizante en memoria, sin dependencias.

Es una defensa de borde contra abuso y adivinar PIN; platform aplica además su propio bloqueo por mesa.
En memoria: se pierde al reiniciar y no se comparte entre réplicas (suficiente para el borde de una sola instancia).
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque


class Ventana:
    def __init__(self, maximo: int, segundos: float, reloj=time.monotonic):
        self.maximo, self.segundos, self.reloj = maximo, segundos, reloj
        self._eventos: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def permitir(self, clave: str) -> bool:
        ahora = self.reloj()
        with self._lock:
            cola = self._eventos[clave]
            while cola and ahora - cola[0] >= self.segundos:
                cola.popleft()
            if len(cola) >= self.maximo:
                return False
            cola.append(ahora)
            if len(self._eventos) > 10000:  # acota la memoria: descarta claves sin actividad reciente
                for k in [k for k, v in self._eventos.items() if not v or ahora - v[-1] >= self.segundos]:
                    del self._eventos[k]
            return True


def ip_cliente(direccion: str, cabecera_xff: str | None) -> str:
    """IP del visitante. Detrás de un proxy de confianza (Railway o CONFIAR_PROXY=1) se toma el último salto de
    X-Forwarded-For; en otro caso se ignora (se puede falsificar) y se usa el par de la conexión."""
    if cabecera_xff and (os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("CONFIAR_PROXY") == "1"):
        ultimo = cabecera_xff.split(",")[-1].strip()
        if ultimo:
            return ultimo[:64]
    return direccion


def desde_entorno() -> Ventana:
    try:
        maximo = int(os.environ.get("ORDERS_RATE_MAX") or 10)
    except ValueError:
        maximo = 10
    return Ventana(max(1, maximo), 60.0)
