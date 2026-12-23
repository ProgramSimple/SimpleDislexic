import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// A row of mutually exclusive choices: model = [{value, label}], bound to `value`.
Rectangle {
    id: root
    property var model: []
    property string value: ""
    property var disabledValues: []
    signal picked(string value)

    implicitHeight: Theme.px(34)
    implicitWidth: row.implicitWidth + Theme.px(6)
    radius: Theme.radius
    color: Theme.surfaceAlt
    border.color: Theme.border

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.margins: Theme.px(3)
        spacing: Theme.px(3)
        Repeater {
            model: root.model
            delegate: AbstractButton {
                id: seg
                required property var modelData
                readonly property bool selected: root.value === modelData.value
                Layout.fillWidth: true
                Layout.fillHeight: true
                enabled: root.disabledValues.indexOf(modelData.value) < 0
                focusPolicy: Qt.StrongFocus
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.label
                Accessible.checked: selected
                implicitWidth: label.implicitWidth + Theme.px(20)
                onClicked: root.picked(modelData.value)
                background: Rectangle {
                    radius: Theme.radius - 2
                    color: seg.selected ? Theme.accent : (seg.hovered ? Theme.hover : "transparent")
                    border.width: seg.visualFocus ? 2 : 0
                    border.color: Theme.text
                    Behavior on color { ColorAnimation { duration: Theme.ms(150) } }
                }
                contentItem: Text {
                    id: label
                    text: seg.modelData.label
                    color: seg.selected ? Theme.onAccent : Theme.text
                    opacity: seg.enabled ? 1 : 0.4
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.smallSize
                    font.bold: seg.selected
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
    }
}
