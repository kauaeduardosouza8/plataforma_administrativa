import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: tools
    required property QtObject returns
    required property var theme

    function openDetails(id) {
        details.record = returns.details(id)
        if (details.record.id)
            details.open()
    }
    function openTransition(id, credit) {
        transition.record = returns.details(id)
        transition.credit = credit
        transition.error = ""
        eventDate.text = returns.today()
        reference.clear()
        eventNotes.clear()
        creditValue.text = transition.record.remaining || ""
        creditMethod.currentIndex = -1
        transition.open()
    }
    function openRegistry(kind, id) {
        registry.kind = kind
        registry.record = returns.registry(kind, id)
        registryName.text = registry.record.legal_name || registry.record.name || ""
        registryCnpj.text = registry.record.cnpj || ""
        registry.error = ""
        registry.open()
    }
    function openFilters() {
        filters.data = returns.filterValues
        filters.error = ""
        filters.open()
    }

    component Caption: Text {
        color: tools.theme.text
        font.pointSize: 10 * tools.theme.font_scale / 100
        textFormat: Text.PlainText
    }
    component FormDialog: Dialog {
        popupType: Popup.Window
        parent: tools.parent
        anchors.centerIn: parent
        width: 495
        modal: true
        property string error
        palette.window: tools.theme.surface
        palette.windowText: tools.theme.text
        palette.text: tools.theme.text
        palette.base: tools.theme.field
        palette.button: tools.theme.surface
        palette.buttonText: tools.theme.text
    }
    component Choice: ComboBox {
        Layout.fillWidth: true
        textRole: "name"
        valueRole: "id"
    }
    component ErrorText: Caption {
        Layout.fillWidth: true
        Layout.columnSpan: 2
        visible: text !== ""
        color: tools.theme.danger
        wrapMode: Text.WordWrap
    }

    FormDialog {
        id: filters
        title: "Filtros de devoluções"
        property var data: ({})
        contentItem: GridLayout {
            columns: 2
            Caption { text: "Cadastro a partir de" }
            TextField { id: fromDate; Layout.fillWidth: true; text: filters.data.registered_from || ""; placeholderText: "DD/MM/AAAA" }
            Caption { text: "Cadastro até" }
            TextField { id: toDate; Layout.fillWidth: true; text: filters.data.registered_to || ""; placeholderText: "DD/MM/AAAA" }
            Caption { text: "Fornecedor" }
            Choice {
                id: filterSupplier
                model: [{id: 0, name: "Todos"}].concat(tools.returns.options.suppliers)
                currentIndex: Math.max(0, indexOfValue(filters.data.supplier_id || 0))
            }
            Caption { text: "Motivo" }
            Choice {
                id: filterReason
                model: [{id: 0, name: "Todos"}].concat(tools.returns.options.reasons)
                currentIndex: Math.max(0, indexOfValue(filters.data.reason_id || 0))
            }
            Caption { text: "Forma de crédito" }
            Choice {
                id: filterMethod
                model: [{id: 0, name: "Todas"}].concat(tools.returns.options.credit_methods)
                currentIndex: Math.max(0, indexOfValue(filters.data.credit_method_id || 0))
            }
            Caption { text: "Valor mínimo" }
            TextField { id: minimum; Layout.fillWidth: true; text: filters.data.minimum || "" }
            Caption { text: "Valor máximo" }
            TextField { id: maximum; Layout.fillWidth: true; text: filters.data.maximum || "" }
            Item {}
            CheckBox { id: incomplete; text: "Somente cadastros incompletos"; checked: filters.data.incomplete_only === true }
            ErrorText { text: filters.error }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: tools.theme; text: "Limpar"; onClicked: filters.data = ({}) }
                HubButton { theme: tools.theme; text: "Cancelar"; onClicked: filters.close() }
                HubButton {
                    theme: tools.theme
                    primary: true
                    text: "Aplicar"
                    onClicked: {
                        filters.error = tools.returns.setFilters({
                            registered_from: fromDate.text, registered_to: toDate.text,
                            supplier_id: filterSupplier.currentValue, reason_id: filterReason.currentValue,
                            credit_method_id: filterMethod.currentValue, minimum: minimum.text,
                            maximum: maximum.text, incomplete_only: incomplete.checked
                        })
                        if (!filters.error)
                            filters.close()
                    }
                }
            }
        }
    }
    FormDialog {
        id: registry
        title: record.id ? "Editar cadastro" : "Novo cadastro"
        property string kind
        property var record: ({})
        contentItem: GridLayout {
            columns: 2
            Caption { text: registry.kind === "suppliers" ? "Razão social" : "Nome" }
            TextField { id: registryName; Layout.fillWidth: true; Accessible.name: "Nome" }
            Caption { visible: registry.kind === "suppliers"; text: "CNPJ" }
            TextField {
                id: registryCnpj
                visible: registry.kind === "suppliers"
                Layout.fillWidth: true
                inputMask: "00.000.000/0000-00;_"
                Accessible.name: "CNPJ"
            }
            ErrorText { text: registry.error }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: tools.theme; text: "Cancelar"; onClicked: registry.close() }
                HubButton {
                    theme: tools.theme
                    primary: true
                    text: "Salvar"
                    onClicked: {
                        const result = tools.returns.saveRegistry(registry.kind, registry.record.id || 0,
                                                                 registryName.text, registryCnpj.text)
                        registry.error = result.error || ""
                        if (!registry.error) {
                            registry.close()
                            if (transition.opened && registry.kind === "credit_methods")
                                creditMethod.currentIndex = creditMethod.indexOfValue(result.id)
                        }
                    }
                }
            }
        }
    }
    FormDialog {
        id: transition
        title: credit ? "Registrar recebimento de crédito" : "Registrar coleta"
        property var record: ({})
        property bool credit
        contentItem: GridLayout {
            columns: 2
            Caption { text: "Data" }
            TextField { id: eventDate; Layout.fillWidth: true; Accessible.name: "Data"; placeholderText: "DD/MM/AAAA" }
            Caption { visible: transition.credit; text: "Forma de recebimento" }
            RowLayout {
                visible: transition.credit
                Layout.fillWidth: true
                Choice { id: creditMethod; model: tools.returns.options.credit_methods; Accessible.name: "Forma de recebimento" }
                HubButton { theme: tools.theme; text: "Cadastrar"; onClicked: tools.openRegistry("credit_methods", 0) }
            }
            Caption { visible: transition.credit; text: "Valor recebido" }
            TextField { id: creditValue; visible: transition.credit; Layout.fillWidth: true; Accessible.name: "Valor recebido" }
            Caption { visible: transition.credit; text: "Referência" }
            TextField { id: reference; visible: transition.credit; Layout.fillWidth: true; Accessible.name: "Referência" }
            Caption { text: "Observação" }
            TextField { id: eventNotes; Layout.fillWidth: true; Accessible.name: "Observação" }
            ErrorText { text: transition.error }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: tools.theme; text: "Cancelar"; onClicked: transition.close() }
                HubButton {
                    theme: tools.theme
                    primary: true
                    text: "Confirmar"
                    onClicked: {
                        if (transition.credit && !creditMethod.currentValue) {
                            transition.error = "Selecione a forma de recebimento."
                            return
                        }
                        transition.error = tools.returns.advance(transition.record.id, eventDate.text, eventNotes.text,
                            transition.credit ? creditMethod.currentValue : 0, creditValue.text, reference.text)
                        if (!transition.error)
                            transition.close()
                    }
                }
            }
        }
    }
    FormDialog {
        id: details
        width: Math.min(820, parent.width - 24)
        height: Math.min(700, parent.height - 12)
        title: "Devolução #" + (record.id || "")
        property var record: ({})
        contentItem: ScrollView {
            id: detailsScroll
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                width: detailsScroll.availableWidth
                spacing: 9
                Caption { text: details.record.status || ""; font.weight: Font.Bold }
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    uniformCellWidths: true
                    Repeater {
                        model: details.record.fields || []
                        delegate: ColumnLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Caption { text: parent.modelData.label; color: tools.theme.muted }
                            Caption { Layout.fillWidth: true; text: parent.modelData.value; wrapMode: Text.WordWrap }
                        }
                    }
                }
                Caption { text: "Produtos desta devolução" }
                CmedList {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 120
                    theme: tools.theme
                    headers: ["Produto", "Quantidade", "Unidade", "Valor"]
                    widths: [.52, .17, .14, .17]
                    rows: details.record.items || []
                }
                Caption {
                    Layout.fillWidth: true
                    visible: !!details.record.notes
                    text: "Observações\n" + (details.record.notes || "")
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    visible: receipts.rows.length > 0
                    Layout.fillWidth: true
                    Caption { Layout.fillWidth: true; text: "Recebimentos de crédito" }
                    HubButton {
                        theme: tools.theme
                        text: "Estornar selecionado"
                        enabled: !!receipts.rows[receipts.selectedRow] && !receipts.rows[receipts.selectedRow].reversed
                        onClicked: {
                            reverse.recordId = receipts.rows[receipts.selectedRow].id
                            reverseReason.clear()
                            reverse.error = ""
                            reverse.open()
                        }
                    }
                }
                CmedList {
                    id: receipts
                    visible: rows.length > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: 125
                    theme: tools.theme
                    headers: ["Data", "Forma", "Valor", "Referência", "Situação", "Observação"]
                    widths: [.14, .17, .13, .15, .12, .29]
                    rows: details.record.receipts || []
                }
                Caption { text: "Histórico de movimentações" }
                CmedList {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 150
                    theme: tools.theme
                    headers: ["Data", "Etapa anterior", "Nova etapa", "Detalhes"]
                    widths: [.14, .22, .22, .42]
                    rows: details.record.history || []
                }
                HubButton { theme: tools.theme; text: "Fechar"; Layout.alignment: Qt.AlignRight; onClicked: details.close() }
            }
        }
    }
    FormDialog {
        id: reverse
        title: "Estornar recebimento"
        property int recordId
        contentItem: ColumnLayout {
            Caption { text: "Informe o motivo do estorno. O saldo será reaberto." }
            TextField { id: reverseReason; Layout.fillWidth: true; Accessible.name: "Motivo do estorno" }
            ErrorText { text: reverse.error }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: tools.theme; text: "Cancelar"; onClicked: reverse.close() }
                HubButton {
                    theme: tools.theme
                    text: "Estornar"
                    primary: true
                    onClicked: {
                        reverse.error = tools.returns.reverseCredit(reverse.recordId, reverseReason.text)
                        if (!reverse.error) {
                            reverse.close()
                            details.record = tools.returns.details(details.record.id)
                        }
                    }
                }
            }
        }
    }
}
