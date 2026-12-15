import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject notice
    readonly property var theme: notice.theme
    implicitHeight: Math.min(290, body.implicitHeight) + buttons.implicitHeight + 40
    color: theme.bg
    Keys.onEscapePressed: notice.finish(!notice.confirmation)

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 8
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            Text {
                id: body
                width: scroll.availableWidth
                text: page.notice.message
                color: page.theme.text
                textFormat: Text.PlainText
                wrapMode: Text.WordWrap
                font.pointSize: 10 * page.theme.font_scale / 100
            }
        }
        RowLayout {
            id: buttons
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            HubButton {
                id: cancel
                objectName: "workspaceMessageCancel"
                visible: page.notice.confirmation
                theme: page.theme
                text: "Não"
                onClicked: page.notice.finish(false)
            }
            HubButton {
                id: accept
                objectName: "workspaceMessageAccept"
                theme: page.theme
                text: page.notice.confirmation ? "Sim" : "Fechar"
                primary: !page.notice.confirmation
                onClicked: page.notice.finish(true)
            }
        }
    }
    Component.onCompleted: (notice.confirmation ? cancel : accept).forceActiveFocus()
}
