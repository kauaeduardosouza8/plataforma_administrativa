import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: cartao
    required property Cores cores
    required property string nome
    required property string descricao
    required property string resumo
    required property string icone
    property bool compacto: false

    text: nome
    Accessible.name: nome
    Accessible.description: descricao + ". " + resumo
    hoverEnabled: true
    ToolTip.visible: hovered && descricaoCartao.truncated
    ToolTip.text: descricao
    ToolTip.delay: 500
    padding: compacto ? 12 : 16
    implicitHeight: compacto ? 94 : 130

    background: Rectangle {
        radius: 11
        color: cartao.down || cartao.hovered ? cartao.cores.realce : cartao.cores.painel
        border.width: cartao.visualFocus ? 2 : 1
        border.color: cartao.visualFocus || cartao.hovered ? cartao.cores.acento : cartao.cores.linha
        Behavior on color { ColorAnimation { duration: 125 } }
    }

    contentItem: ColumnLayout {
        spacing: cartao.compacto ? 4 : 6
        RowLayout {
            spacing: 8
            Rectangle {
                Layout.preferredWidth: cartao.compacto ? 28 : 35
                Layout.preferredHeight: width
                radius: 8
                color: cartao.cores.suave
                Label {
                    anchors.centerIn: parent
                    text: cartao.icone
                    font.family: "Segoe MDL2 Assets"
                    font.pixelSize: cartao.compacto ? 14 : 17
                    color: cartao.cores.acento
                }
            }
            Label {
                visible: cartao.compacto
                Layout.fillWidth: true
                text: cartao.nome
                elide: Text.ElideRight
                font.pixelSize: 15
                font.weight: Font.DemiBold
                color: cartao.cores.texto
            }
            Item { Layout.fillWidth: true; visible: !cartao.compacto }
            Label {
                visible: !cartao.compacto
                text: "↗"
                color: cartao.cores.acento
                font.pixelSize: 15
            }
        }
        Label {
            visible: !cartao.compacto
            Layout.fillWidth: true
            text: cartao.nome
            elide: Text.ElideRight
            font.pixelSize: 16
            font.weight: Font.DemiBold
            color: cartao.cores.texto
        }
        Label {
            id: descricaoCartao
            Layout.fillWidth: true
            text: cartao.descricao
            elide: Text.ElideRight
            font.pixelSize: 12
            color: cartao.cores.secundario
        }
        Label {
            Layout.fillWidth: true
            text: cartao.resumo
            elide: Text.ElideRight
            font.pixelSize: 12
            font.weight: Font.DemiBold
            color: cartao.cores.acento
        }
    }
}
