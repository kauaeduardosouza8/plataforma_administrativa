import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: forms
    required property QtObject pbms
    required property var theme
    readonly property real textScale: theme.font_scale / 100

    function openQueue() {
        lookup.clear()
        quantity.clear()
        saleDate.text = pbms.today()
        saleNotes.clear()
        queueForm.dateVisible = false
        queueForm.error = ""
        queueForm.refreshProducts()
        queueForm.open()
    }
    function openReceipt(row) {
        receipt.record = row
        receipt.error = ""
        receiptNotes.clear()
        pbms.loadSuppliers()
        supplierChoice.currentIndex = 0
        receipt.open()
    }
    function openProduct() {
        product.error = ""
        for (const field of product.fields)
            field.clear()
        product.open()
    }
    function openSupplier() {
        supplier.error = ""
        supplierName.clear()
        contact.clear()
        supplierNotes.clear()
        supplier.open()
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
        palette.text: forms.theme.text
        palette.base: forms.theme.field
        palette.button: forms.theme.surface
        palette.buttonText: forms.theme.text
    }

    FormDialog {
        id: queueForm
        title: "Adicionar medicamento à fila"
        width: Math.min(860, parent.width - 40)
        height: Math.min(515, parent.height - 30)
        property bool dateVisible: false
        onOpened: lookup.forceActiveFocus()
        onClosed: findDelay.stop()
        function refreshProducts() {
            findDelay.stop()
            forms.pbms.findProducts(lookup.text)
            products.clearSelection()
            products.scrollTop()
        }
        function focusResults() {
            if (findDelay.running)
                refreshProducts()
            if (products.rows.length)
                products.focusFirst()
        }
        function confirm() {
            const row = products.rows[products.selectedRow]
            if (findDelay.running || !row)
                return
            if (!/^[0-9]+$/.test(quantity.text.trim()) || Number(quantity.text) < 1 || Number(quantity.text) > 99999) {
                error = "Digite uma quantidade vendida entre 1 e 99.999."
                quantity.forceActiveFocus()
                return
            }
            if (!dateVisible) {
                dateVisible = true
                error = ""
                saleDate.forceActiveFocus()
                saleDate.selectAll()
                return
            }
            error = forms.pbms.addPending(row.id, quantity.text, saleDate.text, saleNotes.text)
            if (error === "")
                close()
        }
        contentItem: ColumnLayout {
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                TextField {
                    id: lookup
                    objectName: "pbmsProductLookup"
                    Layout.fillWidth: true
                    placeholderText: "Buscar medicamento por descrição, código ou EAN..."
                    Accessible.name: placeholderText
                    onTextEdited: {
                        queueForm.dateVisible = false
                        queueForm.error = ""
                        findDelay.restart()
                    }
                    onAccepted: queueForm.focusResults()
                    Keys.onDownPressed: queueForm.focusResults()
                    Timer { id: findDelay; interval: 250; onTriggered: queueForm.refreshProducts() }
                }
                HubButton { theme: forms.theme; text: "+ Novo Produto"; onClicked: forms.openProduct() }
            }
            CmedList {
                id: products
                objectName: "pbmsProductMatches"
                Layout.fillWidth: true
                Layout.fillHeight: true
                enabled: !findDelay.running
                theme: forms.theme
                headers: ["Descrição"]
                widths: [1]
                rows: forms.pbms.productMatches
                onActivated: index => quantity.forceActiveFocus()
            }
            RowLayout {
                Layout.fillWidth: true
                Caption {
                    Layout.fillWidth: true
                    text: products.rows.length ? products.rows.length + " produto(s) exibido(s)" : "Nenhum produto encontrado"
                }
                HubButton {
                    theme: forms.theme
                    objectName: "pbmsMoreProducts"
                    visible: forms.pbms.moreProductMatches
                    enabled: !findDelay.running
                    text: "Carregar mais produtos"
                    onClicked: forms.pbms.loadMoreProducts()
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Caption { text: "Quantidade vendida" }
                TextField {
                    id: quantity
                    Layout.preferredWidth: 90
                    Accessible.name: "Quantidade vendida"
                    inputMethodHints: Qt.ImhDigitsOnly
                    maximumLength: 5
                    onAccepted: queueForm.confirm()
                }
                Caption { text: "Observações" }
                TextField { id: saleNotes; Layout.fillWidth: true; Accessible.name: "Observações" }
            }
            RowLayout {
                visible: queueForm.dateVisible
                Caption { text: "Data da venda" }
                TextField {
                    id: saleDate
                    Accessible.name: "Data da venda"
                    placeholderText: "DD/MM/AAAA"
                    onAccepted: queueForm.confirm()
                }
            }
            Caption {
                Layout.fillWidth: true
                visible: text !== ""
                text: queueForm.error
                wrapMode: Text.WordWrap
                color: forms.theme.danger
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: queueForm.close() }
                HubButton {
                    theme: forms.theme
                    enabled: !findDelay.running && products.selectedRow >= 0 && products.selectedRow < products.rows.length
                    primary: true
                    text: queueForm.dateVisible ? "Confirmar Lançamento" : "Adicionar à fila"
                    onClicked: queueForm.confirm()
                }
            }
        }
    }

    FormDialog {
        id: receipt
        title: "Registrar recebimento"
        width: 620
        property var record
        function confirm() {
            if (!record)
                return
            if (!supplierChoice.count)
                return
            error = forms.pbms.receive(record.id, supplierChoice.currentValue || 0, receiptNotes.text)
            if (error === "")
                close()
        }
        contentItem: ColumnLayout {
            spacing: 8
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                font.weight: Font.Bold
                text: receipt.record?.description || ""
            }
            Caption { text: receipt.record ? "Quantidade vendida: " + receipt.record.values[1] + " un." : "" }
            Caption { text: receipt.record ? "Data da venda PBM: " + receipt.record.values[0] : "" }
            Caption { text: receipt.record ? receipt.record.values[3] + " dia(s) em espera" : "" }
            Caption { visible: !!receipt.record?.ean; text: "Código de Barras (EAN): " + (receipt.record?.ean || "") }
            Caption { visible: !!receipt.record?.active; text: "Princípio Ativo: " + (receipt.record?.active || "") }
            Caption { visible: !!receipt.record?.manufacturer; text: "Fabricante: " + (receipt.record?.manufacturer || "") }
            Caption { text: "Dados do Recebimento"; font.weight: Font.Bold }
            RowLayout {
                Layout.fillWidth: true
                Caption { text: "Fornecedor / Distribuidor" }
                ComboBox {
                    id: supplierChoice
                    Layout.fillWidth: true
                    model: forms.pbms.supplierChoices
                    textRole: "label"
                    valueRole: "id"
                    Accessible.name: "Fornecedor / Distribuidor"
                }
                HubButton { theme: forms.theme; text: "+ Novo Fornecedor"; onClicked: forms.openSupplier() }
            }
            RowLayout {
                Layout.fillWidth: true
                Caption { text: "Observações (opcional)" }
                TextField {
                    id: receiptNotes
                    Layout.fillWidth: true
                    placeholderText: "Ex: Lote 123456, NF 9876, entrega pontual"
                    onAccepted: receipt.confirm()
                }
            }
            Caption {
                Layout.fillWidth: true
                visible: text !== ""
                text: receipt.error
                wrapMode: Text.WordWrap
                color: forms.theme.danger
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: receipt.close() }
                HubButton {
                    theme: forms.theme
                    text: "Confirmar Recebimento"
                    primary: true
                    enabled: supplierChoice.count > 0
                    onClicked: receipt.confirm()
                }
            }
        }
    }

    FormDialog {
        id: product
        title: "Novo Produto"
        width: 510
        readonly property var fields: [code, ean, description, active, manufacturer, purchase, sale, registration]
        function save() {
            const result = forms.pbms.addProduct({
                code: code.text, ean: ean.text, description: description.text, active: active.text,
                manufacturer: manufacturer.text, registration: registration.text,
                purchase: Number(purchase.text.replace(",", ".")), sale: Number(sale.text.replace(",", "."))
            })
            error = result.error || ""
            if (!error) {
                close()
                if (queueForm.opened) {
                    lookup.text = String(result.code)
                    queueForm.refreshProducts()
                    products.focusFirst()
                    quantity.forceActiveFocus()
                }
            }
        }
        contentItem: GridLayout {
            columns: 2
            Caption { text: "Código" }
            TextField {
                id: code
                Layout.fillWidth: true
                placeholderText: "Automático"
                validator: IntValidator { bottom: 0; top: 999999999 }
            }
            Caption { text: "Código de Barras (EAN)" }
            TextField { id: ean; Layout.fillWidth: true; maximumLength: 14 }
            Caption { text: "Descrição" }
            TextField { id: description; Layout.fillWidth: true }
            Caption { text: "Princípio Ativo" }
            TextField { id: active; Layout.fillWidth: true }
            Caption { text: "Fabricante" }
            TextField { id: manufacturer; Layout.fillWidth: true }
            Caption { text: "Preço Compra" }
            TextField { id: purchase; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
            Caption { text: "Preço Venda" }
            TextField { id: sale; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
            Caption { text: "Registro MS" }
            TextField { id: registration; Layout.fillWidth: true }
            Caption {
                Layout.columnSpan: 2
                Layout.fillWidth: true
                visible: text !== ""
                text: product.error
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: product.close() }
                HubButton { theme: forms.theme; text: "Salvar"; primary: true; onClicked: product.save() }
            }
        }
    }

    FormDialog {
        id: supplier
        title: "Novo Fornecedor"
        width: 480
        function save() {
            const result = forms.pbms.addSupplier(supplierName.text, contact.text, supplierNotes.text)
            error = result.error || ""
            if (!error) {
                close()
                if (receipt.opened)
                    supplierChoice.currentIndex = supplierChoice.indexOfValue(result.id)
            }
        }
        contentItem: GridLayout {
            columns: 2
            Caption { text: "Nome do Fornecedor" }
            TextField { id: supplierName; Layout.fillWidth: true }
            Caption { text: "Contato" }
            TextField { id: contact; Layout.fillWidth: true }
            Caption { text: "Observações" }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 70
                TextArea { id: supplierNotes; wrapMode: TextEdit.Wrap }
            }
            Caption {
                Layout.columnSpan: 2
                Layout.fillWidth: true
                visible: text !== ""
                text: supplier.error
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: supplier.close() }
                HubButton { theme: forms.theme; text: "Salvar"; primary: true; onClicked: supplier.save() }
            }
        }
    }
}
