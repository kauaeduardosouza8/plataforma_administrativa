import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

Rectangle {
    id: panel
    required property QtObject tool
    readonly property var theme: tool.theme
    readonly property real scaleText: theme.font_scale / 100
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
        color: panel.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * panel.scaleText
        textFormat: Text.PlainText
    }

    NativeDialogs.FileDialog {
        id: fileDialog
        property string tableKind
        title: "Selecionar " + tableKind
        currentFolder: panel.tool.importFolder
        nameFilters: ["Planilha XLSX (*.xlsx)"]
        onAccepted: panel.tool.importTable(tableKind, selectedFile)
    }

    Dialog {
        id: confirmation
        property string action
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 390
        modal: true
        title: action === "cleanup" ? "Limpeza" : "Otimizar"
        standardButtons: Dialog.Yes | Dialog.No
        onAccepted: panel.tool.maintain(action)
        contentItem: Caption {
            wrapMode: Text.WordWrap
            text: confirmation.action === "cleanup"
                ? "Excluir cache, temporários, logs com mais de 30 dias e backups além dos 5 mais recentes?"
                : "Verificar integridade, criar backup e otimizar o banco?"
        }
    }

    Dialog {
        id: feedback
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 390
        modal: true
        standardButtons: Dialog.Ok
        property string message
        contentItem: Caption { text: feedback.message; wrapMode: Text.WordWrap }
    }

    Connections {
        target: panel.tool
        function onNotify(title, message) {
            feedback.title = title
            feedback.message = message
            feedback.open()
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        Loader {
            Layout.fillWidth: true
            Layout.fillHeight: panel.tool.kind === "storage"
            sourceComponent: panel.tool.kind === "settings" ? taxForm
                           : panel.tool.kind === "tables" ? tablesForm : storageForm
        }
        Item { Layout.fillHeight: true; visible: panel.tool.kind !== "storage" }
        HubButton {
            visible: panel.tool.kind !== "settings"
            Layout.alignment: Qt.AlignRight
            theme: panel.theme
            text: "Fechar"
            onClicked: panel.tool.close()
        }
    }

    Component {
        id: taxForm
        GridLayout {
            columns: 2
            columnSpacing: 12
            rowSpacing: 8
            Caption { text: "UF" }
            ComboBox {
                id: state
                Layout.fillWidth: true
                Accessible.name: "UF"
                model: panel.tool.data.states
                currentIndex: model.indexOf(panel.tool.data.state)
            }
            Caption { text: "ICMS" }
            SpinBox {
                id: rate
                Layout.fillWidth: true
                Accessible.name: "ICMS"
                from: 0
                to: 300
                value: panel.tool.data.rate
                editable: true
                textFromValue: (value, locale) => Number(value / 10).toLocaleString(locale, "f", 1) + " %"
                valueFromText: (text, locale) => {
                    try {
                        return Math.round(Number.fromLocaleString(locale, text.replace("%", "").trim()) * 10)
                    } catch (error) {
                        return rate.value
                    }
                }
            }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton {
                    objectName: "cmedTaxSave"
                    theme: panel.theme
                    text: "Salvar"
                    onClicked: panel.tool.save(state.currentText, rate.value)
                }
                HubButton {
                    theme: panel.theme
                    text: "Cancelar"
                    onClicked: panel.tool.close()
                }
            }
        }
    }

    Component {
        id: tablesForm
        ColumnLayout {
            spacing: 8
            Repeater {
                model: ["PMC", "PMVG"]
                delegate: GroupBox {
                    id: group
                    required property string modelData
                    Layout.fillWidth: true
                    title: "Tabela " + modelData
                    palette.windowText: panel.theme.text
                    RowLayout {
                        anchors.fill: parent
                        Caption {
                            Layout.fillWidth: true
                            text: panel.tool.data[group.modelData]
                            wrapMode: Text.WordWrap
                        }
                        HubButton {
                            theme: panel.theme
                            text: "Atualizar " + group.modelData
                            enabled: !panel.tool.busy
                            onClicked: {
                                fileDialog.tableKind = group.modelData
                                fileDialog.open()
                            }
                        }
                    }
                }
            }
            ProgressBar {
                Layout.fillWidth: true
                from: 0
                to: 100
                value: panel.tool.progress
            }
            Caption {
                Layout.fillWidth: true
                text: panel.tool.message
                wrapMode: Text.WordWrap
            }
        }
    }

    Component {
        id: storageForm
        ColumnLayout {
            spacing: 8
            Caption {
                text: panel.tool.data.summary
                font.pointSize: 18 * panel.scaleText
                font.weight: Font.Bold
            }
            GridLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                columns: 2
                uniformCellWidths: true
                Repeater {
                    model: panel.tool.data.categories
                    delegate: Rectangle {
                        id: tile
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        color: panel.theme.surface
                        radius: panel.theme.panel
                        border.color: panel.theme.border
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            Caption { text: tile.modelData.name }
                            Caption {
                                text: tile.modelData.size
                                font.pointSize: 14 * panel.scaleText
                                font.weight: Font.Bold
                            }
                        }
                    }
                }
            }
            RowLayout {
                HubButton { theme: panel.theme; text: "Recalcular"; onClicked: panel.tool.reload() }
                HubButton {
                    theme: panel.theme
                    text: "Limpeza rápida"
                    onClicked: { confirmation.action = "cleanup"; confirmation.open() }
                }
                HubButton {
                    theme: panel.theme
                    text: "Otimizar banco"
                    onClicked: { confirmation.action = "optimize"; confirmation.open() }
                }
            }
        }
    }
}
