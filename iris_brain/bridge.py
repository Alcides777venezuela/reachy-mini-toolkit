"""Puente Iris (cerebro) <-> Reachy Mini (cuerpo) — Fase 1.

Iris vive en el repo ``3d`` y expone ``POST /api/iris/think`` ->
``{reply, mood, gesture, gazeX, gazeY, ...}`` (voz Dalia, memoria y alma
incluidas). Este puente le pasa el texto del usuario, recibe su respuesta
estructurada y la actúa con el cuerpo: motor de emociones
(:mod:`iris_brain.emotions`) + backend de movimiento intercambiable:

- ``MockReachy``: registra los movimientos (tests y desarrollo sin hardware).
- ``SdkReachy``: SDK oficial ``reachy_mini`` — simulador MuJoCo con
  ``use_sim=True`` o robot físico (Lite/Wireless) cuando exista.

La clave de Gemini vive solo en el ``.env`` del servidor de Iris; este puente
nunca la ve ni la necesita. Configuración por entorno: ``IRIS_URL``
(por defecto ``http://localhost:3000``).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .emotions import Keyframe, Pose, build_timeline


@dataclass
class IrisReply:
    reply: str
    mood: str = "curious"
    gesture: str = "nod"
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    raw: dict = field(default_factory=dict)


class IrisClient:
    """Cliente HTTP mínimo del cerebro Iris (sin dependencias)."""

    def __init__(self, base_url: str | None = None, timeout: float = 30.0,
                 opener: Callable | None = None):
        self.base_url = (base_url or os.environ.get("IRIS_URL")
                         or "http://localhost:3000").rstrip("/")
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen
        self.history: list[dict] = []

    def think(self, message: str) -> IrisReply:
        payload = json.dumps({
            "prompt": message,
            "lang": "es",
            "history": self.history[-8:],
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/api/iris/think", data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        with self._opener(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        reply = IrisReply(
            reply=str(data.get("reply", "")).strip(),
            mood=str(data.get("mood", "curious")),
            gesture=str(data.get("gesture", "nod")),
            gaze_x=float(data.get("gazeX", 0) or 0),
            gaze_y=float(data.get("gazeY", 0) or 0),
            raw=data,
        )
        self.history.append({"role": "user", "text": message})
        self.history.append({"role": "iris", "text": reply.reply})
        return reply

    def health(self) -> dict:
        req = urllib.request.Request(f"{self.base_url}/api/iris/health")
        with self._opener(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))


class RobotBody(Protocol):
    def goto(self, pose: Pose, duration: float) -> None: ...
    def wake_up(self) -> None: ...
    def goto_sleep(self) -> None: ...


class MockReachy:
    """Cuerpo simulado que registra cada movimiento (tests/demo)."""

    def __init__(self):
        self.moves: list[tuple[Pose, float]] = []
        self.awake = False

    def wake_up(self) -> None:
        self.awake = True

    def goto_sleep(self) -> None:
        self.awake = False

    def goto(self, pose: Pose, duration: float) -> None:
        self.moves.append((pose.clamped(), duration))


class SdkReachy:
    """Cuerpo real o simulador oficial vía SDK ``reachy_mini``.

    ``use_sim=True`` levanta el simulador MuJoCo (sin robot físico).
    Import perezoso: el resto del puente funciona sin el SDK instalado.
    """

    def __init__(self, use_sim: bool = True, **kwargs):
        from reachy_mini import ReachyMini  # noqa: PLC0415
        from reachy_mini.utils import create_head_pose  # noqa: PLC0415

        self._create_head_pose = create_head_pose
        self._robot = ReachyMini(use_sim=use_sim, spawn_daemon=use_sim, **kwargs)

    def wake_up(self) -> None:
        self._robot.wake_up()

    def goto_sleep(self) -> None:
        self._robot.goto_sleep()

    def goto(self, pose: Pose, duration: float) -> None:
        pose = pose.clamped()
        head = self._create_head_pose(
            x=pose.x, y=pose.y, z=pose.z, roll=pose.roll, pitch=pose.pitch,
            yaw=pose.yaw, degrees=True, mm=True)
        self._robot.goto_target(
            head=head, antennas=list(pose.antennas),
            body_yaw=pose.body_yaw * 3.141592653589793 / 180.0,
            duration=max(0.1, duration))


class IrisReachyBridge:
    """Orquesta un turno: usuario habla -> Iris piensa -> Reachy actúa."""

    def __init__(self, iris: IrisClient, body: RobotBody,
                 sleep: Callable[[float], None] = time.sleep,
                 on_reply: Callable[[IrisReply], None] | None = None):
        self.iris = iris
        self.body = body
        self._sleep = sleep
        self._on_reply = on_reply

    def act(self, reply: IrisReply) -> list[Keyframe]:
        """Actúa la respuesta con el cuerpo, sincronizado con el habla."""
        timeline = build_timeline(reply.reply, reply.mood, reply.gesture,
                                  reply.gaze_x, reply.gaze_y)
        elapsed = 0.0
        for frame in timeline:
            wait = frame.t - elapsed
            if wait > 0:
                self._sleep(wait)
                elapsed += wait
            self.body.goto(frame.pose, frame.duration)
        return timeline

    def turn(self, message: str) -> IrisReply:
        reply = self.iris.think(message)
        if self._on_reply:
            self._on_reply(reply)
        self.act(reply)
        return reply
