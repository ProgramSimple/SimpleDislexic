import QtQuick
import QtQuick.Controls
import ".."

// Rounded text button. `primary` gives it the accent colour.
Button {
    id: control
    property bool primary: false
    property bool danger: false
    font.family: Theme.fontFamily
    font.pixelSize: Theme.fontSize
    padding: Theme.px(8)
    leftPadding: Theme.px(14)
    rightPadding: Theme.px(14)
    contentItem: Text {
        text: control.text
        font: control.font
        color: control.primary ? Theme.onAccent : (control.danger ? Theme.danger : Theme.text)
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        opacity: control.enabled ? 1 : 0.5
    }
    background: Rectangle {
        implicitHeight: Theme.px(34)
        radius: Theme.radius
        color: control.primary ? (control.down ? Qt.darker(Theme.accent, 1.15) : Theme.accent)
                               : (control.down ? Theme.hover : Theme.surfaceAlt)
        border.width: control.primary ? 0 : 1
        border.color: control.visualFocus ? Theme.accent : Theme.border
        opacity: control.enabled ? 1 : 0.6
        Behavior on color { ColorAnimation { duration: Theme.ms(120) } }
    }
}
