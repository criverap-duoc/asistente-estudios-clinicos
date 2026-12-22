"""Cliente LLM simulado para pruebas: registra payloads y responde de forma determinista."""

from __future__ import annotations


class ClienteSimulado:
    """Backend de prueba: guarda en memoria todo lo recibido; sin lógica clínica."""

    RESPUESTA: str = "{}"

    def __init__(self) -> None:
        self.payloads: list[str] = []

    def enviar(self, texto_redactado: str) -> str:
        """Registra el payload y devuelve una respuesta mínima fija."""
        self.payloads.append(texto_redactado)
        return self.RESPUESTA
