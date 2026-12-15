import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

ColumnLayout {
    id: catalog
    required property QtObject pricing
    required property var theme
    readonly property var state: pricing.catalog
    readonly property bool profilePage: pricing.currentPage === "fiscal_profiles"
    readonly property string kind: profilePage ? "profile" : state.tab === 0 ? "group" : "rule"
    readonly property string key: table.selectedRow < 0 ? "" : String(table.rows[table.selectedRow]?.id ?? "")
    readonly property var headers: ({
        group: ["Grupo", "Margem", "Markup", "NCMs", "Descrição"],
        rule: ["NCM", "Descrição", "Grupo", "Perfil", "Margem", "Exclusões", "Início", "Fim", "Revisão", "Fonte"],
        profile: ["Perfil", "Identificador", "ICMS", "PIS/COFINS", "Adic. ICMS", "Descrição", "Cor"]
    })
    readonly property var columns: ({
        group: [.25, .10, .10, .09, .46],
        rule: [.10, .23, .14, .12, .07, .10, .08, .08, .07, .16],
        profile: [.23, .18, .08, .09, .08, .24, .10]
    })
    signal message(string title, string text)
    signal confirm(string title, string text, var callback)
    spacing: 8

    function edit(key) {
        editor.key = key
        editor.kind = kind
        editor.record = pricing.edit(kind, key)
        editor.error = ""
        editor.open()
    }
    function showRules() {
        if (!key || kind !== "group")
            return
        rules.rows = pricing.groupRules(key)
        rules.title = table.rows[table.selectedRow].values[0]
        rules.open()
    }
    function remove() {
        if (!key)
            return
        const selected = key
        const type = kind
        confirm("Excluir registro", "Excluir “" + table.rows[table.selectedRow].values[0] + "”?", () => {
            const error = pricing.removeConfig(type, selected)
            if (error)
                message("Exclusão", error)
            else
                table.clearSelection()
        })
    }
    function focusSearch() { query.forceActiveFocus(); query.selectAll() }

    RowLayout {
        visible: !catalog.profilePage
        HubButton {
            theme: catalog.theme; text: "Grupos de produtos"; primary: catalog.kind === "group"
            onClicked: { table.clearSelection(); catalog.pricing.selectCatalog(0) }
        }
        HubButton {
            theme: catalog.theme; text: "Regras por NCM"; primary: catalog.kind === "rule"
            onClicked: { table.clearSelection(); catalog.pricing.selectCatalog(1) }
        }
    }
    Flow {
        Layout.fillWidth: true
        Layout.preferredHeight: implicitHeight
        spacing: 6
        TextField {
            id: query
            width: 255
            placeholderText: "Filtrar " + ({group: "grupos", rule: "regras", profile: "perfis"})[catalog.kind]
            text: catalog.state.query
            selectByMouse: true
            onTextEdited: catalog.pricing.setQuery(text)
        }
        HubButton {
            theme: catalog.theme; primary: true
            text: ({group: "Novo grupo", rule: "Nova regra", profile: "Novo perfil"})[catalog.kind]
            onClicked: catalog.edit("")
        }
        HubButton { theme: catalog.theme; text: "Editar"; enabled: !!catalog.key; onClicked: catalog.edit(catalog.key) }
        HubButton { theme: catalog.theme; text: "Excluir"; enabled: !!catalog.key; onClicked: catalog.remove() }
        HubButton {
            theme: catalog.theme; text: "Ver NCMs do grupo"; visible: catalog.kind === "group"
            enabled: !!catalog.key; onClicked: catalog.showRules()
        }
        HubButton {
            theme: catalog.theme; text: "Restaurar regras da planilha-base"; visible: catalog.kind === "rule"
            onClicked: catalog.confirm("Restaurar regras", "Substituir as regras atuais pela transcrição inicial da planilha-base?", () => {
                const error = catalog.pricing.restoreRules()
                if (error)
                    catalog.message("Restaurar regras", error)
                else
                    table.clearSelection()
            })
        }
    }
    CmedList {
        id: table
        Layout.fillWidth: true
        Layout.fillHeight: true
        theme: catalog.theme
        headers: catalog.headers[catalog.kind]
        widths: catalog.columns[catalog.kind]
        rows: catalog.state.rows[catalog.kind]
        rowHeight: Math.ceil((catalog.pricing.parameters.density === "compact" ? 24 : 34) * catalog.theme.font_scale / 100)
        onActivated: {
            if (catalog.kind === "group")
                catalog.showRules()
            else if (catalog.key)
                catalog.edit(catalog.key)
        }
        onRemoveRequested: catalog.remove()
    }

    Dialog {
        id: rules
        parent: catalog
        popupType: Popup.Window
        modal: true
        anchors.centerIn: parent
        width: Math.min(760, parent.width - 32)
        height: Math.min(490, parent.height - 16)
        property var rows: []
        standardButtons: Dialog.Close
        contentItem: CmedList {
            theme: catalog.theme
            headers: ["NCM", "Descrição", "Perfil", "Margem", "Exclusões"]
            widths: [.13, .36, .24, .11, .16]
            rows: rules.rows
        }
    }
    Dialog {
        id: editor
        parent: catalog
        popupType: Popup.Window
        modal: true
        anchors.centerIn: parent
        width: Math.min(580, parent.width - 32)
        title: (key ? "Editar " : "Cadastrar ") + ({group: "grupo", rule: "regra", profile: "perfil"})[kind]
        property string key
        property string kind: "group"
        property var record: ({})
        property string error
        readonly property var fields: ({
            group: [["id", "Identificador", ""], ["name", "Nome", ""], ["target_margin_pct", "Margem de referência (%)", "15"],
                    ["reference_markup_pct", "Markup de referência (%)", "0"], ["description", "Descrição", ""]],
            rule: [["pattern", "NCM ou prefixo", ""], ["description", "Descrição", ""],
                   ["target_margin_pct", "Margem alvo (%)", "15"], ["exclusions", "Exclusões separadas por vírgula", ""],
                   ["source", "Fonte", ""], ["effective_from", "Vigência inicial (AAAA-MM-DD)", ""],
                   ["effective_to", "Vigência final (AAAA-MM-DD)", ""]],
            profile: [["id", "Identificador", ""], ["name", "Nome", ""], ["icms_pct", "ICMS (%)", "0"],
                      ["pis_cofins_pct", "PIS/COFINS (%)", "0"], ["ampara_pct", "Adic. ICMS (%)", "0"],
                      ["description", "Descrição", ""], ["color", "Cor", "#5B9BD5"]]
        })[kind]
        function fieldValues() {
            let result = {}
            for (let index = 0; index < inputFields.count; ++index) {
                const field = inputFields.itemAt(index)
                result[field.modelData[0]] = field.value
            }
            if (kind === "rule") {
                result.profile_id = String(profile.currentValue || "")
                result.group_id = String(group.currentValue || "")
                result.review_required = review.checked
            }
            return result
        }
        onOpened: {
            for (let index = 0; index < inputFields.count; ++index)
                inputFields.itemAt(index).reset()
            profile.currentIndex = Math.max(0, profile.indexOfValue(record.profile_id || ""))
            group.currentIndex = Math.max(0, group.indexOfValue(record.group_id || ""))
            review.checked = record.review_required ?? true
        }
        contentItem: ColumnLayout {
            spacing: 7
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 10
                rowSpacing: 6
                Repeater {
                    id: inputFields
                    model: editor.fields
                    ColumnLayout {
                        required property var modelData
                        readonly property string value: input.text
                        function reset() { input.text = String(editor.record[modelData[0]] ?? modelData[2]) }
                        Layout.fillWidth: true
                        spacing: 3
                        Label { text: parent.modelData[1] }
                        RowLayout {
                            Layout.fillWidth: true
                            TextField {
                                id: input
                                Layout.fillWidth: true
                                readOnly: editor.key !== "" && parent.parent.modelData[0] === "id"
                                selectByMouse: true
                            }
                            HubButton {
                                visible: parent.parent.modelData[0] === "color"
                                theme: catalog.theme; text: "Escolher cor"
                                onClicked: { picker.selectedColor = input.text; picker.open() }
                            }
                            ColorDialog {
                                id: picker
                                title: "Cor do perfil fiscal"
                                onAccepted: input.text = String(selectedColor)
                            }
                        }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: editor.kind === "rule"
                    Label { text: "Grupo de produtos" }
                    ComboBox {
                        id: group
                        Layout.fillWidth: true
                        model: catalog.state.groups
                        textRole: "name"; valueRole: "id"
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: editor.kind === "rule"
                    Label { text: "Perfil fiscal" }
                    ComboBox {
                        id: profile
                        Layout.fillWidth: true
                        model: catalog.state.profiles
                        textRole: "name"; valueRole: "id"
                    }
                }
            }
            CheckBox { id: review; visible: editor.kind === "rule"; text: "Requer revisão fiscal" }
            Label {
                Layout.fillWidth: true
                visible: !!editor.error
                text: editor.error
                wrapMode: Text.WordWrap
            }
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            HubButton { theme: catalog.theme; text: "Cancelar"; onClicked: editor.close() }
            HubButton {
                theme: catalog.theme; text: "Salvar"; primary: true
                onClicked: {
                    editor.error = catalog.pricing.saveConfig(editor.kind, editor.key, editor.fieldValues())
                    if (!editor.error)
                        editor.close()
                }
            }
        }
    }
}
