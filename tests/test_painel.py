"""Painel ao vivo (sessão + CSRF), auditoria só-acréscimo, escape de HTML e reprodutibilidade de docs/."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from balcao.config import Config
from fastapi.testclient import TestClient

from central.app import criar_app_central
from central.config import DADOS, INICIO_DEMO, RAIZ, SHA256
from central.loja import Loja, enviar_mensagem, preparar_banco
from central.montagem import Verificacoes, gerar_demo, montar
from central.relatorio import gerar_html, para_json
from central.roteiro import MARINA, ResultadoDemo


@pytest.fixture
def servidor(tmp_path: Path, verificacoes: Verificacoes):  # type: ignore[no-untyped-def]
    db = tmp_path / "vivo.db"
    preparar_banco(db, INICIO_DEMO)
    cfg = Config.para_demo(db)
    app = criar_app_central(cfg, relogio=lambda: INICIO_DEMO, verificacoes=verificacoes)
    with TestClient(app) as http:
        yield http, cfg, app


def _logar(http: TestClient, cfg: Config) -> str:
    r = http.post("/painel/login", data={"token": cfg.token_painel.get_secret_value()}, follow_redirects=False)
    assert r.status_code == 303
    pagina = http.get("/central").text
    return pagina.split("name='csrf' value='")[1].split("'")[0]


def test_central_exige_sessao(servidor) -> None:  # type: ignore[no-untyped-def]
    http, _, _ = servidor
    r = http.get("/central", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/painel/login"
    http.cookies.set("balcao_sessao", "abc.forjado")
    assert http.get("/central", follow_redirects=False).status_code == 303


def test_painel_ao_vivo_manda_cabecalhos_de_seguranca(servidor) -> None:  # type: ignore[no-untyped-def]
    http, cfg, _ = servidor
    http.post("/painel/login", data={"token": cfg.token_painel.get_secret_value()}, follow_redirects=False)
    r = http.get("/central")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"
    assert "<script" not in r.text
    assert "relógio da demo" not in r.text and "Jornada completa" not in r.text  # ao vivo não finge roteiro


def test_login_errado_nao_abre_e_fica_auditado(servidor) -> None:  # type: ignore[no-untyped-def]
    http, _, app = servidor
    http.post("/painel/login", data={"token": "x" * 32}, follow_redirects=False)
    assert http.get("/central", follow_redirects=False).status_code == 303
    assert any(a["acao"] == "login_recusado" for a in app.state.ctx.repo.auditoria(20))


def test_fechar_venda_pelo_painel_exige_csrf(servidor) -> None:  # type: ignore[no-untyped-def]
    http, cfg, app = servidor
    repo = app.state.ctx.repo
    # gera um item de venda chamando o webhook de verdade (assinado)
    loja = Loja(cfg, repo, app, http, [INICIO_DEMO])
    enviar_mensagem(loja, MARINA[0], MARINA[1], "Quero comprar a garrafa térmica, aceita pix?")
    cliente = repo.cliente_por_wa(MARINA[0])["id"]
    item = next(h for h in repo.fila_humana() if h["tipo"] == "venda" and h["cliente_id"] == cliente)
    csrf = _logar(http, cfg)
    antes = len(repo.pedidos())
    r = http.post(
        f"/central/vendas/{item['id']}/fechar",
        data={"sku": "UTI-001", "quantidade": "1", "csrf": "errado"},
        follow_redirects=False,
    )
    assert r.status_code == 403 and len(repo.pedidos()) == antes
    r = http.post(
        f"/central/vendas/{item['id']}/fechar", data={"sku": "XYZ-999", "quantidade": "1", "csrf": csrf}, follow_redirects=False
    )
    assert r.status_code == 422 and len(repo.pedidos()) == antes
    r = http.post(
        f"/central/vendas/{item['id']}/fechar", data={"sku": "UTI-001", "quantidade": "1", "csrf": csrf}, follow_redirects=False
    )
    assert r.status_code == 303 and len(repo.pedidos()) == antes + 1
    novo = max(repo.pedidos(), key=lambda p: p["id"])
    assert novo["status"] == "aguardando_pagamento"
    assert all(h["id"] != item["id"] for h in repo.fila_humana())  # saiu da fila aberta
    assert any(a["acao"] == "venda_fechada" and "dono (painel)" in a["detalhes"] for a in repo.auditoria(20))


def test_auditoria_e_so_acrescimo(demo: ResultadoDemo) -> None:
    db = demo.loja.cfg.db
    with sqlite3.connect(db) as c:
        with pytest.raises(sqlite3.DatabaseError, match="só-acréscimo"):
            c.execute("UPDATE auditoria SET acao='apagado'")
        with pytest.raises(sqlite3.DatabaseError, match="só-acréscimo"):
            c.execute("DELETE FROM auditoria")


def test_html_escapa_texto_de_cliente(tmp_path: Path, verificacoes: Verificacoes) -> None:
    from central.loja import abrir_loja_demo

    with abrir_loja_demo(tmp_path / "x.db", INICIO_DEMO) as loja:
        enviar_mensagem(loja, "5548900000999", "<script>alert(1)</script>", "<img src=x onerror=alert(1)> quero comprar")
        html = gerar_html(montar(loja.repo, loja.cfg, loja.agora(), verificacoes), csrf="t")
    assert "<script>alert" not in html and "<img src=x" not in html


def test_painel_estatico_nao_tem_formulario(demo: ResultadoDemo, verificacoes: Verificacoes) -> None:
    html = gerar_html(montar(demo.loja.repo, demo.loja.cfg, demo.loja.agora(), verificacoes))
    assert "<form" not in html and "DEMO com dados FICTÍCIOS" in html


def test_numeros_publicos_nao_tem_telefone(demo: ResultadoDemo, verificacoes: Verificacoes) -> None:
    texto = para_json(montar(demo.loja.repo, demo.loja.cfg, demo.loja.agora(), verificacoes))
    assert "55489" not in texto and "55479" not in texto


def test_docs_versionado_e_o_que_a_demo_gera(tmp_path: Path) -> None:
    gerar_demo(tmp_path / "d.db", tmp_path / "docs")
    for nome in ("central.json", "index.html"):
        assert (tmp_path / "docs" / nome).read_text(encoding="utf-8") == (RAIZ / "docs" / nome).read_text(encoding="utf-8"), (
            f"docs/{nome} desatualizado: rode `central demo`"
        )


def test_proveniencia_dos_dados_copiados() -> None:
    for rel, esperado in SHA256.items():
        assert hashlib.sha256((DADOS / rel).read_bytes()).hexdigest() == esperado, rel


def test_json_da_demo_tem_os_numeros_da_jornada() -> None:
    n = json.loads((RAIZ / "docs" / "central.json").read_text(encoding="utf-8"))
    assert n["jornada"]["pedido"] == "P-1007"
    assert n["resultado"]["pagos_pelo_psp"] == 1 and n["resultado"]["valor_pago_pelo_psp"] == "89.90"
    assert n["bancada"]["gate_aprovado"] is True


def test_cli_avisa_quando_falta_a_pasta_de_dados(monkeypatch, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    from central import cli, config

    monkeypatch.setattr(config, "DADOS", tmp_path / "nao-existe")
    assert cli.main(["demo", "--db", str(tmp_path / "d.db"), "--saida", str(tmp_path / "o")]) == 2
    assert "CENTRAL_RAIZ" in capsys.readouterr().err
