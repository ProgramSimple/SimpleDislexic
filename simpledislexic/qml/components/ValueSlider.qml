import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import SimpleDislexic
import ".."

// The slider for setting `key`, with its value written beside it and a padlock
// that freezes it so it is not moved by accident (remembered in slider_locks).
// Clicking the value lets you type one: Enter or clicking away sets it, Escape cancels.
RowLayout {
    id: root
    required property string key
    property real from: 0
    property real to: 1  // from > to puts the larger setting on the left
    property real stepSize: 0
    property bool live: false  // change the setting while dragging, not only on release
    property var format: (v) => String(v)  // the value as shown beside the slider
    property var round: (v) => v  // the value as stored
    property var parse: (n) => n  // a typed number, as shown beside the slider, as the setting's value
    readonly property bool locked: Settings.slider_locks.indexOf(key) >= 0
    spacing: Theme.px(4)

    function setLocked(on) {
        const locks = Array.from(Settings.slider_locks).filter((k) => k !== root.key)
        if (on) locks.push(root.key)
        Settings.slider_locks = locks
    }
    // Sets the value typed beside the slider ("150", "150 %", "1,5"), kept in the
    // slider's range and on its steps. Anything that is not a number is ignored.
    function setTyped(text) {
        const n = parseFloat(String(text).replace(",", ".").replace(/[^0-9.+-]/g, ""))
        let v = root.parse(n)
        if (!isFinite(v)) return
        const lo = Math.min(root.from, root.to), hi = Math.max(root.from, root.to)
        v = Math.min(Math.max(v, lo), hi)
        if (root.stepSize > 0)
            v = Math.min(Math.max(root.from + Math.round((v - root.from) / root.stepSize) * root.stepSize, lo), hi)
        Settings[root.key] = root.round(v)
    }

    Slider {
        id: slider
        objectName: "slider-" + root.key
        from: root.from; to: root.to; stepSize: root.stepSize
        snapMode: Slider.SnapAlways
        value: Settings[root.key]
        enabled: !root.locked
        implicitWidth: Theme.px(180)
        onMoved: if (root.live) Settings[root.key] = root.round(value)
        onPressedChanged: if (!pressed) Settings[root.key] = root.round(value)
    }
    TextField {
        id: valueField
        objectName: "sliderValue-" + root.key
        readonly property string shown: root.format(slider.value)
        property bool editing: false
        property bool cancelled: false
        text: shown  // while editing: just the number, as typed
        enabled: !root.locked
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSize
        color: enabled ? Theme.text : Theme.subtext
        selectionColor: Theme.accent
        selectedTextColor: Theme.onAccent
        horizontalAlignment: TextInput.AlignRight
        leftPadding: Theme.px(6); rightPadding: Theme.px(6)
        topPadding: Theme.px(2); bottomPadding: Theme.px(2)
        inputMethodHints: Qt.ImhFormattedNumbersOnly
        ToolTip.visible: hovered && !activeFocus
        ToolTip.delay: 600
        ToolTip.text: qsTr("Click to type a value")
        // as wide as the widest value, so the slider does not jump while dragging,
        // and the same width in every row so the sliders line up
        Layout.preferredWidth: Math.max(widest.advanceWidth, Theme.fontSize * 3.6) + leftPadding + rightPadding
        background: Rectangle {
            radius: Theme.radius
            color: valueField.activeFocus ? Theme.surface : "transparent"
            border.width: valueField.activeFocus ? 2 : 1
            border.color: valueField.activeFocus ? Theme.accent
                          : (valueField.hovered && valueField.enabled ? Theme.border : "transparent")
        }
        TextMetrics {
            id: widest
            font: valueField.font
            text: [root.from, root.to, (root.from + root.to) / 2].map((v) => root.format(v))
                  .reduce((a, b) => b.length > a.length ? b : a, "") + "0"
        }

        function finish() {
            if (!editing) return
            editing = false
            if (!cancelled) root.setTyped(text)
            text = Qt.binding(() => valueField.shown)
        }
        onActiveFocusChanged: {
            if (activeFocus) {
                editing = true
                cancelled = false
                text = shown.replace(/[^0-9.,+-]/g, "")  // "125 %" -> "125"
                selectAll()
            } else {
                finish()
            }
        }
        onEditingFinished: { finish(); focus = false }  // Enter, or clicking away
        Keys.onEscapePressed: { cancelled = true; focus = false }
    }
    IconButton {
        objectName: "sliderLock-" + root.key
        iconName: root.locked ? "lock" : "lock-open"
        tip: root.locked ? qsTr("Unlock this slider") : qsTr("Lock this slider so it can't be moved by accident")
        tint: root.locked ? Theme.accent : Theme.subtext
        onClicked: root.setLocked(!root.locked)
    }
}
