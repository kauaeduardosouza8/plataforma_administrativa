# Incorporação do Módulo Convênios à Plataforma Administrativa

Escopo: arquitetura de dados, serviços financeiros e interface integrada do módulo **Convênios** (`ENTIDADE A` e `ENTIDADE B`).

O módulo integrado utiliza `plataforma_admin/convenios_page.py` (Qt Widgets) e `plataforma_admin/quick_convenios.py` + `Convenios.qml` (Qt Quick), reaproveitando a camada transacional de cadastros e parcelamento em `plataforma_admin/legado/convenios/`. O fechamento mensal grava todas as suas representações em uma única transação atômica e a consulta de saldo é estritamente somente leitura.

## 1. Estrutura da Camada de Negócio

| Fonte | Responsabilidade |
|---|---|
| `database.py` | Esquema SQLite, validações, motor de parcelamento exato em `Decimal`, vencimentos no dia 10, criação e desativação transacional de vendas |
| `services.py` | Cadastro de funcionários por entidade, consulta por competência, auditoria de comprovantes, taxa líquida configurável, fechamento unificado e saldo |
| `convenios_page.py` / `quick_convenios.py` | Duas grades paralelas por entidade, conferência, nova venda com prévia de parcelas, fechamento transacional e extrato do saldo |

## 2. Regras Operacionais Preservadas

- Funcionários pertencem a `ENTIDADE A` ou `ENTIDADE B`, com número de cartão único e preservação de zeros à esquerda.
- A entidade da nova venda deriva do cadastro atual do funcionário; vendas anteriores preservam a entidade histórica caso o funcionário mude de vínculo.
- Valores monetários utilizam exclusivamente `Decimal` (sem `float`), com distribuição exata de centavos residuais na última parcela.
- As grades `ENTIDADE A` e `ENTIDADE B` permanecem lado a lado na mesma competência mensal, acompanhadas do resumo bruto e do líquido esperado conforme a **taxa líquida configurável** (`taxa_liquida` na tabela `configuracoes`, padrão demonstrativo `90%`).
- Últimas parcelas (`numero_parcela == total_parcelas`) recebem destaque semântico na linha inteira em ambas as entidades.
- Excluir uma venda a partir de uma parcela selecionada realiza a desativação lógica de toda a venda em todas as competências, preservando o histórico auditável.

## 3. Garantias Transacionais na Plataforma

1. **Fechamento Atômico (`save_closing_atomic`)**: utiliza `BEGIN IMMEDIATE` para calcular totais, persistir a taxa líquida informada, ratear proporcionalmente os valores entre `ENTIDADE A` e `ENTIDADE B` na tabela `fechamentos` e atualizar o registro consolidado `fechamento_unificado_AAAA-MM` em uma única transação (com rollback integral em caso de falha).
2. **Consulta Pura de Saldo (`read_balance`)**: lê o histórico de competências fechadas sem realizar gravações colaterais na tabela `configuracoes`, evitando bloqueios durante atualizações do HUB.
