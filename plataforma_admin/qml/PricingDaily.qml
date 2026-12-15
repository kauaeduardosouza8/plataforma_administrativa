import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

Item {
    id: daily
    required property QtObject pricing
    required property var theme
    readonly property var state: pricing.daily
    readonly property var headers: ["Produto", "Código/GTIN", "NCM", "Custo atual", "Preço sugerido",
                                    "XML de origem", "Situação", "Alertas"]
    readonly property var shown: state.columns.map((enabled, index) => enabled ? index : -1).filter(index => index >= 0)
    property date calendarDate: new Date()
    readonly property int itemId: items.selectedRow < 0 ? 0 : items.rows[items.selectedRow]?.id || 0
    readonly property int documentId: documents.selectedRow < 0 ? 0 : documents.rows[documents.selectedRow]?.id || 0
    readonly property var itemDetails: {
        const selected = state.items.find(item => item.id === itemId)
        return selected ? pricing.details(selected.id) : ({})
    }
    signal message(string title, string text)
    signal confirm(string title, string text, var callback)
    signal resolve(var options, var callback)
    signal exportRequested()

    function selectedDate() {
        const parts = state.date.split("-").map(Number)
        return new Date(parts[0], parts[1] - 1, parts[2])
    }
    function syncCalendar() { calendarDate = selectedDate() }
    Component.onCompleted: syncCalendar()
    onStateChanged: {
        if (state.date !== Qt.formatDate(calendarDate, "yyyy-MM-dd"))
            syncCalendar()
    }
    function selectDate(value) {
        documents.clearSelection()
        items.clearSelection()
        pricing.selectDate(Qt.formatDate(value, "yyyy-MM-dd"))
        if (items.rows.length)
            items.focusFirst()
    }
    function run(action, id, value) {
        const result = pricing.dailyAction(action, id, value)
        if (result)
            message("Controle diário", result)
    }
    function importFiles() { if (!state.finalized) xmlFiles.open() }
    function removeFile() {
        if (!documentId || state.finalized)
            return
        const id = documentId
        const name = documents.rows[documents.selectedRow].values[0]
        confirm("Remover XML", "Remover “" + name + "” e seus produtos da listagem deste dia?",
                () => run("remove", id, ""))
    }
    function showDetails() {
        if (!itemId)
            return
        const d = itemDetails
        const values = [["Código / GTIN", d.code], ["NCM", d.ncm], ["CEST", d.cest], ["CFOP", d.cfop],
                        ["Quantidade", d.quantity], ["Custo bruto unitário", d.cost], ["Crédito de ICMS", d.credit],
                        ["Regra NCM atual", d.rule], ["Perfil fiscal", d.profile], ["Margem alvo", d.margin],
                        ["Custo anterior", d.previousCost], ["Preço anterior", d.previousPrice],
                        ["Preço sugerido", d.suggested], ["Alertas", d.warnings]]
        message(d.title, values.filter(entry => entry[1]).map(entry => entry.join(" · ")).join("\n"))
    }
    function resolveItem() {
        const id = itemId
        if (id && itemDetails.conflicts.length)
            resolve(itemDetails.conflicts, profile => run("resolve", id, profile))
        else
            message("Resolver conflito", "Selecione um produto com conflito fiscal pendente.")
    }

    component Caption: Text {
        color: daily.theme.text
        textFormat: Text.PlainText
        font.pointSize: 10 * daily.theme.font_scale / 100
    }
    FileDialog {
        id: xmlFiles
        title: "Vincular XMLs à data de controle"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Arquivos XML (*.xml)"]
        onAccepted: {
            const files = Array.from(selectedFiles, url => url.toString())
            const result = daily.pricing.previewXml(files)
            if (result.error) {
                daily.message("Nenhum XML disponível", result.error)
                return
            }
            daily.confirm("Confirmar vínculo dos XMLs", Qt.formatDate(daily.selectedDate(), "dd/MM/yyyy") + " · "
                + result.count + " XML(s)\n\n" + result.preview + "\n\nConfirma o vínculo à data selecionada?",
                () => daily.message("XMLs vinculados", daily.pricing.importXml()))
        }
    }
    RowLayout {
        anchors.fill: parent
        spacing: 12
        Rectangle {
            visible: daily.state.sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: Math.max(240, Math.min(315, daily.width * .27))
            radius: daily.theme.panel
            color: daily.theme.deep
            border.color: daily.theme.border
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 7
                Caption { text: "Data da listagem"; font.weight: Font.DemiBold }
                RowLayout {
                    Layout.fillWidth: true
                    HubButton {
                        theme: daily.theme; text: "‹"; Accessible.name: "Mês anterior"
                        onClicked: daily.calendarDate = new Date(month.year, month.month - 1, 1)
                    }
                    Caption {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        text: Qt.locale("pt_BR").standaloneMonthName(month.month) + " " + month.year
                    }
                    HubButton {
                        theme: daily.theme; text: "›"; Accessible.name: "Próximo mês"
                        onClicked: daily.calendarDate = new Date(month.year, month.month + 1, 1)
                    }
                }
                DayOfWeekRow { Layout.fillWidth: true; locale: Qt.locale("pt_BR") }
                MonthGrid {
                    id: month
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(235, daily.height * .43)
                    month: daily.calendarDate.getMonth()
                    year: daily.calendarDate.getFullYear()
                    locale: Qt.locale("pt_BR")
                    delegate: Button {
                        id: day
                        required property var model
                        readonly property string iso: Qt.formatDate(model.date, "yyyy-MM-dd")
                        readonly property string marker: daily.state.markers[iso] || ""
                        text: String(model.day)
                        Accessible.name: Qt.formatDate(model.date, "dd/MM/yyyy")
                        opacity: model.month === month.month ? 1 : .52
                        padding: 0
                        background: Rectangle {
                            radius: daily.theme.control
                            color: day.iso === daily.state.date ? daily.theme.accent
                                 : day.marker === "alert" ? "#C94C4C" : day.marker ? "#5B9BD5"
                                 : day.hovered ? daily.theme.hero_bg : "transparent"
                        }
                        contentItem: Caption {
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                            text: day.text
                            color: day.iso === daily.state.date ? daily.theme.accent_text
                                 : day.marker ? "#18222a" : daily.theme.text
                        }
                        onClicked: daily.selectDate(model.date)
                    }
                }
                Caption { visible: daily.state.documents.length > 0; text: "XMLs importados"; font.weight: Font.DemiBold }
                CmedList {
                    id: documents
                    visible: daily.state.documents.length > 0
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    theme: daily.theme
                    headers: ["Arquivo", "Importado em"]
                    widths: [.59, .41]
                    rows: daily.state.documents
                    onRemoveRequested: daily.removeFile()
                    onActivated: index => daily.message(rows[index].values[0], rows[index].details)
                }
                HubButton {
                    visible: daily.state.documents.length > 0
                    enabled: daily.documentId && !daily.state.finalized
                    theme: daily.theme; text: "Remover XML"
                    onClicked: daily.removeFile()
                }
                Item { visible: !documents.visible; Layout.fillHeight: true }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                HubButton {
                    theme: daily.theme; text: daily.state.sidebar ? "«" : "»"
                    Accessible.name: daily.state.sidebar ? "Recolher painel lateral" : "Mostrar painel lateral"
                    onClicked: daily.pricing.toggleSidebar()
                }
                Caption {
                    Layout.fillWidth: true
                    text: "Data de controle · " + Qt.formatDate(daily.selectedDate(), "dd/MM/yyyy")
                    font.weight: Font.DemiBold
                }
                Caption {
                    visible: daily.state.items.length > 0
                    text: daily.state.documents.length + " XML(s) · " + daily.state.items.length + " produto(s)"
                    color: daily.theme.muted
                }
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                visible: daily.state.items.length > 0
                spacing: 6
                HubButton { theme: daily.theme; text: "Importar XMLs"; enabled: !daily.state.finalized; onClicked: daily.importFiles() }
                HubButton {
                    theme: daily.theme; text: "Atualizar cálculos"; enabled: !daily.state.finalized
                    onClicked: daily.confirm(text, "Atualizar a listagem usando os parâmetros e regras atuais?",
                                            () => daily.run("calculate", 0, ""))
                }
                HubButton { theme: daily.theme; text: "Resolver conflito"; enabled: !daily.state.finalized; onClicked: daily.resolveItem() }
                HubButton { theme: daily.theme; text: "Detalhes do produto"; enabled: !!daily.itemId; onClicked: daily.showDetails() }
                HubButton { theme: daily.theme; text: "Exportar listagem"; primary: true; onClicked: daily.exportRequested() }
                HubButton { theme: daily.theme; text: "Colunas compactas"; onClicked: daily.pricing.compactColumns() }
                HubButton {
                    theme: daily.theme; text: "Colunas"
                    onClicked: columnMenu.open()
                    Menu {
                        id: columnMenu
                        popupType: Popup.Window
                        Repeater {
                            model: daily.headers
                            MenuItem {
                                required property int index
                                required property string modelData
                                text: modelData
                                checkable: true
                                checked: daily.state.columns[index]
                                onTriggered: daily.pricing.toggleColumn(index)
                            }
                        }
                    }
                }
            }
            CmedList {
                id: items
                objectName: "pricingDailyItems"
                visible: rows.length > 0
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: daily.theme
                headers: daily.shown.map(index => daily.headers[index])
                widths: daily.shown.map(index => [.25, .12, .09, .10, .11, .13, .10, .10][index])
                rows: daily.state.items.map(item => ({
                    id: item.id, values: daily.shown.map(index => item.values[index]),
                    badges: daily.shown.includes(6) ? {[daily.shown.indexOf(6)]: item.badges[6]} : {}
                }))
                rowHeight: Math.ceil((daily.pricing.parameters.density === "compact" ? 24 : 34) * daily.theme.font_scale / 100)
                onActivated: daily.showDetails()
            }
            Rectangle {
                visible: !items.visible
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: daily.theme.panel
                color: daily.theme.surface
                border.color: daily.theme.border
                ColumnLayout {
                    anchors.centerIn: parent
                    Caption {
                        Layout.alignment: Qt.AlignHCenter
                        text: daily.state.documents.length ? "Nenhum produto nesta listagem" : "Nenhuma listagem nesta data"
                        font.weight: Font.DemiBold
                    }
                    Caption {
                        Layout.alignment: Qt.AlignHCenter
                        text: daily.state.documents.length ? "Consulte os XMLs importados ou selecione outra data."
                                                         : "Importe os XMLs para iniciar o controle diário."
                        color: daily.theme.muted
                    }
                    HubButton {
                        Layout.alignment: Qt.AlignHCenter
                        visible: !daily.state.finalized
                        theme: daily.theme; text: "Importar XMLs"; primary: true
                        onClicked: daily.importFiles()
                    }
                }
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                visible: !!daily.itemId
                spacing: 8
                Repeater {
                    model: [["Custo bruto unitário", daily.itemDetails.cost],
                            ["Regra NCM atual", daily.itemDetails.rule],
                            ["Preço sugerido", daily.itemDetails.suggested]]
                    Caption {
                        required property var modelData
                        text: modelData[0] + " · " + (modelData[1] || "A calcular")
                        color: daily.theme.muted
                    }
                }
            }
        }
    }
}
