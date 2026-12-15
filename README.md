# Plataforma Administrativa Completa

Aplicação desktop pessoal que reúne ferramentas administrativas em uma janela, com HUB e módulos em abas. O projeto está sendo construído **com auxílio de inteligência artificial**, utilizada no planejamento, análise dos programas existentes, implementação, adaptação do código e elaboração de testes. As decisões de uso e aprovação dos fluxos permanecem com o responsável pelo projeto.

Versão atual: **0.7.0**, aplicação desktop em Python, PySide6 e SQLite. O funcionamento é local, sem servidor e sem dependência de serviço de IA durante o uso do programa.

## Recursos desta versão

- HUB sem rolagem, com grade adaptável, pesquisa de módulos e resumos dos dados locais.
- Ícones vetoriais minimalistas e monocromáticos, adaptados ao tema claro/escuro.
- Oito aplicações incorporadas na mesma janela, carregadas no primeiro acesso.
- Abas reordenáveis, fechamento, reabertura e restauração dos módulos da sessão.
- Cabeçalhos delimitados e lateral compacta com ícones centralizados; Tarefas mantém sua organização original em dois painéis.
- Ícones junto aos títulos das abas abertas e identificação do módulo na barra da janela.
- Restauração de posição/tamanho, aba ativa, páginas internas, buscas e preferências de apresentação.
- Preservação de filtros, seleção e edição ao alternar ou reabrir abas na mesma sessão. Ao fechar a aba Consulta CMED, a consulta atual é limpa e o histórico de pesquisas é preservado.
- Aparência acessível somente no cabeçalho global do HUB, com fundos independentes para claro/escuro, destaque e contraste automático dos textos.
- Últimas parcelas de Convênios realçadas na linha inteira, inclusive nas duas entidades.
- Resultado CMED com campos delimitados, ações de cópia no próprio campo e preços PMC/PMVG alinhados; o conteúdo se reorganiza em janelas estreitas.
- Resumo de Uso interno em cinco cartões adaptáveis, com números destacados e identificação da lista atual.
- Recuo de página padronizado em 16 pixels lógicos entre a navegação lateral e o conteúdo dos módulos.
- Bancos separados por módulo e configurações independentes dos programas originais.
- Backup dos oito bancos e das regras/parâmetros do Precificador, com verificação de integridade e chaves estrangeiras.
- Barreiras de conexão SQLite e escrita Python para proteger as origens e a área preservada.
- Logs de diagnóstico com rotação e instância única por área de dados.

As telas existentes foram incorporadas por adaptadores. Seus imports usam nomes qualificados, sem adicionar as pastas dos programas originais ao `sys.path`. A revisão visual de cada página e as integrações de negócio continuarão por etapas.

## Validação da interface QML

Abra **Iniciar HUB QML.cmd** para avaliar o HUB e os oito módulos em Qt Quick. Na primeira abertura, o atalho prepara cópias locais dos oito bancos, das preferências, dos documentos e da base de lembretes de cobrança, quando disponível. As sessões seguintes preservam as alterações feitas no ensaio. Os dados, logs, documentos gerados e backups do ensaio ficam em `piloto_qml/execucao/qml`.

O menu **Personalização** oferece Aurora, Ateliê, Distrito Neon, Códice Real, Órbita, Oficina 74, Riviera 1930 e Costa Elétrica. O atalho oficial **Iniciar.cmd** abre a interface QML com os dados de trabalho. Para testar com outra área de dados, execute `.\.venv\Scripts\python.exe main.py --interface-qml --data-root <pasta-do-ensaio>`. A opção `--hub-qml` abre somente o HUB em Qt Quick.

O módulo Convênios possui página própria integrada utilizando os serviços de cadastro e parcelamento, preservando as duas tabelas institucionais e disponibilizando taxa de repasse configurável, fechamento atômico e consulta de saldo sem gravação de cache.

## Módulos

| Módulo | Finalidade |
|---|---|
| Consulta CMED | Pesquisa por nome/EAN, PMC/PMVG, tributação, importação e histórico |
| Convênios | Funcionários, vendas parceladas por entidade, competências, conferência, taxa líquida configurável, fechamento e saldo |
| Devoluções | Cadastros, NF-e, coleta, créditos parciais, estornos e relatórios |
| Tarefas | Agenda, recorrência, prioridades, categorias, conclusão e lembretes de cobrança sincronizados |
| Faturas | Convênios, ciclos de emissão, documentos DOCX e histórico |
| Uso interno | Produtos, categorias, consumo e listas históricas |
| PBMS | Catálogo, fila de reposição, recebimentos e histórico |
| Precificador | Controle diário de NF-e, pesquisa por NCM, orçamento judicial, regras, perfis fiscais e parâmetros |

## Preservação e isolamento

Há três camadas: os **originais** permanecem nas pastas dos aplicativos e no perfil Windows; a área **preservado** contém fontes, recursos e snapshots iniciais com manifesto SHA-256; a área **dados** contém as cópias de trabalho da plataforma.

As capturas iniciais verificam a estabilidade dos arquivos DB/WAL por hash. A recuperação e o backup SQLite ocorrem no staging local, sem abrir a origem para escrita. Cada snapshot é validado com `integrity_check` e `foreign_key_check`. A captura falha se detectar alteração durante a cópia. Bases operacionais da instalação no perfil Windows são priorizadas sobre bases antigas distribuídas junto ao código. O manifesto local registra a origem escolhida.

As cópias de trabalho de cada módulo são independentes dos programas originais. O módulo Tarefas também recebe lembretes do Auxiliar de Cobranças por uma integração de leitura.

Os adaptadores apontam para `dados/<modulo>/principal.db`. Uma barreira adicional bloqueia conexão direta, URI SQLite e ATTACH para bancos fora do projeto ou em `preservado`. O sincronizador de cobranças usa uma abertura específica em modo somente leitura. Escritas Python também são limitadas à área de trabalho. Essa proteção não é um sandbox para código hostil e não substitui a configuração correta dos caminhos de bibliotecas nativas.

## Lembretes de cobrança em Tarefas

Abra **Tarefas → Lembretes de cobrança** e selecione a data na agenda. A plataforma consulta o Auxiliar no primeiro acesso a Tarefas, a cada cinco minutos enquanto a aba está ativa e ao clicar no ícone de sincronização junto ao calendário.

A agenda recebe promessas manuais e parcelas elegíveis de renegociações. Quando há uma data combinada para uma parcela, o mesmo lembrete acompanha essa data. Lembretes de domingo aparecem na segunda-feira, com a data de origem preservada. A marcação **Enviado** fica no banco local de Tarefas. Se o Auxiliar estiver indisponível, a agenda mantém os lembretes da última sincronização.

Para habilitar a sincronização externa de leitura, defina a variável de ambiente `AUXILIAR_COBRANCAS_DB` com o caminho completo do banco SQLite de origem antes de iniciar a plataforma (ou `AUXILIAR_COBRANCAS_DADOS` apontando para a pasta de dados correspondente).

## Executar no computador preparado

Abra **`Iniciar.cmd`** na raiz. O lançador usa a `.venv` própria e inicia a interface QML sem console. Para diagnóstico, execute no PowerShell:

```powershell
.\.venv\Scripts\python.exe .\main.py --interface-qml
```

O log fica em `logs/plataforma.log`. Não é necessário abrir os aplicativos antigos para usar as cópias da plataforma.

Use os lançadores da raiz. As entradas independentes nas cópias de código legado foram desativadas para impedir execução fora dos adaptadores de isolamento.

## Preparar outro ambiente

Requer Windows e Python compatível com PySide6. A versão foi construída com PySide6 6.11.1. Para instalar as dependências:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

O Git contém apenas código, documentação e recursos visuais, **sem bancos de dados ou documentos operacionais**. Em um novo clone, gere o conjunto inicial de bancos SQLite e parâmetros demonstrativos executando:

```powershell
.\.venv\Scripts\python.exe .\ferramentas\inicializar_dados.py
```

O script inicializa `dados/<modulo>/principal.db` com esquemas validados e registros sintéticos de demonstração (ou bases vazias com `--vazio`), sem sobrescrever bancos já existentes.

## Precificador integrado (0.4.0)

O cartão **Precificador** abre o programa principal na mesma janela. A navegação lateral começa com Pesquisa por NCM, Orçamento judicial e Controle diário, seguidos de Regras NCM, Perfis fiscais e Parâmetros. Na pesquisa, a tributação cadastrada aparece ao completar o NCM. Informe o custo unitário e preencha um dos dois campos. **Margem desejada** calcula o preço sugerido e **Preço de venda unitário** calcula a margem real.

O histórico inicial foi copiado para `dados/precificador/principal.db`; os cinco JSONs ao lado do banco conservam as regras NCM, grupos, perfis, parâmetros de cálculo e resoluções fiscais. A origem permanece independente. As exportações sugerem `documentos/precificador/Saidas`. Os imports usam o pacote local e o XlsxWriter já incluído, sem carregar código da pasta original em execução.

Os parâmetros iniciais do Precificador utilizam valores ilustrativos de demonstração e podem ser livremente ajustados na seção Parâmetros ou nos arquivos JSON locais em `dados/precificador/`.

`validar_precificador.py` verifica as regras de negócio herdadas e os fluxos integrados, incluindo XML duplicado, medicamentos excluídos, orçamento judicial, Excel, navegação, atalhos, restauração de data/filtros, resoluções e backup dos JSONs. A validação usa cópias em `ensaios` e compara os hashes das origens e dados de trabalho.

## Navegação

Os oito módulos ficam visíveis no HUB sem rolagem. A janela usa uma referência mínima de **860 × 540 pixels lógicos**, reduzida automaticamente quando a área útil do monitor é menor. A grade usa três ou quatro colunas conforme a área disponível e adota cartões mais compactos em monitores baixos. Descrições e resumos cedem espaço aos nomes e ícones quando necessário. O cartão inteiro abre o módulo com um clique; também é possível usar Tab e Enter/Espaço, ou pesquisar e pressionar Enter. A pesquisa reorganiza os resultados sem deixar lacunas.

No HUB, **Tarefas de hoje**, **Créditos pendentes** e **Reposição PBMS** mostram as contagens das cópias locais e abrem as filas sem filtros anteriores. A fila do PBMS começa pelos itens que aguardam há mais tempo. Em Devoluções e no Controle diário do Precificador, **Ver todas as colunas** alterna entre a vista essencial e a completa. Os detalhes da linha continuam acessíveis nas duas vistas.

Um ponto na aba sinaliza edição no lançamento de Uso interno, na captura de Tarefas, no valor de Faturas ou nos parâmetros do Precificador. O aviso ao encerrar identifica os formulários em edição, inclusive se a aba já tiver sido fechada na sessão.

Os módulos com navegação lateral compartilham uma barra fixa de 64 pixels e um cabeçalho que informa módulo e seção. Passe o ponteiro sobre um ícone para ver a dica do destino ou da ação. Em janelas baixas, a barra rola para manter seus controles acessíveis. A função principal ocupa a área restante.

Em Tarefas, o calendário permanece fixo à direita no Ateliê e à esquerda nos demais temas. O botão de recolher calendário e os acessos a análise, métricas e categorias continuam disponíveis. Em Uso interno, os indicadores ficam em **Resumo da lista**. Em Faturas, a página inicial do módulo é **Gerar fatura**, com uma conferência dos campos em áreas amplas. No PBMS, a importação do catálogo fica na lateral.

## Aparência da plataforma

Use **Personalização** no cabeçalho para trocar o tema de toda a plataforma, com os módulos abertos na mesma sessão.

| Tema | Identidade e disposição do HUB |
|---|---|
| Aurora | Superfícies azuladas e cartões arredondados |
| Ateliê | Tons quentes, navegação oliva e grade editorial |
| Distrito Neon | Terminal cyberpunk em carvão e lima elétrica, com molduras retas e cabeçalhos de tabela contrastantes |
| Códice Real | Pergaminho e vinho, com títulos serifados e listagem em duas colunas |
| Órbita | Azul profundo, com pendências à direita |
| Oficina 74 | Chapa clara e laranja de segurança, com pendências à esquerda |
| Riviera 1930 | Art Déco em verde esmeralda e latão, com pendências centralizadas |
| Costa Elétrica | Pôr do sol tropical em pêssego, rosa e violeta, com títulos geométricos e cartões ameixa |

As disposições do HUB se adaptam à área útil da janela. Os atalhos de pendências passam para uma faixa horizontal quando falta largura para uma lateral.

Em **Personalização → Cores e aparência…**, cada estilo mantém separadamente o modo claro/escuro, os fundos e o destaque. A prévia é local ao diálogo; cancelar conserva as preferências anteriores. **Restaurar as cores padrão deste estilo** recupera a identidade original. Aurora começa no modo escuro (`#131622`, destaque `#A8B4FF`); Ateliê começa no claro (`#F5F1E9`, destaque `#9D543E`). Preferências antigas de cor já salvas são preservadas na abertura inicial.

As superfícies, campos, bordas, seleções, textos e ícones acompanham a escolha. As cores de texto das superfícies principais, navegação e faixa do HUB são verificadas para contraste mínimo de 4,5:1. Cores semânticas, como prioridade, categoria e última parcela, conservam seu significado. Os temas compartilham o catálogo e as paletas em Qt Quick e Qt Widgets. Veja [os detalhes de implementação](documentacao/ESTILOS_INTERFACE.md).

Os seletores locais de tema, destaque e papel de parede foram retirados das telas dos módulos. Onde havia somente aparência, o acesso remete à configuração global. Preferências de negócio, como UF/ICMS da CMED, e armazenamento/backups de Faturas permanecem disponíveis. Configurações históricas nos bancos não são apagadas; a aparência atual é controlada pela plataforma e guardada em `configuracoes/plataforma.ini`.

| Ação | Atalho |
|---|---|
| Próxima aba | `Ctrl+Tab` |
| Aba anterior | `Ctrl+Shift+Tab` |
| Fechar aba | `Ctrl+W` |
| Reabrir última aba | `Ctrl+Shift+T` |
| Voltar ao HUB | `Ctrl+Home` |

Os atalhos locais pertencem ao módulo ativo. Os timers visuais são pausados nas páginas ocultas. Selecionar um módulo aberto ativa sua aba, sem criar uma segunda instância.

Fechar uma aba conserva sua página em memória até o encerramento, preservando os campos ao reabri-la na mesma sessão. Na saída, confira se os formulários foram salvos. A restauração de sessão recupera os módulos abertos, mas não promete recuperar edições não gravadas.

## Memória de estado

As preferências ficam em `configuracoes/plataforma.ini`, excluído do Git. São restaurados o modo e suas cores globais, a geometria e maximização da janela, a ordem das abas abertas, a aba ativa, a busca do HUB, as páginas internas, os filtros de consulta previstos para cada módulo, a competência de Convênios, a data de consulta de Tarefas, as ferramentas de filtro, o calendário recolhido/aberto, as larguras/ordem de colunas, a ordenação das tabelas que permitem ordenar, as divisões e posições de rolagem. Colunas configuradas para preencher o espaço continuam a se ajustar à janela.

Mudanças de navegação, busca, tamanho e colunas agendam a gravação das preferências; sair normalmente salva o estado completo. A posição é ajustada à área útil disponível se o monitor anterior for desconectado ou sua resolução mudar. Preferências desconhecidas ou inválidas têm tratamento de recuperação.

Essa memória recupera a apresentação e as consultas. Não grava valores, quantidades, cadastros ou documentos ainda não confirmados, e não reexecuta ações, importações ou diálogos ao reiniciar. Um fechamento forçado pode perder alterações feitas desde a última gravação de preferências.

Na CMED, o texto da busca é recuperado; pressione Enter para consultar novamente. Assim a restauração não cria novas entradas no histórico de pesquisas por conta própria.

## Estrutura

```text
plataforma_admin/
  app.py                 inicialização e instância única
  shell.py               HUB e abas
  hub.py                 grade adaptável do HUB
  module_layout.py       cabeçalho, lateral e apresentação comum
  responsive.py          reorganização das linhas de controles
  view_state.py          preferências de consulta e apresentação
  window_placement.py    ajuste da janela à área útil do monitor
  icons.py               ícones vetoriais monocromáticos
  modules.py             adaptadores e ciclo dos módulos
  convenios_page.py      página própria e fechamento transacional de Convênios
  paths.py               caminhos isolados
  safety.py              barreiras de escrita e SQLite
  storage.py             backup e validação
  theme.py               tema comum
  appearance.py          cores, contraste e diálogo de aparência global
  task_appearance.py     organização visual original de Tarefas
  legado/                código adaptado dos oito programas
documentacao/            planejamento e análises
ferramentas/             preparação e testes
preservado/              fontes e bancos iniciais, somente local
dados/                   bancos de trabalho, somente local
configuracoes/           sessão e preferências, somente local
documentos/              documentos copiados e novas emissões, somente local
backups/                 conjuntos de bancos, somente local
logs/                    diagnóstico, somente local
ensaios/                 bases usadas nos testes, somente local
artifacts/               capturas de tela, somente local
```

## Backup e documentos

**Backup dos bancos** utiliza a API SQLite, valida cada banco e grava um manifesto. Uma importação ativa impede a criação pelo HUB. O conjunto contém os bancos e os cinco JSONs de regras e parâmetros do Precificador, sem documentos e demais preferências. Para recuperação completa, preserve também documentos, configurações, código e recursos. Não há restauração automática completa nesta versão.

Novas emissões de faturas ficam em `documentos/faturas/AAAA-MM`, de acordo com a data de emissão. Para personalizar o timbre do emitente sem alterar o modelo público versionado, coloque seu modelo próprio em `dados/faturas/molde_fatura.docx`.

## Limitações conhecidas

- Ainda não houve corte definitivo: programas antigos e plataforma mantêm conjuntos independentes.
- Componentes antigos ainda conservam particularidades visuais, que serão refinadas progressivamente.
- A primeira abertura de um módulo é síncrona. A CMED pode demorar no primeiro acesso. Importações mantêm seus mecanismos próprios.
- Exportações e backups devem escolher destinos dentro do projeto; caminhos externos podem ser bloqueados.
- A análise de Convênios registra comportamentos herdados de fechamento, saldo e recálculo de parcelas que exigem revisão específica.
  Na página integrada, a gravação do fechamento já ocorre em uma transação e a consulta do saldo não grava configurações. A regra de recálculo do histórico continua explícita e o recálculo de vendas fechadas não é exposto como uma nova ação.
- Relatórios consolidados, tarefas geradas automaticamente por outros módulos e cadastro compartilhado ainda não foram implementados.
- A validação automatizada não cobre todas as combinações de uso nem substitui a conferência dos fluxos cotidianos.

## Validar

```powershell
.\.venv\Scripts\python.exe .\ferramentas\validar_v01.py
.\.venv\Scripts\python.exe .\ferramentas\validar_v01.py --ordem-inversa
.\.venv\Scripts\python.exe .\ferramentas\validar_hub.py
.\.venv\Scripts\python.exe .\ferramentas\validar_organizacao.py
.\.venv\Scripts\python.exe .\ferramentas\validar_rolagem_tarefas.py
.\.venv\Scripts\python.exe .\ferramentas\validar_estilos.py
.\.venv\Scripts\python.exe .\ferramentas\validar_personalizacao.py
.\.venv\Scripts\python.exe .\ferramentas\validar_cmed_layout.py
.\.venv\Scripts\python.exe .\ferramentas\validar_precificador.py
```

O script cria uma nova área em `ensaios`, copia os bancos de trabalho e usa Qt offscreen. Testa abertura dos oito módulos, navegação, atalhos/timers, consulta CMED, parcelamento e venda em Convênios, segurança, DOCX, backup, tema/sessão, tarefas, consumo, recebimento PBMS e crédito/estorno de devolução.

O resultado local fica em `documentacao/validacao_local_v01.json` e as capturas em `artifacts`. Ambos ficam fora do Git por poderem conter informações operacionais. Os testes não gravam nas bases de trabalho nem nas origens.

`validar_hub.py` verifica visibilidade e ausência de sobreposição/corte dos cartões, textos, pesquisa, abertura por mouse/teclado e ícones nos dois temas. Ele não abre bancos e usa configurações de ensaio. Para repetir com outra escala Qt, defina `$env:QT_SCALE_FACTOR='1.5'` antes do comando e remova a variável ao terminar com `Remove-Item Env:QT_SCALE_FACTOR`. A escala altera a quantidade de pixels físicos por pixel lógico; os tamanhos testados são da área cliente da janela.

`validar_organizacao.py` cria outras cópias em `ensaios`, percorre todas as páginas laterais, verifica resoluções e o atalho do PBMS, encerra e recria a janela para conferir a restauração de estado. Verifica também que formulários financeiros e ações não são restaurados, testa limites após desconectar um monitor e compara os hashes dos bancos de trabalho/preservados antes e depois. O relatório fica em `resultado.json` dentro do ensaio.

Essa bateria também mede o recuo de todas as páginas com a lateral aberta/fechada, confere os valores e a disposição dos cartões do resumo de Uso interno e verifica a retirada dos acessos locais de aparência. Tributação CMED, armazenamento de Faturas e categorias de Tarefas continuam disponíveis.

No módulo Tarefas, o calendário e os controles acompanham a área disponível da aba. A rolagem fica nas listas de pendentes, concluídas e lembretes; a quantidade de itens não altera o tamanho do calendário. A validação compara listas vazias, com um e com 40 itens nos dois temas, de 860 × 540 a 1920 × 1080, e confere a navegação até o último item.

O scroll do mouse sobre o calendário não troca o mês nem a data selecionada. A navegação pelos botões do calendário continua disponível.

Os cartões de Tarefas usam pintura direta, sem efeitos de opacidade na área rolável. A pintura dos títulos abreviados não altera o texto nem o layout durante o desenho. `validar_rolagem_tarefas.py` verifica pixels dos títulos ao subir e descer pelas três listas, incluindo cartões parcialmente visíveis nas bordas, e garante que a pintura não modifique o texto. No Windows, captura a imagem já exibida, sem forçar uma nova renderização. Usa apenas dados sintéticos em memória, sem abrir bancos.

`validar_cmed_layout.py` não abre bancos. Verifica o painel de resultado com descrições extensas, larguras de 360 a 1440 pixels lógicos, ausência de sobreposição, ações de cópia e contraste em temas claros, escuros e personalizados. A bateria integrada também verifica a área de transferência real dos seis campos e do resumo e o redimensionamento do módulo dentro da plataforma.

O ambiente local de desenvolvimento ocupa aproximadamente 666 MiB, principalmente devido às bibliotecas Qt completas. Ele é compartilhado pelos oito módulos e não é enviado ao Git. Bancos, documentos e ensaios ocupam espaço adicional. Esse tamanho não representa o tamanho de um futuro executável de distribuição.

## Git e desenvolvimento com IA

O desenvolvimento é assistido por inteligência artificial, com mudanças verificáveis e testes por bloco. O Git registra código, documentação e recursos da interface. Bancos, planilhas pessoais, documentos emitidos, snapshots, logs e ambiente virtual estão excluídos pelo `.gitignore`.

Antes de enviar, conferir os arquivos preparados para commit. Adicionar uma regra ao `.gitignore` não remove um arquivo já rastreado. Registrar comportamento entregue e validação em cada bloco, sem substituir o histórico remoto com envio forçado.

## Documentação e continuidade

- [Plano de criação da plataforma](documentacao/PLANO_DA_PLATAFORMA.md)
- [Análise do módulo Convênios](documentacao/ANALISE_CONVENIOS.md)
- [Entrega da versão 0.1.0](documentacao/VERSAO_0_1_0.md)
- [Organização do HUB — versão 0.1.1](documentacao/VERSAO_0_1_1.md)
- [Organização dos módulos e memória de estado — versão 0.2.0](documentacao/VERSAO_0_2_0.md)
- [Aparência global e correções visuais — versão 0.3.0](documentacao/VERSAO_0_3_0.md)
- [Organização do resultado CMED — versão 0.3.1](documentacao/VERSAO_0_3_1.md)
- [Resumo de Uso interno e recuos dos módulos — versão 0.3.2](documentacao/VERSAO_0_3_2.md)

Próximas etapas: refinamento das páginas, ampliação dos testes financeiros, integrações explícitas entre módulos e procedimento completo de migração, recuperação e corte operacional.
