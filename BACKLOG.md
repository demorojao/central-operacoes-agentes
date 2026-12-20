# Backlog (o que a v0.1 não tem)

Ordem: o que bloqueia uso real primeiro.

## Antes de qualquer loja real (hardening obrigatório)

- **Integrações reais:** WhatsApp Cloud API, PSP de Pix e modelo de IA. Hoje tudo é simulado em processo.
- **Identidade no painel:** hoje é um token único com cookie assinado (herdado do Balcão). Falta: usuários e papéis,
  2FA, sessão revogável no servidor (o "sair" só apaga o cookie; um cookie copiado vale até expirar em 8 h) e
  limite de tentativas de login.
- **Banco:** SQLite local. Falta Postgres, backup, migração versionada e retenção/expurgo de dados (LGPD).
- **Segredos:** só variável de ambiente. Falta cofre e rotação.
- **Deploy:** não existe. Falta HTTPS na frente (o Escudo já aponta o que ajustar no TLS fictício), observabilidade
  real (os spans e custos são de modelo falso, com tabela de preço fictícia) e alerta.
- **Fechar venda com mais de um produto pelo painel:** a função aceita vários itens; o formulário ao vivo manda um.

## Conserto na origem (a Central contorna hoje, documentado)

- **Balcão aceitar caminho de dados:** o pacote instalado não traz `data/demo`; a Central versiona cópias com sha256 e
  troca `balcao.avaliacao.carregar_demo` por uma versão com o caminho certo.
- **Balcão: follow-up depois de comprovante:** depois do comprovante, o Balcão reagendava "ainda tem interesse?" para
  quem já tinha comprado. A Central cancela e audita (`followup_cancelado_pedido_ativo`) só para pedidos que ela
  criou; o conserto certo é no agente de follow-up do Balcão.
- **Balcão: expor sessão/CSRF como API pública:** a Central usa `balcao.app._assinar` e `COOKIE`, que são internos.
- **Balcão: "fechar item e criar pedido" atômico na API:** para evitar pedido duplicado, a Central escreve direto nas
  tabelas `fila_humana` e `pedidos` do Balcão numa transação; se o esquema mudar, isso quebra (o teste pega).
- **Fila do Balcão no servidor ao vivo:** `pos_processar` (corte de follow-up) só roda quando alguém fecha venda pelo
  painel ou pela CLI, não a cada mensagem.

## Benchmark de otimização

- **Escala de atendentes** (quantas pessoas por turno): ficou fora da v0.1; só a rota de entrega foi feita.
- **Ajuste do recozimento:** peso da penalidade, cronograma de temperatura e movimentos que preservam permutação
  (troca de duas colunas) podem melhorar muito o QUBO. A v0.1 usa um ajuste simples e diz isso no painel.
- **Comparar com heurística clássica rápida** (vizinho mais próximo + 2-opt) e com OR-Tools, não só com o exato.
- **Instâncias maiores e reais** (ruas, janelas de entrega) e QAOA com mais camadas ou em hardware: só com
  orçamento e critério de sucesso definidos antes.

## Produto

- Várias lojas; filtros por período; exportar CSV; comparação causal antes × depois (hoje o Raio-X do log do
  Balcão é só "a mesma régua", não um experimento).
