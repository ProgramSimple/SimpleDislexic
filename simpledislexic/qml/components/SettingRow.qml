import QtQuick
import QtQuick.Layouts
import ".."

// "Label / description ......... control" row used in Settings and the wizard.
RowLayout {
    id: root
    property string label: ""
    property string description: ""
    default property alias control: holder.data
    readonly property string searchTitle: label  // found by the Settings search
    property bool searchable: true  // false while the row is hidden
    spacing: Theme.px(12)
    Layout.fillWidth: true

    ColumnLayout {
        Layout.fillWidth: true
        spacing: Theme.px(2)
        Text {
            text: root.label
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSize
            color: Theme.text
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Text {
            text: root.description
            visible: root.description !== ""
            font.family: Theme.fontFamily
            font.pixelSize: Theme.smallSize
            color: Theme.subtext
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }
    Item {
        id: holder
        implicitWidth: childrenRect.width
        implicitHeight: childrenRect.height
        Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
    }
}
