import QtQuick
import QtQuick.Controls
import ".."

// iPhone-style on/off switch.
AbstractButton {
    id: control
    checkable: true
    focusPolicy: Qt.StrongFocus
    implicitWidth: Theme.px(50)
    implicitHeight: Theme.px(30)
    Accessible.role: Accessible.CheckBox
    Accessible.checked: checked

    background: Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: control.checked ? "#34c759" : Theme.mix(Theme.surface, Theme.text, Theme.dark ? 0.25 : 0.18)
        opacity: control.enabled ? 1 : 0.45
        border.width: control.visualFocus ? 2 : 0
        border.color: Theme.accent
        Behavior on color { ColorAnimation { duration: Theme.ms(180) } }
    }
    contentItem: Item {
        Rectangle {
            id: knob
            width: control.height - Theme.px(4)
            height: width
            radius: width / 2
            y: Theme.px(2)
            x: control.checked ? control.width - width - Theme.px(2) : Theme.px(2)
            color: "#ffffff"
            border.width: 1
            border.color: Qt.rgba(0, 0, 0, 0.08)
            Behavior on x { NumberAnimation { duration: Theme.ms(180); easing.type: Easing.OutCubic } }
        }
    }
}
