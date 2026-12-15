import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

ColumnLayout {
    id: control
    required property QtObject returns
    required property var theme
    signal openDetails(int record)
    readonly property var state: returns.control
    readonly property var reports: [
        {key: "suppliers", label: "Desempenho por fornecedor"},
        {key: "reasons", label: "Ocorrências por motivo"},
        {key: "credit_methods", label: "Recebimentos por forma"},
        {key: "aging", label: "Pendências por idade"}
    ]
    Layout.margins: 16
    spacing: 8

    component Caption: Text {
        color: control.theme.text
        font.pointSize: 10 * control.theme.font_scale / 100
        textFormat: Text.PlainText
    }

    NativeDialogs.FileDialog {
        id: csv
        title: "Exportar relatório"
        fileMode: NativeDialogs.FileDialog.SaveFile
        nameFilters: ["Arquivo CSV (*.csv)"]
        defaultSuffix: "csv"
        onAccepted: control.returns.exportReport(selectedFile)
    }
    Dialog {
        id: restore
        parent: control
        anchors.centerIn: parent
        popupType: Popup.Window
        width: 445
        modal: true
        title: "Restaurar backup"
        standardButtons: Dialog.Yes | Dialog.Cancel
        property string filename
        contentItem: Caption {
            text: "A restauração substituirá os dados atuais pelos dados desta cópia. Antes disso, o programa criará automaticamente um backup do estado atual.\n\nDeseja continuar?"
            wrapMode: Text.WordWrap
        }
        onAccepted: control.returns.backup("restore", filename)
    }
    TabBar {
        id: tabs
        Layout.fillWidth: true
        currentIndex: control.state.tab
        onCurrentIndexChanged: if (control.visible && currentIndex !== control.state.tab)
            control.returns.setControl(currentIndex, control.state.report)
        TabButton { text: "Qualidade dos dados" }
        TabButton { text: "Relatórios" }
        TabButton { text: "Backups" }
    }
    RowLayout {
        visible: tabs.currentIndex === 0
        Caption { Layout.fillWidth: true; text: control.state.quality.length + " pendência(s) encontrada(s)" }
        HubButton { theme: control.theme; text: "Atualizar"; onClicked: control.returns.refresh() }
        HubButton {
            theme: control.theme
            text: "Abrir devolução"
            enabled: !!quality.rows[quality.selectedRow]
            onClicked: control.openDetails(quality.rows[quality.selectedRow].id)
        }
    }
    CmedList {
        id: quality
        visible: tabs.currentIndex === 0
        Layout.fillWidth: true
        Layout.fillHeight: true
        theme: control.theme
        headers: ["Gravidade", "Categoria", "Devolução", "Fornecedor", "Etapa", "Descrição"]
        widths: [.12, .16, .11, .17, .15, .29]
        rows: control.state.quality
        onActivated: index => control.openDetails(rows[index].id)
    }
    RowLayout {
        visible: tabs.currentIndex === 1
        Layout.fillWidth: true
        ComboBox {
            Layout.fillWidth: true
            model: control.reports
            textRole: "label"
            valueRole: "key"
            currentIndex: Math.max(0, indexOfValue(control.state.report))
            onActivated: control.returns.setControl(1, currentValue)
        }
        HubButton { theme: control.theme; text: "Atualizar"; onClicked: control.returns.refresh() }
        HubButton { theme: control.theme; text: "Exportar CSV"; onClicked: csv.open() }
    }
    CmedList {
        visible: tabs.currentIndex === 1
        Layout.fillWidth: true
        Layout.fillHeight: true
        theme: control.theme
        headers: control.state.headers
        widths: Array.from({length: headers.length}, () => 1 / headers.length)
        rows: control.state.reportRows
    }
    RowLayout {
        visible: tabs.currentIndex === 2
        Caption { Layout.fillWidth: true; text: backups.rows.length + " backup(s) disponível(is)" }
        HubButton { theme: control.theme; text: "Criar backup"; primary: true; onClicked: control.returns.backup("create", "") }
        HubButton {
            theme: control.theme
            text: "Validar"
            enabled: !!backups.rows[backups.selectedRow]
            onClicked: control.returns.backup("validate", backups.rows[backups.selectedRow].path)
        }
        HubButton {
            theme: control.theme
            text: "Restaurar"
            enabled: !!backups.rows[backups.selectedRow]
            onClicked: {
                restore.filename = backups.rows[backups.selectedRow].path
                restore.open()
            }
        }
    }
    CmedList {
        id: backups
        visible: tabs.currentIndex === 2
        Layout.fillWidth: true
        Layout.fillHeight: true
        theme: control.theme
        headers: ["Criado em", "Tipo", "Tamanho", "Arquivo"]
        widths: [.20, .22, .15, .43]
        rows: control.state.backups
    }
}
