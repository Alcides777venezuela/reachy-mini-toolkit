"""Motor de emociones Iris -> Reachy Mini (Fase 1, simulación).

Traduce la salida estructurada de Iris (``POST /api/iris/think`` en el repo 3d:
``reply``, ``mood``, ``gesture``, ``gazeX``, ``gazeY``) a una línea de tiempo de
poses para el cuerpo de Reachy Mini: cabeza 6 DOF (x/y/z mm, roll/pitch/yaw
grados), antenas (radianes, [derecha, izquierda]) y giro del cuerpo (grados).

Sin dependencias externas: corre igual contra el simulador oficial, el robot
físico o un mock. Los límites siguen los rangos seguros del SDK
(pitch/roll ±40°, body_yaw ±160°); aquí usamos rangos mucho más suaves.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

MOODS = ("curious", "happy", "thoughtful", "alert", "playful")
GESTURES = ("nod", "tilt", "wave", "lean", "none")

# Límites suaves de seguridad para gestos conversacionales.
MAX_ROLL_PITCH = 25.0
MAX_YAW = 45.0
MAX_BODY_YAW = 60.0
MAX_ANTENNA = 1.2  # radianes


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


@dataclass(frozen=True)
class Pose:
    """Pose objetivo instantánea del cuerpo."""

    x: float = 0.0  # mm, adelante(+)/atrás
    y: float = 0.0  # mm, izquierda(+)
    z: float = 0.0  # mm, arriba(+)
    roll: float = 0.0  # grados
    pitch: float = 0.0  # grados, abajo(+) según SDK
    yaw: float = 0.0  # grados
    antennas: tuple[float, float] = (0.0, 0.0)  # radianes [derecha, izquierda]
    body_yaw: float = 0.0  # grados

    def clamped(self) -> "Pose":
        return Pose(
            x=_clamp(self.x, -30, 30),
            y=_clamp(self.y, -30, 30),
            z=_clamp(self.z, -20, 30),
            roll=_clamp(self.roll, -MAX_ROLL_PITCH, MAX_ROLL_PITCH),
            pitch=_clamp(self.pitch, -MAX_ROLL_PITCH, MAX_ROLL_PITCH),
            yaw=_clamp(self.yaw, -MAX_YAW, MAX_YAW),
            antennas=(
                _clamp(self.antennas[0], -MAX_ANTENNA, MAX_ANTENNA),
                _clamp(self.antennas[1], -MAX_ANTENNA, MAX_ANTENNA),
            ),
            body_yaw=_clamp(self.body_yaw, -MAX_BODY_YAW, MAX_BODY_YAW),
        )


@dataclass(frozen=True)
class Keyframe:
    """Pose a alcanzar en ``t`` segundos desde el inicio del habla."""

    t: float
    pose: Pose
    duration: float  # segundos de interpolación (goto_target)


# Pose base por emoción: cómo "se siente" Iris mientras habla.
_MOOD_POSE: dict[str, Pose] = {
    "curious": Pose(roll=8, pitch=-4, z=6, antennas=(0.45, 0.45)),
    "happy": Pose(pitch=-8, z=10, antennas=(0.8, 0.8)),
    "thoughtful": Pose(roll=-10, pitch=10, z=-4, antennas=(-0.15, 0.25)),
    "alert": Pose(pitch=-6, z=12, x=10, antennas=(1.0, 1.0)),
    "playful": Pose(roll=12, pitch=-6, z=8, antennas=(0.9, 0.3)),
}

# Amplitud del balanceo al hablar por emoción (grados de pitch / radianes).
_MOOD_ENERGY: dict[str, float] = {
    "curious": 0.6,
    "happy": 1.0,
    "thoughtful": 0.35,
    "alert": 0.5,
    "playful": 1.2,
}


def gaze_to_head(gaze_x: float, gaze_y: float) -> tuple[float, float]:
    """Mirada de Iris (gazeX ±0.75, gazeY ±0.45) -> (yaw, pitch) en grados."""
    yaw = _clamp(gaze_x, -0.75, 0.75) / 0.75 * 30.0
    pitch = -_clamp(gaze_y, -0.45, 0.45) / 0.45 * 15.0
    return yaw, pitch


def estimate_speech_seconds(text: str) -> float:
    """Duración estimada del habla en español (~14 caracteres/segundo)."""
    clean = re.sub(r"\s+", " ", text.strip())
    if not clean:
        return 0.0
    pauses = clean.count(",") * 0.15 + len(re.findall(r"[.!?…]", clean)) * 0.3
    return max(0.8, len(clean) / 14.0 + pauses)


def _gesture_keyframes(gesture: str, base: Pose, total: float) -> list[Keyframe]:
    """Gesto principal al inicio de la respuesta."""
    if gesture == "nod" or total < 1.2:
        return [
            Keyframe(0.0, Pose(**{**base.__dict__, "pitch": base.pitch + 10}), 0.35),
            Keyframe(0.4, Pose(**{**base.__dict__, "pitch": base.pitch - 4}), 0.35),
        ]
    if gesture == "tilt":
        return [Keyframe(0.0, Pose(**{**base.__dict__, "roll": base.roll + 14}), 0.6)]
    if gesture == "lean":
        return [Keyframe(0.0, Pose(**{**base.__dict__, "x": base.x + 18, "pitch": base.pitch - 6}), 0.7)]
    if gesture == "wave":
        # "Saludo" con antenas alternadas + giro suave del cuerpo.
        frames = []
        for i in range(4):
            ant = (1.0, 0.1) if i % 2 == 0 else (0.1, 1.0)
            frames.append(
                Keyframe(i * 0.35, Pose(**{**base.__dict__, "antennas": ant,
                                          "body_yaw": 12 if i % 2 == 0 else -12}), 0.35)
            )
        return frames
    return []


def build_timeline(
    reply: str,
    mood: str = "curious",
    gesture: str = "nod",
    gaze_x: float = 0.0,
    gaze_y: float = 0.0,
) -> list[Keyframe]:
    """Línea de tiempo de poses sincronizada con el habla estimada.

    Estructura: gesto inicial -> balanceo suave al ritmo de las frases ->
    regreso a neutro al terminar de hablar.
    """
    mood = mood if mood in MOODS else "curious"
    gesture = gesture if gesture in GESTURES else "nod"
    total = estimate_speech_seconds(reply)
    yaw, pitch = gaze_to_head(gaze_x, gaze_y)
    base = Pose(**{**_MOOD_POSE[mood].__dict__,
                   "yaw": yaw, "pitch": _MOOD_POSE[mood].pitch + pitch})
    energy = _MOOD_ENERGY[mood]

    frames: list[Keyframe] = _gesture_keyframes(gesture, base, total)

    # Balanceo conversacional: un micro-gesto por frase, sin marear.
    sentences = [s for s in re.split(r"(?<=[.!?…])\s+", reply.strip()) if s]
    t = 0.8
    for i, sentence in enumerate(sentences):
        if t >= total - 0.4:
            break
        sway = math.sin(i * 1.7) * 6 * energy
        frames.append(Keyframe(
            t,
            Pose(**{**base.__dict__,
                    "roll": base.roll + sway,
                    "pitch": base.pitch + (4 if i % 2 == 0 else -3) * energy,
                    "antennas": (base.antennas[0] + 0.15 * energy,
                                 base.antennas[1] + 0.15 * energy)}),
            duration=min(1.2, max(0.5, estimate_speech_seconds(sentence))),
        ))
        t += estimate_speech_seconds(sentence)

    # Cierre: volver a neutro mirando al interlocutor.
    frames.append(Keyframe(total, Pose(yaw=yaw, pitch=pitch), duration=0.8))
    frames.sort(key=lambda f: f.t)
    return [Keyframe(f.t, f.pose.clamped(), f.duration) for f in frames]
