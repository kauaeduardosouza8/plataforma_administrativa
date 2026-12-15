import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: card
    required property var modelData
    required property var theme
    required property bool reminder
    required property bool canReorder
    signal toggle(bool value)
    signal edit()
    signal postpone()
    signal remove()
    property alias dragHandle: reorderHandle
    readonly property bool done: reminder ? modelData.sent : modelData.completed
    readonly property real textScale: theme.font_scale / 100
    readonly property color category: modelData.category_color || theme.border
    implicitHeight: content.implicitHeight + 18
    radius: theme.control
    color: theme.style === "atelie" ? theme.bg : theme.surface
    border.color: theme.border
    Rectangle { anchors.left: parent.left; width: 3; height: parent.height; radius: 1; color: card.category }
    RowLayout {
        id: content
        anchors.fill: parent
        anchors.margins: 9
        spacing: 8
        Rectangle {
            id: reorderHandle
            objectName: "taskDragHandle"
            visible: !card.reminder
            enabled: card.canReorder
            Layout.preferredWidth: Math.max(28, grip.implicitWidth + 12)
            Layout.preferredHeight: Math.max(32, grip.implicitHeight + 4)
            radius: card.theme.control
            color: handleHover.hovered ? card.theme.field : "transparent"
            Accessible.role: Accessible.Grip
            Accessible.name: "Arrastar para reordenar"
            ToolTip.visible: handleHover.hovered
            ToolTip.delay: 550
            ToolTip.text: Accessible.name

            HoverHandler { id: handleHover; enabled: card.canReorder; cursorShape: Qt.OpenHandCursor }
            Text {
                id: grip
                anchors.centerIn: parent
                text: "⠿"
                color: handleHover.hovered ? card.theme.text : card.theme.muted
                font.pointSize: 14 * card.textScale
            }
        }
        CheckBox {
            checked: card.done
            Accessible.name: card.reminder ? "Lembrete enviado" : "Tarefa concluída"
            onToggled: card.toggle(checked)
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            Text {
                Layout.fillWidth: true
                text: card.modelData.title
                textFormat: Text.PlainText
                color: card.done ? card.theme.muted : card.theme.text
                font.strikeout: card.done && !card.reminder
                font.weight: Font.DemiBold
                font.pointSize: 11 * card.textScale
                wrapMode: Text.WordWrap
            }
            Text {
                Layout.fillWidth: true
                visible: !!card.modelData.description
                text: card.modelData.description || ""
                textFormat: Text.PlainText
                color: card.theme.muted
                font.pointSize: 10 * card.textScale
                wrapMode: Text.WordWrap
            }
            Text {
                Layout.fillWidth: true
                text: card.reminder ? (card.modelData.sent ? "Enviado" : "Pendente de envio")
                    : [card.modelData.category_name || "Sem categoria",
                       ({low: "Baixa", normal: "Normal", high: "Alta"})[card.modelData.priority],
                       card.modelData.remaining, card.modelData.postpone_reason || ""].filter(value => value).join(" · ")
                textFormat: Text.PlainText
                color: card.theme.muted
                font.pointSize: 9 * card.textScale
                wrapMode: Text.WordWrap
            }
            Rectangle {
                visible: !card.reminder
                Layout.fillWidth: true
                Layout.preferredHeight: 5
                radius: 2
                color: card.theme.field
                Rectangle {
                    width: parent.width * (card.modelData.progress || 0)
                    height: parent.height
                    radius: parent.radius
                    color: card.modelData.urgency || "transparent"
                }
            }
        }
        HubButton {
            id: actions
            visible: !card.reminder
            theme: card.theme
            text: "⋯"
            Accessible.name: "Ações da tarefa"
            onClicked: menu.open()
            Menu {
                id: menu
                popupType: Popup.Window
                MenuItem { text: "Editar"; onTriggered: card.edit() }
                MenuItem { text: "Adiar"; enabled: !card.done; onTriggered: card.postpone() }
                MenuItem { text: "Excluir"; onTriggered: card.remove() }
            }
        }
    }
}
