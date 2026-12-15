import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: page
    required property QtObject tasks
    readonly property var theme: tasks.theme
    readonly property var stateData: tasks.state
    readonly property var dateLocale: Qt.locale(tasks.dateLocale)
    readonly property var calendarMarkers: tasks.calendarMarkers
    readonly property bool reminders: stateData.view === 2
    readonly property real textScale: theme.font_scale / 100
    readonly property var priorities: [
        {id: "all", name: "Prioridade"}, {id: "low", name: "Baixa"},
        {id: "normal", name: "Normal"}, {id: "high", name: "Alta"}
    ]
    color: theme.bg
    palette.window: theme.surface
    palette.windowText: theme.text
    palette.base: theme.field
    palette.text: theme.text
    palette.button: theme.surface
    palette.buttonText: theme.text
    palette.highlight: theme.selection
    palette.highlightedText: theme.selection_text

    function choose(value) { tasks.selectDate(Qt.formatDate(value, "yyyy-MM-dd")) }
    function moveMonth(step) { choose(new Date(stateData.year, stateData.month + step, 1)) }
    function dayCaption(value) { return Qt.formatDate(value, "dd/MM/yyyy") }
    function capture() {
        if (tasks.quickTitle.trim())
            tasks.capture(tasks.quickTitle)
        else
            forms.openCapture()
    }

    component Caption: Text {
        color: page.theme.text
        font.family: "Segoe UI"
        font.pointSize: 10 * page.textScale
        textFormat: Text.PlainText
    }
    component IconButton: Button {
        id: iconButton
        required property string glyph
        required property string hint
        Layout.preferredWidth: 32
        Layout.preferredHeight: 32
        padding: 6
        hoverEnabled: true
        Accessible.name: hint
        ToolTip.visible: hovered
        ToolTip.text: hint
        ToolTip.delay: 550
        contentItem: Image { source: page.tasks.icon(iconButton.glyph, page.theme.text); fillMode: Image.PreserveAspectFit }
        background: Rectangle {
            color: iconButton.hovered ? page.theme.hero_bg : page.theme.surface
            radius: page.theme.control
            border.color: iconButton.visualFocus ? page.theme.accent_ink : page.theme.border
        }
    }

    TaskForms { id: forms; tasks: page.tasks; theme: page.theme }
    Connections {
        target: page.tasks
        function onNotice(title, message) { forms.showNotice(title, message) }
    }
    RowLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 12

        Rectangle {
            visible: page.stateData.calendar
            Layout.fillHeight: true
            Layout.preferredWidth: Math.max(235, Math.min(320, page.width * .29))
            Layout.minimumWidth: 215
            radius: page.theme.panel
            color: page.theme.deep
            border.color: page.theme.border
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    HubButton { theme: page.theme; text: "‹"; Accessible.name: "Mês anterior"; onClicked: page.moveMonth(-1) }
                    Caption {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        font.weight: Font.DemiBold
                        text: page.dateLocale.standaloneMonthName(page.stateData.month) + " " + page.stateData.year
                    }
                    HubButton { theme: page.theme; text: "›"; Accessible.name: "Próximo mês"; onClicked: page.moveMonth(1) }
                }
                DayOfWeekRow { Layout.fillWidth: true; locale: page.dateLocale }
                MonthGrid {
                    id: month
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(265, page.height * .48)
                    month: page.stateData.month
                    year: page.stateData.year
                    locale: page.dateLocale
                    delegate: Button {
                        id: day
                        required property var model
                        readonly property string iso: Qt.formatDate(model.date, "yyyy-MM-dd")
                        readonly property int count: page.calendarMarkers[iso] ?? 0
                        padding: 0
                        text: String(model.day)
                        Accessible.name: page.dayCaption(model.date) + (count ? ", " + count + " tarefas pendentes" : "")
                        opacity: model.month === month.month ? 1 : .48
                        onClicked: page.choose(model.date)
                        background: Rectangle {
                            radius: page.theme.control
                            color: day.iso === page.stateData.day ? page.theme.accent : day.hovered ? page.theme.hero_bg : "transparent"
                            border.width: day.visualFocus ? 1 : 0
                            border.color: page.theme.accent_ink
                        }
                        contentItem: Item {
                            Caption {
                                anchors.centerIn: parent
                                text: day.text
                                color: day.iso === page.stateData.day ? page.theme.accent_text : page.theme.text
                            }
                            Rectangle {
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 2
                                visible: page.calendarMarkers[day.iso] !== undefined
                                width: 5
                                height: 5
                                radius: 2.5
                                color: day.iso === page.stateData.day ? page.theme.accent_text
                                     : day.count ? page.theme.accent_ink : page.theme.muted
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption {
                        Layout.fillWidth: true
                        text: "• Pendentes   ◦ Concluídas"
                        color: page.theme.muted
                    }
                    HubButton { theme: page.theme; text: "Hoje"; onClicked: page.choose(new Date()) }
                }
                Item { Layout.fillHeight: true }
            }
        }
        Rectangle {
            visible: !page.stateData.calendar
            Layout.preferredWidth: 96
            Layout.fillHeight: true
            radius: page.theme.panel
            color: page.theme.deep
            border.color: page.theme.border
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 3
                Repeater {
                    model: page.tasks.currentWeek
                    HubButton {
                        required property var modelData
                        required property int index
                        objectName: "taskWeekDay_" + index
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        theme: page.theme
                        primary: modelData.day === page.stateData.day
                        normalBackground: primary ? page.theme.accent
                            : modelData.today ? page.theme.hero_bg : page.theme.surface
                        text: page.tasks.weekdayNames[index] + "\n" + modelData.number
                              + (page.calendarMarkers[modelData.day] !== undefined ? "\n•" : "")
                        Accessible.name: modelData.day
                        onClicked: page.tasks.selectDate(modelData.day)
                    }
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                spacing: 5
                IconButton {
                    glyph: page.stateData.calendar ? "collapse" : "expand"
                    hint: page.stateData.calendar ? "Recolher calendário" : "Mostrar calendário"
                    onClicked: page.tasks.toggleCalendar()
                }
                IconButton { visible: page.stateData.calendar; glyph: "calendar"; hint: "Análise mensal"; onClicked: forms.openMonth() }
                IconButton { visible: page.stateData.calendar; glyph: "chart"; hint: "Métricas"; onClicked: forms.openMetrics() }
                IconButton {
                    glyph: "restock"
                    hint: page.tasks.syncStatus || "Sincronizar lembretes de cobrança"
                    onClicked: page.tasks.sync(true)
                }
                IconButton { visible: page.stateData.calendar; glyph: "settings"; hint: "Gerenciar categorias"; onClicked: forms.openCategories() }
                Item { Layout.fillWidth: true }
                Caption {
                    visible: page.stateData.calendar
                    text: page.tasks.clock
                    font.family: page.theme.family
                    font.pointSize: 22 * page.textScale
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Caption {
                    Layout.fillWidth: true
                    objectName: "tasksDateCaption"
                    text: page.stateData.dateCaption
                    font.family: page.theme.family
                    font.weight: page.theme.weight
                    font.pointSize: 16 * page.textScale
                    elide: Text.ElideRight
                }
                HubButton { theme: page.theme; text: "Filtros e ações"; onClicked: page.tasks.toggleTools() }
            }
            RowLayout {
                visible: !page.reminders
                Layout.fillWidth: true
                TextField {
                    id: quick
                    Layout.fillWidth: true
                    placeholderText: "Digite o título de uma nova tarefa..."
                    text: page.tasks.quickTitle
                    Accessible.name: placeholderText
                    onTextEdited: page.tasks.setDraft(text)
                    onAccepted: forms.openTask(0)
                }
                HubButton { theme: page.theme; text: "+ Nova Tarefa"; primary: true; onClicked: forms.openTask(0) }
                HubButton { theme: page.theme; text: "Capturar"; onClicked: page.capture() }
            }
            ColumnLayout {
                visible: !page.reminders && page.stateData.tools
                Layout.fillWidth: true
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    HubButton { Layout.fillWidth: true; theme: page.theme; text: "Planejar"; onClicked: page.tasks.plan() }
                    HubButton { Layout.fillWidth: true; theme: page.theme; text: "Foco"; onClicked: forms.openFocus() }
                    HubButton { Layout.fillWidth: true; theme: page.theme; text: "Revisão"; onClicked: forms.openReview() }
                }
                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        Layout.fillWidth: true
                        placeholderText: "Filtrar tarefas..."
                        text: page.stateData.filters.search
                        Accessible.name: placeholderText
                        onTextEdited: page.tasks.setFilter("search", text)
                    }
                    ComboBox {
                        Layout.preferredWidth: 130
                        model: [{id: 0, name: "Categoria"}].concat(page.tasks.categories)
                        textRole: "name"
                        valueRole: "id"
                        currentIndex: Math.max(0, indexOfValue(page.stateData.filters.category))
                        onActivated: page.tasks.setFilter("category", currentValue)
                    }
                    ComboBox {
                        Layout.preferredWidth: 112
                        model: page.priorities
                        textRole: "name"
                        valueRole: "id"
                        currentIndex: Math.max(0, indexOfValue(page.stateData.filters.priority))
                        onActivated: page.tasks.setFilter("priority", currentValue)
                    }
                }
            }
            ComboBox {
                visible: page.reminders && page.stateData.reminderTools
                Layout.fillWidth: true
                model: [{name: "Todos os lembretes", id: "all"}, {name: "Pendentes de envio", id: "pending"}, {name: "Enviados", id: "sent"}]
                textRole: "name"
                valueRole: "id"
                currentIndex: Math.max(0, indexOfValue(page.stateData.filters.reminder))
                onActivated: page.tasks.setFilter("reminder", currentValue)
            }
            TabBar {
                Layout.fillWidth: true
                currentIndex: page.stateData.view
                onCurrentIndexChanged: page.tasks.selectView(currentIndex)
                TabButton { text: "Pendentes (" + page.tasks.counters.pending + ")"; font.pointSize: 10 * page.textScale }
                TabButton { text: "Concluídas (" + page.tasks.counters.completed + ")"; font.pointSize: 10 * page.textScale }
                TabButton { text: "Lembretes de cobrança (" + page.tasks.counters.reminders + ")"; font.pointSize: 10 * page.textScale }
            }
            ListView {
                id: cards
                objectName: "taskList"
                property int dragIndex: -1
                property point dragPosition
                property int insertionIndex: -1
                property real insertionY: 0
                readonly property real scrollMargin: Math.min(40, height / 4)
                readonly property bool pointerInList: dragPosition.x >= 0 && dragPosition.x < width
                                                       && dragPosition.y >= 0 && dragPosition.y < height
                readonly property real scrollStep: {
                    if (!pointerInList)
                        return 0
                    if (dragPosition.y < scrollMargin)
                        return (dragPosition.y - scrollMargin) / 3
                    if (dragPosition.y > height - scrollMargin)
                        return (dragPosition.y - height + scrollMargin) / 3
                    return 0
                }
                Layout.fillWidth: true
                Layout.fillHeight: true
                model: page.tasks.cards
                spacing: 6
                clip: true
                highlightFollowsCurrentItem: false
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                onModelChanged: cancelReorder()
                onVisibleChanged: if (!visible) cancelReorder()
                onContentYChanged: if (dragIndex >= 0) updateInsertion()

                function updateInsertion() {
                    insertionIndex = -1
                    if (!pointerInList)
                        return

                    const y = contentY + dragPosition.y
                    const x = width / 2
                    let row = indexAt(x, y)
                    if (row >= 0) {
                        const item = itemAtIndex(row)
                        if (y >= item.y + item.height / 2)
                            row++
                    } else {
                        // O espaço entre cartões também é um destino válido.
                        const above = indexAt(x, y - spacing)
                        row = above >= 0 ? above + 1 : indexAt(x, y + spacing)
                        const last = itemAtIndex(count - 1)
                        if (row < 0 && last && y >= last.y + last.height)
                            row = count
                    }
                    if (row < 0 || row === dragIndex || row === dragIndex + 1)
                        return

                    const next = itemAtIndex(row)
                    const previous = itemAtIndex(row - 1)
                    if (!next && !previous)
                        return
                    const gapY = next ? next.y - spacing / 2 : previous.y + previous.height + spacing / 2
                    insertionY = gapY - contentY
                    insertionIndex = row
                }

                function updateReorder(scenePosition) {
                    dragPosition = mapFromItem(null, scenePosition)
                    updateInsertion()
                }

                function cancelReorder() {
                    dragIndex = -1
                    insertionIndex = -1
                }

                function finishReorder(taskId) {
                    const source = dragIndex
                    const slot = insertionIndex
                    cancelReorder()
                    if (slot < 0)
                        return
                    const destination = slot > source ? slot - 1 : slot
                    if (page.tasks.move(taskId, destination - source)) {
                        Qt.callLater(function() {
                            if (page.tasks.cards[destination]?.id === taskId) {
                                cards.forceLayout()
                                cards.positionViewAtIndex(destination, ListView.Contain)
                                const item = cards.itemAtIndex(destination)
                                if (item && item.height <= cards.height) {
                                    // O ListView estima a altura até que o cartão entre na área visível.
                                    const bottom = item.y + item.height - cards.height
                                    cards.contentY = Math.max(bottom, Math.min(item.y, cards.contentY))
                                }
                            }
                        })
                    }
                }

                Timer {
                    interval: 16
                    repeat: true
                    running: cards.dragIndex >= 0 && cards.scrollStep !== 0
                    onTriggered: {
                        const top = cards.originY
                        const bottom = top + Math.max(0, cards.contentHeight - cards.height)
                        cards.contentY = Math.max(top, Math.min(bottom, cards.contentY + cards.scrollStep))
                    }
                }
                Rectangle {
                    parent: cards
                    visible: cards.insertionIndex >= 0
                    y: Math.max(0, Math.min(cards.height - height, cards.insertionY - height / 2))
                    width: cards.width - 4
                    height: 3
                    radius: 1.5
                    color: page.theme.accent_ink
                    z: 3
                }
                delegate: TaskCard {
                    id: taskCard
                    required property int index
                    objectName: "taskCard_" + modelData.id
                    width: cards.width - 4
                    theme: page.theme
                    reminder: page.reminders
                    canReorder: !reminder && cards.count > 1
                    border.color: cards.dragIndex === index ? page.theme.accent_ink : page.theme.border
                    onToggle: value => page.reminders ? page.tasks.sent(modelData.id, value) : page.tasks.complete(modelData.id, value)
                    onEdit: forms.openTask(modelData.id)
                    onPostpone: forms.openPostpone(modelData)
                    onRemove: forms.openRemove(modelData)

                    DragHandler {
                        parent: taskCard.dragHandle
                        enabled: taskCard.canReorder
                        target: null
                        xAxis.enabled: false
                        cursorShape: Qt.ClosedHandCursor
                        grabPermissions: PointerHandler.CanTakeOverFromItems
                        onCentroidChanged: if (active && cards.dragIndex === taskCard.index)
                                               cards.updateReorder(centroid.scenePosition)
                        onGrabChanged: (transition, point) => {
                            if (transition === PointerDevice.GrabExclusive) {
                                cards.cancelFlick()
                                // Mantém o cartão de origem carregado ao rolar a lista.
                                cards.currentIndex = taskCard.index
                                cards.dragIndex = taskCard.index
                                cards.updateReorder(point.scenePosition)
                            } else if (cards.dragIndex !== taskCard.index) {
                                return
                            } else if (transition === PointerDevice.UngrabExclusive) {
                                cards.updateReorder(point.scenePosition)
                                cards.finishReorder(taskCard.modelData.id)
                            } else if (transition === PointerDevice.CancelGrabExclusive) {
                                cards.cancelReorder()
                            }
                        }
                    }
                }
                Caption {
                    anchors.centerIn: parent
                    visible: !cards.count
                    color: page.theme.muted
                    text: page.reminders ? "Nenhum lembrete de cobrança para este dia."
                         : page.stateData.view === 1 ? "Nenhuma tarefa concluída para este dia."
                         : "Nenhuma tarefa pendente para este dia."
                }
            }
        }
    }
}
