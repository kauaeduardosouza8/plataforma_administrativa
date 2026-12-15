# Organização dos módulos e memória de estado — 0.2.0

Data: 16/10/2026. Desenvolvimento realizado com auxílio de inteligência artificial.

## Organização comum

Os sete módulos adotam a organização do PBMS: uma lateral compacta, cabeçalho delimitado e a atividade principal ocupando a área restante. A lateral possui ícones monocromáticos, dicas, indicação da página ativa e expansão opcional para exibir nomes. Cabeçalho geral, abas e cabeçalho do módulo têm delimitações próprias. Os ícones também aparecem nas abas abertas e na identificação nativa da janela.

| Módulo | Atividade principal | Organização auxiliar |
|---|---|---|
| CMED | Busca, resultado e pesquisas recentes | Tabelas, armazenamento e configurações |
| Convênios | Competência e conferência | Funcionários e saldo |
| Devoluções | Coletas, créditos e finalizadas | Fornecedores, motivos, recebimentos, dados e configurações |
| Tarefas | Pendentes, concluídas e lembretes em toda a largura | Calendário, análise, métricas e configurações |
| Faturas | Gerar fatura | Convênios, histórico e configurações |
| Uso interno | Inclusão e produtos da lista ativa | Histórico, produtos, categorias, resumo e configurações |
| PBMS | Aguardando recebimento | Catálogo, importação e configurações |

A adaptação está concentrada em `module_layout.py`, preservando as instâncias e serviços dos módulos. Não há migração ou alteração de regras financeiras. As navegações e os atalhos legados continuam ligados às páginas; a lateral acompanha as mudanças de página.

Em Uso interno, Ctrl+B expande/recolhe a lateral comum e F11 alterna a tela cheia da plataforma, mantendo o módulo dentro da aba. As colunas expansíveis são recalculadas após restaurar o estado para preencher a largura da janela atual. Botões de cópia usam ícones vetoriais e acompanham o tema.

## Resoluções e textos

A janela é limitada à área útil do monitor e recuperada para uma tela disponível quando necessário. A referência mínima é 860 × 540 pixels lógicos, reduzida se a área útil for menor. O HUB possui modos compacto e denso, mantendo os sete módulos sem rolagem em áreas mais baixas. Nas telas dos módulos, cabeçalho e lateral permanecem acessíveis, e o conteúdo pode rolar se for maior que a área disponível.

Linhas de controles selecionadas se reorganizam conforme a largura. Os formulários podem quebrar linhas longas; textos auxiliares têm quebra e estilos comuns. A paleta do Qt acompanha o tema para eliminar fundos claros com textos claros nos componentes incorporados. Os botões pequenos de Tarefas receberam espaçamento compatível com suas dimensões. As colunas de descrição e apresentação do histórico CMED preenchem o espaço disponível.

## Estado persistido

O núcleo grava suas preferências em `configuracoes/plataforma.ini`: geometria, maximização, tema, ordem das abas, aba ativa, páginas internas, filtros de consulta explicitamente permitidos, competência Convênios, data/ferramentas de consulta de Tarefas, subaba do catálogo PBMS, cabeçalhos de tabelas, divisões e rolagem.

O carregamento de sessão não reexecuta diálogos ou ações. Campos de inclusão financeira, consumo, cadastro e documentos em edição não entram no estado persistido. A restauração de consultas usa os serviços existentes e não aplica correções de dados. Preferências incompatíveis com uma página/coluna ausente são ignoradas; o formato de estado é versionado para futuras evoluções.

Os módulos continuam a preservar campos em memória ao alternar ou reabrir a mesma aba durante a sessão. Rascunhos ainda não gravados precisam ser conferidos antes de encerrar.

## Validação

`validar_v01.py` verifica os 21 cenários de integração existentes sobre bancos de ensaio, incluindo transações, backups e integridade. `validar_hub.py` possui cinco cenários de geometria, filtros, teclado, ícones e disposição densa. `validar_organizacao.py` possui nove cenários de organização, acesso às páginas, resoluções, atalhos, persistência após recriar a janela, recuperação de preferências e preservação de dados.

A organização foi exercitada em 860 × 540, 980 × 640, 1.280 × 720, 1.440 × 900 e 1.080 × 1.920 pixels lógicos. O HUB também foi verificado em áreas densas de 900 × 330, 760 × 330 e 680 × 300 pixels lógicos, além dos sete tamanhos de janela existentes. As escalas Qt são ensaiadas em processos separados. As capturas e relatórios locais permanecem fora do Git.

Os bancos de trabalho e os snapshots preservados são comparados por SHA-256 antes e depois do ensaio de organização. As operações de teste usam cópias próprias. Não foi produzido instalador ou executável de distribuição nesta etapa.
