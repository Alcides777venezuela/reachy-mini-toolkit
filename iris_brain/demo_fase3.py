"""Demo offline Fase 3: día de feria + panel + personalidades + sin red.

Corre sin internet, sin claves y sin hardware:
``python -m iris_brain.demo_fase3``
"""

from __future__ import annotations

import json
import tempfile
import urllib.error
from pathlib import Path

from .bridge import IrisClient, MockReachy
from .eventos import EventLog
from .feria import ContactStore
from .offline import CerebroResiliente, ColaSync
from .panel import PanelStand
from .personalidades import ConfigNegocio, crear_sesion

RAIZ = Path(__file__).resolve().parent.parent


def _sin_red(*a, **kw):
    raise urllib.error.URLError("sin conexión (simulado)")


def main() -> None:
    carpeta = Path(tempfile.mkdtemp(prefix="reachy-fase3-"))
    eventos = EventLog(carpeta / "eventos-stand.jsonl")
    store = ContactStore(carpeta / "contactos-feria.jsonl")
    panel = PanelStand(eventos, store, carpeta / "estado-panel.json")

    print("== 1) Día de feria (vendedor agro, Semillas Tulipán) ==")
    config = ConfigNegocio.desde_json(RAIZ / "config" / "semillas-tulipan.json")
    sesion = crear_sesion(config, body=MockReachy(), store=store, eventos=eventos)
    for frase in (None, "Me interesa el Aneto, soy de Portuguesa",
                  "¿Cuánto cuesta?", "Sí", "Me llamo José Pérez",
                  "0412 555 1234", "Sí, autorizo"):
        print("Iris:", sesion.presencia_detectada() if frase is None
              else sesion.escuchar(frase))

    print("\n== 2) Panel del stand (métricas del día) ==")
    print(json.dumps(panel.datos()["metricas"], ensure_ascii=False, indent=2))
    print("Contactos:", [(c["nombre"], c["variedad"], c["zona"])
                         for c in panel.datos()["contactos"]])
    print("Personalidad activa:", panel.activar_personalidad("recepcionista"))

    print("\n== 3) Recepcionista (ejemplo genérico) ==")
    config_r = ConfigNegocio.desde_json(RAIZ / "config" / "recepcion-ejemplo.json")
    recep = crear_sesion(config_r, body=MockReachy(), store=store, eventos=eventos)
    for frase in (None, "¿Cuál es el horario?", "Vengo a una cita",
                  "Soy Ana Ruiz", "0424 555 9876", "Sí"):
        print("Iris:", recep.presencia_detectada() if frase is None
              else recep.escuchar(frase))

    print("\n== 4) Tutor infantil (nunca capta datos de menores) ==")
    config_t = ConfigNegocio.desde_json(RAIZ / "config" / "tutor-ejemplo.json")
    tutor = crear_sesion(config_t, body=MockReachy(), store=store, eventos=eventos)
    for frase in (None, "Me llamo Pedrito y mi número es 0412 555 0000",
                  "Quiero un cuento"):
        print("Iris:", tutor.presencia_detectada() if frase is None
              else tutor.escuchar(frase))

    print("\n== 5) Modo offline total (Iris no responde) ==")
    cerebro = CerebroResiliente(
        cliente=IrisClient(opener=_sin_red, timeout=1.0),
        cola=ColaSync(carpeta / "pendientes-sync.jsonl"), eventos=eventos)
    print("Iris:", cerebro.think("¿Qué me dices del maíz Altea?").reply)
    print("Iris:", cerebro.think("¿Cuánto cuesta la Altiva?").reply)
    print("En línea:", cerebro.en_linea, "| Pendientes:", len(cerebro.cola.pendientes()))
    print("Sincronizar sin red:", cerebro.sincronizar())

    def con_red(req, timeout=None):
        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"ok": true}'
        return Resp()

    cerebro.cliente = IrisClient(opener=con_red, timeout=1.0)
    print("Volvió la conexión:", cerebro.sincronizar())
    print("\nDemo completa. Datos de ejemplo en:", carpeta)


if __name__ == "__main__":
    main()
