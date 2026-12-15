import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: table
    required property var theme
    required property var headers
    required property var rows
    required property var widths
    signal activated(int index)
    signal removeRequested(int index)
    signal headerClicked(int index)
    signal rowSelected(int index)
    signal copyRequested(string value)
    signal checkRequested(int recordId, bool checked)
    property bool sortable: false
    property int selectedRow: list.currentIndex
    property var selectedKey: null
    property int rowHeight: Math.ceil(26 * theme.font_scale / 100)
    readonly property int headerHeight: Math.ceil(headerFont.implicitHeight + 8)
    readonly property var columnEdges: {
        const weights = headers.map((_, index) => Number(widths[index]) || 1)
        const total = weights.reduce((sum, weight) => sum + weight, 0)
        const available = Math.max(0, list.width - verticalBar.implicitWidth)
        let sum = 0
        return [0].concat(weights.map(weight => {
            sum += weight
            return Math.round(available * sum / total)
        }))
    }

    color: theme.surface
    radius: theme.control
    border.color: theme.border
    clip: true

    function focusFirst() {
        list.currentIndex = 0
        selectedKey = rows[0]?.id ?? null
        if (rows.length)
            rowSelected(0)
        list.forceActiveFocus()
    }

    function scrollTop() { list.positionViewAtBeginning() }
    function clearSelection() { selectedKey = null; list.currentIndex = -1 }

    onRowsChanged: {
        if (selectedKey !== null)
            list.currentIndex = rows.findIndex(row => row.id === selectedKey)
    }

    Text {
        id: headerFont
        visible: false
        text: "Ag"
        font.pointSize: 10 * table.theme.font_scale / 100
        font.weight: Font.Medium
    }
    Rectangle {
        id: header
        objectName: "tableHeader"
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 1
        height: table.headerHeight
        color: table.theme.field
        clip: true

        Item {
            anchors.fill: parent
            Repeater {
                model: table.headers
                delegate: Text {
                    id: heading
                    required property int index
                    required property string modelData
                    objectName: "tableHeading_" + index
                    x: table.columnEdges[index] ?? 0
                    width: (table.columnEdges[index + 1] ?? x) - x
                    height: header.height
                    leftPadding: Math.min(6, width / 4)
                    rightPadding: leftPadding
                    text: modelData
                    textFormat: Text.PlainText
                    color: table.theme.muted
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                    font: headerFont.font
                    ToolTip.visible: headingHover.hovered && truncated
                    ToolTip.text: text
                    ToolTip.delay: 550
                    HoverHandler { id: headingHover }
                    TapHandler { enabled: table.sortable; onTapped: table.headerClicked(heading.index) }
                }
            }
        }
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: table.theme.border
        }
    }
    ListView {
        id: list
        objectName: "tableRows"
        anchors.top: header.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 1
        anchors.rightMargin: 1
        anchors.bottomMargin: 1
        model: table.rows
        currentIndex: -1
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        keyNavigationEnabled: true
        Keys.onDownPressed: {
            currentIndex = Math.min(count - 1, currentIndex + 1)
            table.selectedKey = table.rows[currentIndex]?.id ?? null
            if (currentIndex >= 0)
                table.rowSelected(currentIndex)
        }
        Keys.onUpPressed: {
            currentIndex = Math.max(0, currentIndex - 1)
            table.selectedKey = table.rows[currentIndex]?.id ?? null
            if (currentIndex >= 0)
                table.rowSelected(currentIndex)
        }
        ScrollBar.vertical: ScrollBar { id: verticalBar }
        Keys.onReturnPressed: if (currentIndex >= 0) table.activated(currentIndex)
        Keys.onEnterPressed: if (currentIndex >= 0) table.activated(currentIndex)
        Keys.onDeletePressed: if (currentIndex >= 0) table.removeRequested(currentIndex)

        delegate: Rectangle {
            id: row
            required property int index
            required property var modelData
            width: list.width
            height: table.rowHeight
            color: list.currentIndex === index ? table.theme.selection
                : modelData.rowBg || (index % 2 ? table.theme.field : table.theme.surface)
            Accessible.role: Accessible.ListItem
            Accessible.name: modelData.values.join(", ")
            Accessible.onPressAction: table.activated(index)
            Item {
                anchors.fill: parent
                Repeater {
                    model: table.headers.length
                    delegate: Text {
                        id: cell
                        required property int index
                        objectName: "tableCell_" + index
                        x: table.columnEdges[index] ?? 0
                        width: (table.columnEdges[index + 1] ?? x) - x
                        height: row.height
                        leftPadding: Math.min(6, width / 4)
                        rightPadding: index === 0 && row.modelData.copyText ? Math.min(28, width / 2) : leftPadding
                        text: row.modelData.values[index] ?? ""
                        textFormat: Text.PlainText
                        verticalAlignment: Text.AlignVCenter
                        readonly property bool badge: row.modelData.badgeColumn === index
                        readonly property string tip: index === 2 && row.modelData.notes
                            ? text + "\nObservação: " + row.modelData.notes : text
                        color: badge ? "transparent" : list.currentIndex === row.index
                            ? table.theme.selection_text : row.modelData.rowInk || table.theme.text
                        elide: Text.ElideRight
                        font.pointSize: 10 * table.theme.font_scale / 100
                        ToolTip.visible: cellHover.hovered && (truncated || tip !== text)
                        ToolTip.text: tip
                        ToolTip.delay: 550
                        HoverHandler { id: cellHover }
                        Rectangle {
                            visible: cell.badge
                            anchors.centerIn: parent
                            width: Math.max(0, Math.min(row.modelData.badgeText ? badgeLabel.implicitWidth + 12 : 27, parent.width - 2))
                            height: Math.min(24, row.height - 2)
                            radius: height / 2
                            color: row.modelData.badgeBg || "transparent"
                            Text {
                                id: badgeLabel
                                anchors.centerIn: parent
                                width: Math.min(implicitWidth, Math.max(0, parent.width - 4))
                                text: cell.text
                                color: row.modelData.badgeInk || table.theme.text
                                elide: Text.ElideRight
                                horizontalAlignment: Text.AlignHCenter
                                font.pointSize: 9 * table.theme.font_scale / 100
                                font.weight: Font.DemiBold
                            }
                        }
                        Button {
                            visible: cell.index === 0 && !!row.modelData.copyText
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            width: 23
                            height: row.height
                            padding: 0
                            text: "⧉"
                            Accessible.name: "Copiar código de barras"
                            ToolTip.text: Accessible.name
                            ToolTip.visible: hovered
                            hoverEnabled: true
                            onClicked: table.copyRequested(row.modelData.copyText)
                        }
                        CheckBox {
                            visible: cell.index === 0 && row.modelData.checked !== undefined
                            anchors.centerIn: parent
                            checked: row.modelData.checked === true
                            Accessible.name: "Conferir parcela"
                            onToggled: table.checkRequested(row.modelData.id, checked)
                        }
                    }
                }
            }
            TapHandler {
                onTapped: {
                    list.currentIndex = row.index
                    table.selectedKey = row.modelData.id ?? null
                    table.rowSelected(row.index)
                    list.forceActiveFocus()
                }
                onDoubleTapped: table.activated(row.index)
            }
        }
    }
}
