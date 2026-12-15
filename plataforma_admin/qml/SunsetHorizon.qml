import QtQuick

Canvas {
    id: horizon
    required property var colors
    required property color skyline

    onColorsChanged: requestPaint()
    onSkylineChanged: requestPaint()
    onHeightChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()

    onPaint: {
        const context = getContext("2d")
        context.reset()
        if (colors.length !== 3)
            return

        const x = width * 0.66
        const y = height * 0.52
        const radius = height * 0.43
        const sky = context.createLinearGradient(x, y - radius, x, height)
        sky.addColorStop(0, colors[0])
        sky.addColorStop(0.55, colors[1])
        sky.addColorStop(1, colors[2])

        context.save()
        context.beginPath()
        context.arc(x, y, radius, 0, Math.PI * 2)
        context.clip()
        context.fillStyle = sky
        context.fillRect(x - radius, y - radius, radius * 2, radius * 1.18)
        for (let stripe = 0; stripe < 4; stripe++) {
            context.fillRect(x - radius, y + radius * (0.27 + 0.18 * stripe),
                             radius * 2, Math.max(1, radius * 0.08))
        }
        context.restore()

        const waterline = Math.round(height * 0.84)
        const buildings = [[72, 11, 0.11], [85, 9, 0.17], [97, 14, 0.25], [115, 8, 0.15],
                           [171, 12, 0.18], [186, 9, 0.28], [198, 15, 0.13]]
        context.fillStyle = skyline
        for (const [left, span, proportion] of buildings) {
            const top = Math.round(height * proportion)
            context.fillRect(left, waterline - top, span, top)
        }
        context.fillStyle = colors[2]
        context.fillRect(34, waterline, width - 34, 1)
        context.globalAlpha = 0.55
        context.fillRect(118, height * 0.95, 66, 1)
    }
}
