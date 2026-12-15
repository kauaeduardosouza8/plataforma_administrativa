import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

Rectangle {
    id: page
    required property QtObject pricing
    readonly property var theme: pricing.theme
    readonly property string section: pricing.currentPage
    property string selectedSearchProfile: ""
    readonly property var titles: ({
        daily: "Controle diário de preços", ncm_search: "Pesquisa individual por NCM",
        judicial: "Medicamentos para orçamentos judiciais", ncm_rules: "Regras e grupos por NCM",
        fiscal_profiles: "Perfis fiscais", settings: "Parâmetros do precificador"
    })
    color: theme.bg
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text
    palette.highlight: theme.selection
    palette.highlightedText: theme.selection_text

    function message(title, text) { showDialog(title, text, null) }
    function showDialog(title, text, callback) {
        notice.title = title
        notice.body = text
        notice.callback = callback
        notice.open()
    }
    function chooseProfile(options, callback) {
        conflict.options = options
        conflict.callback = callback
        conflict.open()
    }
    function exportFile() {
        if ((section === "daily" && pricing.daily.items.length)
            || (section === "ncm_search" && pricing.calculations.manual.length)) {
            saveFile.selectedFile = pricing.exportUrl()
            saveFile.open()
        }
    }
    function search(profileId) {
        const result = pricing.searchNcm(ncm.text, cost.text, margin.text, salePrice.text, profileId)
        if (result.error)
            message("Pesquisa por NCM", result.error)
        else if (result.conflicts)
            chooseProfile(result.conflicts, profile => search(profile))
        else {
            selectedSearchProfile = profileId
            refreshTax()
        }
    }
    function refreshTax() {
        taxPreview.text = pricing.ncmTax(ncm.text, selectedSearchProfile)
    }
    function resetSearch() {
        ncm.clear()
        cost.clear()
        margin.clear()
        salePrice.clear()
        pricing.clearSearch()
        ncm.forceActiveFocus()
    }

    component Caption: Text {
        color: page.theme.text
        textFormat: Text.PlainText
        font.pointSize: 10 * page.theme.font_scale / 100
    }
    component Subheading: Caption {
        font.family: page.theme.family
        font.weight: page.theme.weight
        font.pointSize: 13 * page.theme.font_scale / 100
    }
    component Panel: Rectangle {
        color: page.theme.surface
        border.color: page.theme.border
        radius: page.theme.panel
    }

    Connections {
        target: page.pricing
        function onCatalogChanged() { page.refreshTax() }
        function onCalculationChanged() { page.refreshTax() }
        function onAction(action) {
            switch (action) {
            case "import":
                page.pricing.navigate("daily")
                daily.importFiles()
                break
            case "export":
                page.exportFile()
                break
            case "remove":
                if (page.section === "daily")
                    daily.removeFile()
                else if (page.section === "ncm_search" && page.pricing.calculations.manual.length)
                    page.showDialog("Remover produto", "Remover o resultado da pesquisa atual?", () => page.pricing.clearSearch())
                break
            case "search":
                if (page.section === "ncm_search")
                    ncm.forceActiveFocus()
                else if (catalog.visible)
                    catalog.focusSearch()
                break
            case "sidebar":
                page.pricing.toggleSidebar()
                break
            }
        }
    }
    FileDialog {
        id: saveFile
        title: "Exportar relatório"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Planilha Excel (*.xlsx)"]
        defaultSuffix: "xlsx"
        onAccepted: {
            const path = selectedFile.toString()
            const result = page.section === "daily" ? page.pricing.dailyAction("export", 0, path)
                                                   : page.pricing.exportManual(path)
            page.message("Exportar relatório", result)
        }
    }
    Dialog {
        id: notice
        popupType: Popup.Window
        modal: true
        anchors.centerIn: parent
        width: Math.min(590, page.width - 40)
        property string body
        property var callback
        contentItem: ScrollView {
            implicitHeight: Math.min(360, dialogText.implicitHeight + 8)
            contentWidth: availableWidth
            clip: true
            Label {
                id: dialogText
                width: parent.width
                text: notice.body
                textFormat: Text.PlainText
                wrapMode: Text.WordWrap
            }
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            HubButton {
                visible: !!notice.callback
                theme: page.theme; text: "Cancelar"
                onClicked: notice.close()
            }
            HubButton {
                theme: page.theme; text: notice.callback ? "Confirmar" : "Fechar"; primary: true
                onClicked: {
                    const callback = notice.callback
                    notice.close()
                    if (callback)
                        callback()
                }
            }
        }
    }
    Dialog {
        id: conflict
        popupType: Popup.Window
        modal: true
        anchors.centerIn: parent
        width: Math.min(480, page.width - 40)
        title: "Resolver conflito fiscal"
        property var options: []
        property var callback
        onOpened: profile.currentIndex = -1
        contentItem: ColumnLayout {
            Label { text: "Selecione o perfil fiscal aplicável ao produto." }
            ComboBox {
                id: profile
                Layout.fillWidth: true
                model: conflict.options
                textRole: "name"; valueRole: "id"
            }
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            HubButton { theme: page.theme; text: "Cancelar"; onClicked: conflict.close() }
            HubButton {
                enabled: profile.currentIndex >= 0
                theme: page.theme; text: "Confirmar"; primary: true
                onClicked: {
                    const value = profile.currentValue
                    const callback = conflict.callback
                    conflict.close()
                    callback(value)
                }
            }
        }
    }
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Navigation {
            Layout.preferredWidth: 62
            Layout.fillHeight: true
            theme: page.theme
            entries: page.pricing.navigation
            onNavigate: key => page.pricing.navigate(key)
        }
        ColumnLayout {
            Layout.fillHeight: true
            Layout.fillWidth: true
            spacing: 0
            ModuleHeader {
                Layout.fillWidth: true
                theme: page.theme
                title: "Precificador"
                section: page.titles[page.section]
                glyph: page.pricing.icon("price", page.theme.accent_ink)
            }
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                StackLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    currentIndex: ({daily: 0, ncm_search: 1, judicial: 2,
                                    ncm_rules: 3, fiscal_profiles: 3, settings: 4})[page.section]
                    PricingDaily {
                        id: daily
                        pricing: page.pricing
                        theme: page.theme
                        onMessage: (title, text) => page.message(title, text)
                        onConfirm: (title, text, callback) => page.showDialog(title, text, callback)
                        onResolve: (options, callback) => page.chooseProfile(options, callback)
                        onExportRequested: page.exportFile()
                    }
                    ColumnLayout {
                        spacing: 10
                        Panel {
                            Layout.fillWidth: true
                            Layout.preferredHeight: manualFields.implicitHeight + 24
                            ColumnLayout {
                                id: manualFields
                                anchors.fill: parent
                                anchors.margins: 12
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Caption { text: "NCM*" }
                                        TextField {
                                            id: ncm
                                            objectName: "pricingNcm"
                                            Layout.fillWidth: true
                                            placeholderText: "8 dígitos"
                                            selectByMouse: true
                                            onTextChanged: {
                                                page.selectedSearchProfile = ""
                                                page.refreshTax()
                                            }
                                            onAccepted: page.search("")
                                        }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Caption { text: "Custo bruto unitário*" }
                                        RowLayout {
                                            TextField {
                                                id: cost
                                                objectName: "pricingCost"
                                                Layout.fillWidth: true
                                                placeholderText: "R$ 0,0000"
                                                selectByMouse: true
                                                onAccepted: page.search("")
                                            }
                                            HubButton {
                                                theme: page.theme; text: "Limpar custo"
                                                onClicked: { cost.clear(); cost.forceActiveFocus() }
                                            }
                                        }
                                    }
                                }
                                Caption {
                                    id: taxPreview
                                    objectName: "pricingTaxPreview"
                                    Layout.fillWidth: true
                                    visible: text.length > 0
                                    wrapMode: Text.WordWrap
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Caption { text: "Margem desejada (%)" }
                                        TextField {
                                            id: margin
                                            objectName: "pricingMargin"
                                            Layout.fillWidth: true
                                            placeholderText: "Ex.: 15,00"
                                            selectByMouse: true
                                            onAccepted: page.search("")
                                        }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Caption { text: "Preço de venda unitário" }
                                        TextField {
                                            id: salePrice
                                            objectName: "pricingSalePrice"
                                            Layout.fillWidth: true
                                            placeholderText: "R$ 0,00"
                                            selectByMouse: true
                                            onAccepted: page.search("")
                                        }
                                    }
                                }
                                Caption { text: "Preencha somente a margem ou o preço de venda." }
                                RowLayout {
                                    HubButton {
                                        objectName: "pricingSearch"
                                        theme: page.theme; text: "Pesquisar e calcular"; primary: true
                                        onClicked: page.search("")
                                    }
                                    HubButton {
                                        objectName: "pricingNewSearch"
                                        theme: page.theme; text: "Nova pesquisa"; onClicked: page.resetSearch()
                                    }
                                }
                            }
                        }
                        Subheading { text: "Resultado" }
                        CmedList {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            theme: page.theme
                            headers: ["NCM", "Custo bruto", "Margem real",
                                      page.pricing.calculations.byPrice ? "Preço de venda" : "Preço sugerido",
                                      "Markup", "Categoria", "Perfil fiscal", "Carga"]
                            widths: [.10, .12, .11, .13, .10, .15, .18, .09]
                            rows: page.pricing.calculations.manual
                        }
                    }
                    ColumnLayout {
                        spacing: 10
                        Panel {
                            Layout.fillWidth: true
                            Layout.preferredHeight: judicialFields.implicitHeight + 24
                            ColumnLayout {
                                id: judicialFields
                                anchors.fill: parent
                                anchors.margins: 12
                                Subheading { text: "Orçamento judicial" }
                                Caption { text: "Custo do medicamento com ST" }
                                Flow {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: implicitHeight
                                    spacing: 7
                                    TextField {
                                        id: judicialCost
                                        width: 180
                                        placeholderText: "R$ 0,00"
                                        selectByMouse: true
                                        onAccepted: judicialCalculate.clicked()
                                    }
                                    HubButton {
                                        id: judicialCalculate
                                        theme: page.theme; text: "Calcular sugestões"; primary: true
                                        onClicked: {
                                            const error = page.pricing.judicial(judicialCost.text)
                                            if (error)
                                                page.message("Orçamento judicial", error)
                                        }
                                    }
                                    HubButton {
                                        theme: page.theme; text: "Limpar"
                                        onClicked: { judicialCost.clear(); page.pricing.clearJudicial(); judicialCost.forceActiveFocus() }
                                    }
                                }
                                Caption { text: "Encargos sobre a venda · " + page.pricing.calculations.burden }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Repeater {
                                model: ["10,00%", "15,00%", "20,00%"]
                                delegate: Panel {
                                    required property int index
                                    required property string modelData
                                    readonly property var suggestion: page.pricing.calculations.judicial[index] || ({})
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 122
                                    ColumnLayout {
                                        anchors.centerIn: parent
                                        Subheading { text: parent.parent.modelData; Layout.alignment: Qt.AlignHCenter }
                                        Subheading {
                                            text: parent.parent.suggestion.price || "—"
                                            color: page.theme.accent_ink
                                            Layout.alignment: Qt.AlignHCenter
                                        }
                                        Caption { text: "Lucro unitário · " + (parent.parent.suggestion.profit || "—") }
                                        Caption { text: "Markup · " + (parent.parent.suggestion.markup || "—") }
                                    }
                                }
                            }
                        }
                        Caption {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: "Confira o teto PMVG vigente antes de emitir o orçamento."
                        }
                        Item { Layout.fillHeight: true }
                    }
                    PricingCatalog {
                        id: catalog
                        pricing: page.pricing
                        theme: page.theme
                        onMessage: (title, text) => page.message(title, text)
                        onConfirm: (title, text, callback) => page.showDialog(title, text, callback)
                    }
                    ScrollView {
                        id: parameterScroll
                        contentWidth: availableWidth
                        clip: true
                        ColumnLayout {
                            width: parameterScroll.availableWidth
                            spacing: 9
                            Caption { text: "Densidade das tabelas" }
                            ComboBox {
                                model: ["Compacta", "Confortável"]
                                currentIndex: page.pricing.parameters.density === "comfortable" ? 1 : 0
                                onActivated: index => page.pricing.setDensity(index === 1 ? "comfortable" : "compact")
                            }
                            Subheading { text: "Parâmetros de cálculo" }
                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2
                                columnSpacing: 10
                                rowSpacing: 6
                                Repeater {
                                    model: page.pricing.parameterFields
                                    delegate: ColumnLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Caption { text: parent.modelData.name + " (%)" }
                                        TextField {
                                            Layout.fillWidth: true
                                            text: String(page.pricing.parameters.values[parent.modelData.key])
                                            selectByMouse: true
                                            onTextEdited: page.pricing.setParameter(parent.modelData.key, text)
                                        }
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Caption { text: "Perfil padrão sem regra" }
                                    ComboBox {
                                        Layout.fillWidth: true
                                        model: page.pricing.catalog.profiles
                                        textRole: "name"; valueRole: "id"
                                        currentIndex: Math.max(0, model.findIndex(p => p.id === page.pricing.parameters.values.default_profile_id))
                                        onActivated: page.pricing.setParameter("default_profile_id", currentValue)
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Caption { text: "Finais comerciais" }
                                    TextField {
                                        Layout.fillWidth: true
                                        text: page.pricing.parameters.values.price_endings
                                        selectByMouse: true
                                        onTextEdited: page.pricing.setParameter("price_endings", text)
                                    }
                                }
                            }
                            CheckBox {
                                text: "Descontar o crédito de ICMS informado na NF-e"
                                checked: page.pricing.parameters.values.allow_icms_credit
                                onToggled: page.pricing.setParameter("allow_icms_credit", checked)
                            }
                            RowLayout {
                                HubButton {
                                    theme: page.theme; text: "Salvar parâmetros"; primary: true
                                    onClicked: page.message("Parâmetros", page.pricing.saveParameters() || "Parâmetros salvos.")
                                }
                                HubButton {
                                    theme: page.theme; text: "Restaurar parâmetros iniciais"
                                    onClicked: page.showDialog("Parâmetros", "Restaurar os parâmetros iniciais?", () => {
                                        const error = page.pricing.resetParameters()
                                        if (error)
                                            page.message("Parâmetros", error)
                                    })
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
