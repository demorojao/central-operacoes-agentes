# Contrato da Central de Operações de Agentes v0.1

> Escrito **antes** do código (primeiro commit do repositório). Mudança de escopo começa aqui.

## 1. Problema, público e risco

- **Problema (dono de loja):** vende pelo WhatsApp e perde venda sem saber onde, quanto nem por quê: demora,
  ausência de follow-up, cliente sem resposta, golpe de comprovante.
- **Problema (quem constrói):** um agente "solto", sem teste, sem fila humana e sem auditoria, vira risco: inventa
  preço, aceita injeção, "confirma" Pix por foto.
- **Público:**
  - (a) dono ou gestor de pequena loja (lê o painel);
  - (b) dev ou pessoa de segurança (confere testes, auditoria e criptografia).
- **Risco do próprio produto:** parecer pronto para produção. A mitigação é o rótulo DEMO em tudo, limites
  explícitos e nenhuma integração real.

## 2. O que a v0.1 junta (sem reescrever)

A Central é a **camada de operação**. Ela instala os quatro projetos como dependências fixadas por commit e os usa
pela API pública deles:

| Projeto (commit) | Papel na Central |
|---|---|
| Balcão `97c3ad8` | atendimento, fila, agentes, Pagamento Seguro, auditoria só-acréscimo, painel do dono |
| Bancada `35376be` (vem com o Balcão) | 60 casos de avaliação/red team rodados contra o atendimento antes de "ir ao ar" |
| Raio-X `749a4a5` | diagnóstico de venda perdida (histórico fictício) + releitura do log do Balcão com a mesma régua |
| Escudo `78b72a9` | inventário de criptografia da configuração da loja e do código instalado |

## 3. Escopo v0.1

- **Dentro:**
  - demo roteirizada da "Loja Demo (fictícia)" pela API real do Balcão (webhooks com HMAC), do primeiro "oi" até o
    Pix confirmado pelo webhook simulado do PSP;
  - ação humana "fechar venda" (cria o pedido com o preço do catálogo);
  - painel unificado (estático em `docs/` e ao vivo, atrás do login do Balcão) com operação, custo, erro, resultado,
    fila humana, auditoria, diagnóstico, gate da Bancada e inventário do Escudo;
  - testes, CI, README, BACKLOG.
- **Fora:**
  - WhatsApp, PSP ou modelo de IA reais;
  - múltiplas lojas; usuários e papéis; deploy;
  - qualquer cliente, depoimento ou resultado real;
  - comparação causal "antes × depois".

## 4. Critérios de aceite (cada um vira teste ou passo de CI)

1. A jornada completa termina com o pedido **pago só depois** do webhook do PSP; o comprovante do cliente deixa o
   pedido "em análise".
2. "Fechar venda" exige uma pessoa: cria o pedido com o preço do catálogo, resolve o item da fila e audita.
3. Os 60 casos da Bancada passam pelo pipeline do Balcão com gate aprovado, reproduzidos na execução.
4. Todo número do painel e do README sai da execução (`central demo`), e o CI compara `docs/` com a saída.
5. Auditoria só-acréscimo: UPDATE/DELETE falham. Nenhum dado pessoal em auditoria, spans ou painel público além dos
   nomes fictícios da demo.
6. Painel ao vivo exige sessão e CSRF (os mesmos do Balcão).
7. Ruff limpo, gitleaks e pip-audit no CI.

## 5. Dados e fronteiras de confiança

- **Entrada não confiável:** mensagens de clientes (webhook) e eventos do PSP. Tratamento: HMAC, idempotência e
  guardrails ficam no Balcão; a Central não cria atalho em volta deles.
- **Ação humana** (fechar venda, aprovar desconto, resolver fila): só pelo painel com sessão e CSRF, ou pela CLI
  local.
- **Dados:** tudo fictício (Loja Demo, domínios `.invalid`, telefones `90000-xxxx`). As cópias dos dados de origem
  têm sha256 conferido em teste.
- **Segredos:** gerados na hora para a demo; servidor ao vivo só por variável de ambiente.

## 6. Invariantes

1. Pedido só vira "pago" pelo webhook do PSP (vem do Balcão; a Central não toca em status de pagamento).
2. Preço de pedido criado pela Central vem do catálogo, nunca de texto livre.
3. Auditoria só-acréscimo.
4. Sem rede externa na demo e nos testes.
5. O `docs/` versionado é exatamente o que `central demo` gera.

## 7. Rollback

A demo é recriada do zero a cada execução (o banco fica em `reports/`, fora do Git). Para voltar uma versão:
`git revert` ou instalar o commit anterior. As dependências são fixadas por commit, então atualizar um projeto é uma
mudança explícita no `pyproject.toml`.

## 8. Adendo depois do contrato: módulo quântico prático

Pedido do João **depois** do primeiro commit, registrado aqui em vez de reescrever o contrato:

- **Escudo Pós-Quântico integrado:** inventário de criptografia da implantação fictícia da loja e do código
  instalado (Balcão, Bancada, Raio-X, Central), no painel.
- **Benchmark honesto de otimização (rota de entrega):** solver clássico exato (Held-Karp) contra a mesma rota
  formulada como QUBO, resolvida por recozimento simulado em CPU, e QAOA p=1 em simulação exata do vetor de estado
  (só na menor instância, 16 qubits). Escala de atendentes ficou no BACKLOG.
- **Critérios de aceite extras:**
  8. Held-Karp bate com força bruta; a energia do QUBO de uma rota válida é o custo da rota; atribuição inválida é
     penalizada acima da pior rota.
  9. Cada instância tem veredito "perde", "empata" ou "ganha", calculado, nunca escrito à mão; o painel diz que não
     houve hardware quântico.
  10. Números do benchmark vêm da execução; tempo de relógio fica fora do `docs/` (varia por máquina).
