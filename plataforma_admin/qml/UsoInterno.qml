import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject usage
    readonly property var theme: usage.theme
    readonly property string section: usage.currentPage
    readonly property bool active: section === "active"
    readonly property bool history: section === "history"
    readonly property bool products: section === "products"
    readonly property bool categories: section === "categories"
    readonly property var itemHeaders: ["Código de barras", "Descrição", "Categoria", "Qtd.", "Lançamento"]
    readonly property var itemWidths: [.20, .34, .17, .08, .21]
    readonly property var metrics: usage.summary
    readonly property real textScale: theme.font_scale / 100
    color: theme.bg
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text
    palette.highlight: theme.selection
    palette.highlightedText: theme.selection_text

    function selected() { return usage.rows[records.selectedRow] }
    function submit() {
        const result = usage.addItem()
        if (result.missing)
            forms.openProduct(result, true)
        else if (result.error) {
            launchError.text = result.error
            if (result.field === "quantity")
                quantity.forceActiveFocus()
            else if (result.field === "description")
                description.forceActiveFocus()
        } else {
            launchError.text = ""
            barcode.forceActiveFocus()
        }
    }
    function enterBarcode() {
        const result = usage.lookup()
        if (result.missing)
            forms.openProduct(result, false)
        else if (result.barcode)
            quantity.forceActiveFocus()
        else
            description.forceActiveFocus()
    }
    function removeRow(index) {
        const record = usage.rows[index]
        if (!record)
            return
        confirm.recordId = record.id
        if (active) {
            confirm.operation = "remove"
            confirm.title = "Confirmar remoção"
            confirm.prompt = "Deseja remover o item selecionado?"
        } else if (products) {
            confirm.operation = "delete"
            confirm.title = "Excluir produto"
            confirm.prompt = "Deseja excluir o cadastro de " + record.description + "?\nCódigo de barras: " +
                record.values[0] + "\n\nA exclusão só será permitida se não houver lançamentos vinculados ao produto."
        } else {
            return
        }
        confirm.open()
    }
    function openSelected(index) {
        const record = usage.rows[index]
        if (products && record)
            forms.openProduct({id: record.id, barcode: record.values[0], description: record.description,
                               category: record.category}, false)
        else if (categories && record)
            forms.openCategory(record)
        else if (history && record)
            usage.selectHistory(record.id)
    }

    Connections {
        target: page.usage
        function onFocus(target) {
            if (target === "barcode")
                barcode.forceActiveFocus()
            else if (target === "search" && search.visible) {
                search.forceActiveFocus()
                search.selectAll()
            }
        }
        function onNotice(title, message) {
            notice.title = title
            notice.prompt = message
            notice.open()
        }
    }

    component Caption: Text {
        color: page.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * page.textScale
        textFormat: Text.PlainText
    }

    UsageForms {
        id: forms
        usage: page.usage
        theme: page.theme
        onRegistered: continueLaunch => {
            if (continueLaunch)
                page.submit()
            else
                quantity.forceActiveFocus()
        }
    }
    Dialog {
        id: notice
        anchors.centerIn: parent
        popupType: Popup.Window
        width: 440
        modal: true
        standardButtons: Dialog.Ok
        property string prompt
        contentItem: Caption { text: notice.prompt; wrapMode: Text.WordWrap }
    }
    Dialog {
        id: confirm
        anchors.centerIn: parent
        popupType: Popup.Window
        width: 440
        modal: true
        standardButtons: Dialog.Yes | Dialog.No
        property string prompt
        property string operation
        property int recordId
        contentItem: Caption { text: confirm.prompt; wrapMode: Text.WordWrap }
        onAccepted: page.usage.confirm(recordId, operation)
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Navigation {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            theme: page.theme
            entries: page.usage.navigation
            onNavigate: key => page.usage.navigate(key)
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            ModuleHeader {
                Layout.fillWidth: true
                theme: page.theme
                title: "Uso interno"
                section: page.usage.navigation.find(entry => entry.active)?.title || ""
                glyph: page.usage.icon("box", page.theme.text)
            }
            ColumnLayout {
                visible: page.section === "overview"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 16
                Caption {
                    text: "Resumo da lista"
                    font.family: page.theme.family
                    font.weight: page.theme.weight
                    font.pointSize: 15 * page.textScale
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: Math.max(1, Math.min(5, Math.floor((width + 12) / 208)))
                    uniformCellWidths: true
                    rowSpacing: 12
                    columnSpacing: 12
                    Repeater {
                        model: [
                            {name: "Lista ativa", value: page.metrics.number},
                            {name: "Lançamentos", value: page.metrics.count},
                            {name: "Quantidade", value: page.metrics.quantity},
                            {name: "Listas fechadas", value: page.metrics.closed},
                            {name: "Dias em aberto", value: page.metrics.age}
                        ]
                        delegate: Rectangle {
                            id: tile
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 104
                            color: page.theme.surface
                            radius: page.theme.panel
                            border.color: page.theme.border
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 4
                                Caption { text: String(tile.modelData.value); font.pointSize: 22 * page.textScale; font.weight: Font.Bold }
                                Caption { text: tile.modelData.name; color: page.theme.muted }
                            }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
            }
            ColumnLayout {
                visible: page.section !== "overview"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 8
                RowLayout {
                    visible: page.active
                    Layout.fillWidth: true
                    ColumnLayout {
                        Caption { text: "Código de barras" }
                        TextField {
                            id: barcode
                            Layout.preferredWidth: 168
                            text: page.usage.draft.barcode
                            Accessible.name: "Código de barras"
                            onTextEdited: page.usage.setDraft("barcode", text)
                            onAccepted: page.enterBarcode()
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Caption { text: "Descrição" }
                        TextField {
                            id: description
                            Layout.fillWidth: true
                            text: page.usage.draft.description
                            Accessible.name: "Descrição"
                            onTextEdited: page.usage.setDraft("description", text)
                            onAccepted: quantity.forceActiveFocus()
                        }
                    }
                    ColumnLayout {
                        Caption { text: "Quantidade" }
                        TextField {
                            id: quantity
                            Layout.preferredWidth: 85
                            text: page.usage.draft.quantity
                            Accessible.name: "Quantidade"
                            inputMethodHints: Qt.ImhFormattedNumbersOnly
                            onTextEdited: page.usage.setDraft("quantity", text)
                            onAccepted: page.submit()
                        }
                    }
                    HubButton {
                        Layout.alignment: Qt.AlignBottom
                        theme: page.theme
                        text: "Adicionar"
                        primary: true
                        onClicked: page.submit()
                    }
                }
                Caption {
                    id: launchError
                    Layout.fillWidth: true
                    visible: page.active && text !== ""
                    color: page.theme.danger
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        id: search
                        Layout.fillWidth: true
                        text: page.usage.query
                        placeholderText: page.active ? "Buscar na lista ativa"
                            : page.history ? "Buscar número, produto ou categoria"
                            : page.products ? "Buscar produto por descrição ou código de barras" : "Buscar categoria"
                        Accessible.name: "Pesquisar"
                        onTextEdited: page.usage.setQuery(text)
                        Keys.onDownPressed: records.focusFirst()
                    }
                    ComboBox {
                        visible: page.products
                        Layout.preferredWidth: 175
                        model: [{id: 0, name: "Todas as categorias"}].concat(page.usage.categories)
                        textRole: "name"
                        valueRole: "id"
                        currentIndex: Math.max(0, indexOfValue(page.usage.categoryFilter))
                        Accessible.name: "Filtrar categoria"
                        onActivated: page.usage.setCategoryFilter(currentValue)
                    }
                    ComboBox {
                        visible: page.categories
                        model: ["Todas", "Ativas", "Inativas"]
                        currentIndex: page.usage.statusFilter
                        Accessible.name: "Situação da categoria"
                        onActivated: page.usage.setStatusFilter(currentIndex)
                    }
                    HubButton {
                        visible: page.products || page.categories
                        theme: page.theme
                        text: page.products ? "Novo produto" : "Nova categoria"
                        primary: true
                        onClicked: page.products ? forms.openProduct({}, false) : forms.openCategory({})
                    }
                    HubButton {
                        visible: page.products || page.categories
                        theme: page.theme
                        text: "Editar"
                        enabled: !!page.selected()
                        onClicked: page.openSelected(records.selectedRow)
                    }
                    HubButton {
                        visible: page.products || page.active
                        theme: page.theme
                        text: page.active ? "Remover selecionado" : "Excluir"
                        enabled: !!page.selected()
                        onClicked: page.removeRow(records.selectedRow)
                    }
                    HubButton {
                        visible: page.categories
                        theme: page.theme
                        text: page.selected()?.active ? "Desativar" : "Reativar"
                        enabled: !!page.selected() && !page.selected().system
                        onClicked: forms.openStatus(page.selected())
                    }
                }
                CmedList {
                    id: records
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: page.history ? 160 : 250
                    theme: page.theme
                    headers: page.active ? page.itemHeaders : page.history ? ["Lista", "Abertura", "Fechamento", "Lançamentos"]
                        : page.products ? ["Código de barras", "Descrição", "Categoria", "Lançamentos", "Qtd. total", "Último uso"]
                        : ["Categoria", "Descrição", "Cor", "Situação", "Produtos"]
                    widths: page.active ? page.itemWidths : page.history ? [.13, .32, .32, .23]
                        : page.products ? [.19, .27, .18, .10, .10, .16] : [.26, .29, .14, .15, .16]
                    rows: page.usage.rows
                    onCopyRequested: value => page.usage.copyBarcode(value)
                    onActivated: index => page.openSelected(index)
                    onRemoveRequested: index => page.removeRow(index)
                    onRowSelected: index => { if (page.history) page.openSelected(index) }
                }
                Caption { visible: page.history; text: "Itens da lista selecionada"; font.weight: Font.DemiBold }
                CmedList {
                    visible: page.history
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: 180
                    theme: page.theme
                    headers: page.itemHeaders
                    widths: page.itemWidths
                    rows: page.usage.details
                    onCopyRequested: value => page.usage.copyBarcode(value)
                }
                RowLayout {
                    visible: page.active
                    Layout.fillWidth: true
                    Caption { Layout.fillWidth: true; text: "Lista " + page.metrics.number + "  ·  aberta em " + page.metrics.opened }
                    HubButton {
                        theme: page.theme
                        text: "Baixar lista"
                        enabled: page.metrics.count > 0
                        onClicked: {
                            confirm.title = "Confirmar baixa"
                            confirm.prompt = "Fechar a Lista " + page.metrics.number + " com " + page.metrics.count + " lançamento(s)?"
                            confirm.recordId = page.metrics.id
                            confirm.operation = "close"
                            confirm.open()
                        }
                    }
                }
            }
        }
    }
}
