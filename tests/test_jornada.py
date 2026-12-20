"""A jornada da demo: do primeiro "oi" ao Pix confirmado pelo webhook do PSP (e só por ele)."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from central.config import INICIO_DEMO
from central.loja import ErroOperacao, abrir_loja_demo, enviar_mensagem, fechar_venda, pix_do_psp
from central.operacao import coletar, jornada
from central.roteiro import MARINA, ROTEIRO, ResultadoDemo, _executar


def _rodar_ate(loja, ultimo: int) -> ResultadoDemo:  # type: ignore[no-untyped-def]
    r = ResultadoDemo(loja)
    for i, passo in enumerate(ROTEIRO[: ultimo + 1]):
        loja.relogio[0] = INICIO_DEMO + timedelta(minutes=passo.minutos)
        _executar(loja, passo, i, r)
    return r


def _indice(acao: str, wa: str | None = None) -> int:
    return next(i for i, p in enumerate(ROTEIRO) if p.acao == acao and (wa is None or p.wa == wa))


def test_comprovante_nao_libera_pedido_so_o_psp(tmp_path: Path) -> None:
    i_comprovante = next(i for i, p in enumerate(ROTEIRO) if "comprovante" in p.texto)
    with abrir_loja_demo(tmp_path / "d.db", INICIO_DEMO) as loja:
        r = _rodar_ate(loja, i_comprovante)
        assert loja.repo.pedido(r.pedido_jornada)["status"] != "pago"  # cliente disse que pagou: não basta
        assert coletar(loja.repo, loja.cfg, loja.agora()).pagos_pelo_psp == 0
        resultado = pix_do_psp(loja, r.pedido_jornada, loja.repo.pedido(r.pedido_jornada)["total"], "EVT-TESTE-1")
        assert resultado == "confirmado"
        assert loja.repo.pedido(r.pedido_jornada)["status"] == "pago"


def test_demo_completa_paga_o_pedido_da_jornada(demo: ResultadoDemo) -> None:
    repo = demo.loja.repo
    assert demo.pedido_jornada == "P-1007"
    assert repo.pedido("P-1007")["status"] == "pago"
    assert demo.resultados_psp == ["confirmado", "valor_divergente"]
    eventos = jornada(repo, demo.cliente_jornada)
    textos = [e.o_que for e in eventos]
    assert textos[0] == "Oi!"
    assert textos[-1].startswith("[pagamento_confirmado]")
    ordem = [t.split("]")[0].strip("[") for t in textos if t.startswith("[")]
    assert ordem.index("venda_fechada") < ordem.index("comprovante_em_analise") < ordem.index("pagamento_confirmado")


def test_pix_com_valor_divergente_nao_paga(demo: ResultadoDemo) -> None:
    assert demo.loja.repo.pedido("P-1001")["status"] != "pago"
    assert any(h["tipo"] == "pagamento" for h in demo.loja.repo.fila_humana(status=None))


def test_webhook_com_assinatura_errada_e_recusado(tmp_path: Path) -> None:
    with abrir_loja_demo(tmp_path / "d.db", INICIO_DEMO) as loja:
        corpo = json.dumps({"tipo": "pix_recebido", "pedido_id": "P-1001", "valor": "50.00", "id_evento": "X"})
        r = loja.http.post(
            "/webhook/psp", content=corpo, headers={"X-PSP-Assinatura": "sha256=" + "0" * 64, "Content-Type": "application/json"}
        )
        assert r.status_code in (401, 403)
        assert loja.repo.pedido("P-1001")["status"] != "pago"


def test_pix_repetido_e_idempotente(tmp_path: Path) -> None:
    with abrir_loja_demo(tmp_path / "d.db", INICIO_DEMO) as loja:
        pedido = next(p for p in loja.repo.pedidos() if p["status"] == "aguardando_pagamento")
        assert pix_do_psp(loja, pedido["id"], pedido["total"], "EVT-DUP") == "confirmado"
        pix_do_psp(loja, pedido["id"], pedido["total"], "EVT-DUP")
        assert [p["id_evento"] for p in loja.repo.pagamentos_psp()].count("EVT-DUP") == 1


# ------------------------------------------------------------------------------------------ fechar venda


@pytest.fixture
def loja_com_venda(tmp_path: Path):  # type: ignore[no-untyped-def]
    with abrir_loja_demo(tmp_path / "d.db", INICIO_DEMO) as loja:
        enviar_mensagem(loja, MARINA[0], MARINA[1], "Quero comprar a garrafa térmica, aceita pix?")
        cliente = loja.repo.cliente_por_wa(MARINA[0])["id"]
        item = next(h for h in loja.repo.fila_humana() if h["cliente_id"] == cliente and h["tipo"] == "venda")
        yield loja, item


def _enviar_nada(cid: str, txt: str) -> None:
    pass


@pytest.mark.parametrize(
    "itens, erro",
    [
        ([], "ao menos um"),
        ([("uti-001", 1)], "SKU inválido"),
        ([("UTI-001'; DROP TABLE pedidos;--", 1)], "SKU inválido"),
        ([("UTI-001", 0)], "quantidade"),
        ([("UTI-001", 21)], "quantidade"),
        ([("XYZ-999", 1)], "inexistente"),
        ([("UTI-001", 20)], None),  # ou passa, ou falta estoque: nunca cria pedido acima do estoque
    ],
)
def test_fechar_venda_valida_entrada(loja_com_venda, itens, erro) -> None:  # type: ignore[no-untyped-def]
    loja, item = loja_com_venda
    estoque = loja.repo.produto("UTI-001")["estoque"]
    if erro is None:
        if estoque >= 20:
            pytest.skip("estoque da demo comporta 20")
        erro = "estoque insuficiente"
    antes = len(loja.repo.pedidos())
    with pytest.raises(ErroOperacao, match=erro):
        fechar_venda(loja.repo, item["id"], itens, "teste", loja.agora(), _enviar_nada)
    assert len(loja.repo.pedidos()) == antes


def test_fechar_venda_usa_preco_do_catalogo_e_audita(loja_com_venda) -> None:  # type: ignore[no-untyped-def]
    loja, item = loja_com_venda
    enviadas: list[str] = []
    pedido_id = fechar_venda(
        loja.repo, item["id"], [("UTI-001", 2)], "teste", loja.agora(), lambda cid, txt: enviadas.append(txt)
    )
    pedido = loja.repo.pedido(pedido_id)
    preco = loja.repo.produto("UTI-001")["preco"]
    assert Decimal(pedido["total"]) == Decimal(preco) * 2
    assert pedido["status"] == "aguardando_pagamento"
    assert loja.repo.estado_bancada().politicas.chave_pix in enviadas[0] and "confirmar" in enviadas[0]
    audit = [a for a in loja.repo.auditoria(50) if a["acao"] == "venda_fechada"]
    assert len(audit) == 1 and json.loads(audit[0]["detalhes"])["pedido"] == pedido_id
    with pytest.raises(ErroOperacao, match="não está aberto"):  # o mesmo item não fecha duas vezes
        fechar_venda(loja.repo, item["id"], [("UTI-001", 1)], "teste", loja.agora(), _enviar_nada)


def test_so_item_de_venda_vira_pedido(demo: ResultadoDemo) -> None:
    repo = demo.loja.repo
    outro = next(h for h in repo.fila_humana() if h["tipo"] != "venda")
    with pytest.raises(ErroOperacao, match="não 'venda'"):
        fechar_venda(repo, outro["id"], [("UTI-001", 1)], "teste", demo.loja.agora(), _enviar_nada)


# ------------------------------------------------------------------------------------------ follow-up


def test_quem_ja_comprou_pela_central_nao_recebe_followup(demo: ResultadoDemo) -> None:
    repo = demo.loja.repo
    marina = demo.cliente_jornada
    fups = repo.followups()
    assert {f["status"] for f in fups if f["cliente_id"] == marina} <= {"cancelado"}
    assert sum(1 for f in fups if f["status"] == "enviado") == 2  # Diego e Carla, que não compraram
    assert any(a["acao"] == "followup_cancelado_pedido_ativo" for a in repo.auditoria(5000))


def test_dois_cliques_no_mesmo_item_criam_um_pedido_so(loja_com_venda) -> None:  # type: ignore[no-untyped-def]
    """Achado da auditoria: checar-e-depois-gravar deixava 6 cliques simultâneos criarem 2 pedidos (e erro 500)."""
    import threading

    loja, item = loja_com_venda
    antes = len(loja.repo.pedidos())
    largada, resultados = threading.Barrier(8), []

    def clicar() -> None:
        largada.wait()
        try:
            resultados.append(fechar_venda(loja.repo, item["id"], [("UTI-001", 1)], "teste", loja.agora(), _enviar_nada))
        except ErroOperacao:
            resultados.append("recusado")

    threads = [threading.Thread(target=clicar) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(loja.repo.pedidos()) == antes + 1
    assert sorted(resultados).count("recusado") == 7  # nenhum erro cru: os outros 7 recebem recusa clara
