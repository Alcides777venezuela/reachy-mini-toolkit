# Fase 1 — Iris cerebro, Reachy cuerpo (simulación)

Objetivo: convertir Reachy Mini en un "súper cerebro" paso a paso. En esta fase
**Iris** (repo `3d`: voz Dalia, visión, alma y memoria privada) piensa y
**Reachy Mini** actúa sus emociones con el cuerpo. Todo en simulación: aún no
hay robot físico.

## Qué había en el toolkit

- Consola web que habla con el backend realtime oficial de Reachy Mini
  (personalidades, micrófono, visión, TTS) sin robot.
- MCP propio publicado en Hugging Face (26 tools) + servidor MCP local.
- `robot_sim.py`: simula cómo el robot consumirá el Space MCP.
- **Lo que faltaba:** ningún control de movimiento (cabeza/antenas) ni conexión
  con Iris. Eso es lo que añade esta fase.

## Arquitectura

```
Usuario ──texto──► iris_brain.bridge.IrisClient ──POST /api/iris/think──► Iris (repo 3d)
                        ▲                                                    │
                        │        {reply, mood, gesture, gazeX, gazeY}       │
                        └────────────────────────────────────────────────────┘
                                     │
                        iris_brain.emotions.build_timeline()
                        (gesto inicial + balanceo al hablar + neutro)
                                     │
              ┌──────────────────────┼──────────────────────┐
          MockReachy            SdkReachy(use_sim)     SdkReachy(físico)
          (tests/demo)          simulador MuJoCo       Lite / Wireless
```

- `iris_brain/emotions.py` — motor de emociones sin dependencias: traduce
  `mood` (curious/happy/thoughtful/alert/playful), `gesture`
  (nod/tilt/wave/lean/none) y mirada (gazeX/gazeY) a poses de cabeza 6 DOF,
  antenas y giro del cuerpo, con límites suaves de seguridad y sincronía con
  la duración estimada del habla.
- `iris_brain/bridge.py` — cliente HTTP de Iris, cuerpos intercambiables
  (`MockReachy`, `SdkReachy` con import perezoso del SDK oficial) y orquestador
  de turnos.
- `iris_brain/demo.py` — demo de consola.

La clave de Gemini vive **solo** en el `.env` del servidor de Iris (repo 3d).
Este puente nunca la ve. Configuración: `IRIS_URL` (defecto
`http://localhost:3000`).

## Cómo correr

```bash
# 1) Tests (sin red, sin claves, sin hardware)
python -m unittest discover -s tests -v

# 2) Demo offline (respuesta de ejemplo actuada en el mock)
python -m iris_brain.demo --offline

# 3) Con Iris despierta (repo 3d: npm run iris, .env con GEMINI_API_KEY)
IRIS_URL=http://localhost:3000 python -m iris_brain.demo "Hola Iris"

# 4) Con el simulador oficial MuJoCo
pip install reachy-mini
python -m iris_brain.demo --sim "Hola Iris"
```

## Qué se probó

- 10 tests automatizados (`tests/test_iris_brain.py`): todas las combinaciones
  mood×gesture, límites seguros de pose, mapeo de mirada, duración del habla,
  parseo de la respuesta de Iris y turno completo actuado en el mock.
- Demo offline ejecutada: el saludo `wave` alterna antenas y cuerpo, el
  balanceo acompaña las frases y cierra en neutro.

## Qué falta para el robot físico

1. Comprar Reachy Mini **Wireless** (recomendado para eventos sin PC atada).
2. Cambiar `SdkReachy(use_sim=True)` por conexión real (USB/red): el resto del
   código no cambia.
3. Audio por el altavoz/micrófonos del robot (hoy la voz sale del servidor
   Iris en la computadora) y seguimiento de cara con la cámara.
4. Calibrar amplitudes de gesto en hardware real (ruido de servos, estabilidad).

## Siguiente fase (Fase 2 — modo feria)

Wake word, escucha continua con interrupción, respuestas cortas para ruido,
captación de contactos (nombre/teléfono/interés) hacia WhatsApp/CRM y
personalidad "vendedor agro" para el stand de Semillas Tulipán.

Nota de entorno (2026-12-12): en la VM de Lou el SDK oficial no instaló
(falla compilando PyGObject), así que el simulador MuJoCo no se ejecutó aquí;
la Fase 1 quedó probada contra el mock. En la computadora de alcides:
`pip install reachy-mini` y luego la demo con `--sim`.
