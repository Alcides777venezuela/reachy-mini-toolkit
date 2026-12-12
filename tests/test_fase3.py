"""Tests Fase 3: panel/métricas, personalidades por negocio y offline total."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from iris_brain.bridge import IrisClient, MockReachy
from iris_brain.eventos import EventLog
from iris_brain.feria import ContactStore
from iris_brain.offline import CerebroResiliente, ColaSync, respuesta_local
from iris_brain.panel import PanelStand, servir
from iris_brain.personalidades import ConfigNegocio, crear_sesion

RAIZ = Path(__file__).resolve().parent.parent


def entorno():
    carpeta = Path(tempfile.mkdtemp())
    eventos = EventLog(carpeta / "eventos.jsonl")
    store = ContactStore(carpeta / "contactos.jsonl")
    panel = PanelStand(eventos, store, carpeta / "estado.json")
    return carpeta, eventos, store, panel


def sesion_agro(eventos, store):
    config = ConfigNegocio.desde_json(RAIZ / "config" / "semillas-tulipan.json")
    return crear_sesion(config, body=MockReachy(), store=store, eventos=eventos)


class TestPanelMetricas(unittest.TestCase):
    def test_metricas_del_dia(self):
        _, eventos, store, panel = entorno()
        s = sesion_agro(eventos, store)
        s.presencia_detectada()
        s.escuchar("Me interesa el Aneto, soy de Portuguesa")
        s.escuchar("Sí"); s.escuchar("Me llamo José Pérez")
        s.escuchar("0412 555 1234"); s.escuchar("Sí, autorizo")
        m = panel.datos()["metricas"]
        self.assertEqual(m["personas_saludadas"], 1)
        self.assertEqual(m["contactos_captados"], 1)
        self.assertEqual(m["variedad_mas_preguntada"], "Aneto")
        self.assertEqual(m["zonas"], {"Portuguesa": 1})
        self.assertEqual(panel.datos()["contactos"][0]["nombre"], "José Pérez")

    def test_selector_personalidad_persiste_y_valida(self):
        _, _, _, panel = entorno()
        self.assertEqual(panel.personalidad_activa(), "vendedor-agro")
        panel.activar_personalidad("tutor-infantil")
        self.assertEqual(panel.personalidad_activa(), "tutor-infantil")
        with self.assertRaises(ValueError):
            panel.activar_personalidad("inventada")

    def test_servidor_local_sirve_panel_y_datos(self):
        _, eventos, store, panel = entorno()
        eventos.registrar("saludo")
        servidor = servir(panel, puerto=0)
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        try:
            base = f"http://127.0.0.1:{servidor.server_address[1]}"
            html = urllib.request.urlopen(base + "/").read().decode()
            self.assertIn("Panel del stand", html)
            datos = json.loads(urllib.request.urlopen(base + "/api/datos").read())
            self.assertEqual(datos["metricas"]["personas_saludadas"], 1)
            req = urllib.request.Request(
                base + "/api/personalidad",
                data=json.dumps({"personalidad": "recepcionista"}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            resp = json.loads(urllib.request.urlopen(req).read())
            self.assertEqual(resp["personalidad_activa"], "recepcionista")
        finally:
            servidor.shutdown()


class TestPersonalidades(unittest.TestCase):
    def test_recepcionista_horarios_y_captacion(self):
        _, eventos, store, _ = entorno()
        config = ConfigNegocio.desde_json(RAIZ / "config" / "recepcion-ejemplo.json")
        r = crear_sesion(config, body=MockReachy(), store=store, eventos=eventos)
        r.presencia_detectada()
        self.assertIn("lunes a viernes", r.escuchar("¿Cuál es el horario?"))
        r.escuchar("Vengo a una cita"); r.escuchar("Soy Ana Ruiz")
        r.escuchar("0424 555 9876"); r.escuchar("Sí")
        contactos = store.listar()
        self.assertEqual(len(contactos), 1)
        self.assertEqual(contactos[0].nombre, "Ana Ruiz")

    def test_tutor_nunca_capta_datos_de_menores(self):
        _, eventos, store, _ = entorno()
        config = ConfigNegocio.desde_json(RAIZ / "config" / "tutor-ejemplo.json")
        t = crear_sesion(config, body=MockReachy(), store=store, eventos=eventos)
        t.presencia_detectada()
        respuesta = t.escuchar("Me llamo Pedrito, mi número es 0412 555 0000")
        self.assertIn("secreto", respuesta)
        self.assertEqual(store.listar(), [])
        self.assertTrue(t.escuchar("Quiero un cuento"))

    def test_config_invalida_rechazada(self):
        carpeta = Path(tempfile.mkdtemp())
        ruta = carpeta / "mal.json"
        ruta.write_text(json.dumps({"nombre_negocio": "X",
                                    "personalidad": "inventada"}))
        with self.assertRaises(ValueError):
            ConfigNegocio.desde_json(ruta)


class TestOffline(unittest.TestCase):
    def test_respuesta_local_catalogo_sin_precios_ni_taninos(self):
        r = respuesta_local("Háblame del Aneto")
        self.assertIn("multicorte", r)
        self.assertNotIn("tanino", r.lower())
        precio = respuesta_local("¿Cuánto cuesta el Altamira?")
        self.assertIn("0412-5170105", precio)
        self.assertNotRegex(precio, r"\$\s?\d")

    def test_caida_de_red_responde_local_y_encola(self):
        carpeta, eventos, _, _ = entorno()

        def sin_red(*a, **kw):
            raise urllib.error.URLError("sin conexión")

        cerebro = CerebroResiliente(
            cliente=IrisClient(opener=sin_red, timeout=1.0),
            cola=ColaSync(carpeta / "pendientes.jsonl"), eventos=eventos)
        reply = cerebro.think("¿Qué me dices del maíz Altea?")
        self.assertIn("FAO 700", reply.reply)
        self.assertFalse(cerebro.en_linea)
        self.assertEqual(len(cerebro.cola.pendientes()), 1)
        self.assertEqual(cerebro.sincronizar()["pendientes"], 1)

    def test_al_volver_la_conexion_sincroniza(self):
        carpeta, eventos, _, _ = entorno()
        cola = ColaSync(carpeta / "pendientes.jsonl")
        cola.agregar("contacto", {"nombre": "José", "telefono": "04125551234"})

        def con_red(req, timeout=None):
            class Resp:
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def read(self): return b'{"ok": true}'
            return Resp()

        cerebro = CerebroResiliente(
            cliente=IrisClient(opener=con_red, timeout=1.0),
            cola=cola, eventos=eventos)
        resultado = cerebro.sincronizar()
        self.assertEqual(resultado, {"en_linea": True, "sincronizados": 1,
                                     "pendientes": 0})
        self.assertEqual(cola.pendientes(), [])


if __name__ == "__main__":
    unittest.main()
