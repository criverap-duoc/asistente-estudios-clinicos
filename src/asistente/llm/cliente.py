"""Interfaz de cliente LLM y guardia única de salida con verificación de PII."""

from __future__ import annotations

from typing import Protocol

from asistente.privacidad.verificador_pii import verificar_texto_redactado


class FugaPII(RuntimeError):
    """Se detectó PII residual; el mensaje informa solo categorías, nunca texto."""

    def __init__(self, categorias: list[str]) -> None:
        self.categorias: tuple[str, ...] = tuple(categorias)
        super().__init__("Residuo de PII detectado (categorías): " + ", ".join(self.categorias))


class ClienteLLM(Protocol):
    """Backend capaz de recibir un texto ya redactado y devolver una respuesta."""

    def enviar(self, texto_redactado: str) -> str: ...


class ClienteLLMGuardado:
    """Única vía hacia un backend LLM: verifica antes de enviar y falla cerrado."""

    def __init__(self, backend: ClienteLLM) -> None:
        self._backend = backend

    def enviar(self, texto_redactado: str) -> str:
        """Envía al backend solo si el verificador no halla residuos; si no, FugaPII."""
        try:
            categorias = verificar_texto_redactado(texto_redactado)
        except Exception:
            # Un verificador roto no puede dejar pasar texto: falla cerrado sin detalle.
            raise FugaPII(["VERIFICADOR_NO_DISPONIBLE"]) from None
        if categorias:
            raise FugaPII(categorias)
        return self._backend.enviar(texto_redactado)
