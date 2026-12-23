import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Modal message with Confirm / Cancel buttons. Child items (text fields, say)
// are shown between the message and the buttons. With closeOnConfirm: false the
// dialog stays open on Confirm, so the handler can check input and call accept().
Popup {
    id: root
    property string title: ""
    property string message: ""
    property string confirmText: qsTr("Continue")
    property string cancelText: qsTr("Cancel")
    property bool warning: false
    property bool confirmEnabled: true
    property bool closeOnConfirm: true
    default property alias extra: extraCol.data
    signal confirmed()
    signal cancelled()

    function accept() { _accepted = true; close() }

    parent: Overlay.overlay
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    anchors.centerIn: parent
    width: Math.min(parent ? parent.width - Theme.px(24) : 400, Theme.px(420))
    padding: Theme.px(18)
    onClosed: if (!_accepted) cancelled()
    onAboutToShow: _accepted = false
    property bool _accepted: false

    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.ms(150) } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.ms(120) } }

    background: Rectangle {
        radius: Theme.radius * 1.5
        color: Theme.surface
        border.color: root.warning ? Theme.exam : Theme.border
        border.width: root.warning ? 2 : 1
    }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.35) }

    contentItem: ColumnLayout {
        spacing: Theme.px(12)
        Text {
            text: (root.warning ? "⚠  " : "") + root.title  // no-tr
            visible: root.title !== ""
            font.family: Theme.fontFamily
            font.pixelSize: Theme.titleSize
            font.bold: true
            color: root.warning ? Theme.exam : Theme.text
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Text {
            text: root.message
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSize
            font.letterSpacing: Theme.letterSpacing
            font.wordSpacing: Theme.wordSpacing
            color: Theme.text
            wrapMode: Text.WordWrap
            lineHeight: 1.25
            Layout.fillWidth: true
        }
        ColumnLayout {
            id: extraCol
            visible: children.length > 0
            spacing: Theme.px(8)
            Layout.fillWidth: true
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: Theme.px(8)
            PillButton {
                text: root.cancelText
                visible: root.cancelText !== ""
                onClicked: root.close()
            }
            PillButton {
                text: root.confirmText
                primary: true
                enabled: root.confirmEnabled
                onClicked: {
                    if (root.closeOnConfirm) root.accept()
                    root.confirmed()
                }
            }
        }
    }
}
