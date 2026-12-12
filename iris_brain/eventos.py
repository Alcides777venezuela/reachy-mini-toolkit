"""Registro local de eventos del stand (Fase 3): métricas del día.

Cada saludo, conversación, variedad preguntada y contacto captado se anota
en un JSONL local (``eventos-stand.jsonl``, ignorado por git). Nada sale a
internet: el panel de control lee este archivo y el de contactos.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

TIPOS = ("saludo", "conversacion", "variedad", "contacto", "offline", "sync")


class EventLog:
    """Bitácora local de eventos, una línea JSON por evento."""

    def __init__(self, ruta: str | Path = "eventos-stand.jsonl"):
        self.ruta = Path(ruta)

    def registrar(self, tipo: str, **datos) -> dict:
        evento = {
            "tipo": tipo,
            "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **{k: v for k, v in datos.items() if v not in ("", None)},
        }
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.ruta.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(evento, ensure_ascii=False) + "\n")
        return evento

    def listar(self, dia: date | None = None) -> list[dict]:
        if not self.ruta.exists():
            return []
        eventos = [json.loads(l) for l in
                   self.ruta.read_text(encoding="utf-8").splitlines() if l.strip()]
        if dia is not None:
            eventos = [e for e in eventos if e.get("fecha", "")[:10] == dia.isoformat()]
        return eventos

    def metricas(self, dia: date | None = None) -> dict:
        """Resumen del día para el panel: saludos, conversaciones, etc."""
        eventos = self.listar(dia)
        conteo = Counter(e["tipo"] for e in eventos)
        preguntas = [e for e in eventos if e["tipo"] == "conversacion"]
        variedades = Counter(e["variedad"] for e in preguntas if e.get("variedad"))
        zonas = Counter(e["zona"] for e in preguntas if e.get("zona"))
        return {
            "dia": (dia or date.today()).isoformat(),
            "personas_saludadas": conteo.get("saludo", 0),
            "conversaciones": conteo.get("conversacion", 0),
            "contactos_captados": conteo.get("contacto", 0),
            "variedad_mas_preguntada": (variedades.most_common(1)[0][0]
                                        if variedades else None),
            "variedades": dict(variedades),
            "zonas": dict(zonas),
            "eventos_offline": conteo.get("offline", 0),
        }
