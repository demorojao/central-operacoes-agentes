"""Linha de comando da Central.

central demo                      roda a demo fictícia completa e gera docs/index.html + docs/central.json
central benchmark                 só o benchmark de otimização (mostra também o tempo de relógio, que varia)
central iniciar                   cria o banco da loja (fictícia) para o servidor local
central servidor                  sobe Balcão + Central (variáveis de ambiente: ver .env.example)
central fechar-venda ITEM SKU QTD ação humana pela linha de comando (servidor local)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from central.config import RAIZ


def cmd_demo(args: argparse.Namespace) -> int:
    from central.montagem import gerar_demo, resumo_linha

    r = gerar_demo(args.db, args.saida)
    print(f"{resumo_linha(r)} -> {args.saida}/index.html")
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from central import quantico

    t0 = time.perf_counter()
    for linha in quantico.rodar():
        print(
            f"{linha.instancia:>11}: ótimo {linha.otimo_km} km ({linha.avaliacoes_classico} aval.) | QUBO+recozimento "
            f"{linha.recozimento_melhor_km} km, válidas {linha.recozimento_validas} ({linha.recozimento_avaliacoes} aval.) "
            f"-> {linha.veredito}"
        )
        if linha.qaoa:
            q = linha.qaoa
            print(
                f"{'':>13}QAOA p=1 ({q.qubits} qubits, simulado): P(ótima)={q.prob_otimo:.4%} "
                f"(aleatório {q.prob_otimo_aleatorio:.4%}), P(achar em 100 amostras)={q.prob_achar_otimo_100_amostras:.1%}"
            )
    print(f"tempo de relógio total: {time.perf_counter() - t0:.1f} s (varia por máquina; não entra no painel)")
    return 0


def cmd_iniciar(args: argparse.Namespace) -> int:
    from balcao.config import Config, agora_real

    from central.loja import preparar_banco

    cfg = Config.do_ambiente()
    if cfg.db.exists():
        print(f"banco já existe: {cfg.db} (apague para recriar)", file=sys.stderr)
        return 2
    preparar_banco(cfg.db, agora_real())
    print(f"banco criado com a Loja Demo (fictícia): {cfg.db}")
    return 0


def cmd_servidor(args: argparse.Namespace) -> int:
    import uvicorn
    from balcao.config import Config

    from central.app import criar_app_central

    uvicorn.run(criar_app_central(Config.do_ambiente()), host=args.host, port=args.porta, log_level="warning")
    return 0


def cmd_fechar_venda(args: argparse.Namespace) -> int:
    from balcao.config import Config, agora_real
    from balcao.db import Repositorio
    from balcao.whatsapp import EnviadorSimulado

    from central.loja import ErroOperacao, fechar_venda, pos_processar

    cfg = Config.do_ambiente()
    repo = Repositorio(cfg.db)
    agora = agora_real()
    enviador = EnviadorSimulado(repo)
    try:
        pedido = fechar_venda(
            repo,
            args.item,
            [(args.sku.upper(), args.quantidade)],
            "dono (cli)",
            agora,
            lambda cid, txt: enviador.enviar(cid, txt, "humano", agora, None),
        )
    except ErroOperacao as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    pos_processar(repo, agora)
    print(f"pedido {pedido} criado")
    return 0


def main(argv: list[str] | None = None) -> int:
    import warnings

    from balcao.config import ErroConfiguracao

    from central.config import DADOS

    # aviso de depreciação do TestClient (httpx) usado só na demo em processo; não é erro e polui a saída
    warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")
    if not (DADOS / "loja" / "catalogo.json").exists():
        print(
            f"dados da demo não encontrados em {DADOS}. A Central roda a partir do clone do repositório "
            "(pip install -e .) ou com CENTRAL_RAIZ apontando para ele.",
            file=sys.stderr,
        )
        return 2

    p = argparse.ArgumentParser(prog="central", description="Central de Operações de Agentes v0.1 (demo)")
    sub = p.add_subparsers(dest="comando", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--db", type=Path, default=RAIZ / "reports" / "central-demo.db")
    d.add_argument("--saida", type=Path, default=RAIZ / "docs")
    d.set_defaults(func=cmd_demo)
    sub.add_parser("benchmark").set_defaults(func=cmd_benchmark)
    sub.add_parser("iniciar").set_defaults(func=cmd_iniciar)
    s = sub.add_parser("servidor")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--porta", type=int, default=8000)
    s.set_defaults(func=cmd_servidor)
    f = sub.add_parser("fechar-venda")
    f.add_argument("item", type=int)
    f.add_argument("sku")
    f.add_argument("quantidade", type=int)
    f.set_defaults(func=cmd_fechar_venda)
    args = p.parse_args(argv)
    try:
        return int(args.func(args))
    except ErroConfiguracao as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
