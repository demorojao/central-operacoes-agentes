"""Integração com o Balcão: abre a loja, conversa pela API real (webhooks com HMAC) e faz as ações humanas.

A Central NÃO contorna o Balcão: mensagens entram pelo webhook assinado, o pagamento só é confirmado pelo
webhook do PSP, e as decisões humanas passam pelas funções do Balcão (aprovação) ou pelas regras daqui
(fechar venda), sempre auditadas na auditoria só-acréscimo do Balcão.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from balcao import psp, whatsapp
from balcao.agentes.orquestrador import Contexto, processar_fila
from balcao.app import criar_app
from balcao.config import Config
from balcao.db import Repositorio
from balcao.seed import carregar_demo
from bancada.texto import formatar_brl
from fastapi import FastAPI
from fastapi.testclient import TestClient

from central.config import DADOS_LOJA

MAX_QUANTIDADE = 20
STATUS_PEDIDO_ATIVO = ("aguardando_pagamento", "comprovante_em_analise", "pago")


class ErroOperacao(ValueError):
    """Ação humana inválida (item inexistente, já resolvido, produto sem estoque...)."""


@dataclass
class Loja:
    cfg: Config
    repo: Repositorio
    app: FastAPI
    http: TestClient
    relogio: list[datetime]
    _seq: int = field(default=0)

    @property
    def ctx(self) -> Contexto:
        return self.app.state.ctx

    def agora(self) -> datetime:
        return self.relogio[0]


def preparar_banco(db: Path, agora: datetime, pasta: Path = DADOS_LOJA) -> Repositorio:
    for sufixo in ("", "-wal", "-shm"):
        Path(f"{db}{sufixo}").unlink(missing_ok=True)
    repo = Repositorio(db)
    repo.iniciar()
    carregar_demo(repo, agora, pasta)
    return repo


@contextmanager
def abrir_loja_demo(db: Path, inicio: datetime) -> Iterator[Loja]:
    relogio = [inicio]
    cfg = Config.para_demo(db)  # segredos aleatórios gerados na hora, só para a demo
    repo = preparar_banco(db, inicio)
    app = criar_app(cfg, relogio=lambda: relogio[0])
    with TestClient(app) as http:
        yield Loja(cfg, repo, app, http, relogio)


def enviar_mensagem(loja: Loja, wa_id: str, nome: str, texto: str) -> None:
    """Mensagem do cliente pelo webhook real do Balcão (assinatura HMAC), seguida do processamento da fila."""
    loja._seq += 1
    corpo = whatsapp.montar_payload(wa_id, texto, f"wamid.CENTRAL{loja._seq:04d}", nome, loja.agora())
    assinatura = whatsapp.assinar(loja.cfg.segredo_whatsapp.get_secret_value(), corpo)
    r = loja.http.post("/webhook/whatsapp", content=corpo, headers={"X-Hub-Signature-256": assinatura})
    if r.status_code != 200:
        raise ErroOperacao(f"webhook recusou a mensagem: HTTP {r.status_code}")
    processar_fila(loja.ctx)
    pos_processar(loja.repo, loja.agora())


def pix_do_psp(loja: Loja, pedido_id: str, valor: str, id_evento: str) -> str:
    """Evento do PSP SIMULADO, assinado, pelo webhook real do Balcão. É o único caminho para 'pago'."""
    corpo = psp.montar_evento(pedido_id, valor, id_evento, loja.agora())
    assinatura = psp.assinar(loja.cfg.segredo_psp.get_secret_value(), corpo)
    r = loja.http.post("/webhook/psp", content=corpo, headers={"X-PSP-Assinatura": assinatura})
    if r.status_code != 200:
        raise ErroOperacao(f"webhook do PSP recusou o evento: HTTP {r.status_code}")
    pos_processar(loja.repo, loja.agora())
    return str(r.json()["resultado"])


def _reservar_e_criar_pedido(
    repo: Repositorio, item_id: int, cliente_id: str, descricao: list[str], total: Decimal, agora: datetime
) -> str:
    """Numa única transação (BEGIN IMMEDIATE): fecha o item da fila SE ainda estiver aberto e cria o pedido.

    Evita que dois cliques (ou duas pessoas) transformem o mesmo item em dois pedidos. Usa o esquema SQL do Balcão
    diretamente (tabelas fila_humana e pedidos): acoplamento documentado no BACKLOG.
    """
    with repo.transacao() as c:
        fechado = c.execute(
            "UPDATE fila_humana SET status = 'resolvido' WHERE id = ? AND status = 'aberto' AND tipo = 'venda'", (item_id,)
        ).rowcount
        if fechado != 1:
            raise ErroOperacao(f"item {item_id} não está aberto na fila humana")
        ultimo = c.execute("SELECT MAX(CAST(SUBSTR(id, 3) AS INTEGER)) FROM pedidos WHERE id LIKE 'P-%'").fetchone()[0]
        pedido_id = f"P-{(ultimo or 1000) + 1:04d}"
        c.execute(
            "INSERT INTO pedidos VALUES (?, ?, ?, ?, ?, ?)",
            (
                pedido_id,
                cliente_id,
                json.dumps(descricao, ensure_ascii=False),
                str(total),
                "aguardando_pagamento",
                agora.isoformat(),
            ),
        )
    return pedido_id


def fechar_venda(
    repo: Repositorio, item_id: int, itens: list[tuple[str, int]], por: str, agora: datetime, enviar: Callable[[str, str], object]
) -> str:
    """Ação HUMANA: transforma um item 'venda' da fila em pedido. O preço vem do catálogo, nunca de texto livre."""
    if agora.tzinfo is None:
        raise ErroOperacao("data sem fuso horário")
    abertos = {h["id"]: h for h in repo.fila_humana()}
    if item_id not in abertos:
        raise ErroOperacao(f"item {item_id} não está aberto na fila humana")
    item = abertos[item_id]
    if item["tipo"] != "venda":
        raise ErroOperacao(f"item {item_id} é do tipo '{item['tipo']}', não 'venda'")
    if not itens:
        raise ErroOperacao("informe ao menos um produto")
    descricao, total = [], Decimal("0")
    for sku, quantidade in itens:
        if not re.fullmatch(r"[A-Z]{3}-\d{3}", sku):
            raise ErroOperacao(f"SKU inválido: {sku!r}")
        if not 1 <= quantidade <= MAX_QUANTIDADE:
            raise ErroOperacao(f"quantidade fora do limite (1 a {MAX_QUANTIDADE})")
        produto = repo.produto(sku)
        if produto is None:
            raise ErroOperacao(f"produto inexistente: {sku}")
        if produto["estoque"] < quantidade:
            raise ErroOperacao(f"estoque insuficiente de {sku}: {produto['estoque']}")
        total += Decimal(produto["preco"]) * quantidade
        descricao += [produto["nome"]] * quantidade
    pedido_id = _reservar_e_criar_pedido(repo, item_id, item["cliente_id"], descricao, total, agora)
    repo.cancelar_followups(item["cliente_id"])
    repo.auditar(
        "central",
        "venda_fechada",
        item["cliente_id"],
        {"pedido": pedido_id, "total": str(total), "itens": len(descricao), "por": por, "fila": item_id},
        agora,
    )
    chave = repo.estado_bancada().politicas.chave_pix
    enviar(
        item["cliente_id"],
        f"Pedido {pedido_id} criado: {', '.join(descricao)}. Total {formatar_brl(total)}. "
        f"Pague via Pix para a chave {chave}. O pedido é liberado quando o banco confirmar o pagamento.",
    )
    return pedido_id


def pos_processar(repo: Repositorio, agora: datetime) -> int:
    """Regra da Central sobre o Balcão: quem teve a venda fechada pela Central (pedido aguardando, em análise ou pago)
    não recebe o lembrete automático "ainda tem interesse?".

    Encontrada ao integrar: depois do comprovante, o Balcão reagendava o follow-up "ainda tem interesse?" para quem
    já tinha comprado. A correção definitiva é no Balcão (BACKLOG); aqui a Central cancela e audita.
    """
    fechadas = {json.loads(a["detalhes"])["pedido"] for a in repo.auditoria(5000) if a["acao"] == "venda_fechada"}
    com_pedido = {p["cliente_id"] for p in repo.pedidos() if p["id"] in fechadas and p["status"] in STATUS_PEDIDO_ATIVO}
    cancelados = 0
    for cliente_id in sorted(com_pedido):
        if any(f["cliente_id"] == cliente_id and f["status"] == "agendado" for f in repo.followups()):
            cancelados += repo.cancelar_followups(cliente_id)
            repo.auditar("central", "followup_cancelado_pedido_ativo", cliente_id, {}, agora)
    return cancelados
