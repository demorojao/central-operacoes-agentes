from __future__ import annotations

import socket
from collections.abc import Iterator
from pathlib import Path

import pytest

from central.montagem import Verificacoes, rodar_verificacoes
from central.roteiro import ResultadoDemo, executar_demo


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nada nos testes pode sair para a rede: WhatsApp, PSP e modelo são simulados em processo."""

    def bloqueado(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("teste tentou abrir conexão de rede")

    monkeypatch.setattr(socket.socket, "connect", bloqueado)
    monkeypatch.setattr(socket, "create_connection", bloqueado)


@pytest.fixture(scope="session")
def verificacoes() -> Verificacoes:
    return rodar_verificacoes()


@pytest.fixture
def demo(tmp_path: Path) -> Iterator[ResultadoDemo]:
    with executar_demo(tmp_path / "demo.db") as r:
        yield r
