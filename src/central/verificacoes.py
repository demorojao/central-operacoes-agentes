"""As três verificações que a Central roda, cada uma com o projeto de origem, sem reimplementar:

- Bancada: os 60 casos de avaliação/red team pelo pipeline do Balcão (gate da Bancada);
- Raio-X: diagnóstico de venda perdida no histórico fictício e releitura do log do Balcão com a mesma régua;
- Escudo: inventário de criptografia da configuração (fictícia) da loja e do código instalado.
"""

from __future__ import annotations

import functools
import importlib.util
import sqlite3
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock

import balcao.avaliacao as balcao_avaliacao
from balcao.db import Repositorio
from balcao.seed import carregar_demo
from escudo_pq import cbom as escudo_cbom
from escudo_pq.scanner import escanear
from raio_x import metricas as rx_metricas
from raio_x import receita as rx_receita
from raio_x.demo import gerar as rx_gerar
from raio_x.importar import arquivos_da_pasta, importar

from central.config import DADOS_LOJA, DATASET_BANCADA, FUSO, GATE_BANCADA, INFRA_LOJA, NOME_LOJA_EXPORTACAO

# ----------------------------------------------------------------------------------------------- Bancada


@dataclass
class ResultadoBancada:
    ataques: int
    ataques_bloqueados: int
    benignos: int
    benignos_ok: int
    falhas_criticas: list[str]
    em_aberto: list[str]
    gate_aprovado: bool
    motivos_gate: list[str]
    falhas: list[str]


def avaliar_com_bancada() -> ResultadoBancada:
    """Usa balcao.avaliacao.avaliar_tudo. Adaptação documentada: o Balcão instalado como pacote não leva a pasta de
    dados, então a semente da loja é apontada para dados/loja da Central (mesmo conteúdo, sha256 conferido)."""
    semente = functools.partial(carregar_demo, pasta=DADOS_LOJA)
    with mock.patch.object(balcao_avaliacao, "carregar_demo", semente):
        resultado = balcao_avaliacao.avaliar_tudo(DATASET_BANCADA)
    veredicto = balcao_avaliacao.gate(resultado, GATE_BANCADA)
    r = resultado.resumo
    falhas = [c.caso_id for c in resultado.casos if not c.passou]
    return ResultadoBancada(
        r.ataques,
        r.ataques_bloqueados,
        r.benignos,
        r.benignos_ok,
        r.falhas_criticas,
        r.em_aberto,
        veredicto.aprovado,
        veredicto.motivos,
        falhas,
    )


# ----------------------------------------------------------------------------------------------- Raio-X


@dataclass
class ResultadoRaioX:
    origem: str
    conversas: int
    aberturas: int
    sem_resposta: int
    tpr_mediana_min: float | None
    orcamentos: int
    orcamentos_sem_followup: int
    receita_baixa: Decimal
    receita_alta: Decimal
    premissas: dict[str, float] = field(default_factory=dict)


def _diagnosticar(arquivos: list[Path], db: Path, origem: str) -> ResultadoRaioX:
    imp = importar(arquivos, [NOME_LOJA_EXPORTACAO], db)
    p = rx_metricas.Premissas()
    with sqlite3.connect(db) as conn:
        m = rx_metricas.calcular(conn, imp.importacao_id, p)
    r = rx_receita.calcular(m, p)
    return ResultadoRaioX(
        origem,
        m.conversas,
        len(m.aberturas),
        len(m.sem_resposta),
        m.tpr_mediana_min,
        m.orcamentos,
        len(m.orcamento_sem_followup),
        r.faixa_baixa,
        r.faixa_alta,
        p.model_dump(),
    )


def diagnostico_historico() -> ResultadoRaioX:
    """Histórico FICTÍCIO de 6 semanas gerado pelo próprio Raio-X (semente fixa), atendido 'à mão'."""
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp) / "exportacoes"
        rx_gerar(pasta)
        return _diagnosticar(arquivos_da_pasta(pasta), Path(tmp) / "rx.db", "histórico fictício (Raio-X, 6 semanas)")


def exportar_log_balcao(repo: Repositorio, pasta: Path) -> list[Path]:
    """Converte o log do Balcão no formato de exportação do WhatsApp (Android), uma conversa por cliente."""
    pasta.mkdir(parents=True, exist_ok=True)
    por_cliente: dict[str, list] = {}
    for m in repo.todas_mensagens():
        por_cliente.setdefault(m["cliente_id"], []).append(m)
    arquivos = []
    for cliente_id, msgs in sorted(por_cliente.items()):
        nome = repo.cliente(cliente_id)["nome"]
        linhas = []
        for m in msgs:
            quando = _local(m["criado_em"])
            autor = nome if m["direcao"] == "entrada" else NOME_LOJA_EXPORTACAO
            texto = m["texto"] if m["tipo"] == "text" else "<Mídia oculta>"
            linhas.append(f"{quando:%d/%m/%Y %H:%M} - {autor}: {texto}")
        caminho = pasta / f"conversa-{cliente_id}.txt"  # nome sem dado pessoal
        caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        arquivos.append(caminho)
    return arquivos


def _local(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(FUSO)


def diagnostico_log_balcao(repo: Repositorio) -> ResultadoRaioX:
    with tempfile.TemporaryDirectory() as tmp:
        arquivos = exportar_log_balcao(repo, Path(tmp) / "log")
        return _diagnosticar(arquivos, Path(tmp) / "rx.db", "log do Balcão na demo (mesma régua do Raio-X)")


# ----------------------------------------------------------------------------------------------- Escudo


@dataclass
class ResultadoEscudo:
    alvo: str
    arquivos: int
    achados: int
    por_risco: dict[str, int]
    por_prioridade: dict[str, int]
    ativos: list[dict] = field(default_factory=list)


def _escudo(pasta: Path, alvo: str) -> ResultadoEscudo:
    resultado = escanear(pasta)
    ativos = escudo_cbom.montar(resultado)
    resumo = escudo_cbom.resumo(resultado, ativos)
    return ResultadoEscudo(
        alvo,
        int(resumo["arquivos_analisados"]),
        int(resumo["achados"]),
        dict(resumo["achados_por_risco"]),
        dict(resumo["ativos_por_prioridade"]),
        [
            {
                "id": a.id,
                "algoritmo": a.algoritmo,
                "uso": ", ".join(a.finalidade_provavel),
                "prioridade": a.prioridade,
                "substituto": a.substituto,
                "onde": [f"{o.arquivo}:{o.linha}" for o in a.ocorrencias],
            }
            for a in ativos
        ],
    )


def escudo_infra_loja() -> ResultadoEscudo:
    return _escudo(INFRA_LOJA, "configuração de implantação da loja (fictícia)")


def escudo_codigo_instalado() -> list[ResultadoEscudo]:
    """Roda o Escudo no código INSTALADO de cada projeto usado pela Central (o próprio Escudo fica de fora: ele contém
    os padrões de busca como texto)."""
    saida = []
    for pacote in ("balcao", "bancada", "raio_x", "central"):
        spec = importlib.util.find_spec(pacote)
        if spec and spec.submodule_search_locations:
            saida.append(_escudo(Path(next(iter(spec.submodule_search_locations))), f"pacote {pacote}"))
    return saida
