import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: forms
    required property QtObject convenios
    required property var theme
    readonly property real textScale: theme.font_scale / 100

    function openCustomer(record) {
        customer.record = record
        customer.error = ""
        customer.open()
    }
    function openSale() {
        amount.clear()
        installments.value = 1
        firstMonth.text = Qt.formatDate(new Date(), "MM/yyyy")
        saleNotes.clear()
        sale.error = ""
        sale.open()
    }
    function openClosing() {
        closing.data = convenios.closing()
        closing.error = ""
        closing.open()
    }
    function openBalance() {
        balance.data = convenios.balance()
        balance.open()
    }

    component Caption: Text {
        color: forms.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * forms.textScale
        textFormat: Text.PlainText
    }
    component FormDialog: Dialog {
        popupType: Popup.Window
        parent: forms.parent
        anchors.centerIn: parent
        modal: true
        property string error
        palette.window: forms.theme.surface
        palette.windowText: forms.theme.text
        palette.base: forms.theme.field
        palette.text: forms.theme.text
        palette.button: forms.theme.surface
        palette.buttonText: forms.theme.text
    }

    FormDialog {
        id: customer
        title: "Funcionário"
        width: 440
        property var record: ({})
        function save() {
            const result = forms.convenios.saveCustomer(record.id || 0, customerName.text, card.text, entity.currentText, active.checked)
            error = result.error || ""
            if (!error) {
                close()
                if (sale.opened)
                    employee.currentIndex = employee.indexOfValue(result.id)
            }
        }
        onOpened: customerName.forceActiveFocus()
        contentItem: GridLayout {
            columns: 2
            Caption { text: "Nome" }
            TextField {
                id: customerName
                Layout.fillWidth: true
                text: customer.record.name || ""
                Accessible.name: "Nome"
                onAccepted: { card.forceActiveFocus(); card.selectAll() }
            }
            Caption { text: "Cartão" }
            TextField {
                id: card
                Layout.fillWidth: true
                text: customer.record.card || ""
                Accessible.name: "Cartão"
                onAccepted: entity.forceActiveFocus()
            }
            Caption { text: "Empresa" }
            ComboBox {
                id: entity
                Layout.fillWidth: true
                model: forms.convenios.entities
                currentIndex: customer.record.entity === "ENTIDADE B" ? 1 : 0
                Accessible.name: "Empresa"
            }
            Item {}
            CheckBox { id: active; text: "Ativo"; checked: customer.record.active !== false }
            Caption {
                Layout.columnSpan: 2
                Layout.fillWidth: true
                visible: text !== ""
                text: customer.error
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: customer.close() }
                HubButton {
                    theme: forms.theme
                    text: "Salvar"
                    onClicked: {
                        if (customer.record.id && customer.record.entity !== entity.currentText)
                            confirmEntity.open()
                        else
                            customer.save()
                    }
                }
            }
        }
    }

    FormDialog {
        id: confirmEntity
        title: "Alterar empresa"
        width: 440
        standardButtons: Dialog.Yes | Dialog.No
        contentItem: Caption {
            text: "As vendas anteriores permanecerão na empresa histórica. Confirmar a alteração?"
            wrapMode: Text.WordWrap
        }
        onAccepted: customer.save()
    }

    FormDialog {
        id: sale
        title: "Nova venda"
        width: 620
        height: 500
        readonly property var preview: opened
            ? forms.convenios.previewSale(amount.text, installments.value, firstMonth.text) : ({rows: []})
        function save() {
            if (employee.editText !== employee.currentText) {
                error = "Selecione um funcionário cadastrado."
                return
            }
            error = forms.convenios.saveSale(employee.currentValue || 0, amount.text, installments.value,
                                         firstMonth.text, saleNotes.text)
            if (!error)
                close()
        }
        contentItem: ColumnLayout {
            spacing: 8
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                Caption { text: "Funcionário" }
                RowLayout {
                    Layout.fillWidth: true
                    ComboBox {
                        id: employee
                        Layout.fillWidth: true
                        editable: true
                        model: forms.convenios.saleCustomers
                        textRole: "label"
                        valueRole: "id"
                        Accessible.name: "Funcionário"
                        onAccepted: amount.forceActiveFocus()
                    }
                    HubButton { theme: forms.theme; text: "Cadastrar"; onClicked: forms.openCustomer({}) }
                }
                Caption { text: "Empresa" }
                Caption { text: employee.model[employee.currentIndex]?.entity || "" }
                Caption { text: "Valor total" }
                TextField {
                    id: amount
                    Layout.fillWidth: true
                    placeholderText: "0,00"
                    Accessible.name: "Valor total"
                    onAccepted: installments.forceActiveFocus()
                }
                Caption { text: "Parcelas" }
                SpinBox { id: installments; from: 1; to: 600; editable: true; Accessible.name: "Parcelas" }
                Caption { text: "Primeira competência" }
                TextField {
                    id: firstMonth
                    Layout.fillWidth: true
                    placeholderText: "MM/AAAA"
                    Accessible.name: "Primeira competência"
                    onAccepted: saleNotes.forceActiveFocus()
                }
                Caption { text: "Observação" }
                TextField { id: saleNotes; Layout.fillWidth: true; Accessible.name: "Observação"; onAccepted: sale.save() }
            }
            CmedList {
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: forms.theme
                headers: ["Parcela", "Vencimento", "Valor"]
                widths: [.26, .37, .37]
                rows: sale.preview.rows
            }
            Caption {
                Layout.fillWidth: true
                text: sale.error || sale.preview.error || ""
                visible: text !== ""
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: sale.close() }
                HubButton { theme: forms.theme; text: "Salvar"; onClicked: sale.save() }
            }
        }
    }

    FormDialog {
        id: closing
        title: "Fechamento · " + forms.convenios.monthText
        width: 440
        property var data: ({})
        contentItem: GridLayout {
            columns: 2
            Caption { text: "Bruto" }
            Caption { text: closing.data.gross || "" }
            Caption { text: "Taxa líquida (%)" }
            TextField {
                id: netRateField
                Layout.fillWidth: true
                text: closing.data.rate || "90"
                Accessible.name: "Taxa líquida (%)"
            }
            Caption { text: "Líquido esperado" }
            Caption { text: closing.opened ? forms.convenios.expectedForRate(netRateField.text) : (closing.data.net || "") }
            Caption { text: "Valor recebido" }
            TextField {
                id: received
                Layout.fillWidth: true
                text: closing.data.received || ""
                Accessible.name: "Valor recebido"
            }
            Caption { text: "Diferença" }
            Caption { text: closing.opened ? forms.convenios.reconcile(received.text, netRateField.text) : "" }
            Caption { text: "Observação" }
            TextField { id: closingNotes; Layout.fillWidth: true; text: closing.data.notes || ""; Accessible.name: "Observação" }
            Caption {
                Layout.columnSpan: 2
                Layout.fillWidth: true
                visible: text !== ""
                text: closing.error
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: closing.close() }
                HubButton {
                    theme: forms.theme
                    text: "Salvar"
                    onClicked: {
                        closing.error = forms.convenios.saveClosing(received.text, closingNotes.text, netRateField.text)
                        if (!closing.error)
                            closing.close()
                    }
                }
            }
        }
    }

    FormDialog {
        id: balance
        title: "Extrato do saldo"
        width: 760
        height: 480
        property var data: ({})
        contentItem: ColumnLayout {
            Caption { text: "Saldo recalculado: " + (balance.data.total || ""); font.weight: Font.DemiBold }
            CmedList {
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: forms.theme
                headers: ["Competência", "Esperado", "Recebido", "Diferença", "Saldo"]
                widths: [.20, .20, .20, .20, .20]
                rows: balance.data.rows || []
            }
        }
    }
}
