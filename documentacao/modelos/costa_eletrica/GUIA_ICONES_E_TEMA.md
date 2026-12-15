# Ícones que acompanham o tema e modelo Costa Elétrica

A Plataforma Administrativa usa um ícone fixo em todos os temas. Este guia preserva a referência histórica da implementação de ícones por tema do commit `11d7908`. Nessa versão, um único SVG fornecia a geometria do ícone, a paleta ativa definia suas cores e a mesma variante alimentava o cabeçalho, a janela, a bandeja e o atalho **Plataforma ADM** do Windows.

O pacote inclui o [modelo em JSON](costa-eletrica.json) e a [prévia interativa](costa-eletrica.html). A prévia abre localmente e permite alternar entre os modos escuro e claro. O JSON contém as cores efetivas de ambos os modos, os padrões editáveis, a tipografia, os raios, o degradê e as cores da marca. Cada aplicativo pode aplicar essas cores ao seu próprio desenho.

## Da seleção à aplicação

1. O catálogo registra um identificador permanente, como `costa_eletrica`, um nome para o menu e os padrões do tema. As escolhas do usuário são guardadas por identificador. O identificador continua válido quando o nome exibido muda.
2. Ao trocar de tema, o aplicativo guarda o perfil anterior e carrega o modo e as cores do destino. Na primeira seleção, usa os valores do catálogo. Um identificador desconhecido na configuração retorna ao tema padrão. Valores fora do formato `#RRGGBB` usam os respectivos padrões ao carregar.
3. O aplicativo resolve uma única paleta a partir do perfil. Ela inclui fundo, superfícies, campos, texto, destaque, seleção, navegação e cores de estado. Qt Widgets usa `QPalette` e QSS. Qt Quick recebe as mesmas cores em um `QVariantMap` e atualiza as propriedades vinculadas a ele.
4. A paleta recolore o SVG. Se os bytes forem diferentes dos da variante ativa, o aplicativo renderiza um `QIcon`, atualiza `QApplication` e a janela principal e emite `brand_changed(QIcon, bytes)`. O cabeçalho Widgets usa o pixmap da janela. O cabeçalho Qt Quick exibe os mesmos bytes em um `Image` com URL `data:image/svg+xml;base64,…` e recebe a atualização pelo sinal de tema.
5. O adaptador do Windows ouve `brand_changed`. Ele aplica o `QIcon` à bandeja e agenda a troca do ícone do atalho. A interface e o ícone da janela são aplicados diretamente na troca de tema. O atalho é atualizado em um processo separado.
6. As preferências são salvas no INI. Ao abrir novamente, o tema, o modo e as cores são restaurados antes de mostrar a janela. A sincronização do atalho também roda na abertura, usando a variante restaurada.

Na Plataforma, o fluxo está em `Shell.set_interface_style()`, `Shell.save_appearance()` e `Shell.apply_appearance()`. O INI guarda `interface_style`, `appearance_profiles` e `font_scale`. As chaves `appearance` e `dark` mantêm a compatibilidade com versões anteriores. O diálogo usa uma prévia local e aplica o perfil ao salvar. A troca atualiza os objetos existentes, preservando abas, filtros e rascunhos. [Código da janela e da persistência](../../../plataforma_admin/shell.py)

## Como a forma do ícone é preservada

O arquivo-base `app_icon.svg` contém as formas, as coordenadas e o `viewBox` da marca. `brand_svg()` substitui somente os três valores de cor, em uma única passada, para que uma cor já substituída nunca seja interpretada como outra cor de origem. A Plataforma usa o fundo do item ativo da navegação quando o tema tem uma paleta própria de navegação. Nos demais temas usa o fundo dos painéis. O símbolo usa o destaque ajustado a uma razão de contraste de pelo menos 4,5:1 sobre o fundo da marca. O contorno mistura 42% do fundo e 58% da cor do símbolo por canal RGB. [Código da renderização do ícone](../../../plataforma_admin/icons.py)

Ao portar para outro aplicativo, reserve três cores distintas no SVG para representar os papéis de fundo, contorno e símbolo. Adapte os valores de `papel_da_cor` aos códigos do SVG desse aplicativo. O exemplo abaixo recebe uma paleta de marca já resolvida, como `brand` no JSON do Costa Elétrica.

```python
import re
from pathlib import Path

papel_da_cor = {
    b"#10121b": "background",
    b"#647941": "border",
    b"#c9fc62": "symbol",
}


def recolorir_svg(arquivo: Path, cores_da_marca: dict[str, str]) -> bytes:
    substituicoes = {}
    for cor_original, papel in papel_da_cor.items():
        cor = cores_da_marca[papel]
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
            raise ValueError(f"Cor inválida para {papel}")
        substituicoes[cor_original] = cor.lower().encode("ascii")

    return re.sub(
        rb"#[0-9a-fA-F]{6}",
        lambda match: substituicoes.get(match[0].lower(), match[0]),
        arquivo.read_bytes(),
    )
```

Para usar o resultado em Qt, passe os bytes a `QSvgRenderer(QByteArray(svg))` e renderize em pixmaps transparentes de 16, 24, 32, 48, 64, 128 e 256 px. Adicione os pixmaps ao mesmo `QIcon` com `addPixmap()`. Ao atualizar o tema, compare os bytes com a variante atual. Assim o aplicativo reaproveita o ícone quando a paleta produz as mesmas cores de marca. A variante padrão do Costa Elétrica usa a mesma marca nos modos claro e escuro, pois ambos usam o mesmo cabeçalho ameixa e o mesmo destaque rosa.

## Cabeçalho, barra de tarefas, bandeja e atalho

| Superfície | Aplicação | O que adaptar |
|---|---|---|
| Cabeçalho Qt Widgets | Mostra um pixmap do `QIcon` em um `QLabel` | Use `pixmap(QSize(...), devicePixelRatioF())` para respeitar a escala do monitor |
| Cabeçalho Qt Quick | `Image.source` lê o SVG da propriedade do modelo | Exponha a propriedade com um sinal de atualização e recalcule `sourceSize` para a escala da tela |
| Janela e barra de tarefas | `setWindowIcon()` na aplicação e na janela | Defina um `AppUserModelID` próprio e estável para o aplicativo no início, antes de exibir a interface |
| Bandeja | Uma instância de `QSystemTrayIcon` recebe `setIcon()` | Reaproveite a instância existente, quando houver. Confira `isSystemTrayAvailable()` e o comportamento de ativar a janela |
| Atalho da área de trabalho | O `.lnk` aponta para um arquivo `.ico` persistente | Use o caminho real de lançamento do aplicativo e atualize a propriedade `IconLocation` do atalho identificado |

Use um `AppUserModelID` diferente para cada aplicativo. A Plataforma usa `PlataformaAdmin.PlataformaAdministrativa`. A bandeja é a área de notificações do Windows e tem ciclo de vida próprio. Se o aplicativo já usa a bandeja para lembretes, aplique a cor ao ícone existente para preservar seus menus e notificações. [Identidade na barra de tarefas, Microsoft](https://learn.microsoft.com/pt-br/windows/win32/api/shobjidl_core/nf-shobjidl_core-setcurrentprocessexplicitappusermodelid) · [Bandeja do sistema, Qt](https://doc.qt.io/qt-6/qsystemtrayicon.html)

### Sincronização do `.lnk` no Windows

1. Renderize a variante para `.ico` com transparência e vários tamanhos. A Plataforma usa Pillow para o formato ICO e `QSaveFile` para completar a gravação antes de disponibilizar o caminho. Os arquivos ficam em `configuracoes/icones`.
2. Derive o nome do arquivo do SHA-256 do SVG recolorido. A Plataforma usa os primeiros 16 caracteres. Selecionar outra variante produz outro caminho, o que evita reutilizar a imagem da variante anterior no cache do Explorer. Voltar à mesma paleta reutiliza o arquivo. Mantenha os `.ico` em uma pasta persistente enquanto os atalhos apontarem para eles.
3. Localize a área de trabalho do usuário com `QStandardPaths.DesktopLocation`. Abra com `WScript.Shell` os `.lnk` encontrados no primeiro nível da pasta e compare `TargetPath` com o caminho absoluto do inicializador do aplicativo. Para a Plataforma, o destino é `Iniciar.cmd`. Quando o destino corresponder, altere `IconLocation` para `caminho_do_ico,0` e salve. O destino, os argumentos e o diretório de trabalho continuam com os valores existentes.
4. Avise o Explorer da alteração do item com `SHChangeNotify`, usando `SHCNE_UPDATEITEM` e `SHCNF_PATHW`. Registre falhas em log e mantenha a janela funcional quando a gravação do atalho falhar.
5. Execute a atualização fora do fluxo síncrono da interface. Na Plataforma, `QProcess` executa o PowerShell do Windows. Durante uma atualização em andamento, uma única posição pendente guarda a variante mais recente. Ao terminar a operação atual, o adaptador envia a última variante que ainda precisa ser aplicada.

A implementação cobre os `.lnk` que apontam diretamente para o inicializador na área de trabalho da conta atual. Um atalho cujo destino é `cmd.exe` e que passa o inicializador como argumento precisa de uma regra de identificação própria. Itens fixados na barra de tarefas ficam fora dessa sincronização. A instância de ensaio da Plataforma usa outro diretório de dados e deixa os atalhos da área de trabalho sob responsabilidade da instância de trabalho. [Adaptador Windows da Plataforma](../../../plataforma_admin/app.py) · [Ícone de um Shell Link, Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ishelllinkw-seticonlocation) · [Notificação ao Explorer, Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shchangenotify)

## Como aplicar o Costa Elétrica

Use `modes.dark` e `modes.light` do JSON como paletas prontas. Comece em `default_mode`. Se o aplicativo oferecer edição de cores, conserve `preferences` como valores-base e recalcule os papéis derivados quando o fundo ou o destaque mudar. No sistema da Plataforma, `accent` é o destaque escolhido. `accent_ink` é a cor de destaque já ajustada para texto ou ícones no conteúdo. `accent_text` é a cor de texto sobre um botão preenchido com o destaque. `chrome_accent` se aplica sobre o fundo escuro de navegação. Essas quatro funções precisam de valores próprios mesmo quando algumas cores coincidirem. [Catálogo de temas](../../../plataforma_admin/style_catalog.py) · [Cálculo de contraste e paletas](../../../plataforma_admin/appearance.py)

| Componente | Aplicação do modelo |
|---|---|
| Área de trabalho | `bg` no plano de fundo, `surface` nos painéis, `field` nos campos e `deep` nas áreas mais recuadas |
| Texto e títulos | `text` no conteúdo, `muted` em auxiliares e `accent_ink` em títulos, ícones e indicadores de foco |
| Cabeçalho e navegação | `nav_bg` nos dois modos, `nav_text` no texto, `nav_active` no item ativo e `chrome_accent` no seu contorno |
| Degradê | Faixa horizontal de 3 px sob o cabeçalho, com pêssego `#FFBD80`, rosa `#FF77B0` e violeta `#BDA4FF`. Ao personalizar o destaque, substitua o tom central |
| Cartões e controles | Raio de 14 px nos painéis, 8 px nos controles e 12 px entre cartões. Use `hero_bg` em cartões destacados e `accent_ink` no detalhe superior |
| Faixa de atalhos | `hero_bg`, `hero_text` e `hero_muted`. Quando houver largura, reserve a extremidade direita para a silhueta urbana e o sol listrado |
| Botões e tabelas | Use `accent` com `accent_text` nas ações primárias e `selection` com `selection_text` na seleção. Use `field` e `muted` no cabeçalho da tabela |
| Estados | Mantenha `danger` para erros e o par `last_bg`/`last_text` quando o produto tiver um destaque próprio de última parcela |

Use **Bahnschrift 700** nos títulos e **Segoe UI** no conteúdo, com fonte sem serifa de reserva. A grade do HUB usa quatro colunas quando há largura e adota uma composição compacta em janelas pequenas. O horizonte é um detalhe decorativo e cede espaço aos controles. Em Qt Quick, o componente original desenha a ilustração com os três tons do degradê e usa `deep` para os prédios. A prévia HTML reproduz esses elementos em SVG. [Componente de horizonte em Qt Quick](../../../plataforma_admin/qml/SunsetHorizon.qml)

### Integração por tipo de aplicativo

- **PySide6 com Qt Widgets.** Carregue o JSON no catálogo de temas. Mapeie as cores para os papéis de `QPalette` de janela, texto, controles, seleção e texto selecionado. Use QSS para a faixa do cabeçalho, cantos, estados de foco e fontes. Aplique a paleta à instância de `QApplication` e atualize o ícone no mesmo método que aplica a aparência.
- **PySide6 com Qt Quick.** Exponha a paleta em um `QVariantMap` com sinal de alteração. Vincule as propriedades `color`, `border.color` e `font.family` aos papéis do JSON. Alimente a propriedade do SVG do ícone com os mesmos bytes usados para criar o `QIcon` do Windows.
- **Web.** Converta cada papel em uma variável CSS, como `--bg`, `--surface` e `--accent-ink`, e atualize as variáveis quando o tema mudar. Use o SVG recolorido na marca e no favicon da página. A prévia HTML traz um exemplo de leitura do JSON incorporado e alternância entre modos.

## Conferência antes de entregar a integração

1. Alterne entre dois temas sem fechar a janela. Confira que a forma da marca permanece igual, as cores mudam no cabeçalho, na janela e na bandeja, e que abas, filtros e rascunhos continuam abertos.
2. Feche e reabra o aplicativo. Verifique se o perfil ativo e as configurações por tema foram restaurados. Teste também salvar uma personalização e cancelar outra sem aplicá-la.
3. Teste nomes ou caminhos com espaços e acentos. Use um `.lnk` de ensaio e verifique se o destino, os argumentos e o diretório de trabalho continuam iguais. Inclua um atalho de outro aplicativo na mesma pasta de ensaio e confirme que ele conserva o próprio ícone.
4. Alterne rapidamente entre temas e confira se o atalho termina com a última variante. Se o atalho estiver sem imagem, veja se o caminho de `IconLocation` existe. Se apenas o atalho ficar com a cor anterior, confira o destino do `.lnk` e o log do adaptador.
5. Confira contraste de pelo menos 4,5:1 para texto normal sobre o fundo efetivo e para o símbolo sobre o fundo da marca. Verifique foco por teclado, controles desabilitados, leitura das tabelas e o ícone a 16 px. No modo claro do Costa Elétrica, use `#6A365A` para o destaque que precisa ser lido sobre a área de trabalho.
