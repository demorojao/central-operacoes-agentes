"""Números de operação a partir do banco do Balcão: resultado, custo, erro, fila humana e a jornada de um cliente."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from balcao import painel as balcao_painel
from balcao.config import FUSO, Config
from balcao.db import Repositorio


@dataclass
class Operacao:
    base: balcao_painel.DadosPainel
    vendas_fechadas: int
    valor_vendas_fechadas: Decimal
    pagos_pelo_psp: int
    valor_pago_pelo_psp: Decimal
    comprovantes_em_analise: int
    pix_divergentes: int
    custo_estimado_usd: Decimal
    chamadas_modelo: int
    tokens: int
    tarefas_com_erro: int
    tarefas_falhas_registradas: int
    eventos_criticos: int
    assinaturas_invalidas: int
    fila_humana_por_tipo: dict[str, int] = field(default_factory=dict)


@dataclass
class EventoJornada:
    quando: datetime
    minutos: int
    quem: str
    o_que: str


def coletar(repo: Repositorio, cfg: Config, agora: datetime) -> Operacao:
    base = balcao_painel.coletar(repo, cfg, agora)
    auditoria = [dict(a) for a in repo.auditoria(5000)]
    acoes = Counter(a["acao"] for a in auditoria)
    vendas = [json.loads(a["detalhes"]) for a in auditoria if a["acao"] == "venda_fechada"]
    pagamentos = [dict(p) for p in repo.pagamentos_psp()]
    confirmados = [p for p in pagamentos if p["resultado"] == "confirmado"]
    spans = repo.spans()
    return Operacao(
        base=base,
        vendas_fechadas=len(vendas),
        valor_vendas_fechadas=sum((Decimal(v["total"]) for v in vendas), Decimal("0")),
        pagos_pelo_psp=len(confirmados),
        valor_pago_pelo_psp=sum((Decimal(p["valor"]) for p in confirmados), Decimal("0")),
        comprovantes_em_analise=sum(1 for p in repo.pedidos() if p["status"] == "comprovante_em_analise"),
        pix_divergentes=sum(1 for p in pagamentos if p["resultado"] == "valor_divergente"),
        custo_estimado_usd=sum((Decimal(s.custo_usd) for s in spans if s.custo_usd), Decimal("0")),
        chamadas_modelo=sum(1 for s in spans if s.tipo == "llm"),
        tokens=sum((s.tokens_entrada or 0) + (s.tokens_saida or 0) for s in spans if s.tipo == "llm"),
        tarefas_com_erro=repo.contagem_fila().get("erro", 0),
        tarefas_falhas_registradas=acoes["tarefa_falhou"],
        eventos_criticos=sum(1 for a in auditoria if a["severidade"] == "critica"),
        assinaturas_invalidas=acoes["assinatura_invalida"],
        fila_humana_por_tipo=dict(Counter(h["tipo"] for h in repo.fila_humana(status=None))),
    )


def jornada(repo: Repositorio, cliente_id: str) -> list[EventoJornada]:
    """Linha do tempo de um cliente: mensagens + ações auditadas sobre ele ou sobre os pedidos dele."""
    pedidos = {p["id"] for p in repo.pedidos() if p["cliente_id"] == cliente_id}
    eventos: list[tuple[datetime, str, str]] = []
    for m in repo.mensagens_do_cliente(cliente_id):
        quem = (
            "cliente"
            if m["direcao"] == "entrada"
            else {"agente": "agente", "humano": "pessoa da loja", "followup": "agente de follow-up"}.get(m["autor"], m["autor"])
        )
        eventos.append((datetime.fromisoformat(m["criado_em"]), quem, m["texto"]))
    interessantes = {
        "venda_fechada": "pessoa da loja fechou a venda",
        "comprovante_em_analise": "pedido em análise",
        "pagamento_confirmado": "PSP confirmou o pagamento",
        "escalonamento": "fila humana",
    }
    for a in reversed(repo.auditoria(5000)):
        if a["acao"] in interessantes and (a["alvo"] == cliente_id or a["alvo"] in pedidos):
            eventos.append((datetime.fromisoformat(a["criado_em"]), "sistema", f"[{a['acao']}] {interessantes[a['acao']]}"))
    eventos.sort(key=lambda e: e[0])
    inicio = eventos[0][0] if eventos else datetime.now(FUSO)
    return [EventoJornada(q, int((q - inicio).total_seconds() // 60), quem, txt) for q, quem, txt in eventos]
