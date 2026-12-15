import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: field
    required property var theme
    required property string caption
    required property string value
    required property url copyIcon
    property bool title: false
    property string info
    signal copyRequested()

    implicitHeight: fields.implicitHeight + (title ? 0 : 18)
    radius: 6
    color: title ? "transparent" : theme.field
    border.width: title ? 0 : 1
    border.color: theme.border

    ColumnLayout {
        id: fields
        anchors.fill: parent
        anchors.margins: field.title ? 0 : 9
        spacing: 4
        Text {
            visible: !field.title
            text: field.caption
            color: field.theme.muted
            font.pointSize: 10 * field.theme.font_scale / 100
        }
        RowLayout {
            Layout.fillWidth: true
            TextEdit {
                Layout.fillWidth: true
                readOnly: true
                selectByMouse: true
                text: field.value
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                color: field.theme.text
                font.family: field.title ? field.theme.family : "Segoe UI"
                font.weight: field.title ? field.theme.weight : field.info ? Font.Bold : Font.Normal
                font.pointSize: (field.title ? 16 : field.info ? 20 : 10) * field.theme.font_scale / 100
            }
            Button {
                Layout.preferredWidth: 32
                Layout.preferredHeight: 32
                Layout.alignment: Qt.AlignTop
                Accessible.name: "Copiar " + field.caption
                ToolTip.text: Accessible.name
                ToolTip.visible: hovered
                ToolTip.delay: 550
                hoverEnabled: true
                padding: 7
                background: Rectangle {
                    radius: 5
                    color: parent.hovered || parent.visualFocus ? field.theme.hero_bg : "transparent"
                }
                contentItem: Image {
                    source: field.copyIcon
                    fillMode: Image.PreserveAspectFit
                }
                onClicked: field.copyRequested()
            }
        }
        Text {
            visible: field.info !== ""
            text: field.info
            color: field.theme.muted
            font.pointSize: 10 * field.theme.font_scale / 100
        }
    }
}
