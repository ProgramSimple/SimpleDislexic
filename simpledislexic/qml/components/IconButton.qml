import QtQuick
import QtQuick.Window
import QtQuick.Controls
import ".."

// Small flat button with a tinted monochrome icon and a tooltip.
ToolButton {
    id: control
    property string iconName: ""
    property string tip: ""
    property color tint: Theme.text
    property int iconSize: Theme.px(18)
    focusPolicy: Qt.NoFocus
    implicitWidth: Theme.px(32)
    implicitHeight: Theme.px(32)
    padding: 0
    Accessible.name: tip
    ToolTip.visible: hovered && tip !== ""
    ToolTip.delay: 600
    ToolTip.text: tip
    contentItem: Item {
        Image {
            anchors.centerIn: parent
            width: control.iconSize
            height: control.iconSize
            sourceSize: Qt.size(control.iconSize * Screen.devicePixelRatio, control.iconSize * Screen.devicePixelRatio)
            source: control.iconName ? Theme.tinted(control.iconName, control.enabled ? control.tint : Theme.subtext) : ""
            opacity: control.enabled ? 1 : 0.5
        }
    }
    background: Rectangle {
        radius: Theme.radius
        color: control.down ? Theme.hover : (control.hovered ? Qt.rgba(Theme.hover.r, Theme.hover.g, Theme.hover.b, Theme.hover.a * 0.7) : "transparent")
        Behavior on color { ColorAnimation { duration: Theme.ms(120) } }
    }
}
