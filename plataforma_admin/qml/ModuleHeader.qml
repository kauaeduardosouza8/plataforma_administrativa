import QtQuick
import QtQuick.Layouts

Rectangle {
    id: header
    required property var theme
    required property string title
    required property string section
    required property url glyph
    property string trailing
    property alias actions: extra.data
    readonly property real textScale: theme.font_scale / 100
    readonly property bool accentTitle: theme.style === "distrito_neon" || !!theme.sunset
    implicitHeight: items.implicitHeight + 19
    color: theme.style === "distrito_neon" ? theme.field : theme.bg
    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: header.theme.sunset ? header.theme.accent_ink : header.theme.border
    }
    RowLayout {
        id: items
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.topMargin: 9
        anchors.bottomMargin: 10
        spacing: 10
        Image {
            Layout.preferredWidth: 24
            Layout.preferredHeight: 24
            source: header.glyph
        }
        Text {
            text: header.title
            textFormat: Text.PlainText
            color: header.accentTitle ? header.theme.accent_ink : header.theme.text
            font.family: header.theme.family
            font.weight: header.theme.weight
            font.pointSize: 16 * header.textScale
        }
        Text { text: " / "; color: header.theme.muted; font.pointSize: 10 * header.textScale }
        Text {
            Layout.fillWidth: true
            text: header.section
            textFormat: Text.PlainText
            color: header.theme.muted
            elide: Text.ElideRight
            font.pointSize: 10 * header.textScale
        }
        RowLayout { id: extra }
        Text {
            visible: text !== ""
            text: header.trailing
            color: header.theme.text
            font.pointSize: 10 * header.textScale
        }
    }
}
