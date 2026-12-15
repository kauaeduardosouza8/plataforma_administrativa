import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: pagina
    required property Cores cores
    required property QtObject hub
    required property var modulo
    required property bool fila
    property alias termo: busca.text
    signal termoEditado(string texto)
    signal verTodos()

    readonly property string chave: modulo ? modulo.chave : ""
    readonly property var registros: {
        const itens = hub.dados[chave] || []
        const texto = normalizar(busca.text)
        return itens.filter(item => (!fila || item.fila) &&
            normalizar(item.titulo + " " + item.detalhe + " " + item.situacao).includes(texto))
    }
    readonly property var titulosFilas: ({
        "tarefas": "Tarefas de hoje",
        "devolucoes": "Créditos pendentes",
        "pbms": "Reposição PBMS"
    })

    objectName: "paginaModulo"

    function normalizar(texto) {
        return texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim()
    }

    function focarBusca() {
        busca.forceActiveFocus()
        busca.selectAll()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: pagina.width < 700 ? 18 : 32
        spacing: 15

        Label {
            Layout.fillWidth: true
            text: pagina.fila ? (pagina.titulosFilas[pagina.chave] || "") : (pagina.modulo ? pagina.modulo.nome : "")
            color: pagina.cores.texto
            font.pixelSize: 29
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Busca {
                id: busca
                objectName: "buscaModulo"
                cores: pagina.cores
                Layout.fillWidth: true
                Layout.maximumWidth: 360
                placeholderText: pagina.chave === "cmed" ? "Buscar por nome ou código" : "Buscar registros"
                onBuscaEditada: texto => pagina.termoEditado(texto)
            }
            Botao {
                cores: pagina.cores
                text: "Ver todos"
                visible: pagina.fila
                onClicked: pagina.verTodos()
            }
            Item { Layout.fillWidth: true }
            Label {
                text: pagina.registros.length + (pagina.registros.length === 1 ? " resultado" : " resultados")
                color: pagina.cores.secundario
                font.pixelSize: 13
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: pagina.cores.painel
            border.color: pagina.cores.linha
            radius: 10

            ListView {
                id: lista
                objectName: "registrosModulo"
                anchors.fill: parent
                anchors.margins: 8
                model: pagina.registros
                spacing: 2
                clip: true
                keyNavigationEnabled: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    id: linha
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 62
                    hoverEnabled: true
                    highlighted: ListView.isCurrentItem
                    Accessible.name: modelData.titulo + ", " + modelData.detalhe + ", " + modelData.situacao
                    onClicked: lista.currentIndex = index
                    background: Rectangle {
                        radius: 6
                        color: linha.highlighted || linha.hovered ? pagina.cores.realce : pagina.cores.painel
                        border.width: linha.visualFocus ? 1 : 0
                        border.color: pagina.cores.acento
                    }
                    contentItem: RowLayout {
                        spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Label {
                                Layout.fillWidth: true
                                text: linha.modelData.titulo
                                elide: Text.ElideRight
                                color: pagina.cores.texto
                                font.weight: Font.DemiBold
                                font.pixelSize: 14
                            }
                            Label {
                                Layout.fillWidth: true
                                text: linha.modelData.detalhe
                                elide: Text.ElideRight
                                color: pagina.cores.secundario
                                font.pixelSize: 12
                            }
                        }
                        Label {
                            text: linha.modelData.situacao
                            color: pagina.cores.acento
                            font.pixelSize: 12
                        }
                    }
                }
            }

            Label {
                anchors.centerIn: parent
                visible: lista.count === 0
                text: pagina.hub.estado === "erro" && !pagina.hub.dados[pagina.chave] ? "Amostra indisponível"
                    : pagina.hub.estado === "carregando" || pagina.hub.estado === "inicial" ? "Carregando amostra…"
                    : "Nenhum registro encontrado"
                color: pagina.cores.secundario
                font.pixelSize: 14
            }
        }
    }
}
