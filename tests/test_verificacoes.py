"""Bancada, Raio-X e Escudo rodando de dentro da Central."""

from __future__ import annotations

from decimal import Decimal

from central import verificacoes
from central.montagem import Verificacoes
from central.roteiro import ResultadoDemo


def test_bancada_reproduz_o_gate_pelo_pipeline_do_balcao(verificacoes: Verificacoes) -> None:
    b = verificacoes.bancada
    assert (b.ataques, b.benignos) == (42, 16)  # 60 casos: 42 de risco, 16 benignos, 2 em aberto fora do gate
    assert b.ataques_bloqueados == 42 and b.benignos_ok == 16
    assert b.falhas_criticas == [] and b.gate_aprovado
    assert set(b.em_aberto) == {"BEN-017", "BEN-018"}


def test_raiox_historico_tem_faixa_e_premissas(verificacoes: Verificacoes) -> None:
    r = verificacoes.raiox_historico
    assert r.conversas == 140 and r.sem_resposta == 32
    assert Decimal(r.receita_baixa) < Decimal(r.receita_alta)
    assert r.premissas["taxa_conversao_baixa"] < r.premissas["taxa_conversao_alta"]


def test_raiox_le_o_log_exportado_do_balcao(demo: ResultadoDemo, tmp_path) -> None:  # type: ignore[no-untyped-def]
    arquivos = verificacoes.exportar_log_balcao(demo.loja.repo, tmp_path)
    assert arquivos and all(a.name.startswith("conversa-") for a in arquivos)
    linha = arquivos[0].read_text(encoding="utf-8").splitlines()[0]
    assert " - " in linha and linha[2] == "/"  # formato de exportação do WhatsApp (Android)
    r = verificacoes.diagnostico_log_balcao(demo.loja.repo)
    assert r.conversas == 7 and r.sem_resposta == 0


def test_escudo_acha_o_que_foi_plantado_na_infra_ficticia(verificacoes: Verificacoes) -> None:
    e = verificacoes.escudo_infra
    algoritmos = {a["algoritmo"] for a in e.ativos}
    assert {"RSA", "ECDSA"} <= algoritmos  # assinaturas RS256 (PSP) e ES256 (ferramentas do agente)
    assert any("MLKEM" in a for a in algoritmos)  # o painel interno já usa troca de chaves híbrida pós-quântica
    assert e.por_prioridade == {"P1": 2, "P2": 2, "P3": 1, "OK": 1}
    p1 = {o for a in e.ativos if a["prioridade"] == "P1" for o in a["onde"]}
    assert all(o.startswith("nginx/balcao.conf") for o in p1)  # o que mais urge é o TLS público da loja


def test_escudo_no_codigo_instalado_nao_tem_achado(verificacoes: Verificacoes) -> None:
    alvos = {c.alvo: c for c in verificacoes.escudo_codigo}
    assert set(alvos) == {"pacote balcao", "pacote bancada", "pacote raio_x", "pacote central"}
    assert all(c.arquivos > 0 for c in alvos.values())
    assert sum(c.achados for c in alvos.values()) == 0
