"""Benchmark de otimização: o clássico é exato, o QUBO é fiel e os vereditos não fingem vantagem."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from central import quantico as q


@pytest.mark.parametrize("n", [4, 5, 6, 7])
def test_held_karp_bate_com_forca_bruta(n: int) -> None:
    inst = q.instancia(n)
    otimo, rota, _ = q.held_karp(inst.dist)
    assert otimo == pytest.approx(q.forca_bruta(inst.dist))
    assert q.custo(inst.dist, rota) == pytest.approx(otimo)
    assert sorted(rota) == list(range(n))


def _vetor(rota: list[int], n: int) -> np.ndarray:
    """Rota com depósito em 0 -> vetor binário x[c,t] (c,t = 1..n-1)."""
    m = n - 1
    x = np.zeros(m * m)
    for t, c in enumerate(rota[1:]):
        x[(c - 1) * m + t] = 1
    return x


def test_energia_do_qubo_e_o_custo_da_rota_valida() -> None:
    inst = q.instancia(5)
    qubo, const, _ = q.montar_qubo(inst.dist)
    for perm in itertools.permutations(range(1, 5)):
        rota = [0, *perm]
        x = _vetor(rota, 5)
        assert q.energia(qubo, const, x) == pytest.approx(q.custo(inst.dist, rota))
        assert q.decodificar(x, 5) == rota


def test_atribuicao_invalida_e_penalizada_acima_do_pior_tour() -> None:
    inst = q.instancia(5)
    qubo, const, _ = q.montar_qubo(inst.dist)
    pior = max(q.custo(inst.dist, [0, *p]) for p in itertools.permutations(range(1, 5)))
    rng = np.random.default_rng(1)
    for _ in range(200):
        x = rng.integers(0, 2, 16).astype(float)
        if q.decodificar(x, 5) is None:
            assert q.energia(qubo, const, x) > pior


def test_recozimento_e_deterministico() -> None:
    d = q.instancia(6).dist
    a, b = q.recozimento(d, leituras=4, varreduras=100), q.recozimento(d, leituras=4, varreduras=100)
    assert a == b


def test_qaoa_distribuicao_e_coerente() -> None:
    r = q.qaoa_p1(q.instancia(5).dist, grade=6)
    assert r.qubits == 16
    assert 0 <= r.prob_otimo <= r.prob_valida <= 1
    # TSP simétrico com depósito fixo: a rota ótima e o seu inverso -> 2 em 2^16 estados num chute uniforme
    assert r.prob_otimo_aleatorio == pytest.approx(2 / 2**16, abs=1e-6)
    assert r.prob_achar_otimo_100_amostras == pytest.approx(1 - (1 - r.prob_otimo) ** 100, abs=1e-4)


def test_qaoa_recusa_instancia_grande_demais_para_o_simulador() -> None:
    with pytest.raises(ValueError):
        q.qaoa_p1(q.instancia(6).dist)  # 25 qubits > limite


@pytest.mark.parametrize(
    "otimo, alt, cl, ql, esperado",
    [
        (50.0, None, 10, 10, "perde (nenhuma rota válida)"),
        (50.0, 55.0, 10, 10, "perde (rota 10.0% mais longa)"),
        (50.0, 50.0, 100, 10, "ganha em esforço, empata na rota"),
        (50.0, 50.0, 10, 100, "empata na rota, perde em esforço"),
    ],
)
def test_veredito(otimo, alt, cl, ql, esperado) -> None:  # type: ignore[no-untyped-def]
    assert q.veredito(otimo, alt, cl, ql) == esperado


def test_benchmark_nunca_declara_vitoria_que_nao_mediu(verificacoes) -> None:  # type: ignore[no-untyped-def]
    for linha in verificacoes.benchmark:
        if linha.recozimento_melhor_km is not None:
            assert linha.recozimento_melhor_km >= linha.otimo_km - 1e-9  # nada vence o ótimo exato
        if linha.veredito.startswith("ganha"):
            assert linha.recozimento_avaliacoes < linha.avaliacoes_classico
    vereditos = [linha.veredito for linha in verificacoes.benchmark]
    assert vereditos[0] == "empata na rota, perde em esforço"
    assert all(v.startswith("perde") for v in vereditos[1:])
    assert verificacoes.benchmark[0].qaoa is not None and verificacoes.benchmark[1].qaoa is None
