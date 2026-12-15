import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Dialog {
    id: editor
    required property QtObject returns
    required property var theme
    property var record: ({})
    property var products: []
    property int editing: -1
    property string error
    popupType: Popup.Window
    anchors.centerIn: parent
    width: Math.min(900, parent.width - 24)
    height: Math.min(690, parent.height - 16)
    modal: true
    title: record.id ? "Editar devolução" : record.nfe_access_key ? "Conferir NF-e de devolução" : "Nova devolução"
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text

    function openRecord(data) {
        if (!data || !data.registered_on)
            return
        record = data
        products = data.items || []
        amount.text = data.amount || ""
        error = ""
        clearItem()
        open()
    }
    function clearItem() {
        editing = -1
        itemName.clear()
        quantity.clear()
        unit.clear()
        value.clear()
    }
    function addItem() {
        const item = returns.prepareItem(itemName.text, quantity.text, unit.text, value.text)
        error = item.error || ""
        if (!error) {
            const list = products.slice()
            if (editing < 0)
                list.push(item)
            else
                list[editing] = item
            products = list
            amount.text = returns.itemTotal(products)
            clearItem()
            itemName.forceActiveFocus()
        }
    }
    function editItem(index) {
        const item = products[index]
        if (!item)
            return
        editing = index
        itemName.text = item.description
        quantity.text = item.quantity
        unit.text = item.unit || ""
        value.text = item.amount_original || ""
        itemName.forceActiveFocus()
    }
    function removeItem(index) {
        products = products.filter((item, i) => index !== i)
        amount.text = returns.itemTotal(products)
        clearItem()
    }
    function save() {
        if ([itemName.text, quantity.text, unit.text, value.text].some(value => value.trim())) {
            error = "Conclua a inclusão do produto usando o botão Adicionar ou Atualizar produto."
            return
        }
        error = returns.saveReturn(record.id || 0, {
            registered_on: registered.text, supplier_id: supplier.currentValue || 0, reason_id: reason.currentValue || 0,
            protocol: protocol.text, origin_invoice: origin.text, return_invoice: invoice.text,
            notes: notes.text, amount: amount.text, items: products, nfe_access_key: record.nfe_access_key || ""
        })
        if (!error)
            close()
    }

    component Caption: Text {
        color: editor.theme.text
        font.pointSize: 10 * editor.theme.font_scale / 100
        textFormat: Text.PlainText
    }
    component FormField: TextField {
        Layout.fillWidth: true
        font.pointSize: 10 * editor.theme.font_scale / 100
    }

    contentItem: ScrollView {
        id: scroll
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: scroll.availableWidth
            spacing: 8
            GridLayout {
                Layout.fillWidth: true
                columns: 4
                Caption { text: "Data de cadastro" }
                FormField { id: registered; text: editor.record.registered_on || ""; Accessible.name: "Data de cadastro" }
                Caption { text: "Protocolo" }
                FormField { id: protocol; text: editor.record.protocol || ""; Accessible.name: "Protocolo" }
                Caption { text: "Fornecedor *" }
                ComboBox {
                    id: supplier
                    Layout.fillWidth: true
                    model: editor.returns.options.suppliers
                    textRole: "name"
                    valueRole: "id"
                    currentIndex: indexOfValue(editor.record.supplier_id || 0)
                    Accessible.name: "Fornecedor"
                }
                Caption { text: "Motivo *" }
                ComboBox {
                    id: reason
                    Layout.fillWidth: true
                    model: editor.returns.options.reasons
                    textRole: "name"
                    valueRole: "id"
                    currentIndex: indexOfValue(editor.record.reason_id || 0)
                    Accessible.name: "Motivo"
                }
                Caption { text: "NF de origem *" }
                FormField { id: origin; text: editor.record.origin_invoice || ""; Accessible.name: "NF de origem" }
                Caption { text: "NF de devolução *" }
                FormField { id: invoice; text: editor.record.return_invoice || ""; Accessible.name: "NF de devolução" }
            }
            GroupBox {
                title: "Produtos da devolução"
                Layout.fillWidth: true
                ColumnLayout {
                    anchors.fill: parent
                    RowLayout {
                        Layout.fillWidth: true
                        FormField { id: itemName; placeholderText: "Descrição"; Accessible.name: "Descrição do produto" }
                        FormField { id: quantity; Layout.preferredWidth: 80; placeholderText: "Quantidade"; Accessible.name: "Quantidade" }
                        FormField { id: unit; Layout.preferredWidth: 65; placeholderText: "Unidade"; Accessible.name: "Unidade" }
                        FormField { id: value; Layout.preferredWidth: 90; placeholderText: "Valor"; Accessible.name: "Valor do produto"; onAccepted: editor.addItem() }
                        HubButton {
                            theme: editor.theme
                            text: editor.editing < 0 ? "Adicionar produto" : "Atualizar produto"
                            onClicked: editor.addItem()
                        }
                    }
                    CmedList {
                        id: productsList
                        Layout.fillWidth: true
                        Layout.preferredHeight: 145
                        theme: editor.theme
                        headers: ["Produto", "Quantidade", "Unidade", "Valor"]
                        widths: [.52, .17, .14, .17]
                        rows: editor.products.map(item => ({
                            values: [item.description, item.quantity, item.unit || "—", item.amount_original || "—"]
                        }))
                        onActivated: index => editor.editItem(index)
                        onRemoveRequested: index => editor.removeItem(index)
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        HubButton {
                            theme: editor.theme
                            text: "Editar produto"
                            enabled: productsList.selectedRow >= 0 && productsList.selectedRow < editor.products.length
                            onClicked: editor.editItem(productsList.selectedRow)
                        }
                        HubButton {
                            theme: editor.theme
                            text: "Remover produto"
                            enabled: productsList.selectedRow >= 0 && productsList.selectedRow < editor.products.length
                            onClicked: editor.removeItem(productsList.selectedRow)
                        }
                        Item { Layout.fillWidth: true }
                        Caption { text: "Valor total" }
                        TextField { id: amount; Layout.preferredWidth: 120; Accessible.name: "Valor total" }
                    }
                }
            }
            Caption { text: "Observações" }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 65
                TextArea { id: notes; text: editor.record.notes || ""; wrapMode: TextEdit.Wrap; Accessible.name: "Observações" }
            }
            Caption {
                Layout.fillWidth: true
                visible: text !== ""
                text: editor.error
                color: editor.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: editor.theme; text: "Cancelar"; onClicked: editor.close() }
                HubButton { theme: editor.theme; text: "Salvar devolução"; primary: true; onClicked: editor.save() }
            }
        }
    }
}
