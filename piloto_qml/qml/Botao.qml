import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: botao
    required property Cores cores
    property string icone
    property bool ativo: false
    property bool lateral: false
    property bool mostrarTexto: true
    property string dica: text

    implicitHeight: 38
    implicitWidth: conteudo.implicitWidth + 24
    padding: 0
    hoverEnabled: true
    Accessible.name: dica
    ToolTip.visible: hovered && (!mostrarTexto || dica !== text)
    ToolTip.text: dica
    ToolTip.delay: 450

    background: Rectangle {
        radius: 8
        color: botao.lateral
            ? (botao.ativo || botao.hovered || botao.down ? botao.cores.menuAtivo : "transparent")
            : (botao.ativo ? botao.cores.suave
                          : botao.hovered || botao.down ? botao.cores.realce : botao.cores.painel)
        border.width: botao.visualFocus ? 2 : (botao.lateral ? 0 : 1)
        border.color: botao.visualFocus
            ? (botao.lateral ? botao.cores.menuTexto : botao.cores.acento) : botao.cores.linha
        Behavior on color { ColorAnimation { duration: 115 } }
    }

    contentItem: RowLayout {
        id: conteudo
        spacing: 7
        Item {
            Layout.fillWidth: !botao.lateral || !botao.mostrarTexto
            Layout.preferredWidth: botao.lateral && botao.mostrarTexto ? 12 : 0
        }
        Label {
            visible: botao.icone !== ""
            text: botao.icone
            font.family: "Segoe MDL2 Assets"
            font.pixelSize: 15
            color: botao.lateral ? botao.cores.menuTexto : botao.cores.acento
        }
        Label {
            visible: botao.mostrarTexto
            text: botao.text
            font.pixelSize: 13
            font.weight: Font.DemiBold
            color: botao.lateral ? botao.cores.menuTexto : botao.cores.texto
        }
        Item { Layout.fillWidth: true }
    }
}
