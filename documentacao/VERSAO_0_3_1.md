# Organização do resultado CMED — 0.3.1

Data: 16/10/2026. Desenvolvimento realizado com auxílio de inteligência artificial.

A consulta exibia seus dados em uma grade de oito colunas, com espaços inconsistentes entre legendas, valores e ações. Os ícones recebiam o preenchimento interno padrão dos botões comuns, que comprimia a área disponível para o desenho.

O resultado agora possui um cabeçalho para o produto, apresentação em uma caixa própria, fabricante/registro em caixas equivalentes e PMC/PMVG lado a lado com preço e informação tributária. Cada campo contém sua ação de cópia, com ícone vetorial monocromático de 18 pixels lógicos em botão de 32 pixels e preenchimento de 4 pixels. O resumo fica no rodapé, alinhado à direita. Os valores continuam disponíveis para seleção com o mouse e são tratados como texto simples.

O painel usa os fundos, bordas e cores de texto do tema global. Abaixo de 620 pixels lógicos de largura do painel, os pares passam para uma coluna. Descrições extensas quebram linha sem invadir os botões. Em telas menores, a área de conteúdo mantém a rolagem vertical existente, preservando cabeçalho e navegação.

O componente visual é separado dos serviços de consulta. Não há migração, alteração de preços, modificação de importações ou mudança nas regras do histórico. As cópias dos campos e o resumo continuam usando os fluxos existentes.

## Validação

- Quatro cenários específicos sem acesso a bancos: diferentes larguras, descrições extensas, ações e temas personalizados. Repetidos com escala Qt de 150%.
- Os 21 testes integrados usam cópias em `ensaios`. A consulta CMED confere a área de transferência real de cada campo e do resumo, além de janelas de 860×540 a 1440×900.
- Conferência visual das capturas no tema claro, no escuro e em janela estreita. Capturas e relatórios locais não são enviados ao Git.
- Comparação SHA-256 dos bancos de trabalho e preservados antes/depois para verificar sua preservação.

Não foi gerado executável de distribuição nesta etapa. A alteração fica disponível ao reiniciar a plataforma pelo `Iniciar.cmd`.
