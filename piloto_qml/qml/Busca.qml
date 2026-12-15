import QtQuick
import QtQuick.Controls

TextField {
    id: campo
    required property Cores cores
    signal buscaEditada(string valor)

    implicitHeight: 38
    leftPadding: 35
    rightPadding: 35
    verticalAlignment: TextInput.AlignVCenter
    selectByMouse: true
    font.pixelSize: 13
    color: cores.texto
    placeholderTextColor: cores.secundario
    selectionColor: cores.acento
    selectedTextColor: cores.painel
    Accessible.name: placeholderText
    onTextEdited: buscaEditada(text)

    background: Rectangle {
        radius: 8
        color: campo.cores.painel
        border.width: campo.activeFocus ? 2 : 1
        border.color: campo.activeFocus ? campo.cores.acento : campo.cores.linha
        Label {
            anchors.verticalCenter: parent.verticalCenter
            x: 12
            text: "\ue721"
            font.family: "Segoe MDL2 Assets"
            font.pixelSize: 13
            color: campo.cores.secundario
        }
    }

    Botao {
        cores: campo.cores
        anchors.right: parent.right
        anchors.rightMargin: 4
        anchors.verticalCenter: parent.verticalCenter
        width: 29
        height: 29
        visible: campo.text !== ""
        text: "Limpar busca"
        icone: "\ue711"
        mostrarTexto: false
        onClicked: {
            campo.clear()
            campo.buscaEditada("")
            campo.forceActiveFocus()
        }
    }
}
