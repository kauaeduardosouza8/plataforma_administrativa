import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject pbms
    readonly property var theme: pbms.theme
    readonly property bool dashboard: pbms.currentPage === "dashboard"
    readonly property int tab: pbms.catalogTab
    readonly property real textScale: theme.font_scale / 100
    readonly property var catalogHeaders: [
        ["Código", "EAN (Barras)", "Descrição / Nome Comercial", "Princípio Ativo", "Fabricante / Laboratório",
         "Preço Compra", "Preço Venda", "Registro MS"],
        ["ID", "Nome do Fornecedor / Distribuidor", "Contato (Tel/E-mail)", "Observações"],
        ["Recebimento", "Venda", "Código", "Medicamento", "Qtd", "Fornecedor", "Espera (dias)", "Observações"]
    ]
    readonly property var catalogWidths: [
        [.08, .13, .26, .12, .13, .10, .10, .08],
        [.08, .34, .22, .36],
        [.12, .11, .08, .24, .06, .15, .09, .15]
    ]
    color: theme.bg
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text
    palette.highlight: theme.selection
    palette.highlightedText: theme.selection_text

    function scrollQueueTop() { queue.scrollTop() }

    function addEntry() {
        if (dashboard)
            forms.openQueue()
        else if (tab === 1)
            forms.openSupplier()
        else if (tab === 0)
            forms.openProduct()
    }

    function selectedRow() {
        return pbms.queueRows[queue.selectedRow]
    }

    function receiveSelected(index) {
        const row = pbms.queueRows[index]
        if (row)
            forms.openReceipt(row)
    }

    function removeSelected(index) {
        const row = pbms.queueRows[index]
        if (row) {
            removeDialog.record = row
            removeDialog.open()
        }
    }

    Connections {
        target: page.pbms
        function onFocus_search() { search.forceActiveFocus(); search.selectAll() }
        function onRequest_dialog(kind) {
            if (kind === "import")
                fileDialog.open()
            else
                page.addEntry()
        }
        function onNotice(title, message) {
            notice.title = title
            notice.message = message
            notice.open()
        }
    }

    component Caption: Text {
        color: page.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * page.textScale
        textFormat: Text.PlainText
    }

    PbmsForms { id: forms; pbms: page.pbms; theme: page.theme }

    NativeDialogs.FileDialog {
        id: fileDialog
        title: "Selecionar Planilha de Produtos PBMS"
        currentFolder: page.pbms.importFolder
        nameFilters: ["Planilhas Excel (*.xlsx *.xlsm)", "Todos os Arquivos (*)"]
        onAccepted: page.pbms.importCatalog(selectedFile)
        onRejected: if (!page.dashboard && page.pbms.hasDefaultImport) fallback.open()
    }
    Dialog {
        id: fallback
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 415
        modal: true
        title: "Importar Planilha Padrão"
        standardButtons: Dialog.Yes | Dialog.No
        contentItem: Caption {
            wrapMode: Text.WordWrap
            text: "Nenhum arquivo foi selecionado. Deseja importar a planilha padrão do projeto?\n\nPRODUTOS-PBMS.xlsx"
        }
        onAccepted: page.pbms.importDefault()
    }
    Dialog {
        id: removeDialog
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 415
        modal: true
        title: "Confirmar Exclusão"
        standardButtons: Dialog.Yes | Dialog.No
        property var record
        contentItem: Caption {
            wrapMode: Text.WordWrap
            text: "Deseja remover «" + (removeDialog.record?.description || "") +
                  "» da fila?\n\nEsta ação não será registrada no histórico de entradas e saídas."
        }
        onAccepted: if (record) page.pbms.remove(record.id)
    }
    Dialog {
        id: notice
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 420
        modal: true
        property string message
        standardButtons: Dialog.Ok
        contentItem: Caption { text: notice.message; wrapMode: Text.WordWrap }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Navigation {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            theme: page.theme
            entries: page.pbms.navigation
            onNavigate: key => page.pbms.navigate(key)
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: section.implicitHeight + 19
                color: page.theme.style === "distrito_neon" ? page.theme.field : page.theme.bg
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: page.theme.border }
                RowLayout {
                    id: section
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    anchors.topMargin: 9
                    anchors.bottomMargin: 10
                    spacing: 10
                    Image {
                        Layout.preferredWidth: 24
                        Layout.preferredHeight: 24
                        source: page.pbms.icon("restock", page.theme.text)
                    }
                    Caption {
                        text: "PBMS"
                        font.family: page.theme.family
                        font.weight: page.theme.weight
                        font.pointSize: 16 * page.textScale
                    }
                    Caption { text: " / "; color: page.theme.muted }
                    Caption {
                        Layout.fillWidth: true
                        text: page.dashboard ? "Aguardando recebimento" : "Catálogo"
                        color: page.theme.muted
                        elide: Text.ElideRight
                    }
                    Caption { text: String(page.pbms.queueTotal) }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 8
                RowLayout {
                    visible: !page.dashboard
                    Layout.fillWidth: true
                    Caption {
                        Layout.fillWidth: true
                        text: "Catálogo de Produtos & Fornecedores"
                        font.pointSize: 13 * page.textScale
                        font.weight: Font.Bold
                        elide: Text.ElideRight
                    }
                    HubButton { theme: page.theme; text: "Importar Planilha XLSX"; onClicked: fileDialog.open() }
                    HubButton { theme: page.theme; text: "+ Novo Produto"; primary: true; onClicked: forms.openProduct() }
                }
                TabBar {
                    visible: !page.dashboard
                    Layout.fillWidth: true
                    currentIndex: page.tab
                    onCurrentIndexChanged: if (!page.dashboard) page.pbms.setCatalogTab(currentIndex)
                    TabButton { text: "Medicamentos" }
                    TabButton { text: "Fornecedores" }
                    TabButton { text: "Recebimentos" }
                }
                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        id: search
                        objectName: "pbmsSearch"
                        Layout.fillWidth: true
                        Layout.minimumHeight: 30
                        text: page.pbms.query
                        placeholderText: page.dashboard ? "Buscar medicamento por descrição, código ou princípio ativo..."
                            : page.tab === 0 ? "Buscar por descrição, princípio ativo, código de barras (EAN) ou código..."
                            : page.tab === 1 ? "Buscar fornecedor por nome ou contato..."
                            : "Buscar recebimento por produto, código, fornecedor ou observação..."
                        Accessible.name: placeholderText
                        onTextEdited: {
                            page.pbms.setQuery(text)
                            if (!page.dashboard)
                                queryDelay.restart()
                        }
                        Keys.onDownPressed: page.dashboard ? queue.focusFirst() : catalog.focusFirst()
                        Keys.onEscapePressed: {
                            page.pbms.setQuery("")
                            page.pbms.refresh()
                        }
                        Timer { id: queryDelay; interval: 250; onTriggered: if (!page.dashboard) page.pbms.refresh() }
                    }
                    HubButton {
                        theme: page.theme
                        text: page.dashboard ? "↻" : "Atualizar"
                        Accessible.name: "Atualizar"
                        onClicked: page.pbms.refresh()
                    }
                    HubButton {
                        visible: page.dashboard
                        theme: page.theme
                        text: "Excluir"
                        enabled: !!page.selectedRow()
                        onClicked: page.removeSelected(queue.selectedRow)
                    }
                    HubButton {
                        visible: page.dashboard
                        theme: page.theme
                        text: "Registrar recebimento →"
                        primary: enabled
                        enabled: !!page.selectedRow()
                        onClicked: page.receiveSelected(queue.selectedRow)
                    }
                    HubButton {
                        visible: page.dashboard || page.tab === 1
                        theme: page.theme
                        text: page.dashboard ? "+ Adicionar" : "+ Novo Fornecedor"
                        primary: !page.dashboard || !page.selectedRow()
                        onClicked: page.addEntry()
                    }
                }
                Caption {
                    visible: text !== ""
                    Layout.fillWidth: true
                    text: page.pbms.errorMessage
                    color: page.theme.danger
                    wrapMode: Text.WordWrap
                }
                CmedList {
                    id: queue
                    objectName: "pbmsQueue"
                    visible: page.dashboard && rows.length > 0
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    theme: page.theme
                    headers: page.pbms.compact ? ["Data Venda", "Qtd", "Medicamento", "Espera", "Código"]
                           : ["Data Venda", "Qtd", "Medicamento", "Espera", "Código", "Princípio Ativo"]
                    widths: page.pbms.compact ? [.14, .07, .55, .11, .13] : [.14, .06, .37, .09, .10, .24]
                    rows: page.pbms.queueRows
                    rowHeight: Math.max(28, Math.ceil(26 * page.textScale))
                    onActivated: index => page.receiveSelected(index)
                    onRemoveRequested: index => page.removeSelected(index)
                }
                Caption {
                    visible: page.dashboard && queue.rows.length === 0 && page.pbms.errorMessage === ""
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    text: page.pbms.query.trim() === "" ? "Fila de reposição vazia\nUse Adicionar para registrar uma reposição."
                          : "Nenhum medicamento encontrado\nRevise a busca para ver mais itens."
                }
                CmedList {
                    id: catalog
                    objectName: "pbmsCatalog"
                    visible: !page.dashboard
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    theme: page.theme
                    headers: page.catalogHeaders[page.tab]
                    widths: page.catalogWidths[page.tab]
                    rows: page.pbms.catalogRows
                    rowHeight: Math.max(28, Math.ceil(26 * page.textScale))
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption {
                        Layout.fillWidth: true
                        color: page.theme.muted
                        text: page.dashboard ? queue.rows.length + (queue.rows.length === 1 ? " medicamento exibido na fila" : " medicamentos exibidos na fila")
                            : page.tab === 2 ? "Recebimentos " + (catalog.rows.length ? page.pbms.historyOffset + 1 : 0) +
                                " a " + (page.pbms.historyOffset + catalog.rows.length)
                            : catalog.rows.length + (page.tab === 0 ? " produto(s) exibido(s)" : " fornecedor(es) cadastrado(s)")
                    }
                    Caption { visible: page.dashboard; text: "Atualização automática 60s"; color: page.theme.muted }
                    HubButton {
                        theme: page.theme
                        visible: page.dashboard && queue.rows.length > 0
                        text: page.pbms.compact ? "Ver todas as colunas" : "Visão compacta"
                        onClicked: page.pbms.toggleColumns()
                    }
                    HubButton {
                        theme: page.theme
                        visible: !page.dashboard && page.tab === 2
                        enabled: page.pbms.historyOffset > 0
                        text: "← Anteriores"
                        onClicked: page.pbms.moreRecords(-1)
                    }
                    HubButton {
                        theme: page.theme
                        visible: !page.dashboard && (page.pbms.more || page.tab === 2)
                        enabled: page.pbms.more
                        text: page.tab === 0 ? "Carregar mais produtos" : page.tab === 1 ? "Carregar mais fornecedores" : "Próximos →"
                        onClicked: page.pbms.moreRecords(1)
                    }
                }
            }
        }
    }
}
