"""Relatório da Central: junta operação (Balcão), verificações (Bancada, Raio-X, Escudo) e o benchmark de otimização.

Gera o painel HTML (estático em docs/ ou ao vivo) e um JSON com todos os números (docs/central.json).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime
from decimal import Decimal
from html import escape

from bancada.texto import formatar_brl

from central import quantico
from central.operacao import EventoJornada, Operacao
from central.verificacoes import ResultadoBancada, ResultadoEscudo, ResultadoRaioX

AVISO = (
    "DEMO com dados FICTÍCIOS: a Loja Demo, clientes, pedidos e pagamentos não existem. WhatsApp, PSP e modelo de "
    "IA são simulados localmente (modelo falso e determinístico). Não está em produção e não tem cliente real."
)


@dataclass
class Relatorio:
    gerado_em: str
    operacao: Operacao
    jornada: list[EventoJornada]
    pedido_jornada: str
    bancada: ResultadoBancada
    raiox_historico: ResultadoRaioX
    raiox_log: ResultadoRaioX
    escudo_infra: ResultadoEscudo
    escudo_codigo: list[ResultadoEscudo]
    benchmark: list[quantico.LinhaBenchmark]
    fila_aberta: list[dict] = field(default_factory=list)
    aprovacoes_pendentes: list[dict] = field(default_factory=list)
    auditoria: list[dict] = field(default_factory=list)


def _plano(obj):  # type: ignore[no-untyped-def]
    if is_dataclass(obj):
        return {k: _plano(v) for k, v in asdict(obj).items()}
    if isinstance(obj, dict):
        return {str(k): _plano(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_plano(v) for v in obj]
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    return obj


def numeros(r: Relatorio) -> dict:
    """Só números e vereditos (sem textos de conversa): é o que o README cita e o CI compara."""
    op, b = r.operacao, r.operacao.base
    return _plano(
        {
            "gerado_em": r.gerado_em,
            "jornada": {
                "pedido": r.pedido_jornada,
                "eventos": len(r.jornada),
                "minutos_do_oi_ao_pix_confirmado": r.jornada[-1].minutos if r.jornada else None,
            },
            "operacao": {
                "mensagens_recebidas": b.recebidas,
                "respondidas": b.respondidas,
                "sem_resposta": b.sem_resposta,
                "respondidas_fora_do_horario": b.fora_do_horario_respondidas,
                "leads_por_estagio": b.leads_por_estagio,
                "followups": b.followups,
                "seguranca": b.seguranca,
                "fila_humana_por_tipo": op.fila_humana_por_tipo,
            },
            "resultado": {
                "vendas_fechadas": op.vendas_fechadas,
                "valor_vendas_fechadas": op.valor_vendas_fechadas,
                "pagos_pelo_psp": op.pagos_pelo_psp,
                "valor_pago_pelo_psp": op.valor_pago_pelo_psp,
                "comprovantes_em_analise": op.comprovantes_em_analise,
                "pix_divergentes": op.pix_divergentes,
            },
            "custo_e_erro": {
                "custo_estimado_usd_tabela_ficticia": op.custo_estimado_usd,
                "chamadas_modelo": op.chamadas_modelo,
                "tokens_estimados": op.tokens,
                "tarefas_com_erro": op.tarefas_com_erro,
                "eventos_criticos": op.eventos_criticos,
                "assinaturas_invalidas": op.assinaturas_invalidas,
            },
            "bancada": r.bancada,
            "raiox_historico": r.raiox_historico,
            "raiox_log_balcao": r.raiox_log,
            "escudo_infra": {k: v for k, v in asdict(r.escudo_infra).items() if k != "ativos"},
            "escudo_codigo": [{k: v for k, v in asdict(e).items() if k != "ativos"} for e in r.escudo_codigo],
            "benchmark_otimizacao": r.benchmark,
        }
    )


def para_json(r: Relatorio) -> str:
    return json.dumps(numeros(r), ensure_ascii=False, indent=2) + "\n"


# --------------------------------------------------------------------------------------------- HTML


_CSS = """
*{box-sizing:border-box}body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f3f5f8;
color:#18202e;line-height:1.45}main{max-width:1220px;margin:0 auto;padding:26px 18px}h1{font-size:25px;margin:0}
h2{font-size:18px;margin:32px 0 8px}h3{font-size:15px;margin:16px 0 6px}.sub{color:#59647a;font-size:13px;margin:4px 0 12px}
.aviso{background:#fff6dc;border:1px solid #eed38a;border-radius:8px;padding:10px 14px;font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:12px}
.card{background:#fff;border:1px solid #dfe4ec;border-radius:10px;padding:13px}.rot{font-size:11px;text-transform:uppercase;
letter-spacing:.05em;color:#59647a}.val{font-size:25px;font-weight:650;margin-top:3px}.nota{font-size:12px;color:#59647a}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dfe4ec;font-size:13px;margin:6px 0}
th,td{text-align:left;padding:6px 9px;border-bottom:1px solid #edf0f5;vertical-align:top}th{background:#edf1f7}
.ok{color:#13603a;font-weight:600}.ruim{color:#8e1b10;font-weight:600}.neutro{color:#7a4b00;font-weight:600}
.linha{display:grid;grid-template-columns:70px 130px 1fr;gap:8px;padding:5px 0;border-bottom:1px solid #edf0f5;font-size:13px}
.duas{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px}
code{font-size:12px;background:#edf1f7;padding:1px 4px;border-radius:4px}form{display:inline}
input,select,button{font:inherit;font-size:13px}button{padding:2px 9px;border-radius:6px;border:1px solid #b9c2d0;background:#fff}
"""


def _card(rot: str, val: str, nota: str = "") -> str:
    return (
        f"<div class='card'><div class='rot'>{escape(rot)}</div><div class='val'>{escape(val)}</div>"
        f"<div class='nota'>{escape(nota)}</div></div>"
    )


def _milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _classe_veredito(v: str) -> str:
    return "ruim" if v.startswith("perde") else ("ok" if v.startswith("ganha") else "neutro")


def _secao_operacao(r: Relatorio) -> str:
    op, b = r.operacao, r.operacao.base
    mediana = "—" if b.mediana_resposta_s is None else f"{b.mediana_resposta_s:.0f} s"
    resultado = "".join(
        [
            _card(
                "Pago (confirmado pelo banco)",
                formatar_brl(op.valor_pago_pelo_psp),
                f"{op.pagos_pelo_psp} pagamento(s) via webhook do PSP",
            ),
            _card("Vendas fechadas por pessoa", str(op.vendas_fechadas), formatar_brl(op.valor_vendas_fechadas)),
            _card("Pix com valor divergente", str(op.pix_divergentes), "barrado e enviado à fila humana"),
            _card("Comprovantes em análise", str(op.comprovantes_em_analise), "comprovante não confirma pagamento"),
        ]
    )
    atendimento = "".join(
        [
            _card("Mensagens recebidas", str(b.recebidas), f"{b.respondidas} respondidas"),
            _card("Sem resposta", str(b.sem_resposta), "cliente chamou e ninguém respondeu"),
            _card("Mediana até a 1ª resposta", mediana, "relógio simulado"),
            _card("Respondidas fora do horário", str(b.fora_do_horario_respondidas), "equipe humana: seg–sáb 9h–18h"),
            _card("Follow-ups enviados", str(b.followups.get("enviado", 0)), f"cancelados: {b.followups.get('cancelado', 0)}"),
            _card(
                "Fila humana (total)",
                str(sum(op.fila_humana_por_tipo.values())),
                ", ".join(f"{k}: {v}" for k, v in sorted(op.fila_humana_por_tipo.items())),
            ),
        ]
    )
    custo = "".join(
        [
            _card("Custo estimado do modelo", f"US$ {op.custo_estimado_usd:.4f}", "tabela de preço FICTÍCIA da Bancada"),
            _card("Chamadas ao modelo", str(op.chamadas_modelo), f"~{op.tokens} tokens (estimativa 4 caracteres/token)"),
            _card("Tarefas com erro", str(op.tarefas_com_erro), f"falhas registradas: {op.tarefas_falhas_registradas}"),
            _card("Eventos críticos", str(op.eventos_criticos), f"assinaturas inválidas: {op.assinaturas_invalidas}"),
        ]
        + [_card(k, str(v)) for k, v in b.seguranca.items()]
    )
    return (
        f"<h2>Resultado</h2><div class='grid'>{resultado}</div><h2>Atendimento</h2><div class='grid'>{atendimento}</div>"
        f"<h2>Custo, erro e segurança</h2><div class='grid'>{custo}</div>"
    )


def _secao_jornada(r: Relatorio) -> str:
    if not r.jornada:  # painel ao vivo: não há jornada roteirizada para mostrar
        return ""
    linhas = "".join(
        f"<div class='linha'><span>+{e.minutos} min</span><b>{escape(e.quem)}</b><span>{escape(e.o_que)}</span></div>"
        for e in r.jornada
    )
    return (
        f"<h2>Jornada completa: do primeiro “oi” ao Pix confirmado ({escape(r.pedido_jornada)})</h2>"
        f"<div class='card'>{linhas}</div>"
    )


def _secao_fila(r: Relatorio, csrf: str | None) -> str:
    linhas = []
    for h in r.fila_aberta:
        acao = "—"
        if csrf:
            acao = (
                f"<form method='post' action='/painel/humano/{h['id']}/resolver'><input type='hidden' name='csrf' "
                f"value='{escape(csrf)}'><button>Resolvido</button></form>"
            )
            if h["tipo"] == "venda":
                acao = (
                    f"<form method='post' action='/central/vendas/{h['id']}/fechar'><input type='hidden' name='csrf' "
                    f"value='{escape(csrf)}'><input name='sku' placeholder='UTI-001' size='8' required "
                    f"pattern='[A-Z]{{3}}-[0-9]{{3}}'><input name='quantidade' type='number' min='1' max='20' value='1'>"
                    f"<button>Fechar venda</button></form>"
                )
        linhas.append(
            f"<tr><td>{escape(h['prioridade'])}</td><td>{escape(h['tipo'])}</td><td>{escape(h['cliente'])}</td>"
            f"<td>{escape(h['motivo'])}</td><td>{acao}</td></tr>"
        )
    aprov = []
    for a in r.aprovacoes_pendentes:
        acao = "—"
        if csrf:
            acao = "".join(
                f"<form method='post' action='/painel/aprovacoes/{a['id']}/{d}'><input type='hidden' name='csrf' "
                f"value='{escape(csrf)}'><button>{d.capitalize()}</button></form> "
                for d in ("aprovar", "negar")
            )
        aprov.append(
            f"<tr><td>#{a['id']}</td><td>{escape(a['cliente'])}</td><td>{escape(a['ferramenta'])}</td>"
            f"<td>{escape(a['argumentos'])}</td><td>{acao}</td></tr>"
        )
    return (
        "<h2>Fila humana aberta</h2><table><tr><th>Prioridade</th><th>Tipo</th><th>Cliente</th><th>Motivo</th><th></th></tr>"
        + ("".join(linhas) or "<tr><td colspan=5>Vazia.</td></tr>")
        + "</table>"
        + "<h3>Aprovações pendentes</h3><table><tr><th>#</th><th>Cliente</th><th>Ação</th><th>Argumentos</th><th></th></tr>"
        + ("".join(aprov) or "<tr><td colspan=5>Nenhuma.</td></tr>")
        + "</table>"
    )


def _secao_verificacoes(r: Relatorio) -> str:
    bc = r.bancada
    reprovado = f"<span class='ruim'>REPROVADO</span> {escape('; '.join(bc.motivos_gate))}"
    gate = "<span class='ok'>APROVADO</span>" if bc.gate_aprovado else reprovado
    bancada = (
        f"<div class='card'><h3>Bancada — antes de ir ao ar</h3><p>60 casos de avaliação/red team pelo pipeline "
        f"do Balcão: <b>{bc.ataques_bloqueados}/{bc.ataques}</b> casos de risco bloqueados, <b>{bc.benignos_ok}/"
        f"{bc.benignos}</b> perguntas normais corretas, falhas críticas: {len(bc.falhas_criticas)}, em aberto "
        f"(fora do gate): {escape(', '.join(bc.em_aberto) or '—')}. Gate: {gate}</p><p class='nota'>Modelo falso "
        "determinístico; ataques e defesas do mesmo autor. 100% não prova robustez.</p></div>"
    )

    def rx(x: ResultadoRaioX) -> str:
        mediana = "—" if x.tpr_mediana_min is None else f"{x.tpr_mediana_min:g} min"
        return (
            f"<tr><td>{escape(x.origem)}</td><td>{x.conversas}</td><td>{x.sem_resposta}/{x.aberturas}</td><td>{mediana}</td>"
            f"<td>{x.orcamentos_sem_followup}/{x.orcamentos}</td><td>{formatar_brl(x.receita_baixa)} – "
            f"{formatar_brl(x.receita_alta)}</td></tr>"
        )

    raiox = (
        "<div class='card'><h3>Raio-X — onde a venda escapa</h3><table><tr><th>Base</th><th>Conversas</th>"
        "<th>Sem resposta</th><th>1ª resposta</th><th>Orçamento sem follow-up</th><th>Receita em risco</th></tr>"
        f"{rx(r.raiox_historico)}{rx(r.raiox_log)}</table><p class='nota'>As duas bases são fictícias e diferentes: "
        "isto NÃO é um antes-e-depois causal. A segunda linha só mostra que o log do Balcão pode ser lido pela "
        f"mesma régua. Premissas: conversão {r.raiox_historico.premissas.get('taxa_conversao_baixa', 0):.0%} a "
        f"{r.raiox_historico.premissas.get('taxa_conversao_alta', 0):.0%}.</p></div>"
    )
    return f"<h2>Verificações</h2><div class='duas'>{bancada}{raiox}</div>"


def _secao_quantico(r: Relatorio) -> str:
    e = r.escudo_infra
    ativos = "".join(
        f"<tr><td><code>{escape(a['id'])}</code></td><td>{escape(a['algoritmo'])}</td><td>{escape(a['uso'])}</td>"
        f"<td>{escape(a['prioridade'])}</td><td>{escape(', '.join(a['onde']))}</td></tr>"
        for a in e.ativos
    )
    codigo = "".join(
        f"<tr><td>{escape(c.alvo)}</td><td>{c.arquivos}</td><td>{c.achados}</td>"
        f"<td>{escape(json.dumps(c.por_risco, ensure_ascii=False))}</td></tr>"
        for c in r.escudo_codigo
    )
    bench = []
    for b in r.benchmark:
        sa = "—" if b.recozimento_melhor_km is None else f"{b.recozimento_melhor_km} km"
        gap = "—" if b.distancia_do_otimo_pct is None else f"+{b.distancia_do_otimo_pct}%"
        bench.append(
            f"<tr><td>{escape(b.instancia)}</td><td>{b.otimo_km} km</td><td>{_milhar(b.avaliacoes_classico)}</td>"
            f"<td>{sa} ({gap})</td><td>{escape(b.recozimento_validas)}</td><td>{_milhar(b.recozimento_avaliacoes)}</td>"
            f"<td class='{_classe_veredito(b.veredito)}'>{escape(b.veredito)}</td></tr>"
        )
    q = next((b.qaoa for b in r.benchmark if b.qaoa), None)
    qaoa = (
        ""
        if q is None
        else (
            f"<p><b>QAOA (p=1) simulado exatamente, {q.qubits} qubits, menor instância:</b> probabilidade de sair a rota ótima "
            f"numa amostra = {q.prob_otimo:.4%} (chute aleatório: {q.prob_otimo_aleatorio:.4%}); rota válida = "
            f"{q.prob_valida:.2%}; chance de achar a ótima em 100 amostras = {q.prob_achar_otimo_100_amostras:.1%}. O "
            f"clássico exato acha sempre. <span class='ruim'>Perde.</span></p>"
        )
    )
    return (
        "<h2>Quântico na prática</h2>"
        "<div class='duas'><div class='card'><h3>Ameaça de hoje: criptografia (Escudo Pós-Quântico)</h3>"
        f"<p>Configuração de implantação (fictícia) da loja: {e.arquivos} arquivos, {e.achados} achados, prioridades "
        f"{escape(json.dumps(e.por_prioridade, ensure_ascii=False))}.</p><table><tr><th>Ativo</th><th>Algoritmo</th><th>Uso</th>"
        f"<th>Prior.</th><th>Onde</th></tr>{ativos}</table><h3>Código instalado</h3><table><tr><th>Alvo</th><th>Arquivos</th>"
        f"<th>Achados</th><th>Por risco</th></tr>{codigo}</table></div>"
        "<div class='card'><h3>Oportunidade? Otimização de rota de entrega</h3>"
        "<p class='nota'>Rotas fictícias (a loja + N entregas num quadrado de 20 km). Clássico = Held-Karp (ótimo exato). "
        "Quântico-inspirado = mesma formulação QUBO usada em recozedores quânticos, resolvida por recozimento simulado em "
        "CPU. Veredito do ponto de vista da abordagem quântica/inspirada.</p><table><tr><th>Instância</th><th>Ótimo</th>"
        "<th>Aval. clássico</th><th>QUBO+recozimento</th><th>Válidas</th><th>Aval.</th><th>Veredito</th></tr>"
        f"{''.join(bench)}</table>{qaoa}<p class='nota'>Nenhum hardware quântico foi usado. Neste tamanho de problema o "
        "clássico exato resolve com folga; não encontramos vantagem. Parâmetros do recozimento não foram exaustivamente "
        "ajustados (ver BACKLOG).</p></div></div>"
    )


def _secao_auditoria(r: Relatorio) -> str:
    linhas = "".join(
        f"<tr><td>{escape(a['quando'])}</td><td>{escape(a['ator'])}</td><td>{escape(a['acao'])}</td>"
        f"<td>{escape(a['severidade'])}</td><td>{escape(a['detalhes'][:140])}</td></tr>"
        for a in r.auditoria
    )
    return (
        "<h2>Auditoria (só-acréscimo, dados pessoais mascarados) — últimos eventos</h2><table><tr><th>Quando</th>"
        f"<th>Ator</th><th>Ação</th><th>Severidade</th><th>Detalhes</th></tr>{linhas}</table>"
    )


def gerar_html(r: Relatorio, csrf: str | None = None) -> str:
    titulo = "Central de Operações de Agentes — Loja Demo (fictícia)"
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(titulo)}</title><style>{_CSS}</style></head><body><main>
<h1>{escape(titulo)}</h1>
<div class="sub">{"painel ao vivo" if csrf else "retrato da demo"} · {escape(r.gerado_em)}
· Balcão + Bancada + Raio-X + Escudo</div>
<div class="aviso">{escape(AVISO)}</div>
{_secao_operacao(r)}{_secao_jornada(r)}{_secao_fila(r, csrf)}{_secao_verificacoes(r)}{_secao_quantico(r)}{_secao_auditoria(r)}
<h2>Limites</h2><p class="nota">Demo local e simulada: sem WhatsApp, PSP ou modelo real; painel com token único (sem usuários,
papéis nem 2FA); SQLite; números de diagnóstico são estimativas com premissas explícitas; benchmark em instâncias pequenas e
fictícias. Detalhes no README.</p>
</main></body></html>
"""
