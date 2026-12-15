import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

Item {
    id: forms
    required property QtObject usage
    required property var theme
    signal registered(bool continueLaunch)

    function openProduct(record, continueLaunch) {
        product.record = record
        product.continueLaunch = continueLaunch
        product.error = ""
        product.open()
    }
    function openCategory(record) {
        category.record = record
        category.error = ""
        category.open()
    }
    function openStatus(record) {
        statusDialog.record = record
        statusDialog.error = ""
        statusDialog.open()
    }

    component Caption: Text {
        color: forms.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * forms.theme.font_scale / 100
        textFormat: Text.PlainText
    }
    component FormDialog: Dialog {
        popupType: Popup.Window
        parent: forms.parent
        anchors.centerIn: parent
        width: 500
        modal: true
        palette.window: forms.theme.surface
        palette.windowText: forms.theme.text
        palette.base: forms.theme.field
        palette.text: forms.theme.text
        palette.button: forms.theme.surface
        palette.buttonText: forms.theme.text
        property string error
        property var record: ({})
    }

    FormDialog {
        id: product
        title: record.id ? "Editar produto" : record.missing ? "Cadastrar código de barras" : "Novo produto"
        property bool continueLaunch
        contentItem: GridLayout {
            columns: 2
            columnSpacing: 12
            rowSpacing: 8
            Caption { text: "Código de barras" }
            TextField {
                id: barcode
                Layout.fillWidth: true
                text: product.record.barcode || ""
                readOnly: !!product.record.missing
                Accessible.name: "Código de barras"
            }
            Caption { text: "Descrição" }
            TextField {
                id: description
                Layout.fillWidth: true
                text: product.record.description || ""
                Accessible.name: "Descrição"
            }
            Caption { text: "Categoria" }
            RowLayout {
                Layout.fillWidth: true
                ComboBox {
                    id: choice
                    Layout.fillWidth: true
                    model: forms.usage.categories
                    textRole: "name"
                    valueRole: "id"
                    Accessible.name: "Categoria"
                    currentIndex: Math.max(0, indexOfValue(product.record.category || 0))
                }
                HubButton { theme: forms.theme; text: "Nova categoria"; onClicked: forms.openCategory({}) }
            }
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
                HubButton {
                    theme: forms.theme
                    primary: true
                    text: "Salvar produto"
                    onClicked: {
                        const saved = forms.usage.saveProduct(product.record.id || 0, barcode.text,
                                                               description.text, choice.currentValue || 0)
                        product.error = saved.error || ""
                        if (!product.error) {
                            product.close()
                            if (product.record.missing) {
                                forms.usage.setDraft("barcode", saved.barcode)
                                forms.usage.setDraft("description", saved.description)
                                forms.registered(product.continueLaunch)
                            }
                        }
                    }
                }
            }
        }
    }

    NativeDialogs.ColorDialog {
        id: picker
        title: "Escolher cor da categoria"
        onAccepted: category.colorText = selectedColor.toString()
    }
    FormDialog {
        id: category
        title: record.id ? "Editar categoria" : "Nova categoria"
        property string colorText: record.values?.[2] || "#7C808A"
        onOpened: colorText = record.values?.[2] || "#7C808A"
        contentItem: GridLayout {
            columns: 2
            columnSpacing: 12
            rowSpacing: 8
            Caption { text: "Nome" }
            TextField {
                id: name
                Layout.fillWidth: true
                text: category.record.values?.[0] || ""
                Accessible.name: "Nome"
            }
            Caption { text: "Descrição" }
            TextField {
                id: categoryDescription
                Layout.fillWidth: true
                text: category.record.description || ""
                Accessible.name: "Descrição"
            }
            Caption { text: "Cor" }
            RowLayout {
                TextField {
                    id: color
                    text: category.colorText
                    Layout.preferredWidth: 110
                    maximumLength: 7
                    Accessible.name: "Cor"
                    onTextEdited: category.colorText = text
                }
                HubButton {
                    theme: forms.theme
                    text: "Escolher…"
                    onClicked: {
                        if (/^#[0-9a-f]{6}$/i.test(category.colorText))
                            picker.selectedColor = category.colorText
                        picker.open()
                    }
                }
            }
            Caption {
                Layout.columnSpan: 2
                Layout.fillWidth: true
                visible: text !== ""
                text: category.error
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: category.close() }
                HubButton {
                    theme: forms.theme
                    primary: true
                    text: "Salvar categoria"
                    onClicked: {
                        const saved = forms.usage.saveCategory(category.record.id || 0, name.text,
                                                               categoryDescription.text, category.colorText)
                        category.error = saved.error || ""
                        if (!category.error) {
                            category.close()
                            if (product.opened)
                                choice.currentIndex = choice.indexOfValue(saved.id)
                        }
                    }
                }
            }
        }
    }

    FormDialog {
        id: statusDialog
        title: "Confirmar alteração"
        contentItem: ColumnLayout {
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: statusDialog.record.active
                    ? "Desativar “" + (statusDialog.record.values?.[0] || "") + "”" +
                        (statusDialog.record.count ? " e mover " + statusDialog.record.count + " produto(s)?" : "?")
                    : "Reativar a categoria “" + (statusDialog.record.values?.[0] || "") + "”?"
            }
            ComboBox {
                id: replacement
                Layout.fillWidth: true
                visible: statusDialog.record.active && statusDialog.record.count > 0
                model: forms.usage.categories.filter(item => item.id !== statusDialog.record.id)
                textRole: "name"
                valueRole: "id"
                Accessible.name: "Categoria que receberá os produtos"
            }
            Caption {
                Layout.fillWidth: true
                visible: text !== ""
                text: statusDialog.error
                color: forms.theme.danger
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: statusDialog.close() }
                HubButton {
                    theme: forms.theme
                    primary: true
                    text: "Confirmar"
                    enabled: !replacement.visible || replacement.count > 0
                    onClicked: {
                        statusDialog.error = forms.usage.changeCategoryStatus(statusDialog.record.id,
                            !statusDialog.record.active, replacement.visible ? replacement.currentValue : 0)
                        if (!statusDialog.error)
                            statusDialog.close()
                    }
                }
            }
        }
    }
}
