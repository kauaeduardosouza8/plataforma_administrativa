import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: rail
    required property var theme
    required property var entries
    signal navigate(string key)

    color: theme.nav_bg
    Rectangle {
        width: 1
        height: parent.height
        anchors.right: parent.right
        color: rail.theme.style === "distrito_neon" ? rail.theme.chrome_accent : rail.theme.border
    }

    component Destination: Button {
        id: button
        required property var modelData
        objectName: "quickDestination_" + modelData.key
        Layout.alignment: Qt.AlignHCenter
        Layout.preferredWidth: 44
        Layout.preferredHeight: 40
        Accessible.name: modelData.title
        Accessible.description: modelData.tooltip
        ToolTip.text: modelData.tooltip
        ToolTip.visible: hovered
        ToolTip.delay: 550
        hoverEnabled: true
        padding: 9
        background: Rectangle {
            radius: rail.theme.control
            color: button.modelData.active || button.hovered ? rail.theme.nav_active : "transparent"
            border.width: button.visualFocus || (rail.theme.sunset && button.modelData.active) ||
                          (rail.theme.style === "distrito_neon" &&
                          (button.modelData.active || button.hovered)) ? 1 : 0
            border.color: button.visualFocus ? rail.theme.nav_text : rail.theme.chrome_accent || rail.theme.border
        }
        contentItem: Image { source: button.modelData.icon; fillMode: Image.PreserveAspectFit }
        onClicked: rail.navigate(modelData.key)
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
    }

    Flickable {
        id: scroll
        anchors.fill: parent
        anchors.margins: 8
        contentWidth: width
        contentHeight: Math.max(height, links.implicitHeight)
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ColumnLayout {
            id: links
            width: scroll.width
            height: scroll.contentHeight
            spacing: 5
            Repeater {
                model: rail.entries.filter(entry => !entry.bottom)
                delegate: Destination {}
            }
            Item { Layout.fillHeight: true }
            Repeater {
                model: rail.entries.filter(entry => entry.bottom)
                delegate: Destination {}
            }
        }
        ScrollBar.vertical: ScrollBar { width: 4 }
    }
}
