#!/usr/bin/env python3
"""Demo Fase 1: Iris piensa, Reachy actúa (simulación, sin robot físico).

Uso:
    # Con Iris corriendo (repo 3d, .env con GEMINI_API_KEY):
    IRIS_URL=http://localhost:3000 python -m iris_brain.demo "Hola Iris"

    # Sin Iris ni claves: respuesta de ejemplo actuada en el mock
    python -m iris_brain.demo --offline

    # Con el simulador oficial MuJoCo (pip install reachy-mini):
    python -m iris_brain.demo --sim "Hola Iris"
"""

from __future__ import annotations

import argparse
import sys

from .bridge import IrisClient, IrisReachyBridge, IrisReply, MockReachy, SdkReachy


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mensaje", nargs="?", default="Hola Iris, preséntate")
    ap.add_argument("--offline", action="store_true",
                    help="no llama a Iris; usa una respuesta de ejemplo")
    ap.add_argument("--sim", action="store_true",
                    help="usa el simulador oficial del SDK (MuJoCo)")
    args = ap.parse_args()

    body = SdkReachy(use_sim=True) if args.sim else MockReachy()
    body.wake_up()
    try:
        if args.offline:
            reply = IrisReply(
                reply="¡Hola! Soy Iris, tu compañera. Este cuerpo de Reachy "
                      "Mini ya se mueve con mis emociones.",
                mood="happy", gesture="wave", gaze_x=0.2, gaze_y=0.1)
            bridge = IrisReachyBridge(IrisClient(), body,
                                      sleep=lambda s: None)
            timeline = bridge.act(reply)
        else:
            bridge = IrisReachyBridge(
                IrisClient(), body,
                on_reply=lambda r: print(f"Iris [{r.mood}/{r.gesture}]: {r.reply}"))
            reply = bridge.turn(args.mensaje)
        print(f"Respuesta: {reply.reply}")
        if isinstance(body, MockReachy):
            for pose, dur in body.moves:
                print(f"  goto roll={pose.roll:+.0f} pitch={pose.pitch:+.0f} "
                      f"yaw={pose.yaw:+.0f} antenas={pose.antennas} "
                      f"cuerpo={pose.body_yaw:+.0f} ({dur:.2f}s)")
    finally:
        body.goto_sleep()
    return 0


if __name__ == "__main__":
    sys.exit(main())
