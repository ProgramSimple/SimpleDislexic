import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import SimpleDislexic
import "components"

// The floating word-predictor bar.
ApplicationWindow {
    id: bar
    title: "SimpleDislexic"
    visible: Settings.first_run_done
    color: "transparent"
    minimumWidth: Theme.px(260)
    minimumHeight: Theme.px(200)
    flags: (Backend.hasTray ? Qt.Tool : Qt.Window) | Qt.FramelessWindowHint
           | Qt.WindowStaysOnTopHint
           | (Backend.systemWideActive ? Qt.WindowDoesNotAcceptFocus : 0)
    font.family: Theme.fontFamily
    font.pixelSize: Theme.fontSize

    palette {
        window: Theme.surface; windowText: Theme.text; base: Theme.surface
        alternateBase: Theme.surfaceAlt; text: Theme.text; button: Theme.surfaceAlt
        buttonText: Theme.text; highlight: Theme.accent; highlightedText: Theme.onAccent
        placeholderText: Theme.subtext; toolTipBase: Theme.surface; toolTipText: Theme.text
        mid: Theme.border; light: Theme.surface; dark: Theme.border
    }

    readonly property bool writingBox: !Backend.systemWideActive
    readonly property int aiPanelWidth: Theme.px(300)
    property string aiSide: "right"
    property bool aiWidened: false
    property int aiTargetStart: -1
    property int aiTargetEnd: -1
    property string aiTask: ""

    // ------------------------------------------------------------ geometry
    Component.onCompleted: {
        width = Settings.window_width
        height = Settings.window_height
        if (Backend.canPositionWindows && Settings.window_x >= 0 && Settings.window_y >= 0) {
            x = Settings.window_x
            y = Settings.window_y
        }
    }
    Timer {
        id: saveGeometry
        interval: 800
        onTriggered: {
            Settings.window_width = bar.width - (bar.aiWidened ? bar.aiPanelWidth : 0)
            Settings.window_height = bar.height
            if (Backend.canPositionWindows) {
                Settings.window_x = Math.max(0, bar.x + (bar.aiWidened && bar.aiSide === "left" ? bar.aiPanelWidth : 0))
                Settings.window_y = Math.max(0, bar.y)
            }
        }
    }
    function geometryChanged() {
        if (!visible) return
        saveGeometry.restart()
        Backend.setBarGeometry(x, y, width, height, screen ? screen.devicePixelRatio : 1)
    }
    onWidthChanged: geometryChanged()
    onHeightChanged: geometryChanged()
    onXChanged: geometryChanged()
    onYChanged: geometryChanged()
    onVisibleChanged: geometryChanged()

    onClosing: (close) => {
        if (Backend.hasTray) {
            close.accepted = false
            bar.hide()
        } else {
            Backend.quit()
        }
    }

    Connections {
        target: Backend
        function onRequestShow() {
            if (!Settings.first_run_done) return
            bar.show(); bar.raise(); bar.requestActivate()
        }
        function onRequestSettings() { bar.openSettings() }
        function onToast(message) { toast.show(message) }
        function onUpdateStateChanged() {
            if (Backend.updateState === "available") updateDialog.open()
            else if (Backend.updateState === "current" || Backend.updateState === "error") {
                infoDialog.title = Backend.updateState === "current" ? qsTr("No updates") : qsTr("Update check failed")
                infoDialog.message = Backend.updateMessage
                infoDialog.open()
                Backend.dismissUpdate()
            }
        }
        function onAiChanged() { bar.layoutAiPanel() }
    }

    function openSettings() {
        settingsLoader.active = true
        settingsLoader.item.show()
        settingsLoader.item.raise()
        settingsLoader.item.requestActivate()
    }

    // ------------------------------------------------------------ text helpers
    function refresh() {
        if (!bar.writingBox) return
        const sel = editor.selectedText.trim()
        if (sel !== "" && /^[^\s.,!?;:]+$/.test(sel)) Backend.showSimilar(sel)
        else Backend.predict(editor.text.substring(0, editor.cursorPosition))
    }

    function choose(word) {
        if (Backend.systemWideActive) { Backend.insertSystemWide(word); return }
        if (Backend.similarMode && editor.selectedText !== "") {
            const s = editor.selectionStart, e = editor.selectionEnd
            editor.remove(s, e)
            editor.insert(s, word)
            editor.cursorPosition = s + word.length
            Backend.accepted(word, editor.text.substring(0, s))
        } else {
            const frag = Backend.fragment
            const pos = editor.cursorPosition
            let start = pos - frag.length
            if (start < 0 || editor.text.substring(start, pos).toLowerCase() !== frag.toLowerCase())
                start = pos
            editor.remove(start, pos)
            const nextChar = editor.text.charAt(start)
            const insertText = (nextChar === " " || /[.,!?;:]/.test(nextChar)) ? word : word + " "
            editor.insert(start, insertText)
            editor.cursorPosition = start + insertText.length + (nextChar === " " ? 1 : 0)
            Backend.accepted(word, editor.text.substring(0, start))
        }
        editor.forceActiveFocus()
    }

    function currentWord() {
        if (editor.selectedText.trim() !== "") return editor.selectedText.trim()
        if (Backend.fragment !== "") return Backend.fragment
        return currentWordRange().text
    }

    // The selected word, or the word just before the cursor, with where it sits
    // in the writing box (so "Use" can swap in the translation).
    function currentWordRange() {
        if (editor.selectedText.trim() !== "") {
            const sel = editor.selectedText
            const lead = sel.length - sel.replace(/^\s+/, "").length
            const word = sel.trim()
            return { text: word, start: editor.selectionStart + lead,
                     end: editor.selectionStart + lead + word.length }
        }
        const before = editor.text.substring(0, editor.cursorPosition)
        const m = before.match(/([^\s.,!?;:]+)[\s.,!?;:]*$/)
        if (!m) return { text: "", start: -1, end: -1 }
        const start = m.index
        return { text: m[1], start: start, end: start + m[1].length }
    }

    function aiAction(task) {
        let text = ""
        if (task === "define") {
            text = currentWord()
            aiTargetStart = aiTargetEnd = -1
        } else if (task === "translate") {
            // One word at a time; Backend.runAi refuses anything longer.
            const w = currentWordRange()
            text = w.text
            aiTargetStart = w.start
            aiTargetEnd = w.end
        } else if (editor.selectedText.trim() !== "") {
            text = editor.selectedText
            aiTargetStart = editor.selectionStart
            aiTargetEnd = editor.selectionEnd
        } else {
            text = editor.text
            aiTargetStart = 0
            aiTargetEnd = editor.text.length
        }
        aiTask = task
        Backend.runAi(task, text)
    }

    function useAiText(result) {
        if (aiTargetStart < 0 || aiTargetEnd > editor.text.length) return
        editor.remove(aiTargetStart, aiTargetEnd)
        editor.insert(aiTargetStart, result)
        editor.cursorPosition = aiTargetStart + result.length
        aiTargetStart = aiTargetEnd = -1
        Backend.closeAiPanel()
    }

    // Open the AI panel on whichever side of the bar has more room.
    function layoutAiPanel() {
        const open = Backend.aiPanelOpen
        if (open === aiWidened) return
        if (open) {
            if (Backend.canPositionWindows && bar.screen) {
                const left = bar.x - bar.screen.virtualX
                const right = bar.screen.virtualX + bar.screen.width - (bar.x + bar.width)
                aiSide = left > right ? "left" : "right"
            } else {
                aiSide = "right"
            }
            if (aiSide === "left" && Backend.canPositionWindows) bar.x -= aiPanelWidth
            bar.width += aiPanelWidth
            aiWidened = true
        } else {
            bar.width = Math.max(bar.minimumWidth, bar.width - aiPanelWidth)
            if (aiSide === "left" && Backend.canPositionWindows) bar.x += aiPanelWidth
            aiWidened = false
        }
    }

    // ------------------------------------------------------------ shortcuts
    Repeater {
        model: 9
        Item {
            required property int index
            Shortcut {
                sequences: ["Ctrl+" + (index + 1), "Alt+" + (index + 1)]
                enabled: bar.writingBox && index < Backend.suggestions.length
                onActivated: bar.choose(Backend.suggestions[index].word)
            }
        }
    }
    Shortcut { sequence: "Ctrl+,"; onActivated: bar.openSettings() }

    // ------------------------------------------------------------ UI
    Rectangle {
        id: frame
        anchors.fill: parent
        radius: Theme.radius * 1.5
        color: Theme.background
        border.color: Theme.border
        Behavior on color { ColorAnimation { duration: Theme.ms(200) } }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Theme.px(8)
            spacing: Theme.px(6)

            // header / drag handle
            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.px(4)
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Theme.px(30)
                    RowLayout {
                        anchors.fill: parent
                        spacing: Theme.px(6)
                        Image {
                            source: Theme.appIcon(Theme.px(20) * Screen.devicePixelRatio)
                            sourceSize: Qt.size(Theme.px(20), Theme.px(20))
                            Layout.leftMargin: Theme.px(2)
                        }
                        Text {
                            text: "SimpleDislexic"
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            font.bold: true
                            color: Theme.text
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.SizeAllCursor
                        onPressed: bar.startSystemMove()
                    }
                }
                Rectangle {
                    radius: Theme.px(4)
                    color: Theme.surfaceAlt
                    border.color: Theme.border
                    implicitWidth: langText.implicitWidth + Theme.px(12)
                    implicitHeight: Theme.px(22)
                    Text {
                        id: langText
                        anchors.centerIn: parent
                        text: Settings.language.toUpperCase()
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.smallSize
                        color: Theme.subtext
                    }
                    MouseArea { anchors.fill: parent; onClicked: bar.openSettings() }
                }
                IconButton { iconName: "settings"; tip: qsTr("Settings (Ctrl+,)"); onClicked: bar.openSettings() }
                IconButton {
                    iconName: "minus"; tip: qsTr("Hide (find me in the tray)")
                    visible: Backend.hasTray
                    onClicked: bar.hide()
                }
                IconButton {
                    iconName: "close"; tip: Backend.hasTray ? qsTr("Close to tray") : qsTr("Quit")
                    onClicked: bar.close()
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Theme.px(8)

                AiPanel {
                    visible: Backend.aiPanelOpen && bar.aiSide === "left"
                    Layout.preferredWidth: bar.aiPanelWidth - Theme.px(8)
                    Layout.fillHeight: true
                    canUse: bar.aiTask !== "define" && bar.aiTargetStart >= 0 && bar.writingBox
                    onUseText: (t) => bar.useAiText(t)
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: Theme.px(6)

                    // writing box
                    Rectangle {
                        visible: bar.writingBox
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: Theme.px(70)
                        Layout.preferredHeight: 3
                        radius: Theme.radius
                        color: Theme.surface
                        border.color: editor.activeFocus ? Theme.accent : Theme.border
                        border.width: editor.activeFocus ? 2 : 1
                        Behavior on border.color { ColorAnimation { duration: Theme.ms(150) } }

                        ScrollView {
                            anchors.fill: parent
                            anchors.margins: Theme.px(2)
                            TextArea {
                                id: editor
                                objectName: "editor"
                                wrapMode: TextEdit.Wrap
                                selectByMouse: true
                                persistentSelection: true
                                placeholderText: qsTr("Type here…  Tab or Ctrl+1-9 picks a word")
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSize + Theme.px(1)
                                font.letterSpacing: Theme.letterSpacing
                                font.wordSpacing: Theme.wordSpacing
                                color: Theme.text
                                selectionColor: Theme.accent
                                selectedTextColor: Theme.onAccent
                                background: null
                                focus: true
                                Accessible.name: qsTr("Writing box")
                                onTextChanged: Qt.callLater(bar.refresh)
                                onCursorPositionChanged: Qt.callLater(bar.refresh)
                                onSelectedTextChanged: Qt.callLater(bar.refresh)
                                Keys.onTabPressed: (event) => {
                                    if (Backend.suggestions.length > 0 && Backend.fragment !== "")
                                        bar.choose(Backend.suggestions[0].word)
                                    else
                                        event.accepted = false
                                }
                            }
                        }
                    }

                    // writing tools
                    RowLayout {
                        visible: bar.writingBox
                        Layout.fillWidth: true
                        spacing: Theme.px(2)
                        IconButton {
                            iconName: "volume"; tip: qsTr("Read aloud")
                            visible: Speech.available
                            onClicked: Backend.speak(editor.selectedText !== "" ? editor.selectedText : editor.text)
                        }
                        IconButton {
                            iconName: "copy"; tip: qsTr("Copy all text")
                            enabled: editor.text !== ""
                            onClicked: Backend.copyText(editor.text)
                        }
                        IconButton {
                            iconName: "trash"; tip: qsTr("Clear")
                            enabled: editor.text !== ""
                            onClicked: clearDialog.open()
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            readonly property int count: editor.text.trim() === "" ? 0 : editor.text.trim().split(/\s+/).length
                            text: count === 0 ? "" : count === 1 ? qsTr("1 word") : qsTr("%1 words").arg(count)
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.smallSize
                            color: Theme.subtext
                        }
                    }

                    Text {
                        visible: Backend.systemWideActive
                        text: qsTr("Type in any app. Click a word to insert it.")
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.smallSize
                        color: Theme.subtext
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    WordList {
                        id: words
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredHeight: 4
                        Layout.minimumHeight: Theme.px(90)
                        onWordChosen: (w) => bar.choose(w)
                        menuButton.onClicked: moreMenu.popup(words.menuButton, 0, words.menuButton.height)
                    }
                }

                AiPanel {
                    visible: Backend.aiPanelOpen && bar.aiSide === "right"
                    Layout.preferredWidth: bar.aiPanelWidth - Theme.px(8)
                    Layout.fillHeight: true
                    canUse: bar.aiTask !== "define" && bar.aiTargetStart >= 0 && bar.writingBox
                    onUseText: (t) => bar.useAiText(t)
                }
            }

            // footer
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.px(18)
                Text {
                    text: qsTr("EXAM MODE")
                    visible: Settings.exam_mode
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.smallSize
                    font.bold: true
                    font.letterSpacing: 1
                    color: Theme.exam
                    Accessible.name: qsTr("Exam mode is on")
                }
                Text {
                    id: toast
                    function show(msg) { text = msg; opacity = 1; toastTimer.restart() }
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignRight
                    elide: Text.ElideRight
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.smallSize
                    color: Theme.subtext
                    opacity: 0
                    Behavior on opacity { NumberAnimation { duration: Theme.ms(250) } }
                    Timer { id: toastTimer; interval: 4500; onTriggered: toast.opacity = 0 }
                    MouseArea { anchors.fill: parent; onClicked: toast.opacity = 0 }
                    ToolTip.visible: toastHover.hovered && toast.opacity > 0 && toast.truncated
                    ToolTip.text: toast.text
                    HoverHandler { id: toastHover }
                }
            }
        }

        // resize grip
        Image {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: Theme.px(2)
            source: Theme.tinted("resize", Theme.subtext)
            sourceSize: Qt.size(Theme.px(12), Theme.px(12))
            opacity: 0.45
            MouseArea {
                anchors.fill: parent
                anchors.margins: -Theme.px(4)
                cursorShape: Qt.SizeFDiagCursor
                onPressed: bar.startSystemResize(Qt.RightEdge | Qt.BottomEdge)
            }
        }
    }

    // ------------------------------------------------------------ menus & dialogs
    Menu {
        id: moreMenu
        MenuItem { text: qsTr("Open settings"); onTriggered: bar.openSettings() }
        MenuSeparator { visible: Settings.device_tier !== "low" }
        MenuItem {
            text: qsTr("Improve sentence (AI)")
            visible: Settings.device_tier !== "low" && bar.writingBox
            height: visible ? implicitHeight : 0
            onTriggered: bar.aiAction("improve")
        }
        MenuItem {
            text: qsTr("Define word (AI)")
            visible: Settings.device_tier !== "low" && bar.writingBox
            height: visible ? implicitHeight : 0
            onTriggered: bar.aiAction("define")
        }
        MenuItem {
            text: qsTr("Translate word (AI)")
            visible: Settings.device_tier !== "low" && bar.writingBox
            height: visible ? implicitHeight : 0
            onTriggered: bar.aiAction("translate")
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Read aloud")
            visible: Speech.available && bar.writingBox
            height: visible ? implicitHeight : 0
            onTriggered: Backend.speak(editor.selectedText !== "" ? editor.selectedText : editor.text)
        }
        MenuItem {
            text: qsTr("Add “%1” to my words").arg(bar.currentWord())
            visible: bar.writingBox && bar.currentWord() !== "" && /^[^\d\s.,!?;:]+$/.test(bar.currentWord())
            height: visible ? implicitHeight : 0
            onTriggered: {
                if (Backend.addCustomWord(bar.currentWord())) toast.show(qsTr("Added to your words."))
            }
        }
        MenuItem { text: qsTr("Check for updates"); onTriggered: Backend.checkForUpdates() }
        MenuSeparator {}
        MenuItem { text: qsTr("Quit SimpleDislexic"); onTriggered: Backend.quit() }
    }

    ConfirmDialog {
        id: clearDialog
        title: qsTr("Clear the writing box?")
        message: qsTr("Everything you typed will be removed. Copy it first if you need it.")
        confirmText: qsTr("Clear")
        onConfirmed: { editor.clear(); editor.forceActiveFocus() }
    }
    ConfirmDialog {
        id: updateDialog
        title: qsTr("Update available")
        message: qsTr("SimpleDislexic %1 is available. You are using %2.").arg(Backend.updateVersion).arg(Backend.version)
        confirmText: qsTr("Download update")
        cancelText: qsTr("Cancel")
        onConfirmed: Backend.downloadUpdate()
        onCancelled: Backend.dismissUpdate()
    }
    ConfirmDialog {
        id: infoDialog
        objectName: "infoDialog"
        confirmText: qsTr("OK")
        cancelText: ""
    }

    Loader {
        id: settingsLoader
        active: false
        source: "SettingsWindow.qml"
    }
    Loader {
        active: !Settings.first_run_done
        source: "FirstRunWizard.qml"
    }
}
