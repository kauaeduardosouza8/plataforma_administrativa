# Resumo de Uso interno e recuos dos módulos — 0.3.2

Data: 16/10/2026. Desenvolvimento realizado com auxílio de inteligência artificial.

## Resumo da lista

Os indicadores de Uso interno dependiam dos estilos locais da antiga interface e apareciam como textos soltos no tema da plataforma. O resumo agora usa cinco cartões delimitados, com fundo e borda derivados do tema global, valores em destaque e legendas alinhadas: lista atual, lançamentos, quantidade total, listas fechadas e dias em aberto.

A grade varia de uma a cinco colunas conforme o espaço disponível. Reutiliza os objetos que os serviços existentes atualizam; não cria valores paralelos, não recalcula regras de negócio e não modifica dados. A navegação por teclado de volta à lista ativa também sai corretamente da página de resumo. O resumo continua sendo restaurado como página da sessão.

## Espaçamento

O recuo externo das páginas passa a ser de 16 pixels lógicos nos quatro lados. O início do conteúdo fica alinhado ao ícone do cabeçalho comum, com a lateral recolhida ou expandida. Em Faturas, foram removidos os espaçadores que centralizavam proporcionalmente o corpo da página e faziam o recuo mudar com a largura da janela. O preenchimento interno de cartões, tabelas e subabas mantém a hierarquia de leitura. Tarefas conserva sua organização de calendário/lista em dois painéis, com o mesmo recuo externo.

## Aparência global

Foram retirados os botões, destinos laterais, links e atalhos que abriam aparência dentro dos módulos. O único acesso é **Aparência**, no cabeçalho global da plataforma. Páginas legadas exclusivamente visuais ficam inacessíveis; objetos internos permanecem guardados para conservar referências usadas pelo código legado, sem excluir preferências históricas dos bancos. Estados antigos que apontam para esses destinos não os reabrem.

Configurações operacionais são mantidas: UF/ICMS e armazenamento na CMED, armazenamento/backup em Faturas, controle de dados em Devoluções e gerenciamento de categorias em Tarefas. O botão de categorias de Tarefas abre diretamente o gerenciador.

## Validação e preservação

A bateria de organização verifica todas as páginas, resoluções, recuos com a lateral aberta/fechada, valores do resumo, ausência de sobreposição, restauração de sessão e retirada dos acessos locais de aparência. Também confere o acionamento do diálogo global e a preservação do acesso às categorias. Capturas dos cartões nos temas claro/escuro ficam em `artifacts`, fora do Git.

Os testes integrados usam cópias dos sete bancos em `ensaios`; alterações de dados feitas para validar operações ficam nessas cópias. A bateria de organização compara os hashes dos bancos de trabalho e preservados antes/depois. Não há migração de esquema nem executável de distribuição nesta etapa. Reinicie pelo `Iniciar.cmd` para carregar a interface atualizada.
