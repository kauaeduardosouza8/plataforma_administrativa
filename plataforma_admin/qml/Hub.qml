import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject hub

    readonly property var theme: hub.theme
    readonly property var metrics: hub.layoutFor(width, height, theme.style, hub.searchField.value)
    readonly property real scaleText: theme.font_scale / 100
    readonly property bool sidebar: metrics.sidebar !== ""
    readonly property bool centered: theme.layout === "marquee"
    color: theme.bg
    clip: true

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: page.metrics.dense ? 14 : 20
        anchors.rightMargin: anchors.leftMargin
        anchors.topMargin: page.metrics.dense ? 8 : 18
        anchors.bottomMargin: page.metrics.dense ? 8 : 16
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: page.theme.title
                color: page.theme.style === "distrito_neon" || page.theme.sunset
                    ? page.theme.accent_ink : page.theme.text
                font.family: page.theme.family
                font.weight: page.theme.weight
                font.pointSize: (page.metrics.dense ? 15 : 23) * page.scaleText
                elide: Text.ElideRight
            }
            TextField {
                id: search
                objectName: "hubSearch"
                Layout.preferredWidth: Math.min(300, page.width * 0.41)
                text: page.hub.searchField.value
                placeholderText: "Buscar módulo…"
                Accessible.name: "Buscar módulo"
                color: page.theme.text
                placeholderTextColor: page.theme.muted
                selectionColor: page.theme.selection
                selectedTextColor: page.theme.selection_text
                font.family: "Segoe UI"
                font.pointSize: 10 * page.scaleText
                leftPadding: 7
                rightPadding: clearSearch.visible ? clearSearch.width + 6 : 7
                topPadding: 5
                bottomPadding: 5
                onTextEdited: page.hub.searchField.setText(text)
                onAccepted: page.hub.openFirst()
                background: Rectangle {
                    color: page.theme.field
                    border.color: search.activeFocus ? page.theme.accent_ink : page.theme.border
                    radius: page.theme.control
                }
                HubButton {
                    id: clearSearch
                    theme: page.theme
                    visible: search.text.length > 0
                    text: "×"
                    Accessible.name: "Limpar busca"
                    padding: 0
                    width: 25
                    height: search.height - 4
                    anchors.right: parent.right
                    anchors.rightMargin: 2
                    anchors.verticalCenter: parent.verticalCenter
                    normalBackground: "transparent"
                    onClicked: {
                        page.hub.searchField.setText("")
                        search.forceActiveFocus()
                    }
                }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            columns: page.sidebar ? 2 : 1
            columnSpacing: 12
            rowSpacing: 12

            Rectangle {
                id: welcome
                objectName: "hubWelcome"
                visible: page.metrics.show_shortcuts
                Layout.row: 0
                Layout.column: page.metrics.sidebar === "right" ? 1 : 0
                Layout.fillWidth: !page.sidebar
                Layout.preferredWidth: page.sidebar ? Math.max(208, queuePanel.implicitWidth + 24) : 0
                Layout.alignment: Qt.AlignTop
                implicitHeight: queuePanel.implicitHeight + 12
                radius: page.theme.panel
                color: page.theme.style === "distrito_neon" ? page.theme.field : page.theme.hero_bg
                clip: true

                SunsetHorizon {
                    visible: !!page.theme.sunset && welcome.width >= queueActions.implicitWidth + width + 32
                    anchors.right: parent.right
                    anchors.rightMargin: 12
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: 224
                    colors: page.theme.sunset || []
                    skyline: page.theme.deep
                }

                Canvas {
                    visible: !page.theme.chrome_accent
                    width: 145
                    height: 105
                    anchors.right: parent.right
                    property color ink: page.theme.accent_ink
                    onInkChanged: requestPaint()
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        ctx.translate(0, 5)
                        ctx.fillStyle = ink
                        ctx.globalAlpha = 45 / 255
                        ctx.beginPath()
                        ctx.moveTo(45, 100)
                        ctx.bezierCurveTo(15, 60, 55, 3, 125, 0)
                        ctx.bezierCurveTo(145, 60, 100, 95, 45, 100)
                        ctx.fill()
                        ctx.globalAlpha = 90 / 255
                        ctx.beginPath()
                        ctx.moveTo(50, 100)
                        ctx.bezierCurveTo(4, 100, -9, 70, 0, 42)
                        ctx.bezierCurveTo(35, 40, 65, 65, 50, 100)
                        ctx.fill()
                    }
                }
                ColumnLayout {
                    id: queuePanel
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    anchors.topMargin: 6
                    anchors.bottomMargin: 6
                    spacing: 5
                    Text {
                        visible: page.metrics.large_shortcuts || page.sidebar
                        Layout.fillWidth: true
                        horizontalAlignment: page.centered ? Text.AlignHCenter : Text.AlignLeft
                        text: "Pendências"
                        color: page.theme.hero_text
                        font.family: page.theme.family
                        font.weight: page.theme.weight
                        font.pointSize: 13 * page.scaleText
                    }
                    GridLayout {
                        id: queueActions
                        Layout.alignment: page.centered ? Qt.AlignHCenter : Qt.AlignLeft
                        Layout.fillWidth: page.sidebar
                        columns: page.sidebar ? 1 : 3
                        columnSpacing: 6
                        rowSpacing: 6
                        Repeater {
                            model: page.hub.queues
                            delegate: HubButton {
                                required property var modelData
                                objectName: "hubQueue_" + modelData.key
                                Layout.fillWidth: page.sidebar
                                theme: page.theme
                                text: modelData.title
                                Accessible.name: modelData.accessible
                                ToolTip.text: modelData.tooltip
                                ToolTip.visible: hovered
                                ToolTip.delay: 550
                                alignedLeft: page.sidebar
                                font.family: page.theme.style === "distrito_neon" ? "Consolas" : "Segoe UI"
                                normalBackground: page.theme.layout === "left" ? page.theme.field : page.theme.surface
                                onClicked: page.hub.openQueue(modelData.key)
                            }
                        }
                    }
                }
            }

            GridLayout {
                Layout.row: page.sidebar || !welcome.visible ? 0 : 1
                Layout.column: page.metrics.sidebar === "left" ? 1 : 0
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                columns: page.metrics.columns
                uniformCellWidths: true
                rowSpacing: 12
                columnSpacing: 12
                Repeater {
                    model: page.hub.modules
                    delegate: HubCard {
                        required property var modelData
                        objectName: "hubCard_" + modelData.key
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        theme: page.theme
                        metrics: page.metrics
                        module: modelData
                        summary: page.hub.moduleSummaries[modelData.key]
                        glyph: page.hub.moduleIcons[modelData.key]
                        onClicked: page.hub.openModule(modelData.key)
                    }
                }
            }
        }

        Rectangle {
            objectName: "hubEmpty"
            visible: page.hub.modules.length === 0
            Layout.fillWidth: true
            implicitHeight: notice.implicitHeight + 24
            color: page.theme.surface
            border.color: page.theme.border
            radius: page.theme.panel
            ColumnLayout {
                id: notice
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                anchors.topMargin: 12
                anchors.bottomMargin: 12
                spacing: 6
                Text {
                    text: "Nenhum módulo encontrado"
                    color: page.theme.text
                    font.pointSize: 12 * page.scaleText
                    font.weight: Font.DemiBold
                }
                Text {
                    text: "Busque pelo nome do módulo ou limpe a pesquisa."
                    color: page.theme.muted
                    font.pointSize: 10 * page.scaleText
                }
                HubButton {
                    objectName: "hubClear"
                    text: "Limpar busca"
                    theme: page.theme
                    primary: true
                    onClicked: {
                        page.hub.searchField.setText("")
                        search.forceActiveFocus()
                    }
                }
            }
        }
        Item { Layout.fillHeight: true }
        Text {
            objectName: "hubHint"
            visible: !page.metrics.dense
            text: "Ctrl+Tab · Alternar abas     Ctrl+Home · Voltar ao início"
            color: page.theme.muted
            font.pointSize: 10 * page.scaleText
        }
    }
}
