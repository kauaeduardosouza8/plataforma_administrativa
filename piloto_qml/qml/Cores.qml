import QtQuick

QtObject {
    required property bool escuro

    readonly property color fundo: escuro ? "#111920" : "#f1f5f6"
    readonly property color painel: escuro ? "#19252e" : "#ffffff"
    readonly property color realce: escuro ? "#263641" : "#eaf2f2"
    readonly property color linha: escuro ? "#31434e" : "#d8e3e7"
    readonly property color texto: escuro ? "#eef5f6" : "#182d38"
    readonly property color secundario: escuro ? "#aabdc7" : "#526a76"
    readonly property color acento: escuro ? "#86d7c1" : "#146650"
    readonly property color suave: escuro ? "#223d3b" : "#e4f2ed"
    readonly property color menu: escuro ? "#101b24" : "#172c37"
    readonly property color menuAtivo: "#294650"
    readonly property color menuTexto: "#e9f5f5"
    readonly property color menuSecundario: "#b6cdd2"
}
