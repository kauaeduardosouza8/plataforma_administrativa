import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Flickable {
    id: pagina
    required property Cores cores
    required property QtObject hub
    required property var icones
    signal abrir(string chave, bool fila)

    readonly property bool baixo: height < 580
    readonly property int margem: baixo || width < 700 ? 18 : 32
    readonly property var filas: [
        {chave: "tarefas", nome: "Tarefas de hoje", icone: "\ue823"},
        {chave: "devolucoes", nome: "Créditos pendentes", icone: "\ue8ee"},
        {chave: "pbms", nome: "Reposição PBMS", icone: "\ue895"}
    ]
    readonly property var filtrados: {
        const termo = normalizar(busca.text)
        return hub.modulos.filter(modulo => normalizar(modulo.nome + " " + modulo.descricao).includes(termo))
    }

    objectName: "paginaHub"
    contentWidth: width
    contentHeight: corpo.implicitHeight + margem * 2
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar {}

    function normalizar(texto) {
        return texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim()
    }

    function focarBusca() {
        busca.forceActiveFocus()
        busca.selectAll()
    }

    function resumo(modulo) {
        const registros = hub.dados[modulo.chave]
        if (registros)
            return registros.length + " " + modulo.unidade
        return hub.estado === "erro" ? "Resumo indisponível" : "Carregando resumo…"
    }

    ColumnLayout {
        id: corpo
        width: Math.min(pagina.width - 2 * pagina.margem, 1440)
        anchors.horizontalCenter: parent.horizontalCenter
        y: pagina.margem
        spacing: pagina.baixo ? 13 : 22

        Label {
            text: "Visão geral"
            color: pagina.cores.texto
            font.pixelSize: pagina.baixo ? 26 : 34
            font.weight: Font.DemiBold
        }

        GridLayout {
            Layout.fillWidth: true
            visible: busca.text.trim() === ""
            columns: width < 500 ? 1 : 3
            columnSpacing: 11
            rowSpacing: 7
            Repeater {
                model: pagina.filas
                delegate: Button {
                    id: fila
                    required property var modelData
                    readonly property var itens: pagina.hub.dados[modelData.chave]
                    readonly property string quantidade: itens ? String(itens.filter(item => item.fila).length) : "…"
                    objectName: "fila_" + modelData.chave
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    implicitHeight: pagina.baixo ? 45 : 57
                    text: modelData.nome
                    Accessible.name: text + " (" + quantidade + ")"
                    hoverEnabled: true
                    onClicked: pagina.abrir(modelData.chave, true)
                    background: Rectangle {
                        radius: 9
                        color: fila.hovered || fila.down ? pagina.cores.realce : pagina.cores.suave
                        border.width: fila.visualFocus ? 2 : 1
                        border.color: fila.visualFocus ? pagina.cores.acento : pagina.cores.linha
                        Behavior on color { ColorAnimation { duration: 115 } }
                    }
                    contentItem: RowLayout {
                        spacing: 7
                        Label {
                            text: fila.modelData.icone
                            color: pagina.cores.acento
                            font.family: "Segoe MDL2 Assets"
                            font.pixelSize: 14
                        }
                        Label {
                            Layout.fillWidth: true
                            text: fila.text
                            color: pagina.cores.texto
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Label {
                            text: fila.quantidade
                            color: pagina.cores.acento
                            font.pixelSize: 18
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 7
            Label {
                text: "Módulos"
                Layout.fillWidth: true
                font.pixelSize: 20
                font.weight: Font.DemiBold
                color: pagina.cores.texto
            }
            Busca {
                id: busca
                objectName: "buscaHub"
                cores: pagina.cores
                Layout.preferredWidth: Math.min(280, corpo.width * 0.48)
                placeholderText: "Buscar módulo"
                onAccepted: {
                    if (pagina.filtrados.length)
                        pagina.abrir(pagina.filtrados[0].chave, false)
                }
            }
            Botao {
                cores: pagina.cores
                text: "Atualizar resumos"
                icone: "\ue72c"
                mostrarTexto: false
                Layout.preferredWidth: 38
                enabled: pagina.hub.estado !== "carregando"
                onClicked: pagina.hub.atualizar()
            }
        }

        Label {
            Layout.fillWidth: true
            visible: pagina.hub.estado === "erro"
            text: "Não foi possível atualizar a amostra. Use o botão de atualização para tentar novamente."
            wrapMode: Text.WordWrap
            color: pagina.cores.secundario
            font.pixelSize: 13
        }

        GridLayout {
            objectName: "gradeModulos"
            Layout.fillWidth: true
            columns: width >= 920 || (pagina.baixo && width >= 710) ? 4 : width >= 695 ? 3 : 2
            columnSpacing: 11
            rowSpacing: 10
            Repeater {
                model: pagina.filtrados
                delegate: CartaoModulo {
                    required property var modelData
                    objectName: "cartao_" + modelData.chave
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    cores: pagina.cores
                    nome: modelData.nome
                    descricao: modelData.descricao
                    resumo: pagina.resumo(modelData)
                    icone: pagina.icones[modelData.chave]
                    compacto: pagina.baixo
                    onClicked: pagina.abrir(modelData.chave, false)
                }
            }
        }

        Label {
            objectName: "semModulos"
            visible: pagina.filtrados.length === 0
            text: "Nenhum módulo encontrado"
            color: pagina.cores.secundario
            font.pixelSize: 15
        }
    }
}
