"""Benchmark HONESTO de otimização: rota de entrega da Loja Demo (fictícia).

Pergunta: para o tamanho de problema que uma loja pequena tem (5 a 11 entregas num dia), uma abordagem
quântica ou "inspirada em quântica" ajuda? A resposta vem da medição, não do marketing.

Concorrentes (todos rodam aqui, em CPU comum, sem hardware quântico):
1. Clássico forte: Held-Karp (programação dinâmica). Dá a rota ÓTIMA, comprovadamente, para n pequeno.
2. QUBO + recozimento simulado: a mesma formulação usada em recozedores quânticos (annealers), resolvida por
   recozimento simulado clássico. É "inspirado em quântica" só na formulação; roda em CPU.
3. QAOA (p=1) em simulador de vetor de estado: algoritmo quântico de verdade, SIMULADO exatamente. Só cabe na
   menor instância (16 qubits); 25 qubits já pediriam ~0,5 GB por vetor de estado.

Medidas determinísticas (reproduzidas em teste): custo da rota, distância ao ótimo, taxa de soluções válidas,
número de avaliações. Tempo de relógio é mostrado só na linha de comando (varia de máquina para máquina).

Limites: instâncias fictícias e pequenas; QAOA com p=1 e busca em grade (sem otimizador variacional sofisticado);
nada disso diz respeito a hardware quântico real com ruído.
"""

from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass, field

import numpy as np

TAMANHOS = (5, 7, 9, 11)
SEMENTE = 20261215
MAX_QUBITS_SIMULADOR = 16


@dataclass(frozen=True)
class Instancia:
    nome: str
    pontos: tuple[tuple[float, float], ...]  # km, ponto 0 = loja
    dist: tuple[tuple[float, ...], ...]

    @property
    def n(self) -> int:
        return len(self.pontos)


def instancia(n: int, semente: int = SEMENTE) -> Instancia:
    """n paradas fictícias (a loja + n-1 entregas) num quadrado de 20 km. Distância euclidiana × 1,3
    (desvio típico de ruas; premissa explícita), arredondada a 0,1 km."""
    if not 3 <= n <= 13:
        raise ValueError("n deve estar entre 3 e 13")
    rng = random.Random(semente + n)
    pontos = [(10.0, 10.0)] + [(round(rng.uniform(0, 20), 2), round(rng.uniform(0, 20), 2)) for _ in range(n - 1)]
    dist = tuple(tuple(round(1.3 * math.dist(a, b), 1) for b in pontos) for a in pontos)
    return Instancia(f"{n - 1} entregas", tuple(pontos), dist)


def custo(dist, rota: list[int]) -> float:  # type: ignore[no-untyped-def]
    return round(sum(dist[rota[i]][rota[(i + 1) % len(rota)]] for i in range(len(rota))), 1)


# ------------------------------------------------------------------------------------- 1. clássico exato


def held_karp(dist) -> tuple[float, list[int], int]:  # type: ignore[no-untyped-def]
    """Rota ótima (começa e termina na loja). Retorna (custo, rota, transições avaliadas)."""
    n = len(dist)
    melhor: dict[tuple[int, int], tuple[float, int]] = {}
    for k in range(1, n):
        melhor[(1 << k, k)] = (dist[0][k], 0)
    avaliacoes = 0
    for tamanho in range(2, n):
        for subconj in itertools.combinations(range(1, n), tamanho):
            bits = sum(1 << b for b in subconj)
            for k in subconj:
                anterior = bits & ~(1 << k)
                opcoes = []
                for m in subconj:
                    if m != k:
                        avaliacoes += 1
                        opcoes.append((melhor[(anterior, m)][0] + dist[m][k], m))
                melhor[(bits, k)] = min(opcoes)
    todos = (1 << n) - 2
    final = []
    for k in range(1, n):
        avaliacoes += 1
        final.append((melhor[(todos, k)][0] + dist[k][0], k))
    valor, ultimo = min(final)
    rota, bits = [], todos
    while ultimo != 0:
        rota.append(ultimo)
        bits, ultimo = bits & ~(1 << ultimo), melhor[(bits, ultimo)][1]
    return round(valor, 1), [0, *reversed(rota)], avaliacoes


def forca_bruta(dist) -> float:  # type: ignore[no-untyped-def]
    """Referência para os testes (só n pequeno)."""
    n = len(dist)
    return min(custo(dist, [0, *p]) for p in itertools.permutations(range(1, n)))


# ------------------------------------------------------------------------------------- 2. QUBO


def montar_qubo(dist) -> tuple[np.ndarray, float, float]:  # type: ignore[no-untyped-def]
    """Variável x[c,t] = entrega c na posição t (c, t = 1..n-1; a loja fica fixa na posição 0).
    Energia = x·Q·x + constante. Penalidade A garante que rota inválida custe mais que qualquer válida."""
    n = len(dist)
    m = n - 1
    idx = {(c, t): (c - 1) * m + (t - 1) for c in range(1, n) for t in range(1, n)}
    q = np.zeros((m * m, m * m))
    pen = float(round(2 * max(max(linha) for linha in dist) * n, 1))
    const = 0.0
    grupos = [[idx[(c, t)] for t in range(1, n)] for c in range(1, n)] + [[idx[(c, t)] for c in range(1, n)] for t in range(1, n)]
    for g in grupos:  # A·(1 - Σx)^2 = A·(1 - Σx + 2·Σ_{i<j} x_i x_j)
        const += pen
        for i in g:
            q[i, i] -= pen
        for i, j in itertools.combinations(g, 2):
            q[i, j] += pen
            q[j, i] += pen
    for t in range(1, m):  # entrega na posição t seguida da entrega na posição t+1
        for c in range(1, n):
            for d in range(1, n):
                if c != d:
                    i, j = idx[(c, t)], idx[(d, t + 1)]
                    q[i, j] += dist[c][d] / 2
                    q[j, i] += dist[c][d] / 2
    for c in range(1, n):  # saída da loja e volta à loja
        q[idx[(c, 1)], idx[(c, 1)]] += dist[0][c]
        q[idx[(c, m)], idx[(c, m)]] += dist[c][0]
    return q, const, pen


def energia(q: np.ndarray, const: float, x: np.ndarray) -> float:
    return float(x @ q @ x + const)


def decodificar(x, n: int) -> list[int] | None:  # type: ignore[no-untyped-def]
    m = n - 1
    grade = np.asarray(x).reshape(m, m)
    if not (grade.sum(axis=0) == 1).all() or not (grade.sum(axis=1) == 1).all():
        return None
    return [0] + [int(np.argmax(grade[:, t])) + 1 for t in range(m)]


@dataclass
class ResultadoRecozimento:
    leituras: int
    validas: int
    melhor_custo: float | None
    avaliacoes: int


def recozimento(dist, leituras: int = 20, varreduras: int = 400, semente: int = SEMENTE) -> ResultadoRecozimento:  # type: ignore[no-untyped-def]
    """Recozimento simulado clássico sobre o QUBO (troca de um bit por vez). Determinístico pela semente."""
    q, const, pen = montar_qubo(dist)
    n, nv = len(dist), q.shape[0]
    diag = np.diag(q).copy()
    rng = random.Random(semente)
    t_ini, t_fim = pen, 0.05
    validas, melhor, avaliacoes = 0, None, 0
    for _ in range(leituras):
        x = np.array([rng.randint(0, 1) for _ in range(nv)], dtype=float)
        campo = q @ x
        for v in range(varreduras):
            temp = t_ini * (t_fim / t_ini) ** (v / max(1, varreduras - 1))
            for i in range(nv):
                avaliacoes += 1
                delta = (1 - 2 * x[i]) * (diag[i] + 2 * (campo[i] - diag[i] * x[i]))
                if delta <= 0 or rng.random() < math.exp(-delta / temp):
                    novo = 1 - x[i]
                    campo += q[:, i] * (novo - x[i])
                    x[i] = novo
        rota = decodificar(x, n)
        if rota is not None:
            validas += 1
            c = custo(dist, rota)
            melhor = c if melhor is None or c < melhor else melhor
    return ResultadoRecozimento(leituras, validas, melhor, avaliacoes)


# ------------------------------------------------------------------------------------- 3. QAOA simulado


@dataclass
class ResultadoQAOA:
    qubits: int
    gamma: float
    beta: float
    prob_otimo: float
    prob_valida: float
    prob_otimo_aleatorio: float
    prob_achar_otimo_100_amostras: float
    avaliacoes_do_circuito: int


def qaoa_p1(dist, grade: int = 16) -> ResultadoQAOA:  # type: ignore[no-untyped-def]
    """QAOA com uma camada (p=1), simulação EXATA do vetor de estado; (γ, β) por busca em grade minimizando ⟨E⟩."""
    q, const, _ = montar_qubo(dist)
    nq = q.shape[0]
    if nq > MAX_QUBITS_SIMULADOR:
        raise ValueError(f"{nq} qubits não cabem no simulador desta demo (máximo {MAX_QUBITS_SIMULADOR})")
    estados = ((np.arange(2**nq)[:, None] >> np.arange(nq)[::-1]) & 1).astype(float)
    energias = np.einsum("si,ij,sj->s", estados, q, estados) + const
    escala = float(np.abs(energias).max())
    e_norm = energias / escala
    e_min = energias.min()
    otimos = np.isclose(energias, e_min)
    m = int(round(math.sqrt(nq)))
    validos = (estados.reshape(-1, m, m).sum(axis=1) == 1).all(axis=1) & (estados.reshape(-1, m, m).sum(axis=2) == 1).all(axis=1)
    psi0 = np.full(2**nq, 1 / math.sqrt(2**nq), dtype=complex)
    melhor = None
    for gamma in np.linspace(0, 2 * math.pi, grade, endpoint=False):
        fase = psi0 * np.exp(-1j * gamma * e_norm * math.pi)
        for beta in np.linspace(0, math.pi, grade, endpoint=False):
            psi = fase.copy()
            c, s = math.cos(beta), -1j * math.sin(beta)
            for k in range(nq):
                v = psi.reshape(2 ** (nq - k - 1), 2, 2**k)
                a, b = v[:, 0, :].copy(), v[:, 1, :].copy()
                v[:, 0, :], v[:, 1, :] = c * a + s * b, s * a + c * b
            prob = np.abs(psi) ** 2
            media = float(prob @ energias)
            if melhor is None or media < melhor[0] - 1e-12:
                melhor = (media, float(gamma), float(beta), prob)
    assert melhor is not None
    _, gamma, beta, prob = melhor
    p_otimo = float(prob[otimos].sum())
    return ResultadoQAOA(
        nq,
        round(gamma, 4),
        round(beta, 4),
        round(p_otimo, 6),
        round(float(prob[validos].sum()), 6),
        round(float(otimos.sum()) / 2**nq, 6),
        round(1 - (1 - p_otimo) ** 100, 4),
        grade * grade,
    )


# ------------------------------------------------------------------------------------- benchmark


@dataclass
class LinhaBenchmark:
    instancia: str
    paradas: int
    otimo_km: float
    avaliacoes_classico: int
    recozimento_melhor_km: float | None
    recozimento_validas: str
    recozimento_avaliacoes: int
    distancia_do_otimo_pct: float | None
    veredito: str
    qaoa: ResultadoQAOA | None = None
    notas: list[str] = field(default_factory=list)


def veredito(otimo: float, alternativa: float | None, aval_cl: int, aval_alt: int) -> str:
    """Do ponto de vista da abordagem quântica/inspirada: 'ganha', 'empata' ou 'perde' (custo da rota, depois esforço)."""
    if alternativa is None:
        return "perde (nenhuma rota válida)"
    if alternativa > otimo + 1e-9:
        return f"perde (rota {round((alternativa / otimo - 1) * 100, 1)}% mais longa)"
    if aval_alt < aval_cl:
        return "ganha em esforço, empata na rota"
    return "empata na rota, perde em esforço"


def rodar(tamanhos: tuple[int, ...] = TAMANHOS) -> list[LinhaBenchmark]:
    linhas = []
    for n in tamanhos:
        inst = instancia(n)
        otimo, _, aval_cl = held_karp(inst.dist)
        sa = recozimento(inst.dist)
        gap = None if sa.melhor_custo is None else round((sa.melhor_custo / otimo - 1) * 100, 1)
        linha = LinhaBenchmark(
            inst.nome,
            n,
            otimo,
            aval_cl,
            sa.melhor_custo,
            f"{sa.validas}/{sa.leituras}",
            sa.avaliacoes,
            gap,
            veredito(otimo, sa.melhor_custo, aval_cl, sa.avaliacoes),
        )
        if (n - 1) ** 2 <= MAX_QUBITS_SIMULADOR:
            linha.qaoa = qaoa_p1(inst.dist)
        else:
            linha.notas.append(f"QAOA não simulado: {(n - 1) ** 2} qubits")
        linhas.append(linha)
    return linhas
