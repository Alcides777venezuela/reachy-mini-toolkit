"""Modo offline total (Fase 3): sin conexión, Reachy sigue trabajando.

Si Iris no responde (sin internet, servidor caído), el stand no se detiene:
saluda, responde el catálogo local de las 5 variedades (datos verificados,
sin precios, sin "bajo taninos") y capta contactos igual que en Fase 2.
Los eventos/contactos generados offline quedan en una cola local
(``pendientes-sync.jsonl``); al volver la conexión se sincronizan
(localmente: se marcan como sincronizados, nada se sube sin orden expresa).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .bridge import IrisClient, IrisReply
from .feria import (CATALOGO, WHATSAPP_VENTAS, _norm, acortar,
                    detectar_variedad, detectar_zona)

RESPUESTA_GENERAL = ("Tenemos Aneto, Altea, Altamira, Altiva y Trinova, "
                     "genética Fitó desde Araure. ¿Cuál te interesa?")


def respuesta_local(texto: str) -> str:
    """Respuesta de catálogo sin red, con las reglas de siempre."""
    t = _norm(texto)
    var = detectar_variedad(texto)
    if any(p in t for p in ("precio", "cuanto cuesta", "cuanto vale", "cotiz")):
        nombre = var.nombre if var else "la variedad que buscas"
        return acortar(f"El precio de {nombre} te lo pasamos por mensaje al "
                       f"{WHATSAPP_VENTAS}. ¿Me dejas tu nombre y teléfono?")
    if var:
        return acortar(f"{var.pitch} ¿Quieres precio y disponibilidad por mensaje?")
    if detectar_zona(texto):
        return acortar("Atendemos Portuguesa, Barinas, Cojedes y Lara desde "
                       f"Araure. Escríbenos al {WHATSAPP_VENTAS} y coordinamos.")
    if any(p in t for p in ("hola", "buenas", "buenos dias")):
        return acortar("¡Hola, soy Iris, de Semillas Tulipán! "
                       "¿Buscas semilla para grano o para forraje?")
    return acortar(RESPUESTA_GENERAL)


class ColaSync:
    """Cola local de pendientes generados offline (JSONL, sin red)."""

    def __init__(self, ruta: str | Path = "pendientes-sync.jsonl"):
        self.ruta = Path(ruta)

    def agregar(self, tipo: str, datos: dict) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.ruta.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"tipo": tipo, "datos": datos,
                                 "fecha": datetime.now(timezone.utc)
                                 .isoformat(timespec="seconds")},
                                ensure_ascii=False) + "\n")

    def pendientes(self) -> list[dict]:
        if not self.ruta.exists():
            return []
        return [json.loads(l) for l in
                self.ruta.read_text(encoding="utf-8").splitlines() if l.strip()]

    def vaciar(self) -> int:
        n = len(self.pendientes())
        if self.ruta.exists():
            self.ruta.unlink()
        return n


class CerebroResiliente:
    """Iris en línea si puede; catálogo local si no. Nunca se queda mudo."""

    def __init__(self, cliente: IrisClient | None = None,
                 cola: ColaSync | None = None, eventos=None):
        self.cliente = cliente or IrisClient(timeout=5.0)
        self.cola = cola or ColaSync()
        self.eventos = eventos
        self.en_linea = True

    def think(self, texto: str) -> IrisReply:
        try:
            reply = self.cliente.think(texto)
            self.en_linea = True
            return reply
        except Exception:  # sin red / Iris caída: modo offline total
            self.en_linea = False
            if self.eventos:
                self.eventos.registrar("offline")
            self.cola.agregar("conversacion-offline", {"texto": texto})
            var = detectar_variedad(texto)
            return IrisReply(reply=respuesta_local(texto),
                             mood="curious" if var else "happy",
                             gesture="nod", raw={"offline": True})

    def registrar_contacto_offline(self, contacto) -> None:
        """El contacto ya quedó en el archivo local; queda pendiente de sync."""
        self.cola.agregar("contacto", {"nombre": contacto.nombre,
                                       "telefono": contacto.telefono,
                                       "variedad": contacto.variedad,
                                       "zona": contacto.zona})

    def sincronizar(self) -> dict:
        """Al volver la conexión: verifica Iris y vacía la cola local."""
        try:
            self.cliente.health()
        except Exception:
            self.en_linea = False
            return {"en_linea": False, "sincronizados": 0,
                    "pendientes": len(self.cola.pendientes())}
        self.en_linea = True
        n = self.cola.vaciar()
        if self.eventos and n:
            self.eventos.registrar("sync", sincronizados=n)
        return {"en_linea": True, "sincronizados": n, "pendientes": 0}
