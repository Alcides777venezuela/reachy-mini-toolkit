"""Personalidades por negocio (Fase 3): mismo motor, tres trabajos.

Configuración por archivo JSON simple (ver ``config/``): nombre del negocio,
personalidad, saludo, meta, datos permitidos y horarios. Personalidades:

- ``vendedor-agro``: la de Fase 2 (Semillas Tulipán), catálogo + captación.
- ``recepcionista``: saluda, pregunta el motivo, informa horarios y capta
  nombre/teléfono con consentimiento para avisar al equipo.
- ``tutor-infantil``: cuentos y preguntas con tono seguro. **Nunca capta
  datos de menores**: si un niño dice su nombre o un teléfono, no se guarda
  nada y se le recuerda no compartir datos personales.

Todas comparten interfaz: ``presencia_detectada()``, ``escuchar(texto)`` y
``despedir()``, y actúan con el motor de emociones de la Fase 1.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .bridge import IrisReply, MockReachy
from .emotions import build_timeline
from .feria import Contacto, ContactStore, FeriaSession, Personalidad, _norm, acortar

PERSONALIDADES = ("vendedor-agro", "recepcionista", "tutor-infantil")


@dataclass
class ConfigNegocio:
    nombre_negocio: str
    personalidad: str = "vendedor-agro"
    saludo: str = ""
    despedida: str = ""
    meta: str = ""
    wake_word: str = "iris"
    datos_permitidos: tuple[str, ...] = ("nombre", "telefono")
    horarios: str = ""
    telefono_contacto: str = ""

    @classmethod
    def desde_json(cls, ruta: str | Path) -> "ConfigNegocio":
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        if datos.get("personalidad") not in PERSONALIDADES:
            raise ValueError(f"Personalidad no válida: {datos.get('personalidad')!r} "
                             f"(opciones: {', '.join(PERSONALIDADES)})")
        datos["datos_permitidos"] = tuple(datos.get("datos_permitidos", ()))
        return cls(**{k: v for k, v in datos.items() if k in cls.__dataclass_fields__})


class _Base:
    """Saludo/despedida/habla actuada comunes a las personalidades nuevas."""

    def __init__(self, config: ConfigNegocio, body=None, store=None, eventos=None):
        self.config = config
        self.body = body or MockReachy()
        self.store = store or ContactStore()
        self.eventos = eventos
        self.estado = "dormido"
        self.historial: list[tuple[str, str]] = []

    def _decir(self, texto: str, mood="happy", gesture="nod") -> str:
        texto = acortar(texto, max_frases=3)
        reply = IrisReply(reply=texto, mood=mood, gesture=gesture)
        for frame in build_timeline(reply.reply, mood, gesture, 0.0, 0.0):
            self.body.goto(frame.pose, frame.duration)
        self.historial.append(("iris", texto))
        return texto

    def presencia_detectada(self, x: float = 0.0) -> str:
        self.estado = "conversando"
        if self.eventos:
            self.eventos.registrar("saludo", personalidad=self.config.personalidad)
        return self._decir(self.config.saludo, gesture="wave")

    def despedir(self, texto: str | None = None) -> str:
        self.estado = "dormido"
        return self._decir(texto or self.config.despedida, gesture="wave")

    def escuchar(self, texto: str) -> str:  # pragma: no cover - interfaz
        raise NotImplementedError


class RecepcionistaSession(_Base):
    """Recibe visitas: motivo -> horarios -> aviso con datos consentidos."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.contacto = Contacto(nombre="", telefono="")
        self.motivo = ""

    def escuchar(self, texto: str) -> str:
        self.historial.append(("visitante", texto))
        t = _norm(texto)
        if self.estado == "dormido":
            if re.search(rf"\b{_norm(self.config.wake_word)}\b", t):
                return self.presencia_detectada()
            return ""
        if self.estado == "captando":
            return self._captar(texto)
        if any(p in t for p in ("horario", "abren", "cierran", "atienden")):
            return self._decir(f"Nuestro horario es {self.config.horarios}. "
                               "¿Quieres que te agende o te avise alguien del equipo?",
                               mood="curious")
        if any(p in t for p in ("gracias", "adios", "chao")):
            return self.despedir()
        if not self.motivo:
            self.motivo = texto.strip()
            if self.eventos:
                self.eventos.registrar("conversacion", personalidad="recepcionista")
            self.estado = "captando"
            return self._decir("Entendido, aviso al equipo enseguida. "
                               "¿Cómo te llamas?", gesture="nod")
        return self._decir("¿En qué más te ayudo? Puedo informarte horarios "
                           "o avisar a alguien del equipo.", mood="curious")

    def _captar(self, texto: str) -> str:
        t = _norm(texto)
        digitos = re.sub(r"\D", "", texto)
        if not self.contacto.nombre and len(digitos) < 7:
            nombre = re.sub(r"(?i)^(me llamo|soy|mi nombre es)\s+", "", texto.strip())
            self.contacto.nombre = nombre.strip(" .").title()
            return self._decir(f"Gracias, {self.contacto.nombre}. "
                               "¿Tu número de teléfono para avisarte?")
        if len(digitos) >= 10:
            self.contacto.telefono = digitos
            return self._decir("¿Me autorizas a guardar tu contacto para que "
                               "el equipo te atienda? Di sí o no.", mood="curious")
        if self.contacto.telefono and re.search(r"\b(si|autorizo|acepto)\b", t):
            self.contacto.consentimiento = True
            self.contacto.variedad = self.motivo[:60]  # motivo de la visita
            self.store.guardar(self.contacto)
            if self.eventos:
                self.eventos.registrar("contacto", personalidad="recepcionista")
            return self.despedir(f"Listo, {self.contacto.nombre}, ya avisé al equipo. "
                                 "Te atienden en un momento.")
        if self.contacto.telefono and re.search(r"\b(no)\b", t):
            self.contacto = Contacto(nombre="", telefono="")
            return self.despedir("Sin problema, no guardo nada. "
                                 "Puedes esperar aquí y te atienden por orden.")
        return self._decir("¿Me repites tu número de teléfono, por favor?",
                           mood="curious")


CUENTOS = (
    "Había una semillita llamada Tulipán que soñaba con ver el sol. "
    "Un día la lluvia la despertó, estiró sus raíces y ¡pum!, salió una "
    "hojita verde saludando al cielo.",
    "El robotcito Reachy guardaba las estrellas en su antena. Cada noche "
    "contaba una, dos, tres… y se dormía soñando con amigos nuevos.",
)
PREGUNTAS = (
    "¿Sabías que una planta de maíz puede crecer más alto que un caballo? "
    "¿Qué planta te gustaría sembrar a ti?",
    "Si pudieras volar como una semilla con el viento, ¿a dónde irías?",
)


class TutorSession(_Base):
    """Tutor infantil: cuentos y preguntas. Sin captar datos de menores."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._turno = 0

    def escuchar(self, texto: str) -> str:
        self.historial.append(("visitante", texto))
        t = _norm(texto)
        if self.estado == "dormido":
            if re.search(rf"\b{_norm(self.config.wake_word)}\b", t):
                return self.presencia_detectada()
            return ""
        # Seguridad infantil: nunca guardar ni pedir datos personales.
        if len(re.sub(r"\D", "", texto)) >= 7 or "me llamo" in t or "mi nombre" in t:
            return self._decir("¡Shh! Los datos personales se guardan en secreto, "
                               "no me los digas. Mejor cuéntame: ¿cuento o pregunta?",
                               mood="playful", gesture="tilt")
        if any(p in t for p in ("cuento", "historia")):
            cuento = CUENTOS[self._turno % len(CUENTOS)]
            self._turno += 1
            return self._decir(cuento, mood="playful", gesture="wave")
        if any(p in t for p in ("pregunta", "jugar", "juego", "si", "dale")):
            pregunta = PREGUNTAS[self._turno % len(PREGUNTAS)]
            self._turno += 1
            return self._decir(pregunta, mood="curious", gesture="tilt")
        if any(p in t for p in ("gracias", "adios", "chao")):
            return self.despedir()
        return self._decir("¡Hola, explorador! ¿Quieres un cuento o una pregunta "
                           "divertida?", mood="playful")


def crear_sesion(config: ConfigNegocio, body=None, store=None, eventos=None):
    """Fábrica: una sesión lista según la personalidad configurada."""
    if config.personalidad == "vendedor-agro":
        personalidad = Personalidad(
            nombre="vendedor-agro", wake_word=config.wake_word,
            saludo=config.saludo or Personalidad().saludo,
            despedida=config.despedida or Personalidad().despedida)
        return FeriaSession(body=body, store=store, personalidad=personalidad,
                            eventos=eventos)
    if config.personalidad == "recepcionista":
        return RecepcionistaSession(config, body=body, store=store, eventos=eventos)
    if config.personalidad == "tutor-infantil":
        return TutorSession(config, body=body, store=store, eventos=eventos)
    raise ValueError(f"Personalidad desconocida: {config.personalidad}")
