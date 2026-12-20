"""Servidor ao vivo: o app do Balcão (webhooks, login, painel de aprovação) + as rotas da Central.

Rotas da Central:
    GET  /central                          painel unificado (exige a sessão do Balcão)
    POST /central/vendas/{item_id}/fechar  ação humana "fechar venda" (sessão + CSRF)

Acoplamento documentado: a sessão e o CSRF reutilizam o mesmo esquema do Balcão (cookie HMAC) por meio de
balcao.app._assinar e balcao.app.COOKIE, que são internos. Se o Balcão mudar, este módulo precisa mudar junto.
"""

from __future__ import annotations

import hmac
from collections.abc import Callable
from datetime import datetime

from balcao.app import COOKIE, _assinar, criar_app
from balcao.config import Config, agora_real
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from central.loja import ErroOperacao, fechar_venda, pos_processar
from central.montagem import Verificacoes, montar, rodar_verificacoes
from central.relatorio import gerar_html

# A página não carrega script nem recurso externo: CSP fechada, sem iframe, sem cache e sem vazar URL.
CABECALHOS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def criar_app_central(
    cfg: Config, relogio: Callable[[], datetime] = agora_real, verificacoes: Verificacoes | None = None
) -> FastAPI:
    app = criar_app(cfg, relogio)
    ctx = app.state.ctx
    token = cfg.token_painel.get_secret_value()
    estado: dict[str, Verificacoes] = {}
    if verificacoes is not None:
        estado["v"] = verificacoes

    def _verificacoes() -> Verificacoes:
        if "v" not in estado:  # roda na primeira visita (Bancada + Raio-X + Escudo + benchmark: alguns segundos)
            estado["v"] = rodar_verificacoes()
        return estado["v"]

    def _sessao(request: Request) -> str:
        nonce, _, assinatura = request.cookies.get(COOKIE, "").partition(".")
        if not nonce or not hmac.compare_digest(_assinar(token, nonce), assinatura):
            raise HTTPException(status_code=303, headers={"Location": "/painel/login"})
        return nonce

    def _csrf(nonce: str) -> str:
        return _assinar(token, f"csrf:{nonce}")

    @app.get("/central", response_class=HTMLResponse)
    def painel_central(request: Request) -> HTMLResponse:
        nonce = _sessao(request)
        relatorio = montar(ctx.repo, cfg, relogio(), _verificacoes())
        return HTMLResponse(gerar_html(relatorio, csrf=_csrf(nonce)), headers=CABECALHOS)

    @app.post("/central/vendas/{item_id}/fechar")
    def fechar(
        request: Request, item_id: int, sku: str = Form(max_length=7), quantidade: int = Form(ge=1, le=20), csrf: str = Form("")
    ) -> RedirectResponse:
        nonce = _sessao(request)
        if not hmac.compare_digest(_csrf(nonce), csrf):
            raise HTTPException(status_code=403, detail="CSRF inválido")
        agora = relogio()
        try:
            fechar_venda(
                ctx.repo,
                item_id,
                [(sku.strip().upper(), quantidade)],
                "dono (painel)",
                agora,
                lambda cid, txt: ctx.enviador.enviar(cid, txt, "humano", agora, None),
            )
        except ErroOperacao as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        pos_processar(ctx.repo, agora)
        return RedirectResponse("/central", status_code=303)

    return app
