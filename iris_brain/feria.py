"""Modo feria (Fase 2): Reachy-Iris en un stand, p. ej. Semillas Tulipán.

Personalidad "vendedor agro" intercambiable, respuestas cortas (máx. 2 frases),
una sola meta: captar el contacto con consentimiento explícito y guardarlo
SOLO en un archivo local (nada se sube a ningún servicio). Precios nunca:
se derivan a mensaje al 0412-5170105.

Datos de variedades: solo los verificados en CATALOGO.md (fichas Fitó
2026-12-12). Sin "bajo taninos" (no consta en ficha), sin dosis de Altiva
(inconsistente entre fichas), sin dosis de Trinova (dos productos homónimos).
Wake word, escucha continua y barge-in a nivel de lógica, probados con mocks;
el audio real (micrófono/altavoz del robot) llega con el hardware.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .bridge import IrisReply, MockReachy
from .emotions import Pose, build_timeline, gaze_to_head

WHATSAPP_VENTAS = "0412-5170105"
ZONAS = ("Portuguesa", "Barinas", "Cojedes", "Lara")
MAX_FRASES = 2


@dataclass(frozen=True)
class Variedad:
    nombre: str
    cultivo: str
    pitch: str  # 1 frase, solo datos verificados
    alias: tuple[str, ...] = ()


CATALOGO: dict[str, Variedad] = {
    "aneto": Variedad("Aneto", "sorgo híbrido forrajero",
                      "Sorgo híbrido forrajero multicorte, con gran capacidad "
                      "de rebrote, para pastoreo, ensilado o heno; saco de 25 kilos."),
    "altea": Variedad("Altea", "maíz para ensilado",
                      "Maíz híbrido FAO 700 para ensilado, planta de 3,30 metros "
                      "con excelente stay green que amplía la ventana de picado."),
    "altamira": Variedad("Altamira", "maíz híbrido para grano",
                         "Maíz híbrido para grano, con grano dentado pesado y "
                         "mazorca de 16 a 18 filas."),
    "altiva": Variedad("Altiva", "alfalfa",
                       "Alfalfa para heno o henolaje, de alto contenido en "
                       "proteína y alto rebrote."),
    "trinova": Variedad("Trinova", "ryegrass",
                        "Ryegrass tetraploide de rebrote rápido y gran "
                        "digestibilidad, semilla certificada en saco de 25 kilos.",
                        alias=("raigras", "rye grass")),
}


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def acortar(respuesta: str, max_frases: int = MAX_FRASES) -> str:
    """Garantía del modo feria: nunca más de ``max_frases`` frases."""
    frases = [f.strip() for f in re.split(r"(?<=[.!?…])\s+", respuesta.strip()) if f.strip()]
    return " ".join(frases[:max_frases])


def detectar_variedad(texto: str) -> Variedad | None:
    t = _norm(texto)
    for clave, var in CATALOGO.items():
        if clave in t or any(a in t for a in var.alias):
            return var
    return None


def detectar_zona(texto: str) -> str | None:
    t = _norm(texto)
    for zona in ZONAS:
        if _norm(zona) in t:
            return zona
    return None


# ---------------------------------------------------------------- contactos
@dataclass
class Contacto:
    nombre: str
    telefono: str
    variedad: str = ""
    zona: str = ""
    consentimiento: bool = False
    fecha: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def valido(self) -> bool:
        digitos = re.sub(r"\D", "", self.telefono)
        return bool(self.nombre.strip()) and 10 <= len(digitos) <= 13 and self.consentimiento


class ContactStore:
    """Registro local de contactos (JSONL). Sin red, sin servicios externos."""

    def __init__(self, ruta: str | Path = "contactos-feria.jsonl"):
        self.ruta = Path(ruta)

    def guardar(self, contacto: Contacto) -> Contacto:
        if not contacto.consentimiento:
            raise ValueError("Sin consentimiento explícito no se guarda el contacto.")
        if not contacto.valido():
            raise ValueError("Contacto incompleto: nombre y teléfono válido son obligatorios.")
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.ruta.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(contacto), ensure_ascii=False) + "\n")
        return contacto

    def listar(self) -> list[Contacto]:
        if not self.ruta.exists():
            return []
        return [Contacto(**json.loads(l)) for l in
                self.ruta.read_text(encoding="utf-8").splitlines() if l.strip()]

    def exportar_csv(self) -> str:
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=["fecha", "nombre", "telefono", "variedad", "zona"])
        w.writeheader()
        for c in self.listar():
            w.writerow({k: getattr(c, k) for k in w.fieldnames})
        return out.getvalue()

    def exportar_whatsapp(self) -> str:
        """Texto listo para pegar en WhatsApp (envío manual, nada automático)."""
        lineas = ["Contactos captados en feria — Semillas Tulipán"]
        for c in self.listar():
            extra = " · ".join(x for x in (c.variedad, c.zona) if x)
            lineas.append(f"- {c.nombre} · {c.telefono}" + (f" · {extra}" if extra else ""))
        return "\n".join(lineas)


# ------------------------------------------------------------------- sesión
@dataclass
class Personalidad:
    nombre: str = "vendedor-agro"
    wake_word: str = "iris"
    saludo: str = ("¡Hola, soy Iris, de Semillas Tulipán, distribuidor Fitó en "
                   "Venezuela! ¿Buscas semilla para grano o para forraje?")
    despedida: str = ("¡Gracias por pasar! Escríbenos al " + WHATSAPP_VENTAS +
                      " y te atendemos personalmente.")


class FeriaSession:
    """Lógica de conversación del stand, independiente del hardware.

    Estados: dormido (espera wake word o presencia) -> conversando ->
    captando (nombre/teléfono/consentimiento) -> despedida. Mientras Iris
    habla, una interrupción (barge-in) corta el habla y escucha.
    """

    def __init__(self, body=None, store: ContactStore | None = None,
                 personalidad: Personalidad | None = None, eventos=None):
        self.body = body or MockReachy()
        self.store = store or ContactStore()
        self.eventos = eventos  # EventLog opcional (Fase 3): métricas del día
        self.p = personalidad or Personalidad()
        self.estado = "dormido"
        self.hablando = False
        self.interrumpido = False
        self.contacto = Contacto(nombre="", telefono="")
        self.historial: list[tuple[str, str]] = []

    # -- cuerpo: reutiliza el motor de emociones de la Fase 1
    def _actuar(self, texto: str, mood="happy", gesture="nod", gaze_x=0.0):
        reply = IrisReply(reply=texto, mood=mood, gesture=gesture, gaze_x=gaze_x)
        for frame in build_timeline(reply.reply, mood, gesture, gaze_x, 0.0):
            self.body.goto(frame.pose, frame.duration)

    def mirar_persona(self, x: float) -> Pose:
        """La mirada sigue a la persona: x en [-1, 1] (izquierda..derecha)."""
        gaze_x = max(-1.0, min(1.0, x)) * 0.75
        yaw, pitch = gaze_to_head(gaze_x, 0.0)
        pose = Pose(yaw=yaw, pitch=pitch, antennas=(0.6, 0.6)).clamped()
        self.body.goto(pose, 0.4)
        return pose

    def _decir(self, texto: str, mood="happy", gesture="nod") -> str:
        texto = acortar(texto)
        self.hablando = True
        self.interrumpido = False
        self._actuar(texto, mood, gesture)
        self.hablando = False
        self.historial.append(("iris", texto))
        return texto

    # -- activación
    def hay_wake_word(self, texto: str) -> bool:
        return bool(re.search(rf"\b{_norm(self.p.wake_word)}\b", _norm(texto)))

    def presencia_detectada(self, x: float = 0.0) -> str:
        """Alguien pasa frente al stand: mirada + saludo con gesto wave."""
        self.mirar_persona(x)
        self.estado = "conversando"
        if self.eventos:
            self.eventos.registrar("saludo", personalidad=self.p.nombre)
        return self._decir(self.p.saludo, mood="happy", gesture="wave")

    def interrumpir(self, texto: str = "") -> bool:
        """Barge-in: si Iris está hablando, corta y pasa a escuchar."""
        if self.hablando:
            self.hablando = False
            self.interrumpido = True
            self._actuar("Te escucho.", mood="curious", gesture="tilt")
            return True
        return False

    # -- conversación
    def escuchar(self, texto: str) -> str:
        """Procesa una frase del visitante y devuelve la respuesta corta."""
        self.historial.append(("visitante", texto))
        if self.hablando:
            self.interrumpir(texto)
        if self.estado == "dormido":
            if self.hay_wake_word(texto):
                return self.presencia_detectada()
            return ""  # sigue dormido: en feria no responde a ruido de fondo
        if self.estado == "captando":
            return self._captar(texto)
        return self._conversar(texto)

    def _conversar(self, texto: str) -> str:
        t = _norm(texto)
        var = detectar_variedad(texto)
        if var:
            self.contacto.variedad = var.nombre
        zona = detectar_zona(texto)
        if zona:
            self.contacto.zona = zona
        if self.eventos:
            self.eventos.registrar("conversacion",
                                   variedad=var.nombre if var else "",
                                   zona=zona or "")
        if any(p in t for p in ("precio", "cuanto cuesta", "cuanto vale", "cotiz")):
            nombre = (var.nombre if var else self.contacto.variedad) or "la variedad que buscas"
            return self._decir(
                f"El precio de {nombre} te lo pasamos por mensaje, con "
                f"disponibilidad según tu zona. ¿Me dejas tu nombre y teléfono "
                f"y te escribimos hoy?", gesture="lean")
        if var:
            return self._decir(
                f"{var.pitch} ¿Quieres que te pasemos precio y disponibilidad "
                f"por mensaje?", mood="curious")
        if re.search(r"\b(si|dale|claro|quiero|de acuerdo)\b", t) and self.contacto.variedad:
            self.estado = "captando"
            return self._decir("¡Perfecto! ¿Cómo te llamas?", gesture="nod")
        if any(p in t for p in ("gracias", "adios", "chao", "hasta luego")):
            return self.despedir()
        return self._decir(
            "Tenemos Aneto, Altea, Altamira, Altiva y Trinova, genética Fitó "
            "desde Araure. ¿Cuál te interesa?", mood="curious", gesture="tilt")

    def _captar(self, texto: str) -> str:
        t = _norm(texto)
        digitos = re.sub(r"\D", "", texto)
        if not self.contacto.nombre and len(digitos) < 7:
            nombre = re.sub(r"(?i)^(me llamo|soy|mi nombre es)\s+", "", texto.strip())
            self.contacto.nombre = nombre.strip(" .").title()
            if self.contacto.telefono and self.contacto.consentimiento:
                self.store.guardar(self.contacto)
                self._evento_contacto()
                return self.despedir(f"Listo, {self.contacto.nombre}, te escribimos hoy.")
            return self._decir(f"Encantada, {self.contacto.nombre}. ¿Tu número de WhatsApp?")
        if len(digitos) >= 10:
            self.contacto.telefono = digitos
            return self._decir(
                "¿Me autorizas a guardar tu contacto para escribirte precio y "
                "disponibilidad? Di sí o no.", mood="curious")
        if self.contacto.telefono and re.search(r"\b(si|autorizo|acepto)\b", t):
            self.contacto.consentimiento = True
            if not self.contacto.nombre:
                return self._decir("¿Y cómo te llamas, para registrarte?")
            self.store.guardar(self.contacto)
            self._evento_contacto()
            return self.despedir(
                f"Listo, {self.contacto.nombre}, te escribimos hoy. "
                f"También puedes escribirnos al {WHATSAPP_VENTAS}.")
        if self.contacto.telefono and re.search(r"\b(no)\b", t):
            self.contacto = Contacto(nombre="", telefono="")  # no se guarda nada
            return self.despedir(
                f"Sin problema, no guardo nada. Escríbenos al {WHATSAPP_VENTAS} "
                "cuando quieras.")
        return self._decir("¿Me repites tu número de WhatsApp, por favor?", mood="curious")

    def _evento_contacto(self):
        if self.eventos:
            self.eventos.registrar("contacto", variedad=self.contacto.variedad,
                                   zona=self.contacto.zona)

    def despedir(self, texto: str | None = None) -> str:
        self.estado = "dormido"
        return self._decir(texto or self.p.despedida, mood="happy", gesture="wave")
