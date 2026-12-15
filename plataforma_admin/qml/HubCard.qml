import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Button {
    id: card
    required property var theme
    required property var metrics
    required property var module
    required property var summary
    required property url glyph

    readonly property bool themed: theme.layout !== ""
    readonly property bool small: metrics.dense || metrics.folio || (themed && metrics.compact)
    readonly property real scaleText: theme.font_scale / 100
    readonly property bool tight: metrics.dense || (themed && metrics.compact)

    text: module.name
    Accessible.name: "Abrir " + module.name
    Accessible.description: module.description
    ToolTip.visible: hovered
    ToolTip.delay: 550
    ToolTip.text: module.description + "\nClique ou pressione Enter para abrir."
    hoverEnabled: true
    Keys.onReturnPressed: clicked()
    Keys.onEnterPressed: clicked()
    implicitHeight: Math.max(metrics.card_height, contentItem.implicitHeight + topPadding + bottomPadding)
    leftPadding: small ? 12 : 16
    rightPadding: leftPadding
    topPadding: small ? 6 : metrics.compact ? 10 : 16
    bottomPadding: topPadding

    background: Rectangle {
        color: card.down ? card.theme.field
                         : card.hovered || card.visualFocus ? card.theme.hero_bg : card.theme.surface
        radius: card.theme.panel
        border.width: card.theme.layout === "folio" || card.theme.layout === "marquee" ? 0 : 1
        border.color: card.hovered || card.visualFocus ? card.theme.accent_ink : card.theme.border
        Rectangle {
            visible: ["grid", "left"].includes(card.theme.layout)
            x: card.theme.sunset ? card.leftPadding : 0
            width: card.theme.sunset ? 42 : parent.width
            height: card.theme.layout === "left" || card.theme.sunset ? 2 : 1
            color: card.theme.accent_ink
        }
        Rectangle {
            visible: card.theme.layout === "folio" || card.theme.layout === "marquee"
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: card.theme.layout === "marquee" || card.visualFocus ? card.theme.accent_ink : card.theme.border
        }
    }

    contentItem: ColumnLayout {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: card.topPadding
        anchors.leftMargin: card.leftPadding
        anchors.rightMargin: card.rightPadding
        height: implicitHeight
        spacing: card.small ? 4 : card.metrics.compact ? 6 : 10
        RowLayout {
            spacing: card.themed && card.metrics.compact ? 8 : 12
            Image {
                Layout.preferredWidth: card.small ? 24 : 32
                Layout.preferredHeight: Layout.preferredWidth
                source: card.glyph
                sourceSize.width: Math.ceil(Layout.preferredWidth * Screen.devicePixelRatio)
                sourceSize.height: sourceSize.width
            }
            Text {
                Layout.fillWidth: true
                text: card.module.name
                textFormat: Text.PlainText
                color: card.theme.text
                font.family: card.themed ? card.theme.family : "Segoe UI"
                font.pointSize: (card.tight ? 11 : 12) * card.scaleText
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
            }
            Text {
                visible: !card.metrics.minimal
                text: "›"
                color: card.theme.accent_ink
                font.pointSize: 20 * card.scaleText
            }
        }
        Text {
            visible: !card.metrics.compact
            Layout.fillWidth: true
            text: card.module.description
            textFormat: Text.PlainText
            color: card.theme.muted
            font.family: "Segoe UI"
            font.pointSize: 10 * card.scaleText
            wrapMode: Text.WordWrap
        }
        Text {
            visible: !card.metrics.minimal
            Layout.fillWidth: true
            text: card.summary.text
            textFormat: Text.PlainText
            color: card.theme.muted
            font.family: "Segoe UI"
            font.pointSize: (card.metrics.dense ? 9 : 10) * card.scaleText
            wrapMode: Text.WordWrap
            ToolTip.visible: summaryHover.hovered && card.summary.tooltip !== ""
            ToolTip.text: card.summary.tooltip
            ToolTip.delay: 550
            HoverHandler { id: summaryHover }
        }
    }
}
