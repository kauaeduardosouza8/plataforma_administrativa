# Organização do HUB — 0.1.1

Data: 16/10/2026. Desenvolvimento realizado com auxílio de inteligência artificial.

O HUB passa a exibir os sete módulos na mesma página, sem área de rolagem. A grade usa quatro colunas quando o HUB tem pelo menos 1.120 pixels lógicos de largura e três abaixo desse limite. A janela mínima permanece em 980 × 640 pixels lógicos.

Os cartões tornam-se alvos completos de clique, com foco por Tab e abertura por Enter/Espaço. A pesquisa continua abrindo o primeiro resultado com Enter e agora reorganiza os cartões encontrados. Uma mensagem indica buscas sem resultado.

Cada módulo possui um ícone vetorial próprio: medicamento, cartão, devolução de caixa, tarefas, recibo, caixa de consumo e reposição. Todos compartilham traço e uma única cor, ajustada ao tema. Não há dependência de fontes de símbolos, imagens externas ou serviços de rede para esses ícones.

O cabeçalho reúne título e busca. Os cartões mantêm título, ícone e resumo; com menos de 590 pixels lógicos de altura no HUB, a descrição fica apenas na dica do cartão, reduzindo sua altura. Os atalhos completos continuam documentados no README.

## Verificação

- Quatro testes do HUB passaram nas escalas Qt 100%, 125%, 150% e 200%: geometria/textos, filtro/estado vazio, interação por mouse/teclado e ícones distintos/monocromáticos.
- A geometria foi verificada em 980 × 640, 1.024 × 768, 1.120 × 700, 1.200 × 640, 1.366 × 768, 1.440 × 900 e 1.920 × 1.080 pixels lógicos, em ambos os temas. Foram conferidas capturas do layout compacto e do layout largo.
- Os 21 testes de integração existentes passaram em novas cópias dos bancos, incluindo a abertura dos sete módulos, preservação do estado das abas, transações de negócio, backups e integridade SQLite.
- Os ensaios específicos do HUB não acessam bancos. A alteração não modifica esquema, dados ou regras de negócio; as gravações da bateria integrada ocorrem exclusivamente na sua área de ensaio.

As capturas e configurações de ensaio permanecem fora do Git. Nenhum instalador ou executável de distribuição foi produzido nesta etapa.
