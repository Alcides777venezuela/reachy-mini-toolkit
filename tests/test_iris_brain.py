"""Tests Fase 1: motor de emociones + puente Iris<->Reachy (sin hardware,
sin red, sin claves). Ejecutar: python -m unittest discover -s tests -v"""

import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from iris_brain.bridge import IrisClient, IrisReachyBridge, IrisReply, MockReachy
from iris_brain.emotions import (
    GESTURES, MOODS, Pose, build_timeline, estimate_speech_seconds, gaze_to_head,
)


class TestEmotions(unittest.TestCase):
    def test_todas_las_emociones_y_gestos_producen_timeline(self):
        for mood in MOODS:
            for gesture in GESTURES:
                frames = build_timeline("Hola, soy Iris. ¿Cómo estás hoy?",
                                        mood, gesture, 0.3, 0.1)
                self.assertGreaterEqual(len(frames), 2, (mood, gesture))
                tiempos = [f.t for f in frames]
                self.assertEqual(tiempos, sorted(tiempos))

    def test_valores_invalidos_caen_a_default(self):
        frames = build_timeline("Hola.", "enojada", "saltar", 99, -99)
        self.assertTrue(frames)

    def test_poses_dentro_de_limites_seguros(self):
        for mood in MOODS:
            for f in build_timeline("¡Qué alegría verte! Vamos a trabajar.",
                                    mood, "wave", 0.75, 0.45):
                self.assertLessEqual(abs(f.pose.roll), 25)
                self.assertLessEqual(abs(f.pose.pitch), 25)
                self.assertLessEqual(abs(f.pose.yaw), 45)
                self.assertLessEqual(abs(f.pose.body_yaw), 60)
                for a in f.pose.antennas:
                    self.assertLessEqual(abs(a), 1.2)

    def test_termina_en_neutro(self):
        frames = build_timeline("Hola amigo.", "happy", "nod", 0.0, 0.0)
        last = frames[-1].pose
        self.assertEqual((last.roll, last.antennas), (0.0, (0.0, 0.0)))

    def test_mirada_mapea_a_cabeza(self):
        self.assertEqual(gaze_to_head(0.75, 0.45), (30.0, -15.0))
        self.assertEqual(gaze_to_head(0, 0), (0.0, 0.0))
        self.assertEqual(gaze_to_head(99, 99), (30.0, -15.0))  # clamp

    def test_duracion_del_habla(self):
        self.assertEqual(estimate_speech_seconds(""), 0.0)
        corta = estimate_speech_seconds("Hola.")
        larga = estimate_speech_seconds("Hola amigo, " * 10)
        self.assertGreater(larga, corta)

    def test_wave_alterna_antenas(self):
        frames = build_timeline("¡Hola a todos!", "playful", "wave")
        antenas = [f.pose.antennas for f in frames[:4]]
        self.assertNotEqual(antenas[0], antenas[1])


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class TestBridge(unittest.TestCase):
    def _client(self, payload):
        def opener(req, timeout=None):
            self.last_req = req
            return FakeResponse(json.dumps(payload).encode())
        return IrisClient("http://iris.test", opener=opener)

    def test_think_parsea_respuesta_de_iris(self):
        client = self._client({"reply": "¡Hola!", "mood": "happy",
                               "gesture": "wave", "gazeX": 0.2, "gazeY": -0.1})
        r = client.think("Hola Iris")
        self.assertEqual((r.reply, r.mood, r.gesture), ("¡Hola!", "happy", "wave"))
        enviado = json.loads(self.last_req.data.decode())
        self.assertEqual(enviado["prompt"], "Hola Iris")
        self.assertEqual(enviado["lang"], "es")

    def test_turno_completo_actua_en_el_cuerpo(self):
        client = self._client({"reply": "Claro que sí, amigo. Vamos paso a paso.",
                               "mood": "curious", "gesture": "tilt",
                               "gazeX": 0.1, "gazeY": 0.0})
        body = MockReachy()
        bridge = IrisReachyBridge(client, body, sleep=lambda s: None)
        reply = bridge.turn("¿Empezamos?")
        self.assertTrue(reply.reply)
        self.assertGreaterEqual(len(body.moves), 2)
        for pose, dur in body.moves:
            self.assertIsInstance(pose, Pose)
            self.assertGreater(dur, 0)

    def test_historial_se_acumula(self):
        client = self._client({"reply": "Hola.", "mood": "happy",
                               "gesture": "nod", "gazeX": 0, "gazeY": 0})
        client.think("uno")
        client.think("dos")
        self.assertEqual(len(client.history), 4)


if __name__ == "__main__":
    unittest.main()
