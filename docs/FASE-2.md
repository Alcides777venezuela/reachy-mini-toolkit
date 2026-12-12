# Fase 2 — Modo feria (stand de Semillas Tulipán, simulación)

Objetivo: Reachy-Iris trabajando en un stand. Saluda a quien pasa, responde
corto sobre las 5 variedades enfoque y capta el contacto con consentimiento.
Todo en simulación/mocks: aún no hay robot físico.

## Qué se hizo

- `iris_brain/feria.py` — lógica completa del stand, sin dependencias:
  - **Personalidad "vendedor agro"** intercambiable (`Personalidad`): saludo,
    despedida y wake word configurables. Respuestas de **máx. 2 frases**
    garantizadas por código (`acortar`), pensadas para ruido de feria.
  - **Catálogo de las 5 variedades enfoque** (Aneto, Altea, Altamira, Altiva,
    Trinova) solo con datos verificados de las fichas Fitó. Fuera lo no
    verificado: "bajo taninos" de Aneto, dosis de Altiva (inconsistente) y
    dosis de Trinova (dos productos homónimos). **Precios nunca**: se derivan
    a mensaje al 0412-5170105, con disponibilidad según zona (Portuguesa,
    Barinas, Cojedes, Lara).
  - **Wake word "Iris"** y presencia: dormido ignora el ruido de fondo;
    despierta por nombre o cuando alguien pasa frente al stand (mirada sigue
    a la persona, saludo con gesto `wave` del motor de emociones de Fase 1).
  - **Barge-in**: si el visitante interrumpe mientras Iris habla, corta el
    habla, pone cara de escucha y atiende.
  - **Captación de contactos** (`ContactStore`): nombre, teléfono, variedad
    de interés y zona, guardados **solo en archivo local**
    (`contactos-feria.jsonl`, ignorado por git) y **solo con consentimiento
    explícito**; si dice que no, no se guarda nada. Exportación lista para
    pegar en WhatsApp (texto) o CSV. Nada se sube a ningún servicio.
- `iris_brain/demo_feria.py` — demo offline del flujo completo con MockReachy.
- `tests/test_feria.py` — 11 tests nuevos.

La clave de Gemini sigue viviendo solo en el `.env` del servidor de Iris
(repo 3d); esta fase ni siquiera la necesita (respuestas de catálogo locales,
ideales para feria sin internet).

## Cómo correr

```bash
# Tests (sin red, sin claves, sin hardware) — 21 en total con Fase 1
python -m unittest discover -s tests -v

# Demo del flujo completo: saludo -> variedad -> precio -> captación -> adiós
python -m iris_brain.demo_feria
```

## Qué falta para el robot físico

1. Reachy Mini **Wireless** y conectar `SdkReachy` real (Fase 1 ya lo deja listo).
2. Audio real: micrófonos con filtro de ruido de feria, wake word por voz
   (hoy es lógica sobre texto), voz Dalia por el altavoz del robot.
3. Cámara: detectar presencia y seguir la cara de verdad (hoy `x` simulada).
4. Aviso visible de escucha/grabación en el stand (privacidad) y borrado de
   contactos al cerrar la jornada si el cliente lo pide.

## Push pendiente (sin cambios)

Las Fases 1 y 2 viven en ramas locales (`feature/iris-brain`,
`feature/iris-brain-feria`). El push a GitHub sigue pendiente de que alcides
apruebe la tarjeta de aprobación; al reintentar, conviene hacer fetch de
`origin/main` y cherry-pick de los commits sobre `main` para un PR limpio,
sin fusionar.

## Siguiente fase recomendada (Fase 3)

Panel de control del stand: métricas del día (saludos, variedades pedidas,
contactos), personalidades intercambiables por negocio (recepcionista, tutor
infantil) y modo offline total con respuestas pregrabadas. Después, con el
robot: ruedas/batería y sensores de presencia según el primer cliente pagado.
