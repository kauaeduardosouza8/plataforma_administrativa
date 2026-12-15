import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: janela
    required property QtObject hub

    objectName: "janelaPiloto"
    visible: true
    title: "Plataforma Administrativa · Piloto QML"
    width: Math.min(1240, Screen.desktopAvailableWidth - 30)
    height: Math.min(760, Screen.desktopAvailableHeight - 55)
    minimumWidth: 580
    minimumHeight: 420
    color: tema.fundo

    readonly property bool lateralCompacta: hub.lateralRecolhida || width < 920
    readonly property var icones: ({
        cmed: "\ue721", convenios: "\ue8c7", devolucoes: "\ue7a6", tarefas: "\ue8fd",
        faturas: "\ue8a5", uso_interno: "\ue7b8", pbms: "\ue895", precificador: "\ue8ef"
    })
    property var abas: ["hub"]
    property var fechadas: []
    property var estados: ({})
    property string ativa: "hub"
    property bool abriuModulo: false
    property bool iniciouAmostra: false
    readonly property var moduloAtivo: modulo(ativa)
    readonly property var estadoAtivo: estados[ativa] || {fila: false, termo: ""}

    Cores { id: tema; escuro: janela.hub.escuro }

    onFrameSwapped: {
        if (!iniciouAmostra) {
            iniciouAmostra = true
            Qt.callLater(hub.atualizar)
        }
    }

    function modulo(chave) {
        return hub.modulos.find(item => item.chave === chave) || null
    }

    function salvarEstado(chave, fila, termo) {
        if (chave !== "hub" && (estadoAtivo.fila !== fila || estadoAtivo.termo !== termo))
            estados = Object.assign({}, estados, {[chave]: {fila: fila, termo: termo}})
    }

    function ativar(chave) {
        ativa = chave
        barraAbas.positionViewAtIndex(abas.indexOf(chave), ListView.Contain)
        if (chave === "hub")
            inicio.forceActiveFocus()
        else if (conteudoModulo.item)
            conteudoModulo.item.forceActiveFocus()
    }

    function abrir(chave, fila) {
        if (chave === "hub") {
            ativar(chave)
            return
        }
        if (!modulo(chave))
            return
        if (!abas.includes(chave))
            abas = abas.concat(chave)
        fechadas = fechadas.filter(item => item !== chave)
        abriuModulo = true
        ativar(chave)
        if (fila || estadoAtivo.fila)
            salvarEstado(chave, fila, "")
    }

    function fechar(chave) {
        const indice = abas.indexOf(chave)
        if (indice <= 0)
            return
        fechadas = fechadas.concat(chave)
        abas = abas.filter(item => item !== chave)
        if (ativa === chave)
            ativar(abas[indice - 1])
    }

    function reabrir() {
        if (!fechadas.length)
            return
        const chave = fechadas[fechadas.length - 1]
        abas = abas.concat(chave)
        fechadas = fechadas.slice(0, -1)
        ativar(chave)
    }

    function alternarAbas(passo) {
        ativar(abas[(abas.indexOf(ativa) + passo + abas.length) % abas.length])
    }

    Shortcut {
        sequence: "Ctrl+F"
        onActivated: {
            if (janela.ativa === "hub")
                inicio.focarBusca()
            else if (conteudoModulo.item)
                conteudoModulo.item.focarBusca()
        }
    }
    Shortcut { sequence: "Ctrl+Home"; onActivated: janela.ativar("hub") }
    Shortcut { sequence: "Ctrl+Tab"; onActivated: janela.alternarAbas(1) }
    Shortcut { sequence: "Ctrl+Shift+Tab"; onActivated: janela.alternarAbas(-1) }
    Shortcut { sequence: "Ctrl+W"; onActivated: janela.fechar(janela.ativa) }
    Shortcut { sequence: "Ctrl+Shift+T"; onActivated: janela.reabrir() }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: lateral
            Layout.preferredWidth: janela.lateralCompacta ? 64 : 218
            Layout.fillHeight: true
            color: tema.menu
            clip: true
            Behavior on Layout.preferredWidth { NumberAnimation { duration: 165; easing.type: Easing.OutCubic } }

            ColumnLayout {
                anchors.fill: parent
                anchors.topMargin: 18
                anchors.bottomMargin: 13
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                spacing: 4

                Botao {
                    objectName: "alternarLateral"
                    Layout.fillWidth: true
                    Layout.bottomMargin: 13
                    cores: tema
                    lateral: true
                    icone: "\ue700"
                    text: "Plataforma"
                    dica: janela.lateralCompacta ? "Expandir menu" : "Recolher menu"
                    mostrarTexto: !janela.lateralCompacta
                    enabled: janela.width >= 920
                    onClicked: janela.hub.alternarLateral()
                }

                Flickable {
                    id: menu
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentWidth: width
                    contentHeight: menuItens.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}

                    ColumnLayout {
                        id: menuItens
                        width: menu.width
                        spacing: 4

                        Botao {
                            Layout.fillWidth: true
                            cores: tema
                            lateral: true
                            ativo: janela.ativa === "hub"
                            icone: "\ue80f"
                            text: "Início"
                            mostrarTexto: !janela.lateralCompacta
                            onClicked: janela.abrir("hub", false)
                        }
                        Repeater {
                            model: janela.hub.modulos
                            delegate: Botao {
                                required property var modelData
                                Layout.fillWidth: true
                                cores: tema
                                lateral: true
                                ativo: janela.ativa === modelData.chave
                                icone: janela.icones[modelData.chave]
                                text: modelData.nome
                                mostrarTexto: !janela.lateralCompacta
                                onClicked: janela.abrir(modelData.chave, false)
                            }
                        }
                    }
                }

                Botao {
                    objectName: "alternarTema"
                    Layout.fillWidth: true
                    cores: tema
                    lateral: true
                    icone: janela.hub.escuro ? "\ue706" : "\ue708"
                    text: janela.hub.escuro ? "Tema claro" : "Tema escuro"
                    mostrarTexto: !janela.lateralCompacta
                    onClicked: janela.hub.alternarTema()
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 49
                color: tema.painel

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 13
                    anchors.rightMargin: 14
                    spacing: 8

                    ListView {
                        id: barraAbas
                        objectName: "barraAbas"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        orientation: ListView.Horizontal
                        boundsBehavior: Flickable.StopAtBounds
                        model: janela.abas
                        spacing: 3
                        ScrollBar.horizontal: ScrollBar {}

                        delegate: RowLayout {
                            id: aba
                            required property string modelData
                            height: barraAbas.height
                            spacing: 2
                            Botao {
                                cores: tema
                                ativo: janela.ativa === aba.modelData
                                icone: aba.modelData === "hub" ? "\ue80f" : janela.icones[aba.modelData]
                                text: aba.modelData === "hub" ? "Início" : janela.modulo(aba.modelData).nome
                                onClicked: janela.ativar(aba.modelData)
                            }
                            Botao {
                                cores: tema
                                visible: aba.modelData !== "hub"
                                Layout.preferredWidth: 25
                                implicitHeight: 30
                                mostrarTexto: false
                                icone: "\ue711"
                                dica: "Fechar " + (aba.modelData === "hub" ? "Início" : janela.modulo(aba.modelData).nome)
                                onClicked: janela.fechar(aba.modelData)
                            }
                        }
                    }

                    Label {
                        text: janela.width >= 750 ? "Piloto · Dados fictícios" : "Dados fictícios"
                        color: tema.secundario
                        font.pixelSize: 12
                    }
                }
                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: 1
                    color: tema.linha
                }
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                PaginaHub {
                    id: inicio
                    anchors.fill: parent
                    visible: janela.ativa === "hub"
                    cores: tema
                    hub: janela.hub
                    icones: janela.icones
                    onAbrir: (chave, fila) => janela.abrir(chave, fila)
                }

                Loader {
                    id: conteudoModulo
                    objectName: "conteudoModulo"
                    anchors.fill: parent
                    visible: janela.ativa !== "hub"
                    active: janela.abriuModulo
                    asynchronous: true
                    onLoaded: if (visible && !item.activeFocus) item.forceActiveFocus()
                    sourceComponent: PaginaModulo {
                        cores: tema
                        hub: janela.hub
                        modulo: janela.moduloAtivo
                        fila: janela.estadoAtivo.fila
                        termo: janela.estadoAtivo.termo
                        onTermoEditado: texto => janela.salvarEstado(janela.ativa, fila, texto)
                        onVerTodos: janela.salvarEstado(janela.ativa, false, "")
                    }
                }

                Label {
                    anchors.centerIn: parent
                    visible: conteudoModulo.visible && conteudoModulo.status !== Loader.Ready
                    text: conteudoModulo.status === Loader.Error ? "A prévia não pôde ser aberta" : "Carregando prévia…"
                    color: tema.secundario
                }
            }
        }
    }
}
