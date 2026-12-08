import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import SimpleDislexic
import "components"

Window {
    id: win
    title: "SimpleDislexic – Settings"
    transientParent: null
    width: Theme.px(760)
    height: Theme.px(580)
    minimumWidth: Theme.px(480)
    minimumHeight: Theme.px(360)
    color: Theme.background

    palette {
        window: Theme.surface; windowText: Theme.text; base: Theme.surface
        alternateBase: Theme.surfaceAlt; text: Theme.text; button: Theme.surfaceAlt
        buttonText: Theme.text; highlight: Theme.accent; highlightedText: Theme.onAccent
        placeholderText: Theme.subtext; toolTipBase: Theme.surface; toolTipText: Theme.text
        mid: Theme.border; light: Theme.surface; dark: Theme.border
    }

    readonly property var pages: ["Appearance", "Typing & language", "My words", "Read aloud",
                                  "AI mode", "Exam mode", "About"]
    property int page: 0

    component Card: Rectangle {
        default property alias content: col.data
        Layout.fillWidth: true
        implicitHeight: col.implicitHeight + Theme.px(28)
        radius: Theme.radius * 1.5
        color: Theme.surface
        border.color: Theme.border
        ColumnLayout {
            id: col
            anchors.fill: parent
            anchors.margins: Theme.px(14)
            spacing: Theme.px(14)
        }
    }
    component Body: Text {
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSize
        color: Theme.text
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }
    component Hint: Text {
        font.family: Theme.fontFamily
        font.pixelSize: Theme.smallSize
        color: Theme.subtext
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }
    component Page: ScrollView {
        default property alias content: pageCol.data
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            id: pageCol
            width: parent.width
            spacing: Theme.px(12)
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // sidebar
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: Theme.px(190)
            color: Theme.surface
            border.color: Theme.border
            ListView {
                id: nav
                anchors.fill: parent
                anchors.margins: Theme.px(8)
                spacing: Theme.px(2)
                model: win.pages
                currentIndex: win.page
                keyNavigationEnabled: true
                delegate: ItemDelegate {
                    id: navItem
                    required property string modelData
                    required property int index
                    width: ListView.view.width
                    height: Theme.px(38)
                    highlighted: win.page === index
                    onClicked: win.page = index
                    background: Rectangle {
                        radius: Theme.radius
                        color: navItem.highlighted ? Theme.hover : (navItem.hovered ? Theme.surfaceAlt : "transparent")
                        Behavior on color { ColorAnimation { duration: Theme.ms(120) } }
                        Rectangle {
                            visible: navItem.highlighted
                            width: Theme.px(3); radius: 2
                            height: parent.height * 0.5
                            anchors.verticalCenter: parent.verticalCenter
                            color: Theme.accent
                        }
                    }
                    contentItem: Text {
                        text: navItem.modelData
                        leftPadding: Theme.px(10)
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSize
                        font.bold: navItem.highlighted
                        color: navItem.modelData === "Exam mode" && Settings.exam_mode ? Theme.exam : Theme.text
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: Theme.px(16)
            currentIndex: win.page

            // ---------------------------------------------------------- Appearance
            Page {
                SectionTitle { text: "Appearance" }
                Card {
                    SettingRow {
                        label: "Theme"
                        description: "System follows your computer's light or dark mode."
                        Segmented {
                            value: Settings.theme
                            model: [{value: "system", label: "System"}, {value: "light", label: "Light"},
                                    {value: "dark", label: "Dark"}, {value: "custom", label: "Custom"}]
                            onPicked: (v) => Settings.theme = v
                        }
                    }
                    GridLayout {
                        visible: Settings.theme === "custom"
                        columns: 2
                        columnSpacing: Theme.px(12)
                        rowSpacing: Theme.px(8)
                        Layout.fillWidth: true
                        Repeater {
                            model: [{key: "background", label: "Background"}, {key: "surface", label: "Panels"},
                                    {key: "text", label: "Text"}, {key: "accent", label: "Accent"},
                                    {key: "highlight", label: "Corrections"}]
                            delegate: RowLayout {
                                id: swatchRow
                                required property var modelData
                                spacing: Theme.px(8)
                                Rectangle {
                                    width: Theme.px(28); height: Theme.px(28); radius: Theme.px(6)
                                    color: Settings.custom_colors[swatchRow.modelData.key]
                                    border.color: Theme.border
                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            colorDialog.key = swatchRow.modelData.key
                                            colorDialog.selectedColor = Settings.custom_colors[swatchRow.modelData.key]
                                            colorDialog.open()
                                        }
                                    }
                                }
                                Body { text: swatchRow.modelData.label; Layout.fillWidth: false }
                            }
                        }
                    }
                    SettingRow {
                        label: "Font"
                        description: "Some people find fonts like Lexend, OpenDyslexic, Atkinson Hyperlegible or Verdana easier to read."
                        ComboBox {
                            id: fontBox
                            implicitWidth: Theme.px(220)
                            model: ["System default"].concat(Qt.fontFamilies())
                            currentIndex: Settings.font_family === "" ? 0 : Math.max(0, model.indexOf(Settings.font_family))
                            onActivated: (i) => Settings.font_family = i === 0 ? "" : model[i]
                        }
                    }
                    SettingRow {
                        label: "Text size"
                        description: Settings.font_size + " px"
                        Slider {
                            from: 11; to: 32; stepSize: 1
                            value: Settings.font_size
                            onMoved: Settings.font_size = Math.round(value)
                            implicitWidth: Theme.px(220)
                        }
                    }
                    SettingRow {
                        label: "Interface size"
                        description: Math.round(Settings.ui_scale * 100) + "%"
                        Slider {
                            from: 0.75; to: 2.0; stepSize: 0.05
                            value: Settings.ui_scale
                            onPressedChanged: if (!pressed) Settings.ui_scale = Math.round(value * 100) / 100
                            implicitWidth: Theme.px(220)
                        }
                    }
                    SettingRow {
                        label: "Extra letter and word spacing"
                        description: "Spreads letters and words out a little to make reading easier."
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.dyslexia_spacing
                            onClicked: Settings.dyslexia_spacing = !Settings.dyslexia_spacing
                        }
                    }
                }
                Card {
                    SettingRow {
                        label: "App animations"
                        description: "Turn off to make the app feel instant and use less power."
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.animations
                            onClicked: Settings.animations = !Settings.animations
                        }
                    }
                    SettingRow {
                        label: "Animation speed"
                        description: Settings.animation_speed < 0.9 ? "Fast" : (Settings.animation_speed > 1.2 ? "Slow" : "Normal")
                        enabled: Settings.animations
                        opacity: enabled ? 1 : 0.5
                        Slider {
                            from: 0.25; to: 2.5; stepSize: 0.05
                            value: Settings.animation_speed
                            onPressedChanged: if (!pressed) Settings.animation_speed = Math.round(value * 100) / 100
                            implicitWidth: Theme.px(220)
                        }
                    }
                }
            }

            // ---------------------------------------------------------- Typing & language
            Page {
                SectionTitle { text: "Typing & language" }
                Card {
                    Body { text: "Word predictor language"; font.bold: true }
                    Repeater {
                        model: Backend.languages
                        delegate: RowLayout {
                            id: langRow
                            required property var modelData
                            Layout.fillWidth: true
                            RadioButton {
                                text: langRow.modelData.name
                                checked: Settings.language === langRow.modelData.code
                                enabled: !Backend.languageBusy
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSize
                                onClicked: Backend.chooseLanguage(langRow.modelData.code)
                                Layout.fillWidth: true
                            }
                            Hint {
                                text: langRow.modelData.bundled ? "Built in"
                                      : (langRow.modelData.installed ? "Downloaded" : "Download needed")
                                Layout.fillWidth: false
                            }
                            PillButton {
                                visible: langRow.modelData.installed && !langRow.modelData.bundled
                                text: "Remove"
                                danger: true
                                enabled: !Backend.languageBusy
                                onClicked: Backend.removeLanguage(langRow.modelData.code)
                            }
                        }
                    }
                    ProgressBar {
                        visible: Backend.languageBusy
                        value: Backend.languageProgress
                        indeterminate: Backend.languageProgress <= 0
                        Layout.fillWidth: true
                    }
                    Hint { visible: Backend.languageMessage !== ""; text: Backend.languageMessage }
                }
                Card {
                    SettingRow {
                        label: "Number of word suggestions"
                        SpinBox {
                            from: 1; to: 12
                            value: Settings.suggestion_count
                            onValueModified: Settings.suggestion_count = value
                        }
                    }
                    SettingRow {
                        label: "Learn from my writing"
                        description: "Words you use often move up the list. Only correctly spelled words are learned, and everything stays on this computer."
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.learn_words
                            onClicked: Settings.learn_words = !Settings.learn_words
                        }
                    }
                    SettingRow {
                        label: "Where to type"
                        description: Backend.systemWideSupported
                                     ? "\"Every app\" shows suggestions while you type in other programs. Click a word to insert it."
                                     : Backend.systemWideReason
                        Segmented {
                            value: Settings.typing_mode
                            model: [{value: "writing_box", label: "Writing box"}, {value: "system_wide", label: "Every app"}]
                            disabledValues: Backend.systemWideSupported ? [] : ["system_wide"]
                            onPicked: (v) => Settings.typing_mode = v
                        }
                    }
                }
            }

            // ---------------------------------------------------------- My words
            Page {
                SectionTitle { text: "My words" }
                Card {
                    Body { text: "Favourite words"; font.bold: true }
                    Hint { text: "Favourites are suggested first. Unknown words you add here are learned too." }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: favField
                            placeholderText: "Add a word…"
                            Layout.fillWidth: true
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            onAccepted: addFav.clicked()
                        }
                        PillButton {
                            id: addFav
                            text: "Add"
                            primary: true
                            enabled: favField.text.trim() !== ""
                            onClicked: { Backend.setFavorite(favField.text.trim(), true); favField.clear() }
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Theme.px(6)
                        Repeater {
                            model: Backend.favorites
                            delegate: WordChip {
                                required property string modelData
                                word: modelData
                                onRemove: Backend.setFavorite(modelData, false)
                            }
                        }
                    }
                }
                Card {
                    Body { text: "Added words"; font.bold: true }
                    Hint { text: "Names and words that are not in the dictionary. Add one from the ⋮ menu or here." }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: customField
                            placeholderText: "Add a new word…"
                            Layout.fillWidth: true
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            onAccepted: addCustom.clicked()
                        }
                        PillButton {
                            id: addCustom
                            text: "Add"
                            primary: true
                            enabled: customField.text.trim() !== ""
                            onClicked: {
                                if (Backend.addCustomWord(customField.text.trim())) customField.clear()
                                else customHint.text = "Use letters only (apostrophes and hyphens are fine)."
                            }
                        }
                    }
                    Hint { id: customHint; text: ""; visible: text !== ""; color: Theme.danger }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Theme.px(6)
                        Repeater {
                            model: Backend.customWords
                            delegate: WordChip {
                                required property string modelData
                                word: modelData
                                onRemove: Backend.removeCustomWord(modelData)
                            }
                        }
                    }
                }
                Card {
                    Body { text: "Hidden words"; font.bold: true }
                    Hint { text: "Words you never want suggested." }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: blockField
                            placeholderText: "Hide a word…"
                            Layout.fillWidth: true
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            onAccepted: if (text.trim() !== "") { Backend.blockWord(text.trim()); clear() }
                        }
                        PillButton {
                            text: "Hide"
                            enabled: blockField.text.trim() !== ""
                            onClicked: { Backend.blockWord(blockField.text.trim()); blockField.clear() }
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Theme.px(6)
                        Repeater {
                            model: Backend.blockedWords
                            delegate: WordChip {
                                required property string modelData
                                word: modelData
                                onRemove: Backend.unblockWord(modelData)
                            }
                        }
                    }
                }
                Card {
                    SettingRow {
                        label: "Forget learned words"
                        description: "Resets what the predictor learned from your writing. Favourites and added words are kept."
                        PillButton { text: "Forget"; danger: true; onClicked: forgetDialog.open() }
                    }
                }
            }

            // ---------------------------------------------------------- Read aloud
            Page {
                SectionTitle { text: "Read aloud" }
                Card {
                    Hint {
                        visible: !Speech.available
                        color: Theme.danger
                        text: Backend.platformName === "linux"
                              ? "No speech engine was found. Install \"speech-dispatcher\" and \"espeak-ng\" from your software centre, then restart SimpleDislexic."
                              : "No speech engine was found on this computer."
                    }
                    SettingRow {
                        label: "Voice"
                        enabled: Speech.available
                        ComboBox {
                            implicitWidth: Theme.px(240)
                            model: ["Default voice"].concat(Speech.voices)
                            currentIndex: Settings.read_voice === "" ? 0 : Math.max(0, model.indexOf(Settings.read_voice))
                            onActivated: (i) => Settings.read_voice = i === 0 ? "" : model[i]
                        }
                    }
                    SettingRow {
                        label: "Reading speed"
                        description: Settings.read_rate < -0.2 ? "Slower" : (Settings.read_rate > 0.2 ? "Faster" : "Normal")
                        enabled: Speech.available
                        Slider {
                            from: -1; to: 1; stepSize: 0.1
                            value: Settings.read_rate
                            onPressedChanged: if (!pressed) Settings.read_rate = Math.round(value * 10) / 10
                            implicitWidth: Theme.px(220)
                        }
                    }
                    SettingRow {
                        label: "Read a word when I select it"
                        enabled: Speech.available
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.read_on_select
                            onClicked: Settings.read_on_select = !Settings.read_on_select
                        }
                    }
                    PillButton {
                        text: "Test voice"
                        enabled: Speech.available
                        onClicked: Backend.speak("This is how words will sound.")
                    }
                }
            }

            // ---------------------------------------------------------- AI mode
            Page {
                SectionTitle { text: "AI mode" }
                Card {
                    SettingRow {
                        label: "Device power"
                        description: "Recommended for this computer: " + Backend.recommendedTier
                                     + " (" + Backend.deviceSummary + "). Low end turns AI off completely."
                        Segmented {
                            value: Settings.device_tier
                            model: [{value: "low", label: "Low end"}, {value: "mid", label: "Mid"}, {value: "high", label: "High end"}]
                            onPicked: (v) => {
                                Settings.device_tier = v
                                if (v === "low") Settings.ai_mode = "off"
                            }
                        }
                    }
                }
                Card {
                    enabled: Settings.device_tier !== "low"
                    opacity: enabled ? 1 : 0.55
                    SettingRow {
                        label: "AI mode"
                        description: Settings.exam_mode ? "Exam mode is on, so AI is disabled."
                                     : Settings.ai_mode === "off" ? "AI features are turned off."
                                     : Settings.ai_mode === "partial" ? "Partial: the AI starts when you use it and turns off again straight after."
                                     : "On: the AI stays ready, and turns off after a while without use."
                        Segmented {
                            value: Settings.ai_mode
                            model: [{value: "off", label: "Off"}, {value: "partial", label: "Partial"}, {value: "on", label: "On"}]
                            disabledValues: Settings.device_tier === "low" ? ["partial", "on"] : []
                            onPicked: (v) => {
                                if (Settings.exam_mode && v !== "off") { Backend.aiTryUse(""); return }
                                if (v !== "off" && Settings.ai_mode === "off") { aiWarn.pending = v; aiWarn.open() }
                                else Settings.ai_mode = v
                            }
                        }
                    }
                    Hint { text: "The local AI can improve sentences, define words and translate one word at a time (also into Russian, German, Japanese and more). It runs on this computer with Ollama - nothing is sent to the internet." }
                    Hint {
                        visible: !Backend.aiInstalled
                        color: Theme.danger
                        textFormat: Text.StyledText
                        linkColor: Theme.accent
                        text: "Ollama is not installed. <a href='https://ollama.com/download'>Download Ollama (free)</a>, then the AI model downloads once the first time you use AI."
                        onLinkActivated: (link) => Backend.openUrl(link)
                    }
                    SettingRow {
                        label: "Translate into"
                        ComboBox {
                            id: tgtBox
                            implicitWidth: Theme.px(200)
                            textRole: "label"
                            valueRole: "value"
                            model: [{value: "en", label: "English"}, {value: "fr", label: "French"}, {value: "es", label: "Spanish"},
                                    {value: "de", label: "German"}, {value: "ru", label: "Russian"}, {value: "ja", label: "Japanese"},
                                    {value: "it", label: "Italian"}, {value: "pt", label: "Portuguese"}, {value: "zh", label: "Chinese"},
                                    {value: "ar", label: "Arabic"}, {value: "pl", label: "Polish"}, {value: "uk", label: "Ukrainian"},
                                    {value: "nl", label: "Dutch"}, {value: "ko", label: "Korean"}, {value: "tr", label: "Turkish"}]
                            Component.onCompleted: currentIndex = indexOfValue(Settings.ai_translate_target)
                            onActivated: Settings.ai_translate_target = currentValue
                        }
                    }
                    SettingRow {
                        label: "Turn AI off after (minutes without use)"
                        description: "Used when AI mode is On."
                        SpinBox {
                            from: 1; to: 240
                            value: Settings.ai_idle_minutes
                            onValueModified: Settings.ai_idle_minutes = value
                        }
                    }
                    SettingRow {
                        label: "AI model"
                        description: "Advanced. Any Ollama model name. Leave empty for the small, fast default."
                        TextField {
                            implicitWidth: Theme.px(200)
                            text: Settings.ai_model
                            placeholderText: Backend.aiModelName
                            onEditingFinished: Settings.ai_model = text.trim()
                        }
                    }
                }
            }

            // ---------------------------------------------------------- Exam mode
            Page {
                SectionTitle { text: "Exam mode" }
                Card {
                    SettingRow {
                        label: "Exam mode"
                        description: "Turns off every AI feature so the app is allowed in tests. Word prediction and reading aloud keep working. \"EXAM MODE\" is shown on the word bar."
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.exam_mode
                            onClicked: Settings.exam_mode ? examOff.open() : examOn.open()
                        }
                    }
                }
            }

            // ---------------------------------------------------------- About
            Page {
                SectionTitle { text: "About" }
                Card {
                    RowLayout {
                        spacing: Theme.px(12)
                        Image { source: Theme.icon("app"); sourceSize: Qt.size(Theme.px(48), Theme.px(48)) }
                        ColumnLayout {
                            Body { text: "SimpleDislexic " + Backend.version; font.bold: true }
                            Hint { text: "A free, open-source word predictor. No account, no tracking - it works offline." }
                        }
                    }
                    RowLayout {
                        PillButton {
                            text: Backend.updateState === "checking" ? "Checking…" : "Check for updates"
                            enabled: Backend.updateState !== "checking"
                            onClicked: Backend.checkForUpdates()
                        }
                        PillButton { text: "Show first-time setup again"; onClicked: Settings.first_run_done = false }
                    }
                    Hint { text: "The app never updates itself and never needs an update to keep working." }
                    Hint { text: "Licence: MIT. Word lists are built from the wordfreq project (CC BY-SA 4.0) and Wikipedia's list of common misspellings (CC BY-SA 4.0)." }
                }
            }
        }
    }

    component WordChip: Rectangle {
        id: chip
        property string word
        signal remove()
        implicitWidth: chipRow.implicitWidth + Theme.px(12)
        implicitHeight: Theme.px(30)
        radius: height / 2
        color: Theme.surfaceAlt
        border.color: Theme.border
        RowLayout {
            id: chipRow
            anchors.centerIn: parent
            spacing: Theme.px(2)
            Text {
                text: chip.word
                font.family: Theme.fontFamily
                font.pixelSize: Theme.smallSize
                color: Theme.text
                Layout.leftMargin: Theme.px(6)
            }
            IconButton {
                iconName: "close"; tip: "Remove"
                implicitWidth: Theme.px(22); implicitHeight: Theme.px(22)
                iconSize: Theme.px(12)
                onClicked: chip.remove()
            }
        }
    }

    ColorDialog {
        id: colorDialog
        property string key: ""
        title: "Choose a colour"
        onAccepted: {
            const c = Object.assign({}, Settings.custom_colors)
            c[key] = selectedColor.toString()
            Settings.custom_colors = c
        }
    }
    ConfirmDialog {
        id: aiWarn
        property string pending: ""
        warning: true
        title: "Turn on AI mode?"
        message: Backend.aiWarning
        confirmText: "Turn on"
        onConfirmed: Settings.ai_mode = pending
    }
    ConfirmDialog {
        id: examOn
        warning: true
        title: "Turn on exam mode?"
        message: "Turning on exam mode will turn off all local AI features."
        confirmText: "Turn on exam mode"
        onConfirmed: Settings.exam_mode = true
    }
    ConfirmDialog {
        id: examOff
        warning: true
        title: "Turn off exam mode?"
        message: "AI features will be allowed again. Only do this if you are not in an exam."
        confirmText: "Turn off exam mode"
        onConfirmed: Settings.exam_mode = false
    }
    ConfirmDialog {
        id: forgetDialog
        title: "Forget learned words?"
        message: "The predictor will forget which words you use most. This cannot be undone."
        confirmText: "Forget"
        onConfirmed: Backend.clearLearning()
    }
}
