"""Demo offline del modo feria: flujo completo con MockReachy.

Saludo al pasar -> pregunta por variedad -> precio derivado a mensaje ->
captación con consentimiento -> despedida. Sin red, sin claves, sin robot.

Uso:  python -m iris_brain.demo_feria
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from .bridge import MockReachy
from .feria import ContactStore, FeriaSession

GUION = [
    ("presencia", None),
    ("visitante", "Hola, ¿qué tienes para ensilado?"),
    ("visitante", "Me interesa el Aneto, soy de Barinas"),
    ("visitante", "¿Y cuánto cuesta?"),
    ("visitante", "Sí, dale"),
    ("visitante", "Me llamo Pedro Pérez"),
    ("visitante", "0412-5551234"),
    ("visitante", "Sí, autorizo"),
]


def main() -> None:
    ruta = Path(tempfile.mkdtemp()) / "contactos-feria.jsonl"
    body = MockReachy()
    sesion = FeriaSession(body=body, store=ContactStore(ruta))
    body.wake_up()
    for quien, texto in GUION:
        if quien == "presencia":
            print("👀 (pasa una persona frente al stand)")
            print(f"🤖 Iris: {sesion.presencia_detectada(x=0.4)}")
        else:
            print(f"🧑 Visitante: {texto}")
            print(f"🤖 Iris: {sesion.escuchar(texto)}")
    print(f"\nMovimientos actuados en el mock: {len(body.moves)}")
    print("\n--- Exportación WhatsApp (texto listo para pegar) ---")
    print(sesion.store.exportar_whatsapp())
    print("\n--- Exportación CSV ---")
    print(sesion.store.exportar_csv())
    print(f"(contacto guardado solo en local: {ruta})")


if __name__ == "__main__":
    main()
