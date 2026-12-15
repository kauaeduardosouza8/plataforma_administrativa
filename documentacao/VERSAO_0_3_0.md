# Aparência global e correções visuais — 0.3.0

Data: 16/10/2026. Desenvolvimento realizado com auxílio de inteligência artificial.

## Correções solicitadas

- Convênios: a linha inteira das últimas parcelas volta a receber um fundo rosado, com texto contrastante e o número da parcela em negrito. Abrange ENTIDADE A/ENTIDADE B e inclui compras de uma parcela. A condição é `numero_parcela == total_parcelas`; filtros e conferência continuam usando os serviços existentes. Mudanças de tema repintam as células com os sinais da tabela bloqueados, sem registrar conferências ou consultar/gravar parcelas novamente.
- Tarefas: restauração do calendário/relógio à esquerda e lista diária com suas abas à direita. Os controles de recolher calendário, análise, métricas e categorias permanecem disponíveis. O estado do calendário também passa a ser recuperado. As abas internas podem reduzir sua largura sem forçar a janela a crescer.
- Lateral: botões de largura uniforme, alinhamento central e conteúdo centralizado no modo compacto. Ao expandir, os nomes voltam à organização com texto à esquerda.

## Aparência única

O botão **Aparência** no cabeçalho geral abre a configuração da plataforma. Permite selecionar claro/escuro, escolher um fundo independente para cada modo e uma cor de destaque global. Os campos aceitam `#RRGGBB`, possuem seletor de cores, restauração do padrão e prévia de leitura. Cancelar não modifica as preferências.

O fundo escuro padrão é `#22242D`, obtido pela leitura dos pixels do painel principal na imagem anexada pelo usuário. A imagem de referência não é incorporada ao Git. O claro mantém `#F2F5FA`. Painéis, campos e bordas derivam dessas cores; textos, seleções e ícones são recalculados para o fundo atual, mesmo quando uma cor clara é escolhida para o modo escuro ou vice-versa.

A geração das cores garante contraste mínimo de 4,5:1 para texto principal e auxiliar nas superfícies de fundo, painel, campo e área interna. O teste percorre 512 fundos RGB diferentes. Elementos com cores próprias de categoria, prioridade ou estado conservam seu significado; textos definidos em estilos locais recebem ajuste de contraste quando necessário. Novos controles e diálogos também recebem a paleta global.

Os seletores individuais de tema, destaque e papel de parede deixam de aparecer nos módulos. Configurações exclusivamente visuais remetem ao diálogo global. UF/ICMS da CMED e armazenamento/backup de Faturas permanecem disponíveis. Valores antigos de aparência nos bancos são conservados para não transformar a correção visual em uma migração de dados.

## Estado e preservação

As escolhas são gravadas no arquivo local de preferências da plataforma, sem alterar o esquema ou os dados de negócio. Formulários não confirmados continuam fora da restauração. Trocar a cor não registra conferência de parcelas nem repete operações.

As baterias de validação usam cópias em `ensaios`. A comparação SHA-256 verifica os bancos de trabalho e os snapshots preservados antes e depois. Capturas e relatórios ficam somente no computador, fora do Git.

`validar_organizacao.py` passa a incluir a organização original de Tarefas, os cenários de contraste e fundos personalizados, validação/cancelamento e persistência de aparência, destaques de última parcela sem escrita, ausência de seletores locais e centralização dos botões. `validar_hub.py` e os 21 cenários de `validar_v01.py` continuam verificando HUB e operações integradas. Não foi produzido executável de distribuição nesta etapa.
