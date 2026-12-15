import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

Item {
    id: forms
    required property QtObject tasks
    required property var theme
    readonly property real textScale: theme.font_scale / 100

    function showNotice(title, message) { feedback.title = title; feedback.message = message; feedback.open() }
    function openCapture() { captureText.clear(); capture.open() }
    function openTask(id) {
        editor.record = tasks.edit(id)
        editor.error = ""
        editor.open()
    }
    function openPostpone(record) {
        postpone.record = record
        postpone.error = ""
        reason.clear()
        postponeDate.text = Qt.formatDate(postpone.tomorrow(), "dd/MM/yyyy")
        postpone.open()
    }
    function openRemove(record) { remove.record = record; remove.open() }
    function openReview() { review.stats = tasks.review(); review.open() }
    function openMonth() { analysis.stats = tasks.monthAnalysis(); analysis.open() }
    function openMetrics() { metrics.stats = tasks.weekMetrics(); metrics.open() }
    function openCategories() { categories.open() }
    function openFocus() {
        focusDialog.taskTitle = tasks.focusTitle()
        if (!focusDialog.taskTitle) {
            showNotice("Modo foco", "Não há tarefas pendentes para focar neste dia.")
            return
        }
        focusMode.currentIndex = 0
        focusDialog.reset()
        focusDialog.open()
    }

    component Caption: Text {
        color: forms.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * forms.textScale
        textFormat: Text.PlainText
    }
    component FormDialog: Dialog {
        popupType: Popup.Window
        parent: forms.parent
        anchors.centerIn: parent
        width: 490
        modal: true
        property string error
        palette.window: forms.theme.surface
        palette.windowText: forms.theme.text
        palette.base: forms.theme.field
        palette.text: forms.theme.text
        palette.button: forms.theme.surface
        palette.buttonText: forms.theme.text
    }
    component ErrorText: Caption {
        Layout.fillWidth: true
        visible: text !== ""
        color: forms.theme.danger
        wrapMode: Text.WordWrap
    }
    component Choice: ComboBox {
        Layout.fillWidth: true
        textRole: "label"
        valueRole: "key"
    }

    FormDialog {
        id: feedback
        property string message
        standardButtons: Dialog.Ok
        contentItem: Caption { text: feedback.message; wrapMode: Text.WordWrap }
    }
    FormDialog {
        id: capture
        title: "Captura rápida"
        onOpened: captureText.forceActiveFocus()
        contentItem: ColumnLayout {
            Caption { text: "Tarefa ou ideia:" }
            TextField {
                id: captureText
                Layout.fillWidth: true
                Accessible.name: "Tarefa ou ideia"
                onAccepted: capture.confirm()
            }
            ErrorText { text: capture.error }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: capture.close() }
                HubButton { theme: forms.theme; text: "Capturar"; primary: true; onClicked: capture.confirm() }
            }
        }
        function confirm() {
            error = forms.tasks.capture(captureText.text)
            if (!error)
                close()
        }
    }
    FormDialog {
        id: editor
        width: 570
        title: record.id ? "Editar tarefa" : "Nova tarefa"
        property var record: ({})
        readonly property var weekdays: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        onOpened: taskTitle.forceActiveFocus()
        function save() {
            const checked = []
            for (let index = 0; index < weekChecks.count; index++)
                if (weekChecks.itemAt(index).checked)
                    checked.push(weekdays[index])
            error = forms.tasks.save(record.id || 0, {
                title: taskTitle.text, description: description.text, priority: priority.currentValue,
                category_id: taskCategory.currentValue, difficulty: difficulty.currentValue,
                start_time: scheduled.checked ? start.text : "", end_time: scheduled.checked ? end.text : "",
                recurrence: frequency.currentValue, recurrence_days: checked.join(","), recurrence_count: times.value
            })
            if (!error)
                close()
        }
        contentItem: GridLayout {
            columns: 2
            columnSpacing: 10
            rowSpacing: 7
            Caption { text: "Título" }
            TextField { id: taskTitle; Layout.fillWidth: true; text: editor.record.title || ""; Accessible.name: "Título" }
            Caption { text: "Descrição" }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 65
                TextArea { id: description; text: editor.record.description || ""; wrapMode: TextEdit.Wrap; Accessible.name: "Descrição" }
            }
            Caption { text: "Prioridade" }
            Choice {
                id: priority
                model: [{key: "low", label: "Baixa"}, {key: "normal", label: "Normal"}, {key: "high", label: "Alta"}]
                currentIndex: indexOfValue(editor.record.priority || "normal")
            }
            Caption { text: "Categoria" }
            RowLayout {
                Layout.fillWidth: true
                ComboBox {
                    id: taskCategory
                    Layout.fillWidth: true
                    model: [{id: 0, name: "Sem categoria"}].concat(forms.tasks.categories)
                    textRole: "name"
                    valueRole: "id"
                    currentIndex: Math.max(0, indexOfValue(editor.record.category_id || 0))
                }
                HubButton { theme: forms.theme; text: "Nova"; onClicked: categoryEditor.openRecord({}) }
            }
            Caption { text: "Dificuldade" }
            Choice {
                id: difficulty
                model: [{key: "easy", label: "Fácil"}, {key: "medium", label: "Média"}, {key: "hard", label: "Difícil"}]
                currentIndex: indexOfValue(editor.record.difficulty || "medium")
            }
            Item {}
            CheckBox { id: scheduled; text: "Definir horário"; checked: !!editor.record.start_time }
            Caption { visible: scheduled.checked; text: "Horário" }
            RowLayout {
                visible: scheduled.checked
                TextField { id: start; text: editor.record.start_time || "08:00"; inputMask: "00:00"; Accessible.name: "Início" }
                Caption { text: "até" }
                TextField { id: end; text: editor.record.end_time || "09:00"; inputMask: "00:00"; Accessible.name: "Término" }
            }
            Caption { text: "Recorrência" }
            Choice {
                id: frequency
                model: [{key: "none", label: "Nenhuma (tarefa única)"}, {key: "daily", label: "Diária"},
                        {key: "weekly", label: "Semanal"}, {key: "monthly", label: "Mensal"}]
                currentIndex: indexOfValue(editor.record.recurrence || "none")
            }
            Caption { visible: frequency.currentValue !== "none"; text: "Ocorrências futuras" }
            SpinBox {
                id: times
                visible: frequency.currentValue !== "none"
                from: 1
                to: 365
                value: editor.record.recurrence_count || 1
                editable: true
            }
            RowLayout {
                visible: frequency.currentValue === "weekly"
                Layout.columnSpan: 2
                Repeater {
                    id: weekChecks
                    model: editor.weekdays
                    delegate: CheckBox {
                        required property int index
                        required property string modelData
                        text: forms.tasks.weekdayNames[index]
                        checked: (editor.record.recurrence_days || "").split(",").includes(modelData)
                    }
                }
            }
            ErrorText { Layout.columnSpan: 2; text: editor.error }
            RowLayout {
                Layout.columnSpan: 2
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: editor.close() }
                HubButton { theme: forms.theme; text: "Salvar"; primary: true; onClicked: editor.save() }
            }
        }
    }
    FormDialog {
        id: postpone
        title: "Adiar tarefa"
        property var record: ({})
        function today() { return Qt.formatDate(new Date(), "yyyy-MM-dd") }
        function tomorrow() {
            const now = new Date()
            now.setDate(now.getDate() + 1)
            return now
        }
        function save(day) {
            error = forms.tasks.postpone(record.id, day, reason.text)
            if (!error)
                close()
        }
        contentItem: ColumnLayout {
            Caption { Layout.fillWidth: true; text: "Adiar “" + (postpone.record.title || "") + "”"; wrapMode: Text.WordWrap }
            Caption { text: "Escolha para quando esta tarefa deve ser movida." }
            TextField { id: postponeDate; Layout.fillWidth: true; placeholderText: "DD/MM/AAAA"; Accessible.name: "Nova data" }
            TextField { id: reason; Layout.fillWidth: true; placeholderText: "Motivo do adiamento (opcional)" }
            ErrorText { text: postpone.error }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { visible: postpone.record.task_date !== postpone.today(); theme: forms.theme; text: "Mover para hoje"; onClicked: postpone.save(postpone.today()) }
                HubButton { theme: forms.theme; text: "Amanhã"; onClicked: postpone.save(Qt.formatDate(postpone.tomorrow(), "yyyy-MM-dd")) }
                HubButton { theme: forms.theme; text: "Usar data"; onClicked: postpone.save(postponeDate.text) }
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: postpone.close() }
            }
        }
    }
    FormDialog {
        id: remove
        title: recurring ? "Excluir tarefa recorrente" : "Excluir tarefa"
        property var record: ({})
        readonly property bool recurring: !!record.parent_id || (!!record.recurrence && record.recurrence !== "none")
        contentItem: ColumnLayout {
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: remove.recurring ? "Esta tarefa faz parte de uma recorrência. O que você deseja excluir?"
                    : "Tem certeza que deseja excluir esta tarefa? Esta ação não pode ser desfeita."
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: remove.close() }
                HubButton {
                    theme: forms.theme
                    text: remove.recurring ? "Apenas esta tarefa" : "Excluir"
                    onClicked: { forms.tasks.remove(remove.record.id, false); remove.close() }
                }
                HubButton {
                    visible: remove.recurring
                    theme: forms.theme
                    text: "Esta e posteriores"
                    onClicked: { forms.tasks.remove(remove.record.id, true); remove.close() }
                }
            }
        }
    }
    FormDialog {
        id: review
        title: "Revisão do dia"
        height: 360
        property var stats: ({})
        contentItem: ColumnLayout {
            Caption {
                text: "Concluídas: " + (review.stats.completed || 0) + " · Pendentes: " + (review.stats.pending || 0)
                    + " · Adiamentos registrados: " + (review.stats.postponed || 0)
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                TextArea { id: reviewNotes; text: review.stats.notes || ""; placeholderText: "Notas rápidas sobre o dia..."; wrapMode: TextEdit.Wrap }
            }
            CheckBox { id: movePending; text: "Mover as tarefas pendentes para amanhã" }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: review.close() }
                HubButton { theme: forms.theme; text: "Salvar revisão"; primary: true; onClicked: { forms.tasks.saveReview(reviewNotes.text, movePending.checked); review.close() } }
            }
        }
    }
    FormDialog {
        id: focusDialog
        title: "Modo foco"
        width: 380
        property string taskTitle
        property int remaining: 1500
        function reset() { countdown.stop(); remaining = [1500, 3000, 300][focusMode.currentIndex] }
        onClosed: countdown.stop()
        Timer {
            id: countdown
            interval: 1000
            repeat: true
            onTriggered: {
                focusDialog.remaining--
                if (focusDialog.remaining <= 0) {
                    stop()
                    forms.showNotice("Modo foco", "Sessão concluída.")
                }
            }
        }
        contentItem: ColumnLayout {
            Caption { Layout.fillWidth: true; text: focusDialog.taskTitle; wrapMode: Text.WordWrap }
            ComboBox { id: focusMode; model: ["25 min foco", "50 min foco", "5 min pausa"]; onActivated: focusDialog.reset() }
            Caption {
                Layout.alignment: Qt.AlignHCenter
                font.pointSize: 30 * forms.textScale
                text: String(Math.floor(focusDialog.remaining / 60)).padStart(2, "0") + ":" + String(focusDialog.remaining % 60).padStart(2, "0")
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: countdown.running ? "Pausar" : "Iniciar"; onClicked: countdown.running ? countdown.stop() : countdown.start() }
                HubButton { theme: forms.theme; text: "Reiniciar"; onClicked: focusDialog.reset() }
                HubButton { theme: forms.theme; text: "Fechar"; onClicked: focusDialog.close() }
            }
        }
    }
    FormDialog {
        id: analysis
        title: "Análise mensal"
        width: 760
        height: 520
        property var stats: ({})
        contentItem: ColumnLayout {
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "Total: " + (analysis.stats.total || 0) + " · Pendentes: " + (analysis.stats.pending || 0)
                    + " · Concluídas: " + (analysis.stats.completed || 0) + " · Alta prioridade: " + (analysis.stats.high || 0)
                    + " · Adiadas: " + (analysis.stats.postponed || 0)
            }
            CmedList {
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: forms.theme
                headers: ["Data", "Tarefa", "Categoria", "Situação"]
                widths: [.17, .48, .20, .15]
                rows: (analysis.stats.tasks || []).map(task => ({
                    values: [task.task_date.split("-").reverse().join("/"), task.title, task.category_name || "Sem categoria",
                             task.completed ? "Concluída" : "Pendente"]
                }))
            }
            HubButton { theme: forms.theme; text: "Fechar"; Layout.alignment: Qt.AlignRight; onClicked: analysis.close() }
        }
    }
    FormDialog {
        id: metrics
        title: "Métricas semanais"
        width: 660
        height: 480
        property var stats: ({})
        contentItem: ColumnLayout {
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "Total: " + (metrics.stats.total || 0) + " · Concluídas: " + (metrics.stats.completed_total || 0)
                    + " · Pendentes: " + (metrics.stats.pending_due || 0) + " · Futuras: " + (metrics.stats.future || 0)
                    + " · Aproveitamento: " + Number(metrics.stats.completion_rate || 0).toFixed(1) + "%"
            }
            CmedList {
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: forms.theme
                headers: ["Data", "Total", "Concluídas"]
                widths: [.40, .30, .30]
                rows: (metrics.stats.daily || []).map(day => ({
                    values: [day.date.split("-").reverse().join("/"), String(day.total), String(day.completed)]
                }))
            }
            CmedList {
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: forms.theme
                headers: ["Categoria", "Total"]
                widths: [.75, .25]
                rows: (metrics.stats.categories || []).map(category => ({values: [category.name, String(category.total)]}))
            }
            Caption { text: "Adiados: " + (metrics.stats.postponed || 0) + " · Recorrentes: " + (metrics.stats.recurring || 0)
                    + " · Agendados: " + (metrics.stats.scheduled || 0) + " · Alta prioridade: " + (metrics.stats.high_priority || 0) }
            HubButton { theme: forms.theme; text: "Fechar"; Layout.alignment: Qt.AlignRight; onClicked: metrics.close() }
        }
    }
    FormDialog {
        id: categories
        title: "Gerenciar categorias"
        height: 355
        contentItem: ColumnLayout {
            CmedList {
                id: categoryList
                Layout.fillWidth: true
                Layout.fillHeight: true
                theme: forms.theme
                headers: ["Nome", "Cor"]
                widths: [.75, .25]
                rows: forms.tasks.categories.map(item => ({id: item.id, values: [item.name, item.color]}))
                onActivated: index => categoryEditor.openRecord(forms.tasks.categories[index])
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Nova"; primary: true; onClicked: categoryEditor.openRecord({}) }
                HubButton { theme: forms.theme; text: "Editar"; enabled: categoryList.selectedRow >= 0; onClicked: categoryEditor.openRecord(forms.tasks.categories[categoryList.selectedRow]) }
                HubButton {
                    theme: forms.theme
                    text: "Excluir"
                    enabled: categoryList.selectedRow >= 0
                    onClicked: { categoryDelete.record = categoryList.rows[categoryList.selectedRow].id; categoryDelete.open() }
                }
                HubButton { theme: forms.theme; text: "Fechar"; onClicked: categories.close() }
            }
        }
    }
    FormDialog {
        id: categoryDelete
        title: "Excluir categoria"
        property int record
        standardButtons: Dialog.Yes | Dialog.No
        contentItem: Caption { text: "Excluir a categoria selecionada? As tarefas serão preservadas."; wrapMode: Text.WordWrap }
        onAccepted: forms.tasks.removeCategory(record)
    }
    NativeDialogs.ColorDialog { id: picker; title: "Escolher cor da categoria"; onAccepted: categoryColor.text = selectedColor.toString() }
    FormDialog {
        id: categoryEditor
        title: record.id ? "Editar categoria" : "Nova categoria"
        property var record: ({})
        function openRecord(data) {
            record = data
            categoryName.text = data.name || ""
            categoryColor.text = data.color || "#5C6BC0"
            error = ""
            open()
        }
        contentItem: ColumnLayout {
            TextField { id: categoryName; Layout.fillWidth: true; placeholderText: "Nome da categoria"; Accessible.name: "Nome da categoria" }
            RowLayout {
                TextField { id: categoryColor; maximumLength: 7; Accessible.name: "Cor da categoria" }
                HubButton { theme: forms.theme; text: "Escolher cor"; onClicked: { picker.selectedColor = categoryColor.text; picker.open() } }
            }
            ErrorText { text: categoryEditor.error }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                HubButton { theme: forms.theme; text: "Cancelar"; onClicked: categoryEditor.close() }
                HubButton {
                    theme: forms.theme
                    text: "Salvar"
                    primary: true
                    onClicked: {
                        categoryEditor.error = forms.tasks.saveCategory(categoryEditor.record.id || 0, categoryName.text, categoryColor.text)
                        if (!categoryEditor.error)
                            categoryEditor.close()
                    }
                }
            }
        }
    }
}
