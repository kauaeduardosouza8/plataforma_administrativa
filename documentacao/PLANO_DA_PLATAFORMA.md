# Plano de criação da plataforma administrativa pessoal

Data do levantamento: 16/10/2026.

A recomendação é construir uma aplicação desktop local em Python e PySide6, com HUB central, módulos incorporados em abas e bancos SQLite separados por domínio. Um único processo cuida da interface. Tarefas demoradas usam trabalhadores controlados. As regras existentes são reaproveitadas e extraídas progressivamente das telas.

O resultado final deve substituir os programas independentes. Um HUB que apenas abre os executáveis atuais pode ajudar na transição, mas não satisfaz o objetivo de uma interface única e navegação contínua.

## 1. Escopo e confiabilidade do levantamento

Foram examinadas as sete pastas de aplicações incluídas no projeto e a pasta de destino, inicialmente vazia por definição do projeto. Esta pasta é a raiz da plataforma e recebe sua documentação e, nas etapas seguintes, seu código. O levantamento combinou documentação, dependências, estrutura de código, classes e funções, caminhos de armazenamento, contagens e esquemas SQLite acessíveis, além dos esquemas SQLite de cada domínio.

Foram identificados aproximadamente 33 mil linhas em arquivos Python de aplicação e ferramentas, excluindo testes, ambientes virtuais, distribuições e históricos. Isso indica reaproveitamento significativo, mas também trabalho real de adaptação. A leitura estrutural não equivale a uma auditoria linha a linha, nem comprova que todas as funções estão corretas.

Não foram executadas as interfaces nem as suítes dos programas. Não foram aplicadas migrações, importações ou correções nos dados de origem. As conexões de levantamento utilizaram `mode=ro` e `query_only`. O SQLite pode precisar dos arquivos auxiliares WAL/SHM mesmo em consultas somente leitura.

A revisão complementar em `ANALISE_CONVENIOS.md` detalha o fechamento unificado com taxa líquida configurável, o saldo acumulado e as garantias transacionais implementadas.

Há uma limitação específica: o arquivo operacional da CMED no perfil do usuário foi localizado e medido, mas sua abertura SQLite somente leitura retornou `unable to open database file`. Sua estrutura e contagem atuais precisam ser confirmadas na etapa de migração. Não foi usado `immutable=1` para contornar a falha em uma base potencialmente ativa, pois isso poderia ignorar dados do WAL.

## 2. Inventário funcional a preservar

| Módulo | Funções identificadas | Condições para a integração |
|---|---|---|
| Consulta CMED | Pesquisa por código de barras e nome, normalização de acentos, exibição PMC/PMVG, UF e ICMS, cópia de campos, consultas recentes, importação XLSX, backups, limpeza e otimização | Extrair consulta/importação do arquivo principal. Preservar descoberta de cabeçalhos e compatibilidade de esquemas. Distinguir base inicial e operacional. Manter tipo da tabela, vigência e tributação na consulta. |
| Convênios | Clientes por entidade e cartão, nova venda, prévia e geração de parcelas, competência mensal, conferência de comprovantes, bruto e líquido configurável, fechamento unificado, saldo acumulado e extrato, exclusão/desativação lógica, backup | Preservar tabelas separadas e entidade histórica da venda. Manter soma exata das parcelas, distribuição de centavos, vencimento e transição de anos. Tratar fechamento em uma transação e separar consulta de saldo de escrita. Ver `ANALISE_CONVENIOS.md`. |
| Devoluções | Fornecedores, motivos, formas de recebimento, cadastro com vários itens, edição, importação NF-e de devolução, coleta, recebimentos parciais, estorno, retorno de etapa, detalhes e histórico, exclusão, filtros, relatórios CSV, qualidade dos dados, backups e restauração | Preservar saldo e trilha dos recebimentos/estornos, chave NF-e e prevenção de duplicidade. Manter regras atuais de confirmação de exclusão e proteção dos cadastros vinculados. |
| Tarefas | Agenda por data, tarefas com prioridade e categoria, horários, recorrências, ordenação manual, conclusão, adiamento com motivo, edição/exclusão, lembretes externos, sincronização e estado local de enviado | A referência analisada é `Update_version`, não a distribuição portátil. Separar tarefas e eventos externos. Preservar datas nominais, tratamento de domingo, conclusão manual e deduplicação. |
| Faturas | Convênios/empresas, busca e edição, CNPJ e código ERP, ciclo recorrente, cálculo de período/vencimento/número, emissão DOCX pelo molde, pastas por convênio, histórico, abertura de documentos, backups | Usar a base operacional, preservar snapshots cadastrais e caminhos dos documentos. Validar a aparência dos DOCX com exemplos representativos. Emissão e gravação no banco exigem recuperação de falhas entre arquivo e registro. |
| Uso interno | Lista ativa de consumo, inclusão e remoção de itens, produtos e códigos de barras, categorias e ativação, fechamento da lista e abertura da próxima, listas históricas, estatísticas, busca e preferências | Extrair persistência e regras do arquivo de interface. Preservar categoria/descrição histórica e precisão adequada de quantidades fracionárias. Não transformar consumo em movimentação de estoque sem fonte de estoque disponível. |
| PBMS | Catálogo de medicamentos, fornecedores, importação de planilha, inclusão de venda na fila com quantidade/data, pendências, dias de espera, recebimento, histórico e busca/paginação, configurações | Reaproveitar serviços e repositórios existentes. Preservar entrada por teclado, transações de recebimento e histórico. Qualificar os pacotes genéricos `app` e `ui`. |

Configurações de aparência, caminhos, backup e navegação passarão a ter serviços comuns, com preferências específicas de cada módulo quando necessário. Recursos apenas presentes em classes antigas, sem fluxo acessível, devem ser classificados como legado antes de entrar no escopo funcional.

## 3. Arquitetura proposta

Usar uma arquitetura modular dentro de uma única aplicação: o HUB controla a janela, e cada módulo mantém interface, serviços e persistência próprios. A separação é de responsabilidade e código, sem exigir servidores separados.

```mermaid
flowchart TB
    U[Janela única: HUB e abas] --> N[Núcleo: navegação, tema, contexto e tarefas]
    N --> M[Módulos administrativos]
    M --> S[Serviços e regras de cada módulo]
    S --> D[(SQLite de cada módulo)]
    S --> I[Integrações explícitas e referências de origem]
    I --> A[Agenda e resumos no HUB]
    N --> B[Backup, logs e gestão dos documentos]
```

Estrutura sugerida para o novo código:

```text
plataforma_admin/
  main.py
  core/                janela, abas, contexto, serviços compartilhados
  ui/                  tema, componentes e modelos de tabela
  modules/
    cmed/
    convenios/
    devolucoes/
    tarefas/
    faturas/
    uso_interno/
    pbms/
  integrations/        contratos e adaptadores entre módulos
  storage/             caminhos, backup e execução de migrações
tests/
documentacao/
ferramentas/
```

Cada módulo expõe um contrato pequeno: identificação, criação da página, abertura de registro por ID, ativação, desativação, indicação de alterações pendentes e encerramento. O núcleo fornece caminhos, tema, agenda de trabalhos, notificações e navegação. O módulo não cria outra `QApplication`, não chama `app.exec()` e não encerra a plataforma ao fechar uma página.

Os imports devem usar nomes completos, como `plataforma_admin.modules.convenios.services`. Hoje existem nomes coincidentes como `database`, `services`, `ui` e `main_window`. Colocar todas as pastas no `sys.path` produziria conflitos e importações dependentes da ordem de carregamento.

A escolha inicial é Qt Widgets, já usado nos sete programas. QML poderá ser avaliado mais adiante para uma necessidade visual concreta. Introduzir agora uma interface web ou reescrever todas as telas em outra tecnologia amplia o trabalho sem resolver os principais riscos de dados e integração.

Referências técnicas: [ciclo da aplicação Qt](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QApplication.html), [abas Qt](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QTabWidget.html) e [modelos de tabela](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QAbstractTableModel.html).

## 4. Navegação e padrão visual

O HUB será a aba inicial fixa. Exibirá módulos favoritos, atividades do dia e pendências úteis, com poucos indicadores e acesso direto ao registro de origem. Uma pendência não deve exigir atravessar várias telas para ser resolvida.

As demais abas ficam na mesma janela, podem ser reordenadas, fechadas e reabertas. Na primeira versão, cada módulo terá uma única aba: selecionar um módulo já aberto o ativa. Isso reduz duplicação de formulários, conexões e timers. Abas adicionais de registros específicos poderão entrar depois, com identidade por módulo e ID.

Trocar de aba preserva filtro, seleção, rolagem e formulário em andamento. Fechar uma aba com edição pendente oferece salvar, descartar ou cancelar. A sessão restaura módulos e filtros ao reabrir o programa. Rascunhos só serão restaurados quando houver persistência explícita e testada; não se deve prometer recuperação de qualquer formulário a partir da simples lista de abas.

O padrão visual inclui tipografia e escala comuns, tema claro/escuro, uma cor de destaque, tabelas compactas, botões curtos com ícone e texto onde a ação exige clareza, tooltips, estado de seleção visível e mensagens junto ao campo inválido. Detalhes secundários ficam em painel lateral ou expansão. Cor não será o único indicador de situação.

As ações principais ficam no mesmo lugar em todos os módulos: busca e filtros no topo, ação de inclusão próxima, listagem ocupando a maior parte da área, detalhes e ações do registro acessíveis pelo teclado. A uniformidade visual não exige transformar todos os domínios no mesmo formulário.

Atalhos globais propostos: `Ctrl+Tab` e `Ctrl+Shift+Tab` para percorrer abas, `Ctrl+W` para fechar a aba atual e `Ctrl+Shift+T` para reabrir a última. Antes de fixá-los, conferir conflitos. `Ctrl+F`, `Ctrl+N` e `F5` têm significado no módulo ativo. Os `Ctrl+1/2/3` já existentes devem permanecer locais inicialmente, pois alguns módulos os usam para suas próprias seções. Desativar os atalhos das páginas ocultas.

Validar o protótipo em resoluções menores e escalas de 100%, 125% e 150%, sem cortar ações ou exigir redução excessiva de texto. Manter Enter, Tab, seleção automática do próximo campo e fluxo de leitor de código de barras.

## 5. Bancos separados: decisão recomendada e suas consequências

Manter um banco por módulo/domínio é adequado. Não criar um arquivo para cada tela ou operação. Vendas, parcelas e fechamentos de Convênios, por exemplo, precisam continuar juntos para suas transações e vínculos internos.

Área de dados sugerida, separada da instalação:

```text
%LOCALAPPDATA%/PlataformaAdmin/PlataformaAdministrativa/
  dados/
    plataforma.db       preferências, sessão, versões e referências entre módulos
    cmed.db
    convenios.db
    devolucoes.db
    tarefas.db
    faturas.db
    uso_interno.db
    pbms.db
  documentos/           saídas e anexos organizados por módulo
  backups/              conjuntos identificados e manifestos
  logs/                 arquivos com rotação
  temporarios/
```

O local poderá ser configurado na instalação, se houver preferência por outro disco. O programa não deve gravar dados dentro do executável ou depender do diretório atual de execução. A migração deve preservar referências a documentos antigos e validar sua abertura, inclusive quando os arquivos continuarem no local anterior.

O banco `plataforma.db` será pequeno e conterá metadados de uso e vínculos. Dados empresariais e lançamentos continuam no banco responsável. A interface integrada não elimina essa separação.

Benefícios: migrações menores, recuperação por módulo, isolamento de falhas lógicas e menor disputa por gravação entre funções independentes. Custos: não há chaves estrangeiras comuns entre arquivos; integrações precisam de rastreamento e reconciliação; um backup individual pode não representar o mesmo instante dos demais.

SQLite é uma escolha coerente para aplicação local e pessoal. Ele permite leitores simultâneos, mas apenas um escritor por arquivo de cada vez. Separar arquivos não elimina a necessidade de transações curtas. Bases ativas ficam em disco local; uma futura operação simultânea em vários computadores deve reavaliar a arquitetura. [Critérios oficiais de uso do SQLite](https://www.sqlite.org/whentouse.html).

WAL deve ser uma decisão por base, acompanhada de `busy_timeout`, checkpoint e configuração de durabilidade. A CMED é predominantemente de consulta, com importações periódicas; o melhor modo deve ser medido. Não fazer uma simples troca de PRAGMA em todos os bancos.

Não assumir transação atômica global entre arquivos: em WAL, alterações em bancos anexados são atômicas individualmente, sem garantia do conjunto. Operações cruzadas devem ter estados rastreáveis e recuperação. A versão de SQLite do pacote final deve conter as correções pertinentes, incluindo a correção de WAL-reset documentada a partir de 3.51.3 ou seu backport. Isso é requisito de escolha do runtime futuro, não diagnóstico de corrupção das bases atuais. [Documentação WAL](https://www.sqlite.org/wal.html).

## 6. Tamanho atual e controle de desempenho

| Domínio | Perfil de armazenamento | Observações arquiteturais |
|---|---|---|
| Consulta CMED | Dezenas de MiB | Tabelas regulatórias completas PMC e PMVG com índices por código de barras e GGREM. |
| Demais módulos operacionais | Dezenas a centenas de KiB | Cadastros, vendas parceladas, devoluções, agenda, convênios, consumo interno, fila PBMS e histórico de NF-e. |

O volume operacional por domínio é compacto e adequado ao armazenamento local em SQLite sem necessidade de servidor externo.

O volume observado é modesto para armazenamento local. Não há evidência que justifique introduzir um servidor de banco por capacidade. O desafio imediato é identificar corretamente as bases ativas e manter as operações responsivas.

Tamanho em disco, memória e tempo de resposta são medidas distintas. A plataforma compartilhará um runtime Python/Qt e bibliotecas entre os módulos, o que pode reduzir duplicação em relação a vários executáveis empacotados. Isso precisa ser confirmado na distribuição final. Os diretórios atuais incluem ambientes, instaladores, ZIPs e versões antigas; sua soma não é uma estimativa válida do aplicativo final.

O SQLite consulta páginas e não exige trazer a base CMED inteira para uma tabela na memória. Para manter esse benefício:

- Criar a interface de cada módulo só no primeiro acesso. Restaurar a lista de abas sem carregar imediatamente todo o seu conteúdo.
- Consultar em lotes e usar modelos de tabela nas listagens maiores. Evitar milhares de widgets por célula.
- Buscar e ordenar no banco com índices adequados aos filtros. Medir buscas por fragmentos de nome, que podem exigir estratégia diferente de um índice simples.
- Executar importações, exportações grandes e geração de documentos fora da thread da interface. Cada trabalhador abre e fecha suas próprias conexões. Resultados de buscas antigas devem ser descartados quando a pesquisa mudar.
- Reunir atualizações de contadores e notificações. Suspender timers visuais de abas ocultas, mantendo ativos somente os serviços de fundo necessários.
- Liberar páginas, sinais, trabalhadores e conexões ao fechar abas. Fechar a página não pode cancelar silenciosamente uma gravação em andamento.
- Importar usando validação e área temporária, com publicação transacional, preservando a última versão válida. Prever falta de espaço para base, temporários, WAL e backup.
- Rotacionar logs e controlar retenção dos backups por tamanho e idade. A exclusão dos históricos existentes não faz parte deste plano.

Metas iniciais propostas, a confirmar no computador real: HUB utilizável em até 3 segundos em abertura normal; troca de aba já carregada com resposta visual em até 150 ms; busca habitual com primeira página em até 300 ms; operações longas com progresso e interface responsiva. Medir abertura fria/quente, RAM em repouso, pico de importação e 50 ciclos de abrir/fechar abas. A RAM não deve crescer continuamente após estabilização. Não fixar uma promessa de consumo em MB antes do protótipo.

## 7. Integrações úteis, sem confundir os domínios

| Integração | Comportamento proposto | Regra de proteção |
|---|---|---|
| Todos os módulos → HUB | Resumos de pendências e atalhos para o registro correspondente | Contagem agregada por serviço. Um módulo indisponível não impede a abertura do HUB. Mostrar atualização dos dados quando relevante. |
| Devoluções → Tarefas | Criar acompanhamento de coleta ou crédito a partir da devolução | Uma referência por evento/origem. Concluir tarefa não registra recebimento de crédito. |
| PBMS → Tarefas | Acompanhar reposições com espera acima do prazo escolhido | Limite configurável e deduplicação. Concluir acompanhamento não confirma recebimento do produto. |
| Convênios → Tarefas | Lembretes de conferência e fechamento por competência | Identificar entidade e competência. Não inferir repasse recebido pela conclusão da tarefa. |
| Faturas → Tarefas | Lembretes de emissão e vencimento | Emissão de documento não equivale a pagamento recebido. |
| PBMS / Uso interno ↔ CMED | Abrir consulta de referência pelo EAN | Validar apresentação e código. Sem sobrescrever automaticamente preços, produtos ou histórico. Preço CMED não é custo de compra. |
| Devoluções ↔ PBMS | Sugerir vínculo de fornecedor por CNPJ quando disponível e confiável | Nome semelhante sozinho não prova identidade. O catálogo PBMS atual não contém fornecedores. |
| Convênios ↔ Faturas | Pré-preencher uma emissão a partir de resumo de competência, se corresponder ao fluxo real | É hipótese a validar. Não emitir nem registrar valores automaticamente antes de confirmar entidade, período e natureza do documento. |

A integração já existente de Tarefas com Auxiliar de Cobranças é uma dependência externa. A pasta do Auxiliar não está entre as sete aplicações incluídas. Preservar o adaptador de leitura e permitir configurar a origem; a incorporação das funções completas do Auxiliar exige acrescentar seu código ao escopo. O mesmo vale para outros programas não incluídos, como Plano de contas ou Precificador.

Tarefas já utiliza eventos externos com identificação da origem e estado local. Essa base pode ser generalizada após testes de compatibilidade. A integração atual não autoriza escrever no banco externo nem mudar suas regras de conclusão.

Cada domínio será o único responsável por suas gravações. Outro módulo chama um serviço ou recebe um evento. Um ID deve ser qualificado pela origem: `devolucoes/47` não é o mesmo registro que `pbms/47`. Vínculos entre fontes usam identificadores estáveis e preservam os IDs legados.

Para integrações persistentes, registrar o evento na mesma transação da mudança de origem e processá-lo de modo idempotente no destino. Confirmar entrega, permitir nova tentativa e impedir duplicação. Começar com ações explícitas e consultas simples; introduzir entrega automática apenas nos fluxos que realmente exigirem isso. Não é necessário instalar um serviço externo de mensageria para uso pessoal.

Uma busca global pode consultar os serviços de cada módulo e mostrar resultados agrupados. Inicialmente, limitar a busca aos identificadores e nomes necessários. Um índice global reconstruível pode entrar depois se houver benefício medido. Evitar copiar todos os dados para um banco central apenas para montar o HUB.

## 8. Riscos concretos e respostas de engenharia

| Risco | Evidência ou efeito provável | Resposta |
|---|---|---|
| Importação do módulo errado | Nomes genéricos repetidos, como `database`, `ui` e `services` | Pacotes qualificados, imports internos explícitos e teste com módulos abertos em ordens diferentes. |
| Mudança de tema em outro módulo | Aplicações atuais aplicam estilos no nível da aplicação | Um único serviço de tema. Preferências operacionais separadas por módulo. Não reutilizar chamadas globais antigas indiscriminadamente. |
| Perda de configurações | QSettings com diferentes organizações e nomes, além de JSON e tabelas próprias | Leitura explícita das preferências legadas e migração com origem identificada. Evitar trocar a identidade global do Qt a cada aba. |
| Atalhos disparando ações invisíveis | Atalhos locais hoje assumem uma única janela | Registrar ações por contexto ativo e testar o foco em campos, tabelas e diálogos. |
| Travamento da janela inteira | Importação ou trabalho síncrono dentro do processo único | Trabalhadores e cancelamento seguro nos limites possíveis. Um erro Python pode ser tratado localmente; falha nativa ainda pode encerrar toda a plataforma. Processos auxiliares só para operações que demandem isolamento. |
| Duplicação de timers e bandejas | Uso interno, Tarefas e PBMS possuem tarefas periódicas; PBMS tem bandeja | Núcleo assume bandeja, encerramento e agendamento. Não copiar um ciclo completo de programa para cada aba. |
| Base errada ou antiga | Divergência comprovada entre Faturas local e operacional, além de caminhos distintos nos módulos | Manifesto por módulo com caminho, esquema, contagens e versão. Validar a instalação em uso antes da cópia. |
| Duplicação na transição | Programa antigo e novo gravando em cópias diferentes | Ensaiar em cópias. No corte, definir um único escritor por módulo e data de início. Evitar escrita dupla. |
| Precisão e semântica diferentes | Faturas e Convênios trabalham com centavos/Decimal; PBMS armazena preços REAL; Uso interno aceita quantidade REAL | Padrão novo para dinheiro: centavos/Decimal. Quantidades mantêm sua unidade e precisão. Qualquer conversão histórica exige migração específica e reconciliação, sem alterar dados silenciosamente. |
| Sucesso parcial entre arquivo e banco | DOCX pode ser salvo e o registro de emissão falhar, ou o contrário | Estados de geração, arquivo temporário, promoção final, hash e rotina de reconciliação. Não sobrescrever documentos anteriores. |
| Histórico alterado por cadastro atual | Empresa, fornecedor, categoria ou descrição mudam ao longo do tempo | Preservar snapshots e vínculos históricos. Compartilhar um cadastro atual não deve reescrever documentos ou lançamentos passados. |
| Fechamento e saldo de Convênios divergentes | Fechamento unificado grava representações em etapas separadas; consultas recalculam valores e podem gravar configuração | Transação única para o fechamento, consulta pura para o HUB e distinção entre snapshot confirmado e resultado recalculado. Validar sem corrigir automaticamente o histórico. |
| Restauração incompatível | Banco restaurado com versão de esquema incompatível ou anexos ausentes | Verificar manifesto/versões, fazer backup prévio e testar a abertura dos documentos e os vínculos entre módulos. |

## 9. Plano de execução por blocos

| Bloco | Entrega | Condição para avançar |
|---|---|---|
| 1. Baseline e escopo fechado | Matriz função → tela → serviço → dado → teste, fontes oficiais identificadas, dependências travadas e cópias de ensaio | Contagens e totais por origem registrados. Divergências de cópias compreendidas. Nenhuma função em uso fica sem destino ou decisão explícita. |
| 2. Protótipo da experiência | HUB navegável, abas, comportamento de estado, formulário e tabela de referência, tema compartilhado | Percorrer fluxos com teclado, trocar abas sem perder edição, conferir escalas de tela e validar aparência com o usuário. |
| 3. Núcleo técnico | Registro dos módulos, caminhos, serviços, logs, workers, ações por contexto, sessões e contratos | Abrir/fechar módulos de exemplo repetidamente sem atalhos duplicados, threads órfãs ou crescimento contínuo de recursos. |
| 4. Primeiro módulo real: CMED | Consulta, histórico, configurações operacionais, importação e manutenção adaptados ao núcleo | Mesmo resultado de consulta, mesmas regras de ICMS e importação, base preservada em falha, navegação responsiva durante trabalho longo. Resolver primeiro o acesso à base operacional. |
| 5. Uso interno | Lista ativa, produtos, categorias e histórico no padrão comum | Fechamento de lista e lançamento por código de barras equivalentes ao legado. Extrair as regras sem perder snapshots históricos. |
| 6. PBMS | Catálogo, importação, fila e recebimentos | Fluxo produto → quantidade → data preservado. Repetição de recebimento não gera duplicidade. Importação não apaga pendências/histórico. |
| 7. Tarefas | Agenda, recorrência, ordenação e adaptador externo preservados | Conferir recorrências em virada de mês/ano e domingo, pendências antigas e conclusão local de eventos externos. |
| 8. Devoluções | Fluxo completo, NF-e, recebimentos parciais, estornos, relatórios e restauração | Saldos e histórico reconciliados. NF-e duplicada rejeitada. Estorno recompõe o saldo corretamente. |
| 9. Faturas | Cadastros, ciclos, emissão, histórico e documentos | Comparar números, datas e valores. Abrir documentos antigos. Conferir visualmente DOCX e testar recuperação de emissão interrompida. |
| 10. Convênios | Vendas, parcelas, competências, conferência, líquido configurável, fechamento unificado e saldo/extrato | Soma exata e rateio reconciliados, entidade e conferências históricas preservadas, fechamento atômico e consulta do HUB sem escrita. Ver `ANALISE_CONVENIOS.md`. |
| 11. Integrações e HUB diário | Pendências e ações cruzadas prioritárias, navegação até a origem e busca agrupada | Repetir sincronização sem duplicação. Conclusão de tarefa não modifica estado financeiro. Reprocessar falha parcial com resultado rastreável. |
| 12. Migração final e substituição | Distribuição única, migração ensaiada, backups, restauração e roteiro de retorno | Todos os fluxos essenciais aprovados, documentos acessíveis, contagens/totais reconciliados e uso real validado por módulo. Publicação e corte definidos pelo usuário. |

A ordem prioriza primeiro a integração visual e uma consulta de baixo risco, depois a extração de uma aplicação concentrada em um arquivo e o reaproveitamento de serviços já separados. Ela pode mudar por frequência de uso, sem iniciar várias migrações operacionais ao mesmo tempo.

Cada bloco termina com teste focado no comportamento alterado. A suíte do módulo deve passar antes de sua promoção. Depois, executar testes de integração do núcleo e uma validação completa da distribuição. Suítes antigas precisam de baseline atual: resultados registrados em trabalhos anteriores não substituem uma execução na nova plataforma.

Não há estimativa confiável de prazo total antes dos blocos 1 e 2. A conclusão depende mais da equivalência de regras, documentos e dados que da construção do HUB. O esforço do primeiro módulo completo deve calibrar as próximas etapas, incluindo testes e período de uso real.

## 10. Migração, backups e retorno

Na implementação, produzir para cada módulo um manifesto com origem, versão de esquema, contagens por tabela, totais financeiros relevantes, arquivos vinculados e destino. Preservar IDs e manter um mapa explícito quando uma transformação exigir novos identificadores.

Ensaiar o processo em cópias, com transformações transacionais, repetíveis e verificadas. Validar `integrity_check`, `foreign_key_check`, contagens, somas e amostras de fluxos. Integridade SQLite não prova equivalência do negócio; saldo e histórico também precisam coincidir.

Para cópias de bases em uso, utilizar a API de backup SQLite ou procedimento consistente com o estado WAL. Copiar apenas o arquivo `.db` enquanto há gravações pode perder informações recentes. [API oficial de backup](https://www.sqlite.org/backup.html).

Um conjunto de recuperação deve incluir os bancos, documentos próprios e manifesto. Para representar um ponto coerente entre módulos, bloquear novas gravações durante a captura e aguardar operações existentes. Executar backups de arquivos separados em momentos arbitrários não produz automaticamente um snapshot global.

A restauração de um módulo isolado deve avisar e reconciliar seus vínculos externos. Uma restauração completa recupera o conjunto correspondente. A primeira cópia de cada origem e os documentos históricos permanecem preservados; qualquer política posterior de exclusão precisa ser definida à parte.

Na transição, os programas antigos ficam disponíveis para consulta ou comparação, com um único sistema autorizado a gravar por domínio. Após uso real validado, o módulo integrado assume a operação. Uma versão antiga pode ser incompatível com o novo esquema: o retorno deve usar backup compatível. Se já houver lançamentos novos na plataforma, reconciliá-los antes de retornar para evitar perda de trabalho.

## 11. Critério de conclusão

A plataforma substitui o conjunto atual quando todas as funções operacionais identificadas têm fluxo equivalente, os dados e documentos históricos continuam disponíveis, a navegação preserva o trabalho em andamento e backups/restauração foram demonstrados. A tela inicial pronta ou a abertura dos sete módulos, sozinhas, não representam essa conclusão.

A primeira entrega recomendada é o HUB, o padrão visual e um módulo completo de CMED operando em uma base de ensaio. Isso permite validar a experiência diária e medir o custo real da arquitetura antes de portar os módulos com maior impacto financeiro.
