# Primeira versão integrada — 0.1.0

Data: 16/10/2026.

Esta entrega implementa a estrutura, as cópias isoladas e o HUB com sete módulos na mesma janela. O desenvolvimento e a documentação foram realizados com auxílio de inteligência artificial.

## Decisões implementadas

- Reaproveitar regras e telas em pacotes qualificados por módulo.
- Compartilhar QApplication, tema, navegação e preferências do núcleo.
- Priorizar bases operacionais das instalações de Tarefas e Faturas.
- Preservar fontes e snapshots iniciais separados dos arquivos de trabalho.
- Bloquear bancos externos, inclusive por URI e ATTACH, e a área preservada.
- Desconectar sincronização externa automática, conservando lembretes copiados.
- Copiar documentos históricos e traduzir sua abertura para caminhos locais.
- Conservar páginas fechadas durante a sessão, controlando timers e atalhos.

## Validação

O script `ferramentas/validar_v01.py` executa os cenários sobre novas cópias em `ensaios`. O resultado detalhado fica fora do repositório por conter metadados dos dados pessoais. O README descreve os comandos e o alcance dos casos.

A bateria integrada possui 21 casos: abertura dos sete módulos, navegação e estado de aba, timers/atalhos, consulta CMED, venda e parcelamento Convênios, barreiras de dados, emissão DOCX, backup, tema/sessão, tarefa/conclusão, lista de consumo, recebimento PBMS sem duplicação, crédito parcial/estorno de devolução, integridade final, proteção durante importação sem parent Qt, 35 ciclos de navegação/fechamento/reabertura, manutenção SQLite local, rollback de fechamento Convênios por falha injetada, consulta pura de saldo, formulários Convênios e fechamento consistente por entidade. As sete bases de ensaio são verificadas por integridade e chaves estrangeiras após as operações.

A janela Convênios legada apresentou acesso inválido à memória durante coleta de objetos, reproduzido em um ensaio isolado. Ela foi substituída por uma página própria com componentes padrão do Qt e serviços existentes de negócio. O fechamento da página nova publica suas representações em uma transação. A validação força coleta de objetos durante abertura e navegação para verificar o cenário que revelou a falha. O código e os dados originais permaneceram intactos.

A inicialização pelo ponto de entrada da aplicação, a restauração de sessão e o encerramento também foram exercitados em uma área de ensaio, com saída 0. A abertura dos módulos em ordem inversa foi validada para verificar colisões entre imports e configurações.

Os critérios incluem integridade e ausência de violações de chaves estrangeiras nos sete bancos, navegação, consultas e gravações, geração de documento e backup. A comparação dos hashes das origens com o manifesto é realizada separadamente, sem abrir os bancos originais pela plataforma.

Na conferência das origens, seis bancos mantiveram os hashes da captura. Em Tarefas, os registros de tarefas, categorias, configurações e modelos permaneceram iguais, enquanto a origem recebeu novas entradas de sincronização e atualizou apenas timestamps de lembretes externos. Essas diferenças foram identificadas em nova captura consistente, sem reimportar ou alterar o conjunto da plataforma. Os snapshots preservados e os sete bancos de trabalho continuaram idênticos à captura inicial após os testes, que utilizaram áreas separadas.

## Limites da entrega

As integrações automáticas entre módulos e a revisão integral das telas e regras financeiras permanecem nas próximas etapas. O backup do HUB contém bancos, sem documentos e preferências. Não foi produzido instalador ou executável de distribuição.

O Git contém somente código, recursos e documentação. As cópias preservadas e os dados operacionais permanecem no computador do usuário.
