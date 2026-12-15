import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject invoices
    readonly property var theme: invoices.theme
    readonly property string section: invoices.currentPage
    readonly property bool companyList: section === "companies"
    readonly property real textScale: theme.font_scale / 100
    readonly property var companyFields: [
        {key: "sacado", title: "Nome do sacado *"}, {key: "codigo_erp", title: "Código ERP *"},
        {key: "cnpj", title: "CNPJ", mask: "00.000.000/0000-00;_"}, {key: "endereco", title: "Endereço"},
        {key: "cidade_estado", title: "Cidade/Estado"}, {key: "cep", title: "CEP", mask: "00000-000;_"},
        {key: "telefone", title: "Telefone"}, {key: "ie", title: "Inscrição Estadual"}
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

    function companyRecord() { return invoices.rows[records.selectedRow] }
    function editCompany(id) {
        companyDialog.companyId = id
        companyDialog.data = id ? invoices.company(id) : ({})
        companyDialog.error = ""
        companyDialog.open()
    }

    component Caption: Text {
        color: page.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * page.textScale
        textFormat: Text.PlainText
    }

    Connections {
        target: page.invoices
        function onFocus_search() { search.forceActiveFocus(); search.selectAll() }
        function onAction(action) {
            if (action === "new")
                page.editCompany(0)
            else if (action === "save" && page.companyList)
                page.editCompany(page.companyRecord()?.id || 0)
            else if (page.section === "invoice")
                invoiceForm.submit()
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
        width: 440
        modal: true
        standardButtons: Dialog.Ok
        property string message
        contentItem: Caption { text: notice.message; wrapMode: Text.WordWrap }
    }
    Dialog {
        id: confirmDelete
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 420
        modal: true
        title: "Excluir convênio"
        standardButtons: Dialog.Yes | Dialog.No
        property var record
        contentItem: Caption {
            wrapMode: Text.WordWrap
            text: "Excluir '" + (confirmDelete.record?.values[0] || "") + "'?\n\nAs faturas já geradas permanecerão no histórico."
        }
        onAccepted: if (record) page.invoices.deleteCompany(record.id)
    }
    Dialog {
        id: companyDialog
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 660
        modal: true
        title: companyId ? "Editar convênio" : "Novo cadastro"
        property int companyId: 0
        property var data: ({})
        property string error
        contentItem: ColumnLayout {
            spacing: 8
            Caption {
                text: companyDialog.companyId ? "Editar cadastro da empresa" : "Cadastrar nova empresa"
                font.pointSize: 15 * page.textScale
                font.weight: Font.DemiBold
            }
            Caption {
                Layout.fillWidth: true
                text: "Os dados serão padronizados ao salvar. O ciclo define os dias das vendas e o vencimento no mês seguinte à emissão."
                wrapMode: Text.WordWrap
                color: page.theme.muted
            }
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                Repeater {
                    id: fields
                    model: page.companyFields
                    delegate: RowLayout {
                        required property var modelData
                        property alias value: field.text
                        Layout.columnSpan: 2
                        Layout.fillWidth: true
                        Caption { Layout.preferredWidth: 160; text: parent.modelData.title }
                        TextField {
                            id: field
                            Layout.fillWidth: true
                            text: companyDialog.data[parent.modelData.key] || ""
                            inputMask: parent.modelData.mask || ""
                            Accessible.name: parent.modelData.title
                        }
                    }
                }
                Caption { text: "Ciclo mensal *" }
                RowLayout {
                    Caption { text: "Do dia" }
                    SpinBox { id: start; from: 1; to: 31; value: companyDialog.data.periodo_dia_inicio || 1 }
                    Caption { text: "ao dia" }
                    SpinBox { id: end; from: 1; to: 31; value: companyDialog.data.periodo_dia_fim || 31 }
                    Caption { text: "vence dia" }
                    SpinBox { id: due; from: 1; to: 31; value: companyDialog.data.vencimento_dia || 10 }
                }
            }
            Caption {
                visible: text !== ""
                Layout.fillWidth: true
                text: companyDialog.error
                color: page.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: page.theme; text: "Cancelar"; onClicked: companyDialog.close() }
                HubButton {
                    theme: page.theme
                    text: "Salvar cadastro"
                    primary: true
                    onClicked: {
                        const raw = {periodo_dia_inicio: start.value, periodo_dia_fim: end.value, vencimento_dia: due.value}
                        for (let index = 0; index < fields.count; index++)
                            raw[page.companyFields[index].key] = fields.itemAt(index).value
                        companyDialog.error = page.invoices.saveCompany(companyDialog.companyId, raw)
                        if (!companyDialog.error)
                            companyDialog.close()
                    }
                }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Navigation {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            theme: page.theme
            entries: page.invoices.navigation
            onNavigate: key => page.invoices.navigate(key)
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            ModuleHeader {
                Layout.fillWidth: true
                theme: page.theme
                title: "Faturas"
                section: page.invoices.navigation.find(entry => entry.active)?.title || ""
                glyph: page.invoices.icon("receipt", page.theme.text)
            }
            FaturasForm {
                id: invoiceForm
                visible: page.section === "invoice"
                Layout.fillWidth: true
                Layout.fillHeight: true
                invoices: page.invoices
                theme: page.theme
            }
            ColumnLayout {
                visible: page.companyList || page.section === "history"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 8
                Caption {
                    text: page.companyList ? "Selecione um cadastro para editar ou crie uma nova empresa em uma tela dedicada."
                                           : "Consulte as novas emissões e os documentos legados preservados."
                    Layout.fillWidth: true
                    color: page.theme.muted
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    visible: page.companyList
                    HubButton { theme: page.theme; text: "Novo cadastro"; primary: true; onClicked: page.editCompany(0) }
                    HubButton {
                        theme: page.theme
                        text: "Editar"
                        enabled: !!page.companyRecord()
                        onClicked: page.editCompany(page.companyRecord().id)
                    }
                    HubButton {
                        theme: page.theme
                        text: "Excluir selecionado"
                        enabled: !!page.companyRecord()
                        onClicked: { confirmDelete.record = page.companyRecord(); confirmDelete.open() }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { visible: page.companyList; text: "Pesquisar" }
                    TextField {
                        id: search
                        Layout.fillWidth: true
                        text: page.invoices.query
                        placeholderText: page.companyList ? "Nome, CNPJ ou cidade — Ctrl+F" : "Pesquisar por convênio ou número"
                        Accessible.name: "Pesquisar"
                        onTextEdited: page.invoices.setQuery(text)
                        Keys.onDownPressed: records.focusFirst()
                    }
                    HubButton {
                        visible: !page.companyList
                        theme: page.theme
                        text: "Abrir selecionada"
                        enabled: records.selectedRow >= 0
                        onClicked: page.invoices.openInvoice(records.selectedRow)
                    }
                    HubButton {
                        visible: !page.companyList
                        theme: page.theme
                        text: "Abrir pasta"
                        onClicked: page.invoices.openFolder("output")
                    }
                }
                CmedList {
                    id: records
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    theme: page.theme
                    sortable: true
                    headers: page.companyList ? ["Sacado", "Código ERP", "CNPJ", "Período", "Vencimento"]
                                              : ["Gerada em", "Número", "Sacado", "Valor", "Emissão", "Vencimento", "Situação"]
                    widths: page.companyList ? [.38, .11, .18, .14, .19] : [.15, .13, .29, .11, .10, .11, .11]
                    rows: page.invoices.rows
                    onHeaderClicked: index => page.invoices.sortColumn(index)
                    onActivated: index => {
                        if (!page.companyList)
                            page.invoices.openInvoice(index)
                    }
                    onRemoveRequested: index => {
                        if (page.companyList) {
                            confirmDelete.record = rows[index]
                            confirmDelete.open()
                        }
                    }
                }
            }
            ColumnLayout {
                visible: page.section === "settings"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 16
                spacing: 8
                GroupBox {
                    Layout.fillWidth: true
                    title: "Armazenamento e recuperação"
                    ColumnLayout {
                        anchors.fill: parent
                        Caption {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: "Dados: " + page.invoices.folders.data + "\nBackups: " + page.invoices.folders.backups
                        }
                        RowLayout {
                            HubButton { theme: page.theme; text: "Abrir dados"; onClicked: page.invoices.openFolder("data") }
                            HubButton { theme: page.theme; text: "Abrir backups"; onClicked: page.invoices.openFolder("backups") }
                            HubButton { theme: page.theme; text: "Criar backup agora"; onClicked: page.invoices.backup() }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }
    }
}
