# De onde vêm os dados

Tudo aqui é **fictício**. Nenhum cliente, telefone, pedido ou pagamento existe.

| Arquivo | Origem | sha256 (início…fim) |
|---|---|---|
| `loja/catalogo.json` | `balcao-atendimento@97c3ad8`, `data/demo/catalogo.json` (cópia exata) | `ee73016…9570387` |
| `loja/clientes_pedidos.json` | `balcao-atendimento@97c3ad8`, `data/demo/clientes_pedidos.json` (cópia exata) | `bb01bd2…7723feda` |
| `bancada-v0.1/casos.jsonl` | `bancada-agentes@35376be`, `data/datasets/v0.1/casos.jsonl` (cópia exata) | `17f581e…c237a727` |
| `bancada-v0.1/gate.toml` | `bancada-agentes@35376be`, `config/gate.toml` (cópia exata) | `be81ded…ba3296d2` |
| `loja/infra/**` | escrito para esta demo: uma implantação **inventada** da Loja Demo para o Escudo inventariar | — |

Os hashes completos estão em `src/central/config.py` e são conferidos em teste
(`tests/test_painel.py::test_proveniencia_dos_dados_copiados`).

**Por que cópias?** Os pacotes do Balcão e da Bancada, instalados por `pip`, não trazem a pasta de dados do
repositório. Em vez de baixar arquivos em tempo de execução, a Central versiona as cópias e prova pelo hash que são as
mesmas. O conserto de verdade é o Balcão aceitar o caminho dos dados como parâmetro (ver `BACKLOG.md`).

O histórico de 6 semanas do Raio-X não é copiado: ele é gerado por `raio_x.demo.gerar`, que vem no pacote instalado,
com a mesma semente do repositório do Raio-X.
