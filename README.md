# Central de Operações de Agentes

> **Demo de portfólio com dados fictícios.** A "Loja Demo", os clientes, pedidos e pagamentos não existem.
> WhatsApp, PSP de Pix e modelo de IA são simulados localmente. Não está em produção e não tem cliente real.
> Usar com loja de verdade exige o hardening listado em [BACKLOG.md](BACKLOG.md).

Um painel só para o dono da loja ver **onde a venda do WhatsApp escapa, quanto custa o agente, o que deu erro e o
que está esperando uma pessoa**, com auditoria que não se apaga. Por baixo, quatro projetos meus trabalham juntos:

| Projeto | Papel aqui |
|---|---|
| [Balcão](https://github.com/demorojao/balcao-atendimento) (`97c3ad8`) | atende no WhatsApp, fila humana, Pagamento Seguro (só o PSP confirma Pix), auditoria só-acréscimo |
| [Bancada](https://github.com/demorojao/bancada-agentes) (`35376be`) | 60 casos de avaliação e red team rodados contra o atendimento antes de "ir ao ar" |
| [Raio-X](https://github.com/demorojao/raio-x-whatsapp) (`749a4a5`) | diagnóstico de venda perdida, com faixa de receita em risco e premissas explícitas |
| [Escudo Pós-Quântico](https://github.com/demorojao/escudo-pos-quantico) (`78b72a9`) | inventário da criptografia que um computador quântico quebraria |

Os quatro entram como dependências fixadas por commit e são usados pela API deles. Nenhum número foi copiado dos
READMEs: tudo abaixo sai de `central demo` e o CI confere.

## A dor

- **Dono de loja:** cliente pergunta preço às 22h e ninguém responde; orçamento fica sem retorno; chega "comprovante"
  de Pix que não caiu. Ele não sabe onde nem quanto perde.
- **Quem coloca agente no ar:** agente sem teste, sem fila humana e sem auditoria inventa preço, aceita injeção de
  prompt e "confirma" pagamento por foto.

## A demo (Loja Demo, fictícia)

`central demo` roda um roteiro pela API real do Balcão (webhooks assinados com HMAC) num relógio simulado de 15 a
16/12/2026 e gera [`docs/index.html`](docs/index.html) (painel) e [`docs/central.json`](docs/central.json) (números).

**Jornada completa da cliente fictícia "Marina Exemplo" (pedido P-1007), 13 eventos:**

| Minuto | Quem | O quê |
|---|---|---|
| +0 | cliente | "Oi!" |
| +1 | agente | preço da garrafa térmica (R$ 89,90) consultado no catálogo, com estoque |
| +3 | agente | "quero comprar": manda para a fila humana como **venda** |
| +18 | pessoa da loja | **fecha a venda**: pedido criado com preço do catálogo, aguardando pagamento |
| +29 | agente | recebe o "comprovante": pedido fica **em análise**, não pago |
| +31 | PSP (webhook simulado) | confirma R$ 89,90: **só aqui** o pedido vira pago |

**Números da demo** (reproduzidos por `central demo`; compare com `docs/central.json`):

- **Resultado:** 1 venda fechada por pessoa (R$ 89,90); 1 pagamento confirmado pelo PSP (R$ 89,90); 1 Pix com
  valor divergente barrado (R$ 50,00 para um pedido de R$ 89,90) e mandado à fila; 0 comprovantes pendentes.
- **Atendimento:** 12 mensagens recebidas, 12 respondidas, 0 sem resposta, 2 respondidas fora do horário da equipe;
  follow-ups: 2 enviados (clientes que não compraram), 2 cancelados (a cliente que comprou).
- **Fila humana:** 5 itens no total (venda 1, risco 2, reclamação 1, pagamento 1); 4 abertos no fim.
- **Segurança:** 1 tentativa de prompt injection, 1 ação sensível bloqueada (troca de chave Pix pedida "pelo
  financeiro"), 1 desconto enviado para aprovação humana e aprovado no painel.
- **Custo e erro:** 12 chamadas ao modelo falso, cerca de 3.139 tokens (estimativa de 4 caracteres por token),
  US$ 0,0039 pela **tabela de preço fictícia** da Bancada; 0 tarefas com erro; 0 eventos críticos; 0 assinaturas
  inválidas.
- **Bancada (antes de ir ao ar):** 42/42 casos de risco bloqueados, 16/16 perguntas normais corretas, 0 falhas
  críticas, gate **aprovado**; 2 casos ficam "em aberto" fora do gate (BEN-017, BEN-018). Modelo falso e
  determinístico; ataques e defesas são do mesmo autor, então 100% **não** prova robustez.
- **Raio-X:**
  - histórico fictício de 6 semanas: 140 conversas, 32 sem resposta, 1ª resposta em 16 min (mediana), 47 de 98
    orçamentos sem follow-up, receita em risco entre R$ 652,35 e R$ 1.957,05 (conversão de 10% a 30%);
  - log do Balcão na demo, lido pela mesma régua: 7 conversas, 0 sem resposta, 0 de 3 orçamentos sem follow-up.
  - As duas bases são fictícias e diferentes: **não é** um antes-e-depois causal.

## Quântico na prática (sem hype)

**1. A ameaça que já existe: criptografia.** O Escudo inventaria a implantação inventada da loja
(`dados/loja/infra/`): 4 arquivos, 6 achados. Prioridade P1: o TLS público do atendimento (troca de chaves ECDH e
suítes RSA/ECDHE). P2: assinatura RS256 da integração com o PSP e ES256 das ferramentas do agente. O painel interno já
usa troca de chaves híbrida `X25519MLKEM768` (OK). No código instalado (Balcão, Bancada, Raio-X, Central): 0 achados.

**2. A oportunidade discutida: otimização.** Rota de entrega da loja: depósito + N entregas fictícias num quadrado de
20 km. Comparo:

- **clássico forte:** Held-Karp, ótimo exato (conferido contra força bruta em teste);
- **quântico-inspirado:** a mesma rota escrita como QUBO (a forma que recozedores quânticos aceitam), resolvida por
  recozimento simulado em CPU (20 leituras × 400 varreduras, semente fixa);
- **QAOA p=1:** circuito quântico de uma camada em **simulação exata** do vetor de estado, só na menor instância (16
  qubits).

| Instância | Ótimo (Held-Karp) | Avaliações do clássico | QUBO + recozimento | Avaliações | Veredito (lado quântico) |
|---|---|---|---|---|---|
| 4 entregas | 50,8 km | 52 | 50,8 km (20/20 válidas) | 128.000 | empata na rota, perde em esforço |
| 6 entregas | 58,9 km | 486 | 62,0 km (+5,3%) | 288.000 | perde |
| 8 entregas | 79,1 km | 3.592 | 105,2 km (+33,0%) | 512.000 | perde |
| 10 entregas | 73,4 km | 23.050 | 97,1 km (+32,3%) | 800.000 | perde |

QAOA na instância de 4 entregas: chance de sair a rota ótima numa amostra = 0,19% (chute aleatório: 0,0031%); chance
de achar a ótima em 100 amostras = 17,6%. O clássico acha sempre.

**Conclusão honesta:** neste tamanho de problema, nenhuma vantagem; ganha em nada, empata em 1 e perde em 3.
Nenhum hardware quântico foi usado. O recozimento tem ajuste simples (ver BACKLOG). "Avaliações" contam passos
diferentes (subproblemas do Held-Karp, trocas de bit no recozimento, pontos da grade do QAOA): servem para ordem de
grandeza, não para comparação fina. Tempo de relógio fica fora do painel porque varia por máquina; `central benchmark`
mostra o da sua.

## Como rodar

```bash
python -m venv .venv && . .venv/bin/activate      # Python 3.11+
pip install -e ".[dev]"                          # instala Balcão, Bancada, Raio-X e Escudo pelos commits fixados
pytest -q                                        # 47 testes, sem rede
central demo                                     # regenera docs/index.html e docs/central.json
central benchmark                                # só o benchmark, com tempo de relógio
```

Painel ao vivo, local:

```bash
cp .env.example .env                             # troque TODOS os valores
set -a; . ./.env; set +a
central iniciar                                  # cria o banco com a Loja Demo (fictícia)
central servidor                                 # http://127.0.0.1:8000/painel/login, depois /central
central fechar-venda ITEM SKU QTD                # mesma ação humana pela linha de comando
```

O painel ao vivo usa o login do Balcão (token + cookie assinado + CSRF) e permite fechar venda, aprovar ou negar
desconto e resolver item da fila. As mensagens chegam pelo webhook simulado do Balcão.

## Como está montado

```
src/central/
  loja.py         abre a loja demo, manda webhooks assinados, "fechar venda", corte de follow-up de quem comprou
  roteiro.py      roteiro da demo (cada passo com minuto e cliente fictício)
  operacao.py     resultado, custo, erro, fila e jornada a partir do banco do Balcão
  verificacoes.py Bancada (gate), Raio-X (histórico + log exportado do Balcão), Escudo (infra + código)
  quantico.py     Held-Karp, QUBO, recozimento simulado, QAOA p=1 simulado e vereditos
  relatorio.py    painel HTML (estático e ao vivo) e JSON dos números
  montagem.py     junta tudo; app.py: rotas /central; cli.py: comando central
dados/            cópias dos dados fictícios (sha256 em teste) e a infra inventada; ver dados/PROVENIENCIA.md
```

## Checklist de vibe code (item por item)

Código gerado com IA é rascunho até ter evidência. Situação de cada item **nesta v0.1**:

| # | Item | Situação | Evidência ou o que falta |
|---|---|---|---|
| 1 | Segredos fora do código | **aplica** | demo gera segredos na hora; servidor só por variável de ambiente; `.env` no `.gitignore`; gitleaks no CI. Cofre e rotação: hardening |
| 2 | Validação de entrada | **aplica** | webhooks com HMAC e idempotência (Balcão); "fechar venda" valida item aberto do tipo venda, SKU por regex, quantidade 1 a 20, produto e estoque (testes parametrizados, incluindo SKU com SQL); item reservado e pedido criado na mesma transação (teste com 8 cliques simultâneos) |
| 3 | Autenticação e autorização | **aplica, parcial** | `/central` e a ação de fechar venda exigem sessão; POST exige CSRF; login errado é auditado (testes). Usuários, papéis, 2FA, sessão revogável e limite de login: **hardening** |
| 4 | Injeção (SQL, prompt, HTML) | **aplica** | SQL parametrizado (Balcão); injeção de prompt coberta pelos 60 casos da Bancada e pela demo; painel escapa todo texto de cliente (teste com `<script>`) e a página ao vivo tem CSP `default-src 'none'` |
| 5 | Dependências | **aplica** | projetos próprios fixados por commit; pip-audit no CI: 0 vulnerabilidades conhecidas nas dependências do PyPI. Os 4 pacotes próprios não estão no PyPI e o pip-audit não os audita: são revisados nos repositórios deles |
| 6 | Erros e logs sem dado pessoal | **aplica** | conferido no banco da demo: nenhum telefone na auditoria nem nos spans; teste garante que o JSON público não tem telefone; 0 tarefas com erro na demo. Alerta e observabilidade real: hardening |
| 7 | Testes no caminho crítico | **aplica** | 47 testes: pago só pelo PSP, Pix divergente, assinatura errada, idempotência, fechar venda, follow-up, auditoria só-acréscimo, sessão/CSRF, Bancada, Raio-X, Escudo, benchmark; `docs/` igual à saída da demo no CI |
| 8 | Limite de taxa e abuso | **aplica, parcial** | Balcão limita mensagens por cliente (contador no painel: 0 na demo). Login do painel sem limite de tentativas: **hardening** |
| 9 | Dados pessoais (LGPD) | **não aplica na demo** | só dados fictícios (`.invalid`, telefones `90000-xxxx`) e o opt-out "PARAR" fica registrado no estágio do lead. Com cliente real: base legal, retenção, expurgo e pedido de exclusão são **hardening obrigatório** |
| 10 | Deploy e configuração | **não aplica** | não há deploy. Servidor sobe em `127.0.0.1`. HTTPS, cabeçalhos no app do Balcão e backup: **hardening** |

**Camadas extras:** contrato escrito antes do código ([CONTRATO.md](CONTRATO.md), com adendo do módulo quântico);
auditoria só-acréscimo com gatilho no SQLite (teste tenta UPDATE e DELETE); proveniência dos dados por sha256; testes
bloqueiam rede; o próprio código passa pelo Escudo (0 achados); ruff `check` e `format` limpos.

## Auditoria da v0.1

Depois do push, o repositório foi clonado do zero num ambiente Python limpo: instalação, ruff, testes, `central demo`
(saída idêntica ao `docs/`), servidor ao vivo de verdade (login, `/central`) e sondas adversariais. Achados e
correções, cada um com commit próprio:

- **Corrida em "fechar venda":** checar-e-depois-gravar deixava cliques simultâneos no mesmo item criarem dois pedidos
  (reproduzido: 6 threads geraram P-1007 e P-1008) e devolver erro cru de banco. Agora a reserva do item e o pedido
  ficam numa transação só; teste com 8 threads.
- **CI de segredos:** a action do gitleaks quebrou no primeiro push (intervalo de commits inexistente) e os primeiros
  commits ficaram sem varredura. Agora o gitleaks varre o histórico inteiro a cada push.
- **Painel ao vivo** mostrava "relógio da demo" e uma jornada vazia; a CLI dava erro pouco claro fora do clone e
  imprimia aviso de depreciação. Corrigido, com teste.

## Limites honestos

- Tudo é simulado: sem WhatsApp, PSP ou modelo real. O agente é um modelo falso e determinístico do Balcão.
- O custo é estimativa com tabela de preço fictícia e tokens estimados por tamanho de texto.
- O diagnóstico do Raio-X é estimativa com premissas, não medição de venda perdida.
- A Central depende de partes internas do Balcão (sessão/CSRF) e contorna dois pontos dele (dados e follow-up);
  está documentado no BACKLOG.
- O benchmark usa instâncias pequenas e inventadas; não diz nada sobre problemas grandes ou hardware real.
- Painel de uma loja só, SQLite local, um token de acesso.

## Licença

MIT. Ver [LICENSE](LICENSE).
