"""Panel de control del stand (Fase 3): página web local, sin internet.

Muestra métricas del día (personas saludadas, conversaciones, contactos,
variedad más preguntada, zonas), la lista de contactos captados y el
selector de personalidad activa. Lee solo archivos locales
(``eventos-stand.jsonl`` y ``contactos-feria.jsonl``) y guarda la
personalidad elegida en ``estado-panel.json`` (también local).

Uso: ``python -m iris_brain.panel`` -> http://localhost:8765
"""

from __future__ import annotations

import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .eventos import EventLog
from .feria import ContactStore
from .personalidades import PERSONALIDADES

PUERTO = 8765

HTML = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Panel del stand — Reachy-Iris</title>
<style>
 body{font-family:system-ui,sans-serif;margin:0;background:#0f2a17;color:#f2f7ee}
 header{padding:16px 20px;background:#14532d} h1{margin:0;font-size:22px}
 main{padding:16px 20px;display:grid;gap:16px;max-width:900px;margin:auto}
 .tarjetas{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
 .tarjeta{background:#1b4332;border-radius:12px;padding:14px}
 .tarjeta b{font-size:30px;color:#facc15;display:block}
 section{background:#16382a;border-radius:12px;padding:14px}
 table{width:100%;border-collapse:collapse} td,th{padding:6px;text-align:left}
 select,button{font-size:16px;padding:8px;border-radius:8px}
</style></head><body>
<header><h1>🌻 Panel del stand — Reachy-Iris</h1></header>
<main>
 <div class="tarjetas" id="metricas"></div>
 <section><h2>Personalidad activa</h2>
  <select id="personalidad"></select>
  <button onclick="guardar()">Activar</button>
  <span id="aviso"></span></section>
 <section><h2>Variedades y zonas</h2><div id="detalle"></div></section>
 <section><h2>Contactos captados</h2><div id="contactos"></div></section>
</main>
<script>
async function cargar(){
 const d = await (await fetch('/api/datos')).json();
 const m = d.metricas;
 const tarjetas = [['Personas saludadas',m.personas_saludadas],
  ['Conversaciones',m.conversaciones],['Contactos captados',m.contactos_captados],
  ['Variedad top',m.variedad_mas_preguntada||'—']];
 document.getElementById('metricas').innerHTML =
  tarjetas.map(([k,v])=>`<div class="tarjeta"><b>${v}</b>${k}</div>`).join('');
 const sel = document.getElementById('personalidad');
 sel.innerHTML = d.personalidades.map(p=>
  `<option ${p===d.personalidad_activa?'selected':''}>${p}</option>`).join('');
 const lista = o => Object.entries(o).map(([k,v])=>`${k}: ${v}`).join(' · ')||'—';
 document.getElementById('detalle').textContent =
  'Variedades — '+lista(m.variedades)+' | Zonas — '+lista(m.zonas);
 document.getElementById('contactos').innerHTML = d.contactos.length ?
  '<table><tr><th>Nombre</th><th>Teléfono</th><th>Interés</th><th>Zona</th></tr>'+
  d.contactos.map(c=>`<tr><td>${c.nombre}</td><td>${c.telefono}</td>`+
   `<td>${c.variedad}</td><td>${c.zona}</td></tr>`).join('')+'</table>'
  : 'Aún no hay contactos hoy.';
}
async function guardar(){
 const p = document.getElementById('personalidad').value;
 await fetch('/api/personalidad',{method:'POST',
  headers:{'Content-Type':'application/json'},
  body:JSON.stringify({personalidad:p})});
 document.getElementById('aviso').textContent = ' Activada: '+p;
}
cargar();
</script></body></html>"""


class PanelStand:
    """Datos y estado del panel, sin servidor (probable en tests)."""

    def __init__(self, eventos: EventLog | None = None,
                 store: ContactStore | None = None,
                 ruta_estado: str | Path = "estado-panel.json"):
        self.eventos = eventos or EventLog()
        self.store = store or ContactStore()
        self.ruta_estado = Path(ruta_estado)

    def personalidad_activa(self) -> str:
        if self.ruta_estado.exists():
            elegida = json.loads(self.ruta_estado.read_text(encoding="utf-8")) \
                .get("personalidad")
            if elegida in PERSONALIDADES:
                return elegida
        return "vendedor-agro"

    def activar_personalidad(self, personalidad: str) -> str:
        if personalidad not in PERSONALIDADES:
            raise ValueError(f"Personalidad no válida: {personalidad!r}")
        self.ruta_estado.write_text(
            json.dumps({"personalidad": personalidad}, ensure_ascii=False),
            encoding="utf-8")
        return personalidad

    def datos(self) -> dict:
        return {
            "metricas": self.eventos.metricas(),
            "contactos": [asdict(c) for c in self.store.listar()],
            "personalidades": list(PERSONALIDADES),
            "personalidad_activa": self.personalidad_activa(),
        }


def servir(panel: PanelStand | None = None, puerto: int = PUERTO) -> HTTPServer:
    panel = panel or PanelStand()

    class Manejador(BaseHTTPRequestHandler):
        def _enviar(self, cuerpo: bytes, tipo: str):
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            if self.path == "/api/datos":
                self._enviar(json.dumps(panel.datos(), ensure_ascii=False)
                             .encode("utf-8"), "application/json; charset=utf-8")
            else:
                self._enviar(HTML.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            if self.path != "/api/personalidad":
                self.send_response(404); self.end_headers(); return
            largo = int(self.headers.get("Content-Length", 0))
            datos = json.loads(self.rfile.read(largo) or b"{}")
            try:
                activa = panel.activar_personalidad(datos.get("personalidad", ""))
            except ValueError as exc:
                self.send_response(400); self.end_headers()
                self.wfile.write(str(exc).encode("utf-8")); return
            self._enviar(json.dumps({"personalidad_activa": activa}).encode(),
                         "application/json")

        def log_message(self, *args):  # panel silencioso
            pass

    return HTTPServer(("127.0.0.1", puerto), Manejador)


if __name__ == "__main__":
    servidor = servir()
    print(f"Panel del stand en http://localhost:{PUERTO} (Ctrl+C para salir)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
