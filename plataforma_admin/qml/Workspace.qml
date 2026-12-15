import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: workspace
    required property QtObject workspace
    readonly property var theme: workspace.workspace.theme
    readonly property real textScale: theme.font_scale / 100
    readonly property bool customChrome: !!theme.chrome_accent
    readonly property var sunset: theme.sunset || []
    readonly property color headerInk: customChrome ? theme.nav_text : theme.text
    implicitHeight: header.implicitHeight + tabStrip.implicitHeight
    color: customChrome ? theme.nav_bg : theme.bg

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: header
            Layout.fillWidth: true
            implicitHeight: headerRow.implicitHeight + 17
            color: workspace.color
            Rectangle {
                width: parent.width
                height: workspace.sunset.length ? 3 : 1
                anchors.bottom: parent.bottom
                color: workspace.theme.style === "distrito_neon" ? workspace.theme.chrome_accent
                       : workspace.customChrome ? workspace.theme.nav_active : workspace.theme.border
                gradient: workspace.sunset.length ? sunsetGradient : null
                Gradient {
                    id: sunsetGradient
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: workspace.sunset[0] || "transparent" }
                    GradientStop { position: 0.5; color: workspace.sunset[1] || "transparent" }
                    GradientStop { position: 1; color: workspace.sunset[2] || "transparent" }
                }
            }
            RowLayout {
                id: headerRow
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                anchors.topMargin: 8
                anchors.bottomMargin: 9
                spacing: 6

                Image {
                    objectName: "quickBrandIcon"
                    Layout.preferredWidth: 28
                    Layout.preferredHeight: 28
                    sourceSize.width: Math.ceil(width * Screen.devicePixelRatio)
                    sourceSize.height: sourceSize.width
                    fillMode: Image.PreserveAspectFit
                    source: Qt.resolvedUrl("../assets/app_icon.svg")
                }
                Text {
                    text: "plataforma administrativa"
                    color: workspace.headerInk
                    font.family: workspace.theme.style === "distrito_neon" ? "Consolas" : "Segoe UI"
                    font.pointSize: 12 * workspace.textScale
                    font.weight: Font.DemiBold
                }
                Text {
                    visible: workspace.width >= 745
                    text: "Área de trabalho"
                    color: workspace.customChrome ? workspace.headerInk : workspace.theme.muted
                    font.family: "Segoe UI"
                    font.pointSize: 10 * workspace.textScale
                    ToolTip.visible: area.hovered
                    ToolTip.text: "Todas as alterações desta versão ficam nas cópias deste projeto."
                    HoverHandler { id: area }
                }
                Item { Layout.fillWidth: true }
                HubButton {
                    objectName: "quickBackup"
                    theme: workspace.theme
                    text: "Backup dos bancos"
                    topPadding: 6
                    bottomPadding: 6
                    onClicked: workspace.workspace.backup()
                }
                Text {
                    text: workspace.workspace.styles.find(style => style.key === workspace.theme.style).name
                    Layout.leftMargin: 8
                    Layout.rightMargin: 8
                    color: workspace.customChrome ? workspace.theme.chrome_accent : workspace.theme.muted
                    font.family: workspace.theme.style === "distrito_neon" ? "Consolas" : "Segoe UI"
                    font.pointSize: 9 * workspace.textScale
                }
                HubButton {
                    id: personalization
                    objectName: "quickPersonalization"
                    theme: workspace.theme
                    normalBackground: workspace.theme.hero_bg
                    text: "Personalização  ▾"
                    Accessible.name: "Personalização da plataforma"
                    ToolTip.text: "Estilo, cores e tamanho do texto de toda a plataforma"
                    ToolTip.visible: hovered && !stylesMenu.opened
                    ToolTip.delay: 550
                    topPadding: 6
                    bottomPadding: 6
                    onClicked: stylesMenu.open()
                    Menu {
                        id: stylesMenu
                        popupType: Popup.Window
                        x: personalization.width - width
                        y: personalization.height
                        width: 220
                        palette.window: workspace.theme.surface
                        palette.text: workspace.theme.text
                        palette.highlight: workspace.theme.selection
                        palette.highlightedText: workspace.theme.selection_text
                        Instantiator {
                            model: workspace.workspace.styles
                            delegate: MenuItem {
                                required property var modelData
                                objectName: "quickStyle_" + modelData.key
                                text: modelData.name
                                checkable: true
                                checked: modelData.key === workspace.theme.style
                                onTriggered: workspace.workspace.chooseStyle(modelData.key)
                            }
                            onObjectAdded: (index, object) => stylesMenu.insertItem(index, object)
                            onObjectRemoved: (index, object) => stylesMenu.removeItem(object)
                        }
                        MenuSeparator {}
                        MenuItem {
                            text: "Cores e aparência…"
                            onTriggered: workspace.workspace.appearance()
                        }
                    }
                }
            }
        }

        ListView {
            id: tabStrip
            objectName: "quickTabs"
            Layout.fillWidth: true
            implicitHeight: Math.max(41, Math.ceil(30 * workspace.textScale) + 11)
            orientation: ListView.Horizontal
            boundsBehavior: Flickable.StopAtBounds
            interactive: false
            clip: true
            model: workspace.workspace.tabs
            spacing: 3
            onModelChanged: {
                const current = model.findIndex(tab => tab.active)
                if (current >= 0)
                    Qt.callLater(positionViewAtIndex, current, ListView.Contain)
            }
            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded; height: 4 }
            delegate: Rectangle {
                id: tab
                required property int index
                required property var modelData
                objectName: "quickTab_" + index
                readonly property color ink: workspace.customChrome
                    ? (modelData.active ? workspace.theme.nav_active_text : workspace.theme.nav_text)
                    : (modelData.active ? workspace.theme.text : workspace.theme.muted)
                y: 3
                height: tabStrip.height - 6
                width: tabRow.implicitWidth + 22
                radius: workspace.theme.control
                color: modelData.active || (workspace.customChrome && tabSelect.hovered)
                    ? (workspace.customChrome ? workspace.theme.nav_active : workspace.theme.hero_bg) : "transparent"
                border.width: modelData.active || tabSelect.visualFocus ? 1 : 0
                border.color: workspace.customChrome ? workspace.theme.chrome_accent : workspace.theme.border

                RowLayout {
                    id: tabRow
                    anchors.fill: parent
                    anchors.leftMargin: 11
                    anchors.rightMargin: 11
                    spacing: 7
                    Button {
                        id: tabSelect
                        text: tab.modelData.title
                        Accessible.name: tab.modelData.tooltip || text
                        ToolTip.visible: hovered && tab.modelData.tooltip !== ""
                        ToolTip.text: tab.modelData.tooltip
                        ToolTip.delay: 550
                        hoverEnabled: true
                        padding: 0
                        background: null
                        onClicked: workspace.workspace.selectTab(tab.index)
                        Keys.onReturnPressed: clicked()
                        contentItem: RowLayout {
                            spacing: 7
                            Image {
                                Layout.preferredWidth: 19
                                Layout.preferredHeight: 19
                                source: tab.modelData.icon
                            }
                            Text {
                                text: tabSelect.text
                                color: tab.ink
                                font.family: "Segoe UI"
                                font.pointSize: 10 * workspace.textScale
                            }
                        }
                        DragHandler {
                            id: tabDrag
                            enabled: tab.modelData.closeable
                            target: null
                            xAxis.enabled: true
                            yAxis.enabled: false
                            property real offset: 0
                            onActiveTranslationChanged: if (active) offset = activeTranslation.x
                            onActiveChanged: {
                                if (active) {
                                    offset = 0
                                    return
                                }
                                if (Math.abs(offset) < 10)
                                    return
                                const x = tab.x + tab.width / 2 + offset
                                let to = tabStrip.indexAt(x, tab.height / 2)
                                if (to < 0)
                                    to = x < tab.x ? 1 : tabStrip.count - 1
                                workspace.workspace.moveTab(tab.index, Math.max(1, to))
                            }
                        }
                    }
                    Button {
                        objectName: "quickClose_" + tab.index
                        visible: tab.modelData.closeable
                        Accessible.name: "Fechar " + tab.modelData.title
                        text: "×"
                        padding: 0
                        hoverEnabled: true
                        implicitWidth: 16
                        implicitHeight: 20
                        contentItem: Text {
                            text: parent.text
                            color: tab.ink
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            font.pointSize: 12 * workspace.textScale
                        }
                        background: Rectangle {
                            radius: 4
                            color: parent.hovered ? workspace.theme.field : "transparent"
                            border.width: parent.visualFocus ? 1 : 0
                            border.color: workspace.theme.accent_ink
                        }
                        onClicked: workspace.workspace.closeTab(tab.index)
                    }
                }
            }
        }
    }
}
