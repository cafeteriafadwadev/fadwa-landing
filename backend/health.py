"""Health minimo. No abre bases ni llama a Herencia. Incluye la version desplegada (archivo `VERSION`) para verificar que staging corre lo que se espera."""
from pathlib import Path

VERSION = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip() if (Path(__file__).resolve().parents[1] / "VERSION").exists() else "desconocida"


def health() -> dict:
    return {"status": "ok", "service": "fadwa-landing", "version": VERSION, "catalog": "not-owned"}
