import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

Rectangle {
    id: panel
    required property QtObject appearance
    readonly property var theme: appearance.theme
    readonly property real scaleText: theme.font_scale / 100
    implicitHeight: form.implicitHeight + 24
    color: theme.bg
    Keys.onEscapePressed: appearance.cancel()

    ColorDialog {
        id: picker
        title: "Escolher cor"
        property string fieldKey
        onAccepted: panel.appearance.setColor(fieldKey, String(selectedColor))
    }

    component Caption: Text {
        color: panel.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * panel.scaleText
    }

    ColumnLayout {
        id: form
        anchors.fill: parent
        anchors.margins: 12
        spacing: 6

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 12
            rowSpacing: 6
            Caption { text: "Estilo da interface" }
            ComboBox {
                id: style
                objectName: "appearanceStyle"
                Layout.fillWidth: true
                model: panel.appearance.styles
                textRole: "title"
                valueRole: "key"
                currentIndex: indexOfValue(panel.appearance.selectedStyle)
                Accessible.name: "Estilo da interface"
                font.pointSize: 10 * panel.scaleText
                palette.base: panel.theme.surface
                palette.text: panel.theme.text
                palette.button: panel.theme.field
                palette.buttonText: panel.theme.text
                onActivated: panel.appearance.selectStyle(currentValue)
            }
            Item {}
            Caption {
                Layout.fillWidth: true
                text: style.model[style.currentIndex]?.description || ""
                color: panel.theme.muted
                wrapMode: Text.WordWrap
            }
            Caption { text: "Modo" }
            ComboBox {
                Layout.fillWidth: true
                model: ["Escuro", "Claro"]
                currentIndex: panel.appearance.dark ? 0 : 1
                Accessible.name: "Modo"
                font.pointSize: 10 * panel.scaleText
                palette.base: panel.theme.surface
                palette.text: panel.theme.text
                palette.button: panel.theme.field
                palette.buttonText: panel.theme.text
                onActivated: panel.appearance.setDark(currentIndex === 0)
            }
            Caption { text: "Escala das fontes" }
            SpinBox {
                Layout.fillWidth: true
                from: panel.appearance.minimumScale
                to: panel.appearance.maximumScale
                stepSize: 5
                value: panel.appearance.fontScale
                editable: true
                Accessible.name: "Escala das fontes"
                font.pointSize: 10 * panel.scaleText
                textFromValue: value => value + "%"
                valueFromText: text => {
                    const parsed = Number.parseInt(text)
                    return Number.isNaN(parsed) ? panel.appearance.fontScale : parsed
                }
                palette.base: panel.theme.field
                palette.text: panel.theme.text
                palette.button: panel.theme.field
                palette.buttonText: panel.theme.text
                onValueModified: panel.appearance.setScale(value)
            }
            Repeater {
                model: panel.appearance.colorFields
                delegate: RowLayout {
                    required property var modelData
                    Layout.columnSpan: 2
                    Layout.fillWidth: true
                    spacing: 6
                    Caption {
                        Layout.preferredWidth: 122
                        text: parent.modelData.title
                    }
                    TextField {
                        objectName: "appearance_" + parent.modelData.key
                        Layout.preferredWidth: 110
                        text: panel.appearance.preferences[parent.modelData.key]
                        Accessible.name: parent.modelData.title
                        maximumLength: 7
                        padding: 6
                        font.pointSize: 10 * panel.scaleText
                        color: panel.theme.text
                        selectionColor: panel.theme.selection
                        selectedTextColor: panel.theme.selection_text
                        onTextEdited: panel.appearance.setColor(parent.modelData.key, text)
                        background: Rectangle {
                            radius: panel.theme.control
                            border.color: parent.activeFocus ? panel.theme.accent_ink : panel.theme.border
                            color: panel.theme.field
                        }
                    }
                    HubButton {
                        theme: panel.theme
                        text: "Escolher…"
                        onClicked: {
                            picker.fieldKey = parent.modelData.key
                            picker.selectedColor = panel.appearance.preferences[picker.fieldKey]
                            picker.open()
                        }
                    }
                    HubButton {
                        theme: panel.theme
                        text: "Padrão"
                        onClicked: panel.appearance.resetColor(parent.modelData.key)
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 96
            color: panel.appearance.preview.bg
            border.color: panel.appearance.preview.border
            radius: panel.appearance.preview.radius
            Text {
                anchors.fill: parent
                anchors.margins: 14
                verticalAlignment: Text.AlignVCenter
                text: panel.appearance.preview.text
                color: panel.appearance.preview.fg
                font.family: panel.appearance.preview.font
                font.pointSize: 10 * panel.scaleText
            }
        }
        HubButton {
            Layout.fillWidth: true
            theme: panel.theme
            text: "Restaurar as cores padrão deste estilo"
            onClicked: panel.appearance.resetStyle()
        }
        Caption {
            Layout.fillWidth: true
            visible: text !== ""
            text: panel.appearance.message
            wrapMode: Text.WordWrap
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            HubButton {
                objectName: "appearanceSave"
                theme: panel.theme
                text: "Salvar"
                onClicked: panel.appearance.save()
            }
            HubButton {
                theme: panel.theme
                text: "Cancelar"
                onClicked: panel.appearance.cancel()
            }
        }
    }
}
