import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject convenios
    readonly property var theme: convenios.theme
    readonly property bool monthly: convenios.currentPage === "monthly"
    readonly property real textScale: theme.font_scale / 100
    property var saleRow: null
    color: theme.bg
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text
    palette.highlight: theme.selection
    palette.highlightedText: theme.selection_text

    component Caption: Text {
        color: page.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * page.textScale
        textFormat: Text.PlainText
    }

    function customerRow() { return convenios.customers[customers.selectedRow] }

    ConveniosForms { id: forms; convenios: page.convenios; theme: page.theme }
    Connections {
        target: page.convenios
        function onFocus_search() { search.forceActiveFocus(); search.selectAll() }
        function onAction(kind) {
            if (kind === "sale")
                forms.openSale()
            else if (kind === "customer")
                forms.openCustomer({})
            else
                forms.openBalance()
        }
        function onNotice(title, message) {
            notice.title = title
            notice.message = message
            notice.open()
        }
    }

    Dialog {
        id: notice
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 430
        modal: true
        standardButtons: Dialog.Ok
        property string message
        contentItem: Caption { text: notice.message; wrapMode: Text.WordWrap }
    }
    Dialog {
        id: confirm
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 430
        modal: true
        standardButtons: Dialog.Yes | Dialog.No
        property int record
        property string kind
        title: kind === "sale" ? "Excluir venda" : "Desativar funcionário"
        contentItem: Caption {
            text: confirm.kind === "sale"
                ? "Desativar a venda inteira e suas parcelas em todas as competências? O histórico será preservado."
                : "Desativar o funcionário selecionado? O histórico será preservado."
            wrapMode: Text.WordWrap
        }
        onAccepted: {
            page.convenios.remove(record, kind)
            page.saleRow = null
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Navigation {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            theme: page.theme
            entries: page.convenios.navigation
            onNavigate: key => page.convenios.navigate(key)
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            ModuleHeader {
                Layout.fillWidth: true
                theme: page.theme
                title: "Convênios"
                section: page.monthly ? "Competência" : "Funcionários"
                glyph: page.convenios.icon("card", page.theme.text)
                actions: [
                    HubButton { theme: page.theme; text: "Nova venda"; primary: true; onClicked: forms.openSale() }
                ]
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    HubButton {
                        visible: page.monthly
                        theme: page.theme
                        text: "‹"
                        Accessible.name: "Competência anterior"
                        onClicked: { page.saleRow = null; page.convenios.moveMonth(-1) }
                    }
                    TextField {
                        visible: page.monthly
                        Layout.preferredWidth: 95
                        text: page.convenios.monthText
                        Accessible.name: "Competência"
                        placeholderText: "MM/AAAA"
                        onEditingFinished: { page.saleRow = null; page.convenios.setMonth(text) }
                    }
                    HubButton {
                        visible: page.monthly
                        theme: page.theme
                        text: "›"
                        Accessible.name: "Próxima competência"
                        onClicked: { page.saleRow = null; page.convenios.moveMonth(1) }
                    }
                    TextField {
                        id: search
                        Layout.fillWidth: true
                        text: page.convenios.query
                        placeholderText: "Buscar funcionário ou cartão…"
                        Accessible.name: placeholderText
                        onTextEdited: { page.saleRow = null; page.convenios.setQuery(text) }
                    }
                    HubButton {
                        visible: page.monthly
                        theme: page.theme
                        text: "Excluir venda"
                        enabled: !!page.saleRow
                        onClicked: {
                            confirm.record = page.saleRow.sale
                            confirm.kind = "sale"
                            confirm.open()
                        }
                    }
                    HubButton { visible: page.monthly; theme: page.theme; text: "Fechamento"; onClicked: forms.openClosing() }
                    HubButton { visible: !page.monthly; theme: page.theme; text: "Cadastrar"; onClicked: forms.openCustomer({}) }
                    HubButton {
                        visible: !page.monthly
                        theme: page.theme
                        text: "Editar"
                        enabled: !!page.customerRow()
                        onClicked: forms.openCustomer(page.customerRow())
                    }
                    HubButton {
                        visible: !page.monthly
                        theme: page.theme
                        text: "Desativar"
                        enabled: !!page.customerRow()
                        onClicked: {
                            confirm.record = page.customerRow().id
                            confirm.kind = "customer"
                            confirm.open()
                        }
                    }
                }
                RowLayout {
                    visible: page.monthly
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Repeater {
                        id: panels
                        model: page.convenios.entities
                        delegate: ColumnLayout {
                            id: entity
                            required property string modelData
                            required property int index
                            property alias grid: parcels
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.preferredWidth: 1
                            Caption { text: page.convenios.summary[entity.modelData] || entity.modelData }
                            CmedList {
                                id: parcels
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                theme: page.theme
                                headers: page.convenios.compact ? ["✓", "Funcionário", "Parcela", "Nº"] : ["✓", "Funcionário", "Venda", "Parcela", "Nº"]
                                widths: page.convenios.compact ? [.09, .59, .19, .13] : [.08, .48, .16, .16, .12]
                                rows: page.convenios.installments[entity.modelData] || []
                                onRowSelected: index => {
                                    page.saleRow = rows[index]
                                    panels.itemAt(1 - entity.index)?.grid.clearSelection()
                                }
                                onCheckRequested: (id, checked) => page.convenios.check(id, checked)
                            }
                        }
                    }
                }
                CmedList {
                    id: customers
                    visible: !page.monthly
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    theme: page.theme
                    headers: ["Nome", "Cartão", "Empresa", "Acumulado", "Situação"]
                    widths: [.40, .15, .15, .17, .13]
                    rows: page.convenios.customers
                    onActivated: index => forms.openCustomer(rows[index])
                }
                RowLayout {
                    visible: page.monthly
                    Layout.fillWidth: true
                    Caption {
                        Layout.fillWidth: true
                        text: "Bruto: " + (page.convenios.summary.gross || "—") +
                              "     Líquido esperado · " + (page.convenios.summary.rate || "90%") + ": " + (page.convenios.summary.net || "—")
                        wrapMode: Text.WordWrap
                    }
                    HubButton {
                        theme: page.theme
                        text: page.convenios.compact ? "Ver todas as colunas" : "Visão compacta"
                        onClicked: page.convenios.toggleColumns()
                    }
                }
            }
        }
    }
}
