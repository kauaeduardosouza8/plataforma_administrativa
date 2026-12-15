# Versão 0.4.0 — Precificador no HUB

Entrega local de 20/10/2026. A plataforma passa a ter oito módulos.

## Comportamento entregue

- Cartão Precificador com ícone vetorial e resumo da quantidade de XMLs locais.
- Programa principal incorporado à mesma janela, com seis destinos laterais:
  Controle diário, Pesquisa por NCM, Orçamento judicial, Regras NCM,
  Perfis fiscais e Parâmetros.
- Tema e destaque controlados pelo HUB; densidade das tabelas mantida nos parâmetros.
- Fechamento/reabertura da aba preserva a instância e os campos. Reinício restaura
  página, data selecionada, filtros, subaba de regras e apresentação das tabelas.
- Botões e atalhos de importação, exportação, visualização e calendário preservados,
  com ações limitadas à aba ativa. F11/Esc controlam a janela da plataforma.
- Linhas de ações reorganizadas nas larguras menores; recuo de 16 pixels igual aos
  outros módulos. Tabelas conservam sua própria rolagem.
- Sugestões de exportação em `documentos/precificador/Saidas`.

## Preservação

O banco do módulo é validado com `integrity_check` e `foreign_key_check`, cobrindo:
registros validados de documentos, itens, pesquisas individuais e eventos.

`dados/precificador/principal.db` e os cinco JSONs de regras/parâmetros são cópias
independentes. Fontes e dados do aplicativo original permanecem intactos. Não há
sincronização automática entre a plataforma e o programa original.

O backup do HUB agora inclui oito bancos e os cinco JSONs do Precificador,
com hashes no manifesto. Documentos e demais preferências continuam fora desse
conjunto. Não há restauração automática completa.

O código e os recursos necessários estão em `plataforma_admin/legado/precificador`.
Os imports são qualificados, sem inserir pastas dos originais no `sys.path`.
XlsxWriter 3.2.9 foi incorporado a partir da distribuição do programa de origem,
com licença e imports locais; nenhuma instalação é exigida durante o uso.

## Validação

Foram aprovados **84 testes distintos**, mais a repetição dos 21 testes integrados
com ordem de abertura invertida (**105 execuções aprovadas**):

| Bateria | Resultado |
|---|---|
| `validar_precificador.py` | 40 aprovados: 5 fluxos integrados e 35 testes herdados de negócio |
| `validar_hub.py` | 5 aprovados, oito cartões nos dois temas |
| `validar_v01.py` | 21 aprovados, oito módulos |
| `validar_v01.py --ordem-inversa` | 21 aprovados, Precificador carregado primeiro |
| `validar_organizacao.py` | 18 aprovados, navegação, sessão, resoluções e preservação |

O teste do Precificador executou importação de NF-e sintética, exclusão de
medicamentos, rejeição de XML duplicado, pesquisa individual com gravação do
histórico, cálculo judicial e exportação Excel real. O Excel foi reaberto com
openpyxl. Também validou backup dos JSONs, conexões protegidas e integridade.

Capturas de Controle diário, Orçamento judicial, Parâmetros e HUB foram inspecionadas
nos temas claro/escuro; a adaptação foi medida a partir de 860 × 540 pixels lógicos.
Logs/capturas estão em `artifacts`, e relatórios em `ensaios`, ambos somente locais.

Os hashes dos arquivos originais e preservados coincidiram com o manifesto inicial;
a família DB/WAL de origem permaneceu igual, e as contagens de trabalho coincidiram
com a captura. Os testes operacionais usaram cópias de ensaio. A integração preserva
os cálculos e avisos fiscais do aplicativo original; não representa revisão fiscal
das regras nem validação automática do teto CMED.
