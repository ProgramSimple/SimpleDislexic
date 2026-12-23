import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import SimpleDislexic
import "components"

// First-time setup: device power -> theme -> language -> AI -> done.
Window {
    id: wiz
    title: qsTr("Welcome to SimpleDislexic")
    transientParent: null  // the word bar is hidden during setup
    width: Theme.px(560)
    height: Theme.px(520)
    minimumWidth: Theme.px(420)
    minimumHeight: Theme.px(420)
    visible: true
    color: Theme.background

    palette {
        window: Theme.surface; windowText: Theme.text; base: Theme.surface
        alternateBase: Theme.surfaceAlt; text: Theme.text; button: Theme.surfaceAlt
        buttonText: Theme.text; highlight: Theme.accent; highlightedText: Theme.onAccent
        placeholderText: Theme.subtext; mid: Theme.border; light: Theme.surface; dark: Theme.border
    }

    property bool wantsAi: false
    // Steps; the AI step is skipped on low-end devices.
    readonly property var steps: Settings.device_tier === "low"
                                 ? ["device", "theme", "language", "done"]
                                 : ["device", "theme", "language", "ai", "done"]
    property int step: 0
    readonly property string current: steps[Math.min(step, steps.length - 1)]

    function applyTier(tier) {
        Settings.device_tier = tier
        // Low-end devices get the lightest experience.
        Settings.animations = tier !== "low"
        if (tier === "low") { Settings.ai_mode = "off"; wantsAi = false }
    }
    function finish() {
        Settings.ai_mode = (wantsAi && Settings.device_tier !== "low")
                           ? (Settings.device_tier === "high" ? "on" : "partial") : "off"
        Settings.first_run_done = true
        Backend.showBar()
        wiz.close()
    }
    onClosing: if (!Settings.first_run_done) finish()

    component Choice: AbstractButton {
        id: ch
        property string title
        property string detail
        property bool selected: false
        property bool recommended: false
        Layout.fillWidth: true
        implicitHeight: col.implicitHeight + Theme.px(22)
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.RadioButton
        Accessible.name: title
        Accessible.checked: selected
        background: Rectangle {
            radius: Theme.radius * 1.5
            color: ch.selected ? Theme.hover : (ch.hovered ? Theme.surfaceAlt : Theme.surface)
            border.width: ch.selected || ch.visualFocus ? 2 : 1
            border.color: ch.selected || ch.visualFocus ? Theme.accent : Theme.border
            Behavior on color { ColorAnimation { duration: Theme.ms(150) } }
        }
        contentItem: ColumnLayout {
            id: col
            spacing: Theme.px(2)
            RowLayout {
                Layout.leftMargin: Theme.px(12)
                Layout.rightMargin: Theme.px(12)
                Text {
                    text: ch.title
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSize
                    font.bold: true
                    color: Theme.text
                    Layout.fillWidth: true
                }
                Rectangle {
                    visible: ch.recommended
                    radius: Theme.px(4)
                    color: Theme.accent
                    implicitWidth: recText.implicitWidth + Theme.px(10)
                    implicitHeight: recText.implicitHeight + Theme.px(4)
                    Text {
                        id: recText
                        anchors.centerIn: parent
                        text: qsTr("Recommended")
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.smallSize
                        color: Theme.onAccent
                    }
                }
            }
            Text {
                text: ch.detail
                visible: ch.detail !== ""
                font.family: Theme.fontFamily
                font.pixelSize: Theme.smallSize
                color: Theme.subtext
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                Layout.leftMargin: Theme.px(12)
                Layout.rightMargin: Theme.px(12)
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.px(22)
        spacing: Theme.px(12)

        // progress dots
        RowLayout {
            spacing: Theme.px(6)
            Repeater {
                model: wiz.steps.length
                Rectangle {
                    required property int index
                    width: index === wiz.step ? Theme.px(22) : Theme.px(8)
                    height: Theme.px(8)
                    radius: height / 2
                    color: index <= wiz.step ? Theme.accent : Theme.border
                    Behavior on width { NumberAnimation { duration: Theme.ms(200) } }
                }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: ["device", "theme", "language", "ai", "done"].indexOf(wiz.current)

            // device
            ColumnLayout {
                spacing: Theme.px(10)
                SectionTitle { text: qsTr("How powerful is this computer?") }
                Text {
                    text: qsTr("We checked: %1. This turns heavy features on or off so the app stays smooth.").arg(Backend.deviceSummary)
                    font.family: Theme.fontFamily; font.pixelSize: Theme.smallSize; color: Theme.subtext
                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
                Choice {
                    title: qsTr("Low end"); detail: qsTr("Older or school laptops. No animations, no AI.")
                    selected: Settings.device_tier === "low"; recommended: Backend.recommendedTier === "low"
                    onClicked: wiz.applyTier("low")
                }
                Choice {
                    title: qsTr("Mid range"); detail: qsTr("Most computers. AI can start only when you use it.")
                    selected: Settings.device_tier === "mid"; recommended: Backend.recommendedTier === "mid"
                    onClicked: wiz.applyTier("mid")
                }
                Choice {
                    title: qsTr("High end"); detail: qsTr("Fast computers with lots of memory. AI can stay ready.")
                    selected: Settings.device_tier === "high"; recommended: Backend.recommendedTier === "high"
                    onClicked: wiz.applyTier("high")
                }
                Item { Layout.fillHeight: true }
            }

            // theme
            ColumnLayout {
                spacing: Theme.px(10)
                SectionTitle { text: qsTr("Pick a look") }
                Choice { title: qsTr("Match my computer"); detail: qsTr("Light or dark, following your system."); selected: Settings.theme === "system"; onClicked: Settings.theme = "system" }
                Choice { title: qsTr("Light"); selected: Settings.theme === "light"; onClicked: Settings.theme = "light" }
                Choice { title: qsTr("Dark"); selected: Settings.theme === "dark"; onClicked: Settings.theme = "dark" }
                Choice { title: qsTr("Custom colours"); detail: qsTr("Choose your own colours later in Settings."); selected: Settings.theme === "custom"; onClicked: Settings.theme = "custom" }
                Item { Layout.fillHeight: true }
            }

            // language
            ColumnLayout {
                spacing: Theme.px(10)
                SectionTitle { text: qsTr("Which language do you write in?") }
                Repeater {
                    model: Backend.languages
                    delegate: Choice {
                        required property var modelData
                        title: modelData.name
                        detail: modelData.installed ? "" : qsTr("Downloads once (about 300 KB).")
                        selected: Settings.language === modelData.code
                        enabled: !Backend.languageBusy
                        onClicked: Backend.chooseLanguage(modelData.code)
                    }
                }
                ProgressBar {
                    visible: Backend.languageBusy
                    value: Backend.languageProgress
                    indeterminate: Backend.languageProgress <= 0
                    Layout.fillWidth: true
                }
                Text {
                    visible: Backend.languageMessage !== "" && !Backend.languageBusy
                    text: Backend.languageMessage
                    color: Theme.danger
                    font.family: Theme.fontFamily; font.pixelSize: Theme.smallSize
                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
                Item { Layout.fillHeight: true }
            }

            // ai
            ColumnLayout {
                spacing: Theme.px(10)
                SectionTitle { text: qsTr("Use AI helpers?") }
                Text {
                    text: qsTr("A small AI on this computer can improve sentences, explain words and translate words. Nothing is sent to the internet. It needs the free Ollama app.")
                    font.family: Theme.fontFamily; font.pixelSize: Theme.fontSize; color: Theme.text
                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
                Choice {
                    title: qsTr("No thanks"); detail: qsTr("You can turn AI on later in Settings.")
                    selected: !wiz.wantsAi; onClicked: wiz.wantsAi = false
                }
                Choice {
                    title: qsTr("Yes, use AI")
                    detail: Settings.device_tier === "high" ? qsTr("AI stays ready and turns off when not used for a while.")
                                                             : qsTr("AI starts when you use it, then turns off.")
                    selected: wiz.wantsAi
                    onClicked: aiWarn.open()
                }
                Item { Layout.fillHeight: true }
            }

            // done
            ColumnLayout {
                spacing: Theme.px(12)
                SectionTitle { text: qsTr("You're all set!") }
                Text {
                    text: qsTr("Start typing in the word bar and pick words from the list - click them, press Tab for the first one, or Ctrl + a number.\n\nSelect a word to see words that look or sound like it.\n\nThere are more options to tweak in Settings (the gear button or the ⋮ menu).")
                    font.family: Theme.fontFamily; font.pixelSize: Theme.fontSize; color: Theme.text
                    font.letterSpacing: Theme.letterSpacing
                    lineHeight: 1.3
                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
                Item { Layout.fillHeight: true }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            PillButton {
                text: qsTr("Back")
                visible: wiz.step > 0
                onClicked: wiz.step--
            }
            Item { Layout.fillWidth: true }
            PillButton {
                text: wiz.current === "done" ? qsTr("Start") : qsTr("Next")
                primary: true
                enabled: !Backend.languageBusy
                onClicked: wiz.current === "done" ? wiz.finish() : wiz.step++
            }
        }
    }

    ConfirmDialog {
        id: aiWarn
        warning: true
        title: qsTr("Turn on AI mode?")
        message: Backend.aiWarning
        confirmText: qsTr("Turn on")
        onConfirmed: wiz.wantsAi = true
    }
}
