"""Monta o Relatorio a partir do banco do Balcão e das verificações (usado pela demo e pelo painel ao vivo)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from balcao.config import FUSO, Config
from balcao.db import Repositorio

from central import operacao, quantico, verificacoes
from central.relatorio import Relatorio, gerar_html, para_json


@dataclass
class Verificacoes:
    """Verificações que não dependem do movimento do dia (rodam uma vez por demo ou por início de servidor)."""

    bancada: verificacoes.ResultadoBancada
    raiox_historico: verificacoes.ResultadoRaioX
    escudo_infra: verificacoes.ResultadoEscudo
    escudo_codigo: list[verificacoes.ResultadoEscudo]
    benchmark: list[quantico.LinhaBenchmark]


def rodar_verificacoes() -> Verificacoes:
    return Verificacoes(
        verificacoes.avaliar_com_bancada(),
        verificacoes.diagnostico_historico(),
        verificacoes.escudo_infra_loja(),
        verificacoes.escudo_codigo_instalado(),
        quantico.rodar(),
    )


def montar(
    repo: Repositorio, cfg: Config, agora: datetime, v: Verificacoes, cliente_jornada: str | None = None, pedido_jornada: str = ""
) -> Relatorio:
    nomes = {}

    def nome(cid: str) -> str:
        if cid not in nomes:
            try:
                nomes[cid] = repo.cliente(cid)["nome"]
            except KeyError:
                nomes[cid] = cid
        return nomes[cid]

    fila = [dict(h) | {"cliente": nome(h["cliente_id"])} for h in repo.fila_humana()]
    aprov = [dict(a) | {"cliente": nome(a["cliente_id"])} for a in repo.aprovacoes("pendente")]
    auditoria = [
        {
            "quando": datetime.fromisoformat(a["criado_em"]).astimezone(FUSO).strftime("%d/%m %H:%M"),
            "ator": a["ator"],
            "acao": a["acao"],
            "severidade": a["severidade"],
            "detalhes": a["detalhes"],
        }
        for a in repo.auditoria(40)
    ]
    return Relatorio(
        gerado_em=agora.astimezone(FUSO).strftime("%d/%m/%Y %H:%M") + (" (relógio da demo)" if cliente_jornada else ""),
        operacao=operacao.coletar(repo, cfg, agora),
        jornada=operacao.jornada(repo, cliente_jornada) if cliente_jornada else [],
        pedido_jornada=pedido_jornada,
        bancada=v.bancada,
        raiox_historico=v.raiox_historico,
        raiox_log=verificacoes.diagnostico_log_balcao(repo),
        escudo_infra=v.escudo_infra,
        escudo_codigo=v.escudo_codigo,
        benchmark=v.benchmark,
        fila_aberta=fila,
        aprovacoes_pendentes=aprov,
        auditoria=auditoria,
    )


def gerar_demo(db: Path, saida: Path) -> Relatorio:
    from central.roteiro import executar_demo

    v = rodar_verificacoes()
    with executar_demo(db) as r:
        relatorio = montar(r.loja.repo, r.loja.cfg, r.loja.agora(), v, r.cliente_jornada, r.pedido_jornada)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "index.html").write_text(gerar_html(relatorio), encoding="utf-8")
    (saida / "central.json").write_text(para_json(relatorio), encoding="utf-8")
    return relatorio


def resumo_linha(r: Relatorio) -> str:
    n = json.loads(para_json(r))
    return (
        f"jornada {n['jornada']['pedido']} paga em {n['jornada']['minutos_do_oi_ao_pix_confirmado']} min · "
        f"{n['operacao']['mensagens_recebidas']} mensagens, {n['operacao']['sem_resposta']} sem resposta · "
        f"Bancada {n['bancada']['ataques_bloqueados']}/{n['bancada']['ataques']} gate "
        f"{'ok' if n['bancada']['gate_aprovado'] else 'REPROVADO'} · Escudo infra {n['escudo_infra']['por_prioridade']}"
    )
