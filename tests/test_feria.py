"""Tests Fase 2 modo feria: personalidad, wake word, barge-in, captación."""

import tempfile
import unittest
from pathlib import Path

from iris_brain.bridge import MockReachy
from iris_brain.feria import (
    CATALOGO, Contacto, ContactStore, FeriaSession, acortar,
    detectar_variedad, detectar_zona,
)


def sesion():
    ruta = Path(tempfile.mkdtemp()) / "contactos.jsonl"
    return FeriaSession(body=MockReachy(), store=ContactStore(ruta))


class TestCatalogo(unittest.TestCase):
    def test_cinco_variedades_enfoque(self):
        self.assertEqual(set(CATALOGO), {"aneto", "altea", "altamira", "altiva", "trinova"})

    def test_sin_datos_no_verificados(self):
        todo = " ".join(v.pitch.lower() for v in CATALOGO.values())
        self.assertNotIn("tanino", todo)          # no consta en ficha Aneto
        self.assertNotIn("precio", todo)
        self.assertNotIn("livorno", todo)

    def test_detecta_variedad_y_zona_con_acentos(self):
        self.assertEqual(detectar_variedad("quiero raigrás").nombre, "Trinova")
        self.assertEqual(detectar_variedad("el ANETO").nombre, "Aneto")
        self.assertEqual(detectar_zona("soy de cójedes"), "Cojedes")

    def test_respuestas_max_dos_frases(self):
        self.assertEqual(acortar("Uno. Dos. Tres. Cuatro."), "Uno. Dos.")
        s = sesion(); s.presencia_detectada()
        for frase in ("hola", "me interesa el altea", "cuanto cuesta", "gracias"):
            r = s.escuchar(frase)
            self.assertLessEqual(r.count("."), 2, r)


class TestActivacion(unittest.TestCase):
    def test_dormido_ignora_ruido_y_despierta_con_wake_word(self):
        s = sesion()
        self.assertEqual(s.escuchar("qué bonito el stand de al lado"), "")
        self.assertEqual(s.estado, "dormido")
        r = s.escuchar("¡Iris, hola!")
        self.assertIn("Semillas Tulipán", r)
        self.assertEqual(s.estado, "conversando")

    def test_presencia_saluda_con_gesto_y_mirada(self):
        s = sesion()
        antes = len(s.body.moves)
        s.presencia_detectada(x=0.8)
        self.assertGreater(len(s.body.moves), antes)
        pose = s.mirar_persona(-1.0)
        self.assertLess(pose.yaw, 0)
        self.assertGreater(s.mirar_persona(1.0).yaw, 0)

    def test_barge_in_corta_el_habla(self):
        s = sesion(); s.presencia_detectada()
        s.hablando = True
        self.assertTrue(s.interrumpir("perdón, una pregunta"))
        self.assertFalse(s.hablando)
        self.assertTrue(s.interrumpido)
        self.assertFalse(s.interrumpir())  # ya no estaba hablando


class TestConversacionYCaptacion(unittest.TestCase):
    def test_precio_nunca_se_dice_se_deriva_a_mensaje(self):
        s = sesion(); s.presencia_detectada()
        r = s.escuchar("¿cuánto cuesta el Altamira?")
        self.assertNotRegex(r, r"\$\s?\d")
        self.assertIn("por mensaje", r)

    def test_flujo_completo_guarda_con_consentimiento(self):
        s = sesion(); s.presencia_detectada()
        s.escuchar("Me interesa el Aneto, soy de Barinas")
        s.escuchar("cuanto cuesta")
        s.escuchar("sí, dale")
        s.escuchar("Me llamo Pedro Pérez")
        s.escuchar("0412-5551234")
        r = s.escuchar("sí, autorizo")
        self.assertIn("te escribimos", r)
        contactos = s.store.listar()
        self.assertEqual(len(contactos), 1)
        c = contactos[0]
        self.assertEqual((c.nombre, c.variedad, c.zona), ("Pedro Pérez", "Aneto", "Barinas"))
        self.assertIn("Pedro Pérez", s.store.exportar_whatsapp())
        self.assertIn("telefono", s.store.exportar_csv())

    def test_sin_consentimiento_no_se_guarda_nada(self):
        s = sesion(); s.presencia_detectada()
        s.escuchar("quiero el Trinova"); s.escuchar("sí")
        s.escuchar("Ana"); s.escuchar("0424-5559876")
        r = s.escuchar("no")
        self.assertIn("no guardo nada", r)
        self.assertEqual(s.store.listar(), [])

    def test_store_rechaza_sin_consentimiento_o_incompleto(self):
        store = ContactStore(Path(tempfile.mkdtemp()) / "c.jsonl")
        with self.assertRaises(ValueError):
            store.guardar(Contacto("Ana", "04245559876", consentimiento=False))
        with self.assertRaises(ValueError):
            store.guardar(Contacto("", "123", consentimiento=True))


if __name__ == "__main__":
    unittest.main()
