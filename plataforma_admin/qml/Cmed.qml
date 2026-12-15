import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject cmed
    readonly property var theme: cmed.theme
    readonly property var product: cmed.product
    readonly property real textScale: theme.font_scale / 100
    readonly property url copyIcon: cmed.icon("copy", theme.text)
    color: theme.bg

    Connections {
        target: page.cmed
        function onFocus_query() { query.forceActiveFocus(); query.selectAll() }
        function onFocus_results() { results.focusFirst() }
    }

    component RailButton: Button {
        id: nav
        required property url glyph
        required property string hint
        property bool selected: false
        Layout.preferredWidth: 44
        Layout.preferredHeight: 40
        Accessible.name: hint
        ToolTip.text: hint
        ToolTip.visible: hovered
        ToolTip.delay: 550
        hoverEnabled: true
        padding: 9
        background: Rectangle {
            radius: page.theme.control
            color: nav.selected || nav.hovered ? page.theme.nav_active : "transparent"
            border.width: nav.visualFocus ? 1 : 0
            border.color: page.theme.nav_text
        }
        contentItem: Image { source: nav.glyph; fillMode: Image.PreserveAspectFit }
        Keys.onReturnPressed: clicked()
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            color: page.theme.nav_bg
            Rectangle {
                anchors.right: parent.right
                width: 1
                height: parent.height
                color: page.theme.border
            }
            Flickable {
                id: rail
                anchors.fill: parent
                anchors.margins: 8
                contentWidth: width
                contentHeight: Math.max(height, navigation.implicitHeight)
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ColumnLayout {
                    id: navigation
                    width: rail.width
                    height: rail.contentHeight
                    spacing: 5
                    RailButton {
                        Layout.alignment: Qt.AlignHCenter
                        selected: true
                        hint: "Consultar medicamento"
                        glyph: page.cmed.icon("search", page.theme.nav_active_text)
                        onClicked: query.forceActiveFocus()
                    }
                    Item { Layout.fillHeight: true }
                    Repeater {
                        model: page.cmed.actions
                        delegate: RailButton {
                            required property var modelData
                            Layout.alignment: Qt.AlignHCenter
                            hint: modelData.hint
                            glyph: modelData.icon
                            onClicked: page.cmed.openTool(modelData.key)
                        }
                    }
                }
                ScrollBar.vertical: ScrollBar { width: 4 }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: sectionRow.implicitHeight + 19
                color: page.theme.style === "distrito_neon" ? page.theme.field : page.theme.bg
                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: 1
                    color: page.theme.border
                }
                RowLayout {
                    id: sectionRow
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    anchors.topMargin: 9
                    anchors.bottomMargin: 10
                    spacing: 10
                    Image {
                        Layout.preferredWidth: 24
                        Layout.preferredHeight: 24
                        source: page.cmed.icon("medicine", page.theme.text)
                    }
                    Text {
                        text: "Consulta CMED"
                        color: page.theme.style === "distrito_neon" ? page.theme.accent_ink : page.theme.text
                        font.family: page.theme.family
                        font.weight: page.theme.weight
                        font.pointSize: 16 * page.textScale
                    }
                    Text { text: " / "; color: page.theme.muted; font.pointSize: 10 * page.textScale }
                    Text {
                        Layout.fillWidth: true
                        text: "Consultar medicamento"
                        color: page.theme.muted
                        elide: Text.ElideRight
                        font.pointSize: 10 * page.textScale
                    }
                }
            }
            ScrollView {
                id: viewport
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                contentHeight: Math.max(availableHeight, form.implicitHeight + 32)
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ColumnLayout {
                    id: form
                    x: 16
                    y: 16
                    width: viewport.availableWidth - 32
                    height: viewport.contentHeight - 32
                    spacing: 6

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        TextField {
                            id: query
                            objectName: "cmedSearch"
                            Layout.fillWidth: true
                            Layout.minimumHeight: 46
                            text: page.cmed.queryText
                            placeholderText: "Digite o código de barras, a descrição ou o princípio ativo"
                            Accessible.name: placeholderText
                            color: page.theme.text
                            placeholderTextColor: page.theme.muted
                            selectionColor: page.theme.selection
                            selectedTextColor: page.theme.selection_text
                            font.pointSize: 10 * page.textScale
                            padding: 7
                            onTextEdited: page.cmed.setQuery(text)
                            onAccepted: page.cmed.search()
                            background: Rectangle {
                                color: page.theme.field
                                border.color: query.activeFocus ? page.theme.accent_ink : page.theme.border
                                radius: page.theme.control
                            }
                        }
                        HubButton {
                            objectName: "cmedSubmit"
                            Layout.minimumHeight: 46
                            theme: page.theme
                            primary: true
                            text: "Pesquisar"
                            onClicked: page.cmed.search()
                        }
                    }
                    Text {
                        objectName: "cmedMessage"
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        text: page.cmed.statusText
                        textFormat: Text.PlainText
                        color: page.theme.text
                        wrapMode: Text.WordWrap
                        font.pointSize: 10 * page.textScale
                    }
                    CmedList {
                        id: results
                        objectName: "cmedResults"
                        visible: rows.length > 0
                        Layout.fillWidth: true
                        Layout.preferredHeight: 170
                        theme: page.theme
                        headers: ["Produto", "Princípio ativo", "Apresentação", "Fabricante", "Registro MS"]
                        widths: [.25, .20, .29, .16, .10]
                        rows: page.cmed.results
                        onActivated: index => page.cmed.chooseResult(index)
                    }
                    Rectangle {
                        visible: !!page.product.name
                        Layout.fillWidth: true
                        implicitHeight: details.implicitHeight + 28
                        color: page.theme.surface
                        radius: page.theme.panel
                        border.color: page.theme.border
                        ColumnLayout {
                            id: details
                            anchors.fill: parent
                            anchors.leftMargin: 16
                            anchors.rightMargin: 16
                            anchors.topMargin: 14
                            anchors.bottomMargin: 14
                            spacing: 10
                            CmedField {
                                Layout.fillWidth: true
                                theme: page.theme
                                title: true
                                caption: "Produto"
                                value: page.product.name || ""
                                copyIcon: page.copyIcon
                                onCopyRequested: page.cmed.copyField(caption, value)
                            }
                            CmedField {
                                Layout.fillWidth: true
                                theme: page.theme
                                caption: "Apresentação"
                                value: page.product.presentation || ""
                                copyIcon: page.copyIcon
                                onCopyRequested: page.cmed.copyField(caption, value)
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                columns: width < 588 ? 1 : 2
                                uniformCellWidths: true
                                rowSpacing: 10
                                columnSpacing: 10
                                Repeater {
                                    model: [
                                        {caption: "Fabricante", value: page.product.lab, info: ""},
                                        {caption: "Registro MS", value: page.product.registration, info: ""},
                                        {caption: "PMC", value: page.product.pmc, info: page.product.pmcInfo},
                                        {caption: "PMVG", value: page.product.pmvg, info: page.product.pmvgInfo}
                                    ]
                                    delegate: CmedField {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        theme: page.theme
                                        caption: modelData.caption
                                        value: modelData.value || ""
                                        info: modelData.info || ""
                                        copyIcon: page.copyIcon
                                        onCopyRequested: page.cmed.copyField(caption, value)
                                    }
                                }
                            }
                            HubButton {
                                Layout.alignment: Qt.AlignRight
                                theme: page.theme
                                text: "Copiar resumo"
                                onClicked: page.cmed.copySummary()
                            }
                        }
                    }
                    Text {
                        text: "Últimas pesquisas"
                        color: page.theme.text
                        font.weight: Font.Bold
                        font.pointSize: 12 * page.textScale
                    }
                    CmedList {
                        objectName: "cmedHistory"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 100
                        Layout.preferredHeight: 100
                        theme: page.theme
                        headers: ["Horário", "Produto", "Apresentação", "PMC", "PMVG"]
                        widths: [.13, .30, .31, .13, .13]
                        rows: page.cmed.history
                        onActivated: index => page.cmed.repeatSearch(index)
                    }
                    Text {
                        Layout.fillWidth: true
                        text: "Os valores provêm das tabelas CMED importadas e não substituem a verificação das regras tributárias e comerciais."
                        color: page.theme.text
                        font.pointSize: 10 * page.textScale
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }
    }
}
