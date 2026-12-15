import QtQuick
import QtQuick.Controls.Basic

Button {
    id: button
    required property var theme
    property bool primary: false
    property bool alignedLeft: false
    property color normalBackground: primary ? theme.accent : theme.surface

    hoverEnabled: true
    leftPadding: 10
    rightPadding: 10
    topPadding: 4
    bottomPadding: 4
    font.family: "Segoe UI"
    font.pointSize: 10 * theme.font_scale / 100
    Keys.onReturnPressed: if (enabled) clicked()
    Keys.onEnterPressed: if (enabled) clicked()

    contentItem: Text {
        text: button.text
        color: !button.enabled ? button.theme.muted
              : button.primary ? button.theme.accent_text : button.theme.text
        font: button.font
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: button.alignedLeft ? Text.AlignLeft : Text.AlignHCenter
    }
    background: Rectangle {
        radius: button.theme.control
        color: button.down ? button.theme.field : button.normalBackground
        border.width: button.primary && !button.visualFocus ? 0 : 1
        border.color: button.hovered || button.visualFocus ? button.theme.accent_ink : button.theme.border
    }
}
