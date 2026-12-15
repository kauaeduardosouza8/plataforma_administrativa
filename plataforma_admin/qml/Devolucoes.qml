import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject returns
    readonly property var theme: returns.theme
    readonly property string section: returns.currentPage
    readonly property bool queue: ["AGUARDANDO_COLETA", "AGUARDANDO_CREDITO", "FINALIZADA"].includes(section)
    readonly property bool control: section === "data_control"
    readonly property bool credit: section === "AGUARDANDO_CREDITO"
    readonly property real textScale: theme.font_scale / 100
    readonly property var fullHeaders: [credit ? "Coleta" : "Cadastro", "Produtos", "Quantidade", "Valor", "Fornecedor",
                                        "Motivo", "Protocolo", "NF origem", "NF devolução"]
    readonly property var registryHeaders: ({
        suppliers: ["Fornecedor", "CNPJ", "Devoluções", "Pendentes", "Valor total"],
        reasons: ["Motivo", "Devoluções", "Pendentes", "Valor total"],
        credit_methods: ["Forma", "Devoluções", "Finalizadas", "Valor recebido", "Último uso"]
    })
    color: theme.bg
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text
    palette.highlight: theme.selection
    palette.highlightedText: theme.selection_text

    function selected() { return returns.rows[records.selectedRow] }
    function uniformWidths(count) { return Array.from({length: count}, () => 1 / count) }
    function newReturn() {
        const options = returns.options
        if (!options.suppliers.length || !options.reasons.length) {
            returns.navigate(!options.suppliers.length ? "suppliers" : "reasons")
            notice.title = "Cadastro necessário"
            notice.message = !options.suppliers.length ? "Cadastre um fornecedor." : "Cadastre um motivo de devolução."
            notice.open()
        } else {
            editor.openRecord(returns.edit(0))
        }
    }
    function editSelected(index) {
        const row = returns.rows[index]
        if (row && queue)
            editor.openRecord(returns.edit(row.id))
        else if (row && !control)
            tools.openRegistry(section, row.id)
    }
    function beginImport() {
        if (!returns.options.reasons.length) {
            returns.navigate("reasons")
            notice.title = "Cadastre um motivo"
            notice.message = "Antes de importar uma devolução, cadastre ao menos um motivo."
            notice.open()
        } else {
            xml.open()
        }
    }
    function removeSelected(action) {
        const row = selected()
        if (!row)
            return
        confirm.operation = action
        confirm.record = row.id
        if (action === "restore") {
            confirm.title = "Retornar para a etapa anterior"
            confirm.prompt = "Deseja retornar esta devolução para a etapa anterior? A correção ficará registrada no histórico."
        } else if (action === "return") {
            const data = returns.edit(row.id)
            confirm.title = "Excluir devolução"
            confirm.prompt = "Excluir definitivamente a devolução #" + row.id + "?\nFornecedor: " + data.supplier_display +
                "\nNF de devolução: " + data.return_invoice + "\nValor: " + data.amount +
                "\n\nSerão apagados os produtos, o histórico de etapas, os dados de coleta e crédito e todos os vínculos desta devolução."
        } else {
            confirm.title = "Excluir cadastro"
            confirm.prompt = "Deseja excluir “" + row.values[0] + "”?"
        }
        confirm.open()
    }

    component Caption: Text {
        color: page.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * page.textScale
        textFormat: Text.PlainText
    }
    Connections {
        target: page.returns
        function onFocus_search() { if (search.visible) { search.forceActiveFocus(); search.selectAll() } }
        function onAction(action) { if (action === "new") page.newReturn(); else page.beginImport() }
        function onNotice(title, message) { notice.title = title; notice.message = message; notice.open() }
    }
    NativeDialogs.FileDialog {
        id: xml
        title: "Selecionar NF-e de devolução"
        currentFolder: page.returns.xmlFolder
        nameFilters: ["Arquivos XML (*.xml)"]
        onAccepted: {
            const data = page.returns.importXml(selectedFile)
            if (data.error || data.duplicate) {
                notice.title = data.duplicate ? "NF-e já cadastrada" : "XML não aceito"
                notice.message = data.error || ("Esta NF-e já pertence à devolução #" + data.duplicate + ".")
                notice.open()
            } else {
                editor.openRecord(data)
            }
        }
    }
    Dialog {
        id: notice
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 450
        modal: true
        standardButtons: Dialog.Ok
        property string message
        contentItem: Caption { text: notice.message; wrapMode: Text.WordWrap }
    }
    Dialog {
        id: confirm
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 465
        modal: true
        standardButtons: Dialog.Yes | Dialog.No
        property int record
        property string operation
        property string prompt
        contentItem: Caption { text: confirm.prompt; wrapMode: Text.WordWrap }
        onAccepted: page.returns.remove(record, operation)
    }
    ReturnEditor { id: editor; returns: page.returns; theme: page.theme }
    ReturnTools { id: tools; returns: page.returns; theme: page.theme }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Navigation {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            theme: page.theme
            entries: page.returns.navigation
            onNavigate: key => page.returns.navigate(key)
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            ModuleHeader {
                Layout.fillWidth: true
                theme: page.theme
                title: "Devoluções"
                section: page.returns.section
                glyph: page.returns.icon("return", page.theme.text)
                actions: [
                    HubButton { theme: page.theme; text: "Importar XML"; onClicked: page.beginImport() },
                    HubButton { theme: page.theme; text: "Nova devolução"; primary: true; onClicked: page.newReturn() }
                ]
            }
            ReturnControl {
                visible: page.control
                Layout.fillWidth: true
                Layout.fillHeight: true
                returns: page.returns
                theme: page.theme
                onOpenDetails: record => tools.openDetails(record)
            }
            ColumnLayout {
                visible: !page.control
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 8
                Caption {
                    visible: page.queue
                    Layout.fillWidth: true
                    color: page.theme.muted
                    text: ["AGUARDANDO_COLETA", "AGUARDANDO_CREDITO", "FINALIZADA"].map(key =>
                        (key === "AGUARDANDO_COLETA" ? "Coleta" : key === "AGUARDANDO_CREDITO" ? "Crédito" : "Finalizadas")
                        + " " + (page.returns.summary[key]?.count || 0)).join("  ·  ")
                }
                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        id: search
                        Layout.fillWidth: true
                        text: page.returns.query
                        placeholderText: page.queue ? "Buscar produto, fornecedor, protocolo ou nota fiscal…" : "Pesquisar cadastro"
                        Accessible.name: placeholderText
                        onTextEdited: page.returns.setQuery(text)
                        Keys.onDownPressed: records.focusFirst()
                    }
                    HubButton {
                        visible: page.queue
                        theme: page.theme
                        text: page.returns.filterValues.count ? "Filtros (" + page.returns.filterValues.count + ")" : "Filtros"
                        onClicked: tools.openFilters()
                    }
                    HubButton {
                        visible: page.queue && page.returns.filterValues.count > 0
                        theme: page.theme
                        text: "Limpar filtros"
                        onClicked: page.returns.clearFilters()
                    }
                    HubButton {
                        visible: !page.queue
                        theme: page.theme
                        primary: true
                        text: "Novo cadastro"
                        onClicked: tools.openRegistry(page.section, 0)
                    }
                    HubButton {
                        visible: !page.queue
                        theme: page.theme
                        text: "Editar"
                        enabled: !!page.selected()
                        onClicked: page.editSelected(records.selectedRow)
                    }
                    HubButton {
                        visible: !page.queue
                        theme: page.theme
                        text: "Excluir"
                        enabled: !!page.selected()
                        onClicked: page.removeSelected(page.section)
                    }
                }
                CmedList {
                    id: records
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: rows.length > 0
                    theme: page.theme
                    headers: !page.queue ? page.registryHeaders[page.section] || []
                        : page.returns.compact ? [page.fullHeaders[0], "Produtos", "Valor", "Fornecedor"] : page.fullHeaders
                    widths: !page.queue ? page.uniformWidths(headers.length)
                        : page.returns.compact ? [.15, .40, .15, .30] : [.10, .25, .07, .10, .14, .11, .07, .08, .08]
                    rows: page.returns.rows
                    sortable: page.queue
                    onHeaderClicked: index => page.returns.sort(page.returns.compact ? [0, 1, 3, 4][index] : index)
                    onActivated: index => page.queue ? tools.openDetails(rows[index].id) : page.editSelected(index)
                    onRemoveRequested: index => page.removeSelected(page.queue ? "return" : page.section)
                }
                Caption {
                    visible: !records.rows.length
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    text: page.queue ? "Nenhuma devolução nesta etapa\nRevise os filtros ou selecione outra etapa na lateral."
                                     : "Nenhum cadastro encontrado"
                }
                RowLayout {
                    visible: page.queue
                    Layout.fillWidth: true
                    Caption { Layout.fillWidth: true; color: page.theme.muted; text: records.rows.length + " registro(s) exibido(s)" }
                    HubButton {
                        theme: page.theme
                        text: page.returns.compact ? "Ver todas as colunas" : "Visão compacta"
                        onClicked: page.returns.toggleColumns()
                    }
                    HubButton {
                        theme: page.theme
                        text: "Detalhes"
                        enabled: !!page.selected()
                        onClicked: tools.openDetails(page.selected().id)
                    }
                    HubButton {
                        id: more
                        theme: page.theme
                        text: "Mais ações  ▾"
                        enabled: !!page.selected()
                        onClicked: actions.open()
                        Menu {
                            id: actions
                            popupType: Popup.Window
                            y: -height
                            MenuItem { text: "Editar"; onTriggered: page.editSelected(records.selectedRow) }
                            MenuItem {
                                text: "Retornar para a etapa anterior"
                                enabled: page.section !== "AGUARDANDO_COLETA"
                                onTriggered: page.removeSelected("restore")
                            }
                            MenuItem { text: "Excluir devolução"; onTriggered: page.removeSelected("return") }
                        }
                    }
                    HubButton {
                        visible: page.section !== "FINALIZADA"
                        theme: page.theme
                        primary: true
                        text: page.credit ? "Registrar crédito" : "Registrar coleta"
                        enabled: !!page.selected()
                        onClicked: tools.openTransition(page.selected().id, page.credit)
                    }
                }
            }
        }
    }
}
