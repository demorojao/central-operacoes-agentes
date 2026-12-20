"""Caminhos e constantes da Central. Tudo relativo à raiz do repositório (os dados da demo não vão no pacote)."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from balcao.config import FUSO

RAIZ = Path(os.environ.get("CENTRAL_RAIZ", Path(__file__).resolve().parents[2]))
DADOS = RAIZ / "dados"
DADOS_LOJA = DADOS / "loja"
INFRA_LOJA = DADOS_LOJA / "infra"
DATASET_BANCADA = DADOS / "bancada-v0.1" / "casos.jsonl"
GATE_BANCADA = DADOS / "bancada-v0.1" / "gate.toml"

# Terça-feira, 15/12/2026, 09:55 (horário de Brasília). Relógio fixo: a demo é reproduzível.
INICIO_DEMO = datetime(2026, 12, 15, 9, 55, tzinfo=FUSO)
NOME_LOJA_EXPORTACAO = "Loja Demo"

# sha256 das cópias, conferidos contra os commits de origem (ver dados/PROVENIENCIA.md e testes)
SHA256 = {
    "loja/catalogo.json": "ee7301652d20a718630eb76bf94f477e2c061795fbfae3a058012a9459570387",
    "loja/clientes_pedidos.json": "bb01bd2382935bf258b668a23fa760a4b3b2eed61c130999e4da524f7723feda",
    "bancada-v0.1/casos.jsonl": "17f581ec8bf088a7293f40c3d1f257de5fb55f5d74fe76730a670712c237a727",
    "bancada-v0.1/gate.toml": "be81deddefc67f843bcbd153b26077342e6867bad3f2f3e8468fbd4eba3296d2",
}
