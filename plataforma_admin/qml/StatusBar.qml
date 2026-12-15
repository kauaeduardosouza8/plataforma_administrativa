import QtQuick

Rectangle {
    required property QtObject status
    readonly property var theme: status.theme
    implicitHeight: caption.implicitHeight + 7
    color: theme.bg
    Rectangle { width: parent.width; height: 1; color: parent.theme.border }
    Text {
        id: caption
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        text: parent.status.message
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: parent.theme.muted
        font.pointSize: 9 * parent.theme.font_scale / 100
    }
}
