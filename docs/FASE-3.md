# Fase 3 — Panel del stand, personalidades por negocio y offline total

Objetivo: que el stand se pueda operar y vender como servicio a otros
negocios. Todo en simulación/mocks, sin robot físico y sin que ningún dato
salga a internet.

## Qué se hizo

- `iris_brain/eventos.py` — bitácora local de eventos
  (`eventos-stand.jsonl`, ignorada por git): saludos, conversaciones,
  variedad/zona preguntadas, contactos, caídas offline y sincronizaciones.
  `FeriaSession` ahora registra eventos si se le pasa un `EventLog`.
- `iris_brain/panel.py` — **panel de control local** (solo biblioteca
  estándar): página en `http://localhost:8765` con métricas del día
  (personas saludadas, conversaciones, contactos captados, variedad más
  preguntada, zonas), lista de contactos y selector de personalidad activa
  (persiste en `estado-panel.json`, local). API: `GET /api/datos`,
  `POST /api/personalidad`.
- `iris_brain/personalidades.py` + `config/*.json` — **personalidades por
  negocio** con el mismo motor de emociones y configuración JSON simple
  (nombre del negocio, saludo, meta, datos permitidos, horarios):
  - `vendedor-agro` (Fase 2) con ejemplo listo: `config/semillas-tulipan.json`.
  - `recepcionista`: saluda, pregunta el motivo, informa horarios
    configurables y capta nombre/teléfono con consentimiento para avisar
    al equipo. Ejemplo: `config/recepcion-ejemplo.json`.
  - `tutor-infantil`: cuentos y preguntas con tono seguro; **nunca capta
    datos de menores** (si un niño dice nombre/teléfono, no guarda nada y
    le recuerda guardar sus datos en secreto). Ejemplo:
    `config/tutor-ejemplo.json`.
- `iris_brain/offline.py` — **modo offline total**: si Iris no responde
  (sin conexión/servidor caído), Reachy sigue saludando, responde el
  catálogo local de las 5 variedades (datos verificados, sin precios, sin
  "bajo taninos") y capta contactos. Lo generado offline queda en cola
  local (`pendientes-sync.jsonl`); al volver la conexión, `sincronizar()`
  verifica Iris y vacía la cola. Nada se sube a ningún servicio sin orden
  expresa.
- `iris_brain/demo_fase3.py` — demo offline completa: día de feria, panel,
  recepcionista, tutor y caída/regreso de red simulados.
- `tests/test_fase3.py` — 9 tests nuevos (métricas, selector, servidor
  local, recepcionista, seguridad infantil, config inválida, caída de red
  con mock y sincronización).

## Cómo correr

```bash
# Tests (sin red, sin claves, sin hardware) — 30 en total con Fases 1 y 2
python -m unittest discover -s tests -v

# Demo offline completa de la Fase 3
python -m iris_brain.demo_fase3

# Panel del stand (lee eventos-stand.jsonl y contactos-feria.jsonl locales)
python -m iris_brain.panel   # http://localhost:8765
```

## Qué falta para el robot físico

1. Reachy Mini **Wireless** + `SdkReachy` real (Fase 1 lo deja listo).
2. Audio real con filtro de ruido, wake word por voz y voz por el altavoz.
3. Cámara: presencia y seguimiento de cara reales (hoy simulados).
4. Panel accesible desde el teléfono del encargado en la red local del
   stand, con clave de acceso, y aviso visible de escucha (privacidad).

## Push pendiente (sin cambios)

Las Fases 1–3 viven en ramas locales (`feature/iris-brain`,
`feature/iris-brain-feria`, `feature/iris-brain-panel`). El push a GitHub
sigue pendiente de que alcides apruebe la tarjeta de aprobación; al
reintentar, fetch de `origin/main` y cherry-pick de los commits sobre
`main` para un PR limpio, sin fusionar.

## Siguiente fase recomendada (Fase 4)

Contenido y preventa sin hardware: grabar la demo del stand en simulación
para redes, paquete comercial (precios de alquiler por evento e instalación
+ mensualidad para negocios) y lista de espera de pilotos pagos que financie
el Reachy Wireless. Con el robot: audio/cámara reales y primera feria piloto.
