import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ScrollView {
    id: view
    required property QtObject invoices
    required property var theme
    readonly property real textScale: theme.font_scale / 100
    readonly property var draft: invoices.draft
    readonly property bool wide: availableWidth >= 882
    property string error
    clip: true
    contentWidth: availableWidth
    contentHeight: form.implicitHeight + 32
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    function submit() {
        error = invoices.generate()
        if (!error)
            amount.forceActiveFocus()
    }

    component Caption: Text {
        color: view.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * view.textScale
        textFormat: Text.PlainText
    }

    component DateEntry: TextField {
        id: field
        required property string dateKey
        Layout.preferredWidth: 155
        text: view.draft[dateKey]
        maximumLength: 10
        placeholderText: "DD/MM/AAAA"
        inputMethodHints: Qt.ImhDate
        rightPadding: 26
        onEditingFinished: {
            if (dateKey === "issue")
                view.invoices.setIssue(text)
            else
                view.invoices.setField(dateKey, text)
        }
        Button {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 25
            height: field.height
            text: "▾"
            Accessible.name: "Abrir calendário"
            onClicked: {
                const parts = field.text.split("/")
                const candidate = parts.length === 3
                    ? new Date(Number(parts[2]), Number(parts[1]) - 1, Number(parts[0])) : null
                const selected = candidate && candidate.getFullYear() >= 2000 && candidate.getFullYear() <= 2100
                    ? candidate : new Date()
                calendar.target = field
                calendar.month = selected.getMonth()
                calendar.year = selected.getFullYear()
                calendar.open()
            }
        }
    }

    Popup {
        id: calendar
        parent: view
        popupType: Popup.Window
        anchors.centerIn: parent
        width: 280
        modal: true
        property TextField target
        property int month: 0
        property int year: 2026

        function move(direction) {
            const selected = new Date(year, month + direction, 1)
            if (selected.getFullYear() >= 2000 && selected.getFullYear() <= 2100) {
                month = selected.getMonth()
                year = selected.getFullYear()
            }
        }

        contentItem: ColumnLayout {
            RowLayout {
                Layout.fillWidth: true
                HubButton { theme: view.theme; text: "‹"; Accessible.name: "Mês anterior"; onClicked: calendar.move(-1) }
                Caption {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: Qt.locale("pt_BR").standaloneMonthName(calendar.month) + " " + calendar.year
                }
                HubButton { theme: view.theme; text: "›"; Accessible.name: "Próximo mês"; onClicked: calendar.move(1) }
            }
            DayOfWeekRow { Layout.fillWidth: true; locale: Qt.locale("pt_BR") }
            MonthGrid {
                Layout.fillWidth: true
                Layout.preferredHeight: 165
                month: calendar.month
                year: calendar.year
                locale: Qt.locale("pt_BR")
                delegate: Button {
                    required property var model
                    text: String(model.day)
                    opacity: model.month === calendar.month ? 1 : .45
                    onClicked: {
                        const value = Qt.formatDate(model.date, "dd/MM/yyyy")
                        const field = calendar.target
                        if (field.dateKey === "issue")
                            view.invoices.setIssue(value)
                        else
                            view.invoices.setField(field.dateKey, value)
                        calendar.close()
                    }
                }
            }
        }
    }

    ColumnLayout {
        id: form
        width: view.availableWidth - 32
        x: 16
        y: 16
        spacing: 8

        GridLayout {
            Layout.fillWidth: true
            columns: view.wide ? 2 : 1
            columnSpacing: 18
            rowSpacing: 8
            layoutDirection: view.wide && view.theme.style === "atelie" ? Qt.RightToLeft : Qt.LeftToRight
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                GroupBox {
                    Layout.fillWidth: true
                    title: "Convênio"
                    GridLayout {
                        anchors.fill: parent
                        columns: 2
                        rowSpacing: 6
                        Caption { text: "Seleção *" }
                        ComboBox {
                            id: company
                            Layout.fillWidth: true
                            model: view.invoices.companies
                            textRole: "name"
                            valueRole: "id"
                            currentIndex: indexOfValue(view.invoices.companyId)
                            Accessible.name: "Convênio"
                            onActivated: view.invoices.selectCompany(currentValue)
                        }
                        Caption { text: "Dados" }
                        TextEdit {
                            Layout.fillWidth: true
                            readOnly: true
                            selectByMouse: true
                            text: view.invoices.companyPreview
                            textFormat: TextEdit.PlainText
                            color: view.theme.text
                            font.pointSize: 10 * view.textScale
                            wrapMode: TextEdit.Wrap
                        }
                        Caption { text: "Número da fatura *" }
                        TextField {
                            Layout.preferredWidth: 280
                            Layout.maximumWidth: 280
                            Layout.fillWidth: true
                            readOnly: true
                            text: view.draft.number
                            placeholderText: "Preenchido automaticamente pelo convênio"
                            Accessible.name: "Número da fatura"
                        }
                    }
                }
                GroupBox {
                    Layout.fillWidth: true
                    title: "Período e vencimento"
                    GridLayout {
                        anchors.fill: parent
                        columns: 2
                        rowSpacing: 6
                        Caption { text: "Data de emissão *" }
                        DateEntry { dateKey: "issue"; Accessible.name: "Data de emissão" }
                        Caption { text: "Data de vencimento *" }
                        DateEntry { dateKey: "due"; Accessible.name: "Data de vencimento" }
                        Caption { text: "Período *" }
                        RowLayout {
                            DateEntry { dateKey: "start"; Accessible.name: "Início do período" }
                            Caption { text: "até" }
                            DateEntry { dateKey: "end"; Accessible.name: "Fim do período" }
                        }
                    }
                }
                GroupBox {
                    Layout.fillWidth: true
                    title: "Valor da emissão"
                    RowLayout {
                        anchors.fill: parent
                        Caption { text: "Valor *" }
                        TextField {
                            id: amount
                            objectName: "invoiceAmount"
                            Layout.preferredWidth: 220
                            text: view.draft.value
                            Accessible.name: "Valor da emissão"
                            maximumLength: 20
                            inputMethodHints: Qt.ImhFormattedNumbersOnly
                            onTextEdited: view.invoices.setField("value", text)
                            onEditingFinished: view.invoices.formatAmount()
                        }
                        Item { Layout.fillWidth: true }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: !view.wide
                Layout.preferredWidth: view.wide ? 270 : 0
                Layout.alignment: Qt.AlignBottom
                implicitHeight: summary.implicitHeight + 24
                color: view.theme.style === "riviera_1930" ? "#fff6e4" : view.theme.hero_bg
                border.color: view.theme.style === "riviera_1930" ? "#8b6532" : view.theme.border
                radius: view.theme.panel
                ColumnLayout {
                    id: summary
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 14
                    anchors.topMargin: 12
                    anchors.bottomMargin: 12
                    spacing: 8
                    Caption {
                        text: "Conferência da fatura"
                        color: view.theme.style === "riviera_1930" ? "#20382e" : view.theme.hero_text
                        font.family: view.theme.family
                        font.weight: view.theme.weight
                        font.pointSize: 14 * view.textScale
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: view.wide ? 1 : 3
                        uniformCellWidths: true
                        columnSpacing: 12
                        rowSpacing: 8
                        Repeater {
                            model: [
                                {title: "Convênio", value: company.currentText || "Selecione um convênio"},
                                {title: "Número", value: view.draft.number || "—"},
                                {title: "Valor informado", value: view.draft.value || "A informar", amount: true},
                                {title: "Emissão", value: view.draft.issue},
                                {title: "Vencimento", value: view.draft.due},
                                {title: "Período", value: view.draft.start + " a " + view.draft.end}
                            ]
                            delegate: ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                spacing: 3
                                Caption {
                                    text: parent.modelData.title
                                    color: view.theme.style === "riviera_1930" ? "#5e4e36" : view.theme.hero_muted
                                }
                                Caption {
                                    Layout.fillWidth: true
                                    text: parent.modelData.value
                                    color: view.theme.style === "riviera_1930" ? "#20382e" : view.theme.hero_text
                                    font.family: parent.modelData.amount ? view.theme.family : "Segoe UI"
                                    font.pointSize: (parent.modelData.amount ? 21 : 10) * view.textScale
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                }
            }
        }
        Caption {
            Layout.fillWidth: true
            visible: text !== ""
            text: view.error
            color: view.theme.danger
            wrapMode: Text.WordWrap
        }
        RowLayout {
            Layout.fillWidth: true
            HubButton {
                Layout.fillWidth: true
                Layout.minimumHeight: 44
                theme: view.theme
                primary: true
                text: "Gerar documento"
                onClicked: view.submit()
            }
            HubButton { theme: view.theme; text: "Abrir pasta de faturas"; onClicked: view.invoices.openFolder("output") }
        }
        Caption {
            Layout.fillWidth: true
            visible: text !== ""
            text: view.invoices.statusText
            wrapMode: Text.WordWrap
        }
    }
}
