# Personalização global da plataforma

Os temas compartilham o catálogo e as paletas entre Qt Quick e Qt Widgets, com os mesmos serviços e bancos independentes.

## Como usar

1. Feche e abra a plataforma para carregar esta atualização do código.
2. No cabeçalho, abra **Personalização** e escolha o tema pelo nome.
3. Para editar cores, modo ou tamanho do texto, use **Personalização → Cores e aparência…**. A escala das fontes vale para todos os temas e módulos, vai de 80% a 125% e usa 100% como padrão.
4. Para recuperar o desenho de referência após personalizar cores, use **Restaurar as cores padrão deste estilo** e **Salvar**.

Depois de carregar a atualização, a troca entre estilos ocorre na mesma sessão, preservando abas, filtros e campos preenchidos. Cancelar o diálogo não aplica as alterações. A escolha é restaurada na próxima abertura.

## Identidades

| Elemento | Aurora | Ateliê |
|---|---|---|
| Modo inicial do estilo | Escuro | Claro |
| Fundo inicial | `#131622` | `#F5F1E9` |
| Destaque inicial | `#A8B4FF` | `#9D543E` |
| Superfícies | Azul acinzentado, bordas suaves | Marfim, oliva, terracota |
| Títulos | Segoe UI | Georgia nos títulos editoriais |
| Navegação lateral | Ícones com dicas individuais | Ícones com dicas individuais |
| HUB | Grade adaptável, normalmente quatro colunas | Duas colunas em áreas amplas; grade compacta em monitores menores |
| Tarefas | Calendário à esquerda, cartões arredondados | Calendário à direita, lista com separadores |
| Conferência de Faturas | À direita em janelas amplas | À esquerda em janelas amplas |

### Coleção da versão 0.5.0

| Tema | Modo inicial | Fundo inicial | Destaque | Composição em janela ampla |
|---|---|---|---|---|
| Distrito Neon | Escuro | `#10121B` | `#C9FC62` | Grade compacta, tipografia de terminal e cabeçalhos de tabela verde-lima |
| Códice Real | Claro | `#F3EAD8` | `#78392E` | Lista em duas colunas com títulos serifados |
| Órbita | Escuro | `#0B1826` | `#A5D6FF` | Pendências à direita |
| Oficina 74 | Claro | `#F1EFEA` | `#A54514` | Pendências à esquerda |
| Riviera 1930 | Escuro | `#122C28` | `#F3D299` | Pendências centralizadas e lista em duas colunas |

Desde a versão 0.6.0, Distrito Neon leva a tipografia de terminal ao painel de seleção e aos filtros ativos. Códice Real usa títulos serifados e moldura no extrato do Convênios. Órbita destaca o painel do Precificador. Oficina 74 numera as etapas de Devoluções. Riviera 1930 apresenta a conferência de Faturas em uma ficha marfim.

### Costa Elétrica

O tema se inspira nas cores de Vice City em GTA VI. O modo escuro começa com fundo ameixa (`#181123`) e o claro usa rosa suave (`#FFF0EB`). O destaque configurável (`#FF77B0`) ocupa o centro do degradê, entre pêssego (`#FFBD80`) e violeta (`#BDA4FF`). O cabeçalho usa essa faixa de cor, os títulos usam Bahnschrift e o HUB em Qt Quick exibe um horizonte original de pôr do sol quando há espaço ao lado dos atalhos.

Os temas permitem modo claro e escuro, com preferências separadas. Em áreas estreitas, os atalhos laterais se reorganizam em uma faixa horizontal e os módulos voltam à grade compacta. O HUB continua sem rolagem global.

As propostas anteriores foram usadas como referência de identidade e organização. A implementação mantém os fluxos e controles operacionais existentes, em vez de introduzir um segundo aplicativo ou motor gráfico. A conferência de Faturas reflete os campos atuais; não é uma renderização do DOCX. O documento continua sendo produzido pelo serviço e modelo existentes.

## Persistência e compatibilidade

As preferências ficam exclusivamente em `configuracoes/plataforma.ini`:

- `interface_style`: identificador do tema ativo no catálogo.
- `appearance_profiles`: cores e modo de cada estilo.
- `font_scale`: escala das fontes aplicada à plataforma inteira.
- `appearance` e `dark`: preferências do estilo ativo, mantendo compatibilidade com as configurações anteriores.

Na abertura, um identificador de estilo inválido retorna ao Aurora. Cores, modos ou perfis malformados são normalizados. Preferências antigas de cor já salvas não são descartadas. Na primeira seleção do outro estilo, seus padrões são carregados; nas próximas trocas, as personalizações desse estilo são recuperadas.

Os estilos não escrevem aparência nos bancos dos módulos. As regras de seleção, parcelas, preços, recebimentos, emissão e importação continuam nos serviços atuais.

O cabeçalho e a janela usam o ícone fixo da Plataforma. O atalho do Windows pode apontar diretamente para `plataforma_admin/assets/app_icon.ico`.

O [guia do modelo Costa Elétrica](modelos/costa_eletrica/GUIA_ICONES_E_TEMA.md) reúne o JSON de cores, uma prévia interativa e a referência histórica dos ícones por tema.

## Arquitetura

- `style_catalog.py`: catálogo de identidades, padrões e normalização do identificador.
- `appearance.py`: paletas com contraste e diálogo com prévia independente.
- `interface_qss.py` e `theme.py`: identidade de controles, tabelas, diálogos, foco, navegação e cartões.
- `shell.py`: menu global, aplicação imediata e persistência por estilo.
- `hub.py`: grades adaptáveis e atalhos de pendências.
- `module_layout.py`: navegação lateral fixa com dicas individuais e adaptação de Faturas.
- `task_appearance.py`: organização do calendário e aplicação visual sem recarregar tarefas.
- `invoice_presentation.py`: conferência dos campos de Faturas. Em janelas estreitas, o painel fica abaixo do formulário, antes das ações de emissão.
- `context_details.py` exibe os detalhes da seleção no Precificador, ao lado da tabela em áreas amplas e abaixo dela em áreas estreitas. Em Devoluções, o botão **Detalhes** e o duplo clique na linha abrem a janela de detalhes.
- `pricing_module.py`: recolore os alertas existentes sem reconstruir tabelas, recalcular preços ou perder editores/seleção.

O caminho de personalização reaproveita os mesmos objetos das telas. Os cartões de Tarefas continuam sem composição de opacidade, e o bloqueio de navegação por scroll no calendário permanece ativo.

## Validação

As suítes de integração executam em cópias sob `ensaios`. As capturas de interface são organizadas por tema em `artifacts/interfaces_implementadas`. As bases de trabalho e preservadas são comparadas por SHA-256.

```powershell
.\.venv\Scripts\python.exe ferramentas\validar_estilos.py
.\.venv\Scripts\python.exe ferramentas\validar_personalizacao.py
.\.venv\Scripts\python.exe ferramentas\validar_hub.py
.\.venv\Scripts\python.exe ferramentas\validar_organizacao.py
.\.venv\Scripts\python.exe ferramentas\validar_rolagem_tarefas.py
.\.venv\Scripts\python.exe ferramentas\validar_cmed_layout.py
.\.venv\Scripts\python.exe ferramentas\validar_v01.py
.\.venv\Scripts\python.exe ferramentas\validar_v01.py --ordem-inversa
.\.venv\Scripts\python.exe ferramentas\validar_precificador.py
```

O teste específico verifica a seleção pelo menu, restauração após reinício, recuperação de configuração inválida, lembrança das cores de cada estilo, preservação de filtros/rascunhos/itens e os oito módulos nos dois modos. As resoluções cobertas vão de 860 × 540 a 1920 × 1080. Os testes de Tarefas conferem títulos visíveis e calendário sem navegação pela roda do mouse.

Resultado em 21/10/2026: **102 testes distintos aprovados** — 4 de paleta/diálogo, 5 de personalização integrada, 5 do HUB, 18 de organização, 5 de rolagem/títulos/calendário, 4 de layout CMED, 21 de operação integrada e 40 do Precificador. A integração também passou na ordem inversa de abertura dos módulos, e o HUB foi validado adicionalmente nas escalas 125% e 150%. A suíte de títulos foi executada no Windows, conferindo os pixels já exibidos. Os 16 bancos de trabalho/preservação mantiveram seus SHA-256 originais.

Foi guardada uma cópia dos arquivos-base anteriores em `backups/interfaces_20261021_142158`, com os hashes iniciais dos bancos em `bancos_antes.json`. Os arquivos novos também devem ser considerados em uma eventual reversão do código. Esta entrega atualiza o código-fonte; não constrói nem publica um executável.
