import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import SimpleDislexic
import "components"

Window {
    id: win
    title: qsTr("SimpleDislexic – Settings")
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

    readonly property var pages: [qsTr("Appearance"), qsTr("Typing & language"), qsTr("My words"), qsTr("Read aloud"),
                                  qsTr("AI mode"), qsTr("Exam mode"), qsTr("About")]
    property int page: 0

    // ------------------------------------------------------------ search
    // Every SettingRow, Heading or item with a `searchTitle` is found, on any page.
    property string searchText: ""
    property var searchResults: []  // [{title, page, pageName}], in page order
    property var searchTargets: []  // the items behind searchResults
    property int openedResult: -1
    onSearchTextChanged: runSearch()

    // lower case, accents removed: "Thème" finds "theme"
    function fold(s) {  // no-tr
        return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()  // no-tr
    }
    function words(s) { return s.split(/[\s.,;:!?()"“”«»'’\/&-]+/).filter((w) => w !== "") }  // no-tr
    // At most `max` letters added, missing, changed or swapped (Damerau / OSA distance).
    function near(a, b, max) {
        if (Math.abs(a.length - b.length) > max) return false
        let before = [], prev = [], cur
        for (let j = 0; j <= b.length; j++) prev.push(j)
        for (let i = 1; i <= a.length; i++) {
            cur = [i]
            for (let j = 1; j <= b.length; j++) {
                let d = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
                if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1])
                    d = Math.min(d, before[j - 2] + 1)
                cur.push(d)
            }
            before = prev
            prev = cur
        }
        return prev[b.length] <= max
    }
    // A typed word matches as part of the text, or as a close misspelling of one of its words.
    function wordMatches(q, text, textWords) {
        if (text.indexOf(q) >= 0) return true
        if (q.length < 4) return false
        const max = q.length >= 8 ? 2 : 1
        return textWords.some((w) => near(q, w, max)
                              || (q.length >= 5 && w.length > q.length && near(q, w.substring(0, q.length), max)))
    }
    function runSearch() {
        const query = words(fold(searchText))
        const found = [], targets = []
        if (query.length > 0) {
            for (let p = 0; p < stack.children.length; p++)
                collect(stack.children[p], p, query, found, targets)
        }
        openedResult = -1
        searchTargets = targets
        searchResults = found
    }
    function collect(item, p, query, found, targets) {
        for (let i = 0; i < item.children.length; i++) {
            const child = item.children[i]
            if (typeof child.searchTitle === "string" && child.searchTitle !== "" && child.searchable !== false) {
                const text = fold(child.searchTitle + " " + (child.description || ""))
                const textWords = words(text)
                if (query.every((q) => wordMatches(q, text, textWords))) {
                    found.push({title: child.searchTitle, page: p, pageName: pages[p]})
                    targets.push(child)
                }
            }
            collect(child, p, query, found, targets)
        }
    }
    function openSearchResult(i) {
        const target = searchTargets[i]
        if (!target) return
        openedResult = i
        page = searchResults[i].page
        pendingReveal = [stack.children[page], target]
        win.update()
    }
    // A page that was hidden is laid out for the next frame: measure after it.
    property var pendingReveal: null  // [page, item]
    onFrameSwapped: {
        if (!pendingReveal) return
        const r = pendingReveal
        pendingReveal = null
        r[0].reveal(r[1])
    }
    Connections {
        target: Backend
        function onAppLanguageChanged() { win.runSearch() }  // results in the new language
    }
    Shortcut {
        sequences: [StandardKey.Find]
        onActivated: { searchField.forceActiveFocus(); searchField.selectAll() }
    }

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
    component Heading: Body {
        font.bold: true
        readonly property string searchTitle: text
    }
    component Page: ScrollView {
        id: pg
        default property alias content: pageCol.data
        contentWidth: availableWidth
        contentHeight: pageCol.implicitHeight
        clip: true

        // Scrolls to `item` (a search result) and lights it up for a moment.
        function reveal(item) {
            const pos = item.mapToItem(pageCol, 0, 0)
            const flick = pg.contentItem
            flick.contentY = Math.max(0, Math.min(pos.y - Theme.px(24), pageCol.implicitHeight - flick.height))
            const pad = Theme.px(6)
            flash.x = pos.x - pad
            flash.y = pos.y - pad
            flash.width = item.width + 2 * pad
            flash.height = item.height + 2 * pad
            flashAnim.restart()
        }

        ColumnLayout {
            id: pageCol
            width: parent.width
            spacing: Theme.px(12)
        }
        Rectangle {
            id: flash
            objectName: "searchFlash-" + pg.StackLayout.index
            opacity: 0
            radius: Theme.radius
            color: Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.14)
            border.color: Theme.accent
            border.width: Theme.px(2)
            SequentialAnimation {
                id: flashAnim
                NumberAnimation { target: flash; property: "opacity"; to: 1; duration: Theme.ms(150) }
                PauseAnimation { duration: 1200 }  // shown even with animations off
                NumberAnimation { target: flash; property: "opacity"; to: 0; duration: Theme.ms(600) }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // sidebar
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: Theme.px(210)
            color: Theme.surface
            border.color: Theme.border
            TextField {
                id: searchField
                objectName: "settingsSearch"
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.px(8) }
                placeholderText: qsTr("Search settings")
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSize
                rightPadding: clearSearch.visible ? clearSearch.width + Theme.px(4) : padding
                onTextChanged: win.searchText = text
                onAccepted: win.openSearchResult(0)
                Keys.onEscapePressed: (event) => { event.accepted = text !== ""; clear() }
                Keys.onDownPressed: if (results.count > 0) { results.forceActiveFocus(); results.currentIndex = 0 }
                IconButton {
                    id: clearSearch
                    visible: searchField.text !== ""
                    iconName: "close"; tip: qsTr("Clear the search")
                    implicitWidth: Theme.px(24); implicitHeight: Theme.px(24)
                    iconSize: Theme.px(12)
                    anchors { right: parent.right; rightMargin: Theme.px(4); verticalCenter: parent.verticalCenter }
                    onClicked: searchField.clear()
                }
            }
            ListView {
                id: results
                objectName: "searchResultsList"
                visible: win.searchText.trim() !== ""
                anchors { left: parent.left; right: parent.right; top: searchField.bottom; bottom: parent.bottom; margins: Theme.px(8) }
                clip: true
                spacing: Theme.px(2)
                model: win.searchResults
                keyNavigationEnabled: true
                Keys.onReturnPressed: win.openSearchResult(currentIndex)
                Keys.onEnterPressed: win.openSearchResult(currentIndex)
                delegate: ItemDelegate {
                    id: resultItem
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    highlighted: win.openedResult === index || (results.activeFocus && results.currentIndex === index)
                    onClicked: win.openSearchResult(index)
                    background: Rectangle {
                        radius: Theme.radius
                        color: resultItem.highlighted ? Theme.hover : (resultItem.hovered ? Theme.surfaceAlt : "transparent")
                    }
                    contentItem: ColumnLayout {
                        spacing: Theme.px(1)
                        Text {
                            text: resultItem.modelData.title
                            leftPadding: Theme.px(4)
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            color: Theme.text
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                        Text {
                            text: resultItem.modelData.pageName
                            leftPadding: Theme.px(4)
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.smallSize
                            color: Theme.subtext
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }
                Text {
                    objectName: "settingsSearchEmpty"
                    visible: results.count === 0
                    width: parent.width
                    topPadding: Theme.px(8)
                    leftPadding: Theme.px(4)
                    text: qsTr("No settings match “%1”.").arg(win.searchText.trim())
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.smallSize
                    color: Theme.subtext
                    wrapMode: Text.WordWrap
                }
            }
            ListView {
                id: nav
                objectName: "navList"
                visible: !results.visible
                anchors { left: parent.left; right: parent.right; top: searchField.bottom; bottom: parent.bottom; margins: Theme.px(8) }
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
                        color: navItem.index === 5 && Settings.exam_mode ? Theme.exam : Theme.text  // Exam mode
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                }
            }
        }

        StackLayout {
            id: stack
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: Theme.px(16)
            currentIndex: win.page

            // ---------------------------------------------------------- Appearance
            Page {
                SectionTitle { text: qsTr("Appearance") }
                Card {
                    SettingRow {
                        label: qsTr("App language")
                        description: qsTr("The language of the app's buttons and messages. System uses your computer's language. The language you write in is chosen in Typing & language.")
                        Segmented {
                            objectName: "appLanguage"
                            value: Settings.app_language
                            // each language's name in that language
                            model: [{value: "system", label: qsTr("System")}, {value: "en", label: "English"},
                                    {value: "fr", label: "Français"}, {value: "es", label: "Español"}]
                            onPicked: (v) => Settings.app_language = v
                        }
                    }
                    SettingRow {
                        label: qsTr("Theme")
                        description: qsTr("System follows your computer's light or dark mode.")
                        Segmented {
                            value: Settings.theme
                            model: [{value: "system", label: qsTr("System")}, {value: "light", label: qsTr("Light")},
                                    {value: "dark", label: qsTr("Dark")}, {value: "custom", label: qsTr("Custom")}]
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
                            model: [{key: "background", label: qsTr("Background")}, {key: "surface", label: qsTr("Panels")},
                                    {key: "text", label: qsTr("Text")}, {key: "accent", label: qsTr("Accent")},
                                    {key: "highlight", label: qsTr("Corrections")}]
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
                        label: qsTr("Font")
                        description: qsTr("Some people find fonts like Lexend, OpenDyslexic, Atkinson Hyperlegible or Verdana easier to read.")
                        ComboBox {
                            id: fontBox
                            implicitWidth: Theme.px(220)
                            model: [qsTr("System default")].concat(Qt.fontFamilies())
                            currentIndex: Settings.font_family === "" ? 0 : Math.max(0, model.indexOf(Settings.font_family))
                            onActivated: (i) => Settings.font_family = i === 0 ? "" : model[i]
                        }
                    }
                    SettingRow {
                        label: qsTr("Text size")
                        ValueSlider {
                            key: "font_size"
                            from: 11; to: 32; stepSize: 1
                            live: true
                            round: (v) => Math.round(v)
                            format: (v) => qsTr("%1 px").arg(Math.round(v))
                            parse: (n) => n
                        }
                    }
                    SettingRow {
                        label: qsTr("Interface size")
                        description: qsTr("Makes buttons, panels and text bigger or smaller.")
                        ValueSlider {
                            key: "ui_scale"
                            from: 0.75; to: 2.0; stepSize: 0.05
                            round: (v) => Math.round(v * 100) / 100
                            format: (v) => qsTr("%1%").arg(Math.round(v * 100))
                            parse: (n) => n / 100
                        }
                    }
                    SettingRow {
                        label: qsTr("Extra letter and word spacing")
                        description: qsTr("Spreads letters and words out a little to make reading easier.")
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.dyslexia_spacing
                            onClicked: Settings.dyslexia_spacing = !Settings.dyslexia_spacing
                        }
                    }
                }
                Card {
                    SettingRow {
                        label: qsTr("App animations")
                        description: qsTr("Turn off to make the app feel instant and use less power.")
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.animations
                            onClicked: Settings.animations = !Settings.animations
                        }
                    }
                    SettingRow {
                        label: qsTr("Animation speed")
                        description: Settings.animation_speed < 0.9 ? qsTr("Fast") : (Settings.animation_speed > 1.2 ? qsTr("Slow") : qsTr("Normal"))
                        enabled: Settings.animations
                        opacity: enabled ? 1 : 0.5
                        ValueSlider {
                            // animation_speed multiplies how long animations take: slow on the left
                            key: "animation_speed"
                            from: 2.5; to: 0.25; stepSize: 0.05
                            round: (v) => Math.round(v * 100) / 100
                            format: (v) => qsTr("%1%").arg(Math.round(100 / v))
                            parse: (n) => 100 / n
                        }
                    }
                }
            }

            // ---------------------------------------------------------- Typing & language
            Page {
                SectionTitle { text: qsTr("Typing & language") }
                Card {
                    Heading { text: qsTr("Word predictor language") }
                    Repeater {
                        model: Backend.languages
                        delegate: RowLayout {
                            id: langRow
                            required property var modelData
                            Layout.fillWidth: true
                            RadioButton {
                                objectName: "language-" + langRow.modelData.code
                                text: langRow.modelData.name
                                // The language being downloaded, otherwise the one in use.
                                function ticked() {
                                    return (Backend.languagePending || Settings.language) === langRow.modelData.code
                                }
                                checked: ticked()
                                enabled: !Backend.languageBusy
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSize
                                onClicked: {
                                    // A click ticks the radio by itself and each row is its own
                                    // group: put the rule back so a failed download unticks it.
                                    checked = Qt.binding(() => ticked())
                                    Backend.chooseLanguage(langRow.modelData.code)
                                }
                                Layout.fillWidth: true
                            }
                            Hint {
                                text: langRow.modelData.bundled ? qsTr("Built in")
                                      : (langRow.modelData.installed ? qsTr("Downloaded") : qsTr("Download needed"))
                                Layout.fillWidth: false
                            }
                            PillButton {
                                visible: langRow.modelData.installed && !langRow.modelData.bundled
                                text: qsTr("Remove")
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
                        label: qsTr("Number of word suggestions")
                        SpinBox {
                            from: 1; to: 12
                            value: Settings.suggestion_count
                            onValueModified: Settings.suggestion_count = value
                        }
                    }
                    SettingRow {
                        label: qsTr("Learn from my writing")
                        description: qsTr("Words you use often move up the list. Only correctly spelled words are learned, and everything stays on this computer.")
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.learn_words
                            onClicked: Settings.learn_words = !Settings.learn_words
                        }
                    }
                    SettingRow {
                        label: qsTr("Where to type")
                        description: Backend.systemWideSupported
                                     ? qsTr("\"Every app\" shows suggestions while you type in other programs. Click a word to insert it.")
                                     : Backend.systemWideReason
                        Segmented {
                            value: Settings.typing_mode
                            model: [{value: "writing_box", label: qsTr("Writing box")}, {value: "system_wide", label: qsTr("Every app")}]
                            disabledValues: Backend.systemWideSupported ? [] : ["system_wide"]
                            onPicked: (v) => Settings.typing_mode = v
                        }
                    }
                }
            }

            // ---------------------------------------------------------- My words
            Page {
                SectionTitle { text: qsTr("My words") }
                Card {
                    Heading { text: qsTr("Favourite words") }
                    Hint { text: qsTr("Favourites are suggested first. Unknown words you add here are learned too.") }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: favField
                            placeholderText: qsTr("Add a word…")
                            Layout.fillWidth: true
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            onAccepted: addFav.clicked()
                        }
                        PillButton {
                            id: addFav
                            text: qsTr("Add")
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
                    Heading { text: qsTr("Added words") }
                    Hint { text: qsTr("Names and words that are not in the dictionary. Add one from the ⋮ menu or here.") }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: customField
                            placeholderText: qsTr("Add a new word…")
                            Layout.fillWidth: true
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            onAccepted: addCustom.clicked()
                        }
                        PillButton {
                            id: addCustom
                            text: qsTr("Add")
                            primary: true
                            enabled: customField.text.trim() !== ""
                            onClicked: {
                                if (Backend.addCustomWord(customField.text.trim())) customField.clear()
                                else customHint.text = qsTr("Use letters only (apostrophes and hyphens are fine).")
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
                    Heading { text: qsTr("Hidden words") }
                    Hint { text: qsTr("Words you never want suggested.") }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: blockField
                            placeholderText: qsTr("Hide a word…")
                            Layout.fillWidth: true
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSize
                            onAccepted: if (text.trim() !== "") { Backend.blockWord(text.trim()); clear() }
                        }
                        PillButton {
                            text: qsTr("Hide")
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
                        label: qsTr("Forget learned words")
                        description: qsTr("Resets what the predictor learned from your writing. Favourites and added words are kept.")
                        PillButton { text: qsTr("Forget"); danger: true; onClicked: forgetDialog.open() }
                    }
                }
            }

            // ---------------------------------------------------------- Read aloud
            Page {
                id: readPage
                SectionTitle { text: qsTr("Read aloud") }
                readonly property var currentVoice: Backend.voiceOptions.find((o) => o.current) || null
                readonly property bool anyVoiceInstalled: Backend.voiceOptions.some((o) => o.installed)
                Card {
                    Heading { text: qsTr("Natural voice") }
                    Hint {
                        text: Backend.voiceSupported
                              ? qsTr("A clearer, more human-sounding voice. Choose one to download it (once); after that it works offline.")
                              : qsTr("The natural voice isn't available in this copy of SimpleDislexic, so the computer's own voice is used.")
                    }
                    Repeater {
                        model: Backend.voiceSupported ? Backend.voiceOptions : []
                        delegate: RowLayout {
                            id: voiceRow
                            required property var modelData
                            Layout.fillWidth: true
                            RadioButton {
                                objectName: "voice-" + voiceRow.modelData.id
                                text: voiceRow.modelData.name + "  ·  " + voiceRow.modelData.description  // no-tr
                                // The voice being downloaded, otherwise the one in use.
                                function ticked() {
                                    return Backend.voicePending !== "" ? Backend.voicePending === voiceRow.modelData.id
                                                                       : voiceRow.modelData.current
                                }
                                checked: ticked()
                                enabled: !Backend.voiceBusy
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSize
                                onClicked: {
                                    // A click ticks the radio by itself and each row is its own
                                    // group: put the rule back so a failed download unticks it.
                                    checked = Qt.binding(() => ticked())
                                    Backend.chooseVoice(voiceRow.modelData.id)
                                }
                                Layout.fillWidth: true
                            }
                            Hint {
                                text: voiceRow.modelData.installed ? qsTr("Downloaded")
                                      : qsTr("Download (%1 MB)").arg(voiceRow.modelData.sizeMb)
                                Layout.fillWidth: false
                            }
                            PillButton {
                                visible: voiceRow.modelData.installed
                                text: qsTr("Remove")
                                danger: true
                                enabled: !Backend.voiceBusy
                                onClicked: Backend.removeVoice(voiceRow.modelData.id)
                            }
                        }
                    }
                    ProgressBar {
                        visible: Backend.voiceBusy
                        value: Backend.voiceProgress
                        indeterminate: Backend.voiceProgress <= 0
                        Layout.fillWidth: true
                    }
                    Hint { visible: Backend.voiceMessage !== ""; text: Backend.voiceMessage }
                    SettingRow {
                        visible: Backend.voiceSupported && readPage.anyVoiceInstalled
                        searchable: visible
                        label: qsTr("Use the natural voice")
                        description: qsTr("Turn off to use the computer's own voice instead.")
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.natural_voice
                            onClicked: Settings.natural_voice = !Settings.natural_voice
                        }
                    }
                    Hint {
                        visible: Speech.naturalActive && readPage.currentVoice !== null
                        text: readPage.currentVoice ? readPage.currentVoice.credit : ""
                    }
                    Hint { visible: Speech.naturalError !== ""; text: Speech.naturalError; color: Theme.danger }
                }
                Card {
                    Hint {
                        visible: !Speech.available
                        color: Theme.danger
                        text: Backend.platformName === "linux"
                              ? qsTr("No speech engine was found. Install \"speech-dispatcher\" and \"espeak-ng\" from your software centre, then restart SimpleDislexic.")
                              : qsTr("No speech engine was found on this computer.")
                    }
                    SettingRow {
                        label: qsTr("System voice")
                        description: Speech.naturalActive ? qsTr("Used when the natural voice is off.") : ""
                        enabled: Speech.voices.length > 0 && !Speech.naturalActive
                        ComboBox {
                            implicitWidth: Theme.px(240)
                            model: [qsTr("Default voice")].concat(Speech.voices)
                            currentIndex: Settings.read_voice === "" ? 0 : Math.max(0, model.indexOf(Settings.read_voice))
                            onActivated: (i) => Settings.read_voice = i === 0 ? "" : model[i]
                        }
                    }
                    SettingRow {
                        label: qsTr("Reading speed")
                        description: Settings.read_rate < -0.2 ? qsTr("Slower") : (Settings.read_rate > 0.2 ? qsTr("Faster") : qsTr("Normal"))
                        enabled: Speech.available
                        ValueSlider {
                            key: "read_rate"
                            from: -1; to: 1; stepSize: 0.1
                            round: (v) => Math.round(v * 10) / 10
                            format: (v) => qsTr("%1%").arg(Math.round(100 * Math.pow(2, v)))  // natural_voice.length_scale
                            parse: (n) => Math.log2(n / 100)
                        }
                    }
                    SettingRow {
                        label: qsTr("Read a word when I select it")
                        enabled: Speech.available
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.read_on_select
                            onClicked: Settings.read_on_select = !Settings.read_on_select
                        }
                    }
                    PillButton {
                        text: qsTr("Test voice")
                        enabled: Speech.available
                        onClicked: Backend.testVoice()  // in the voice's own language
                    }
                }
            }

            // ---------------------------------------------------------- AI mode
            Page {
                SectionTitle { text: qsTr("AI mode") }
                Card {
                    SettingRow {
                        label: qsTr("Device power")
                        description: qsTr("Recommended for this computer: %1 (%2). Low end turns AI off completely.")
                                     .arg({low: qsTr("Low end"), mid: qsTr("Mid"), high: qsTr("High end")}[Backend.recommendedTier])
                                     .arg(Backend.deviceSummary)
                        Segmented {
                            value: Settings.device_tier
                            model: [{value: "low", label: qsTr("Low end")}, {value: "mid", label: qsTr("Mid")}, {value: "high", label: qsTr("High end")}]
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
                        label: qsTr("AI mode")
                        description: Settings.exam_mode ? qsTr("Exam mode is on, so AI is disabled.")
                                     : Settings.ai_mode === "off" ? qsTr("AI features are turned off.")
                                     : Settings.ai_mode === "partial" ? qsTr("Partial: the AI starts when you use it and turns off again straight after.")
                                     : qsTr("On: the AI stays ready, and turns off after a while without use.")
                        Segmented {
                            value: Settings.ai_mode
                            model: [{value: "off", label: qsTr("Off")}, {value: "partial", label: qsTr("Partial")}, {value: "on", label: qsTr("On")}]
                            disabledValues: Settings.device_tier === "low" ? ["partial", "on"] : []
                            onPicked: (v) => {
                                if (Settings.exam_mode && v !== "off") { Backend.aiTryUse(""); return }
                                if (v !== "off" && Settings.ai_mode === "off") { aiWarn.pending = v; aiWarn.open() }
                                else Settings.ai_mode = v
                            }
                        }
                    }
                    Hint { text: qsTr("The local AI can improve sentences, define words and translate one word at a time (also into Russian, German, Japanese and more). It runs on this computer with Ollama - nothing is sent to the internet.") }
                    Hint {
                        visible: !Backend.aiInstalled
                        color: Theme.danger
                        textFormat: Text.StyledText
                        linkColor: Theme.accent
                        text: qsTr("Ollama is not installed. <a href='https://ollama.com/download'>Download Ollama (free)</a>, then the AI model downloads once the first time you use AI.")
                        onLinkActivated: (link) => Backend.openUrl(link)
                    }
                    SettingRow {
                        label: qsTr("Translate into")
                        ComboBox {
                            id: tgtBox
                            implicitWidth: Theme.px(200)
                            textRole: "label"
                            valueRole: "value"
                            model: [{value: "en", label: qsTr("English")}, {value: "fr", label: qsTr("French")}, {value: "es", label: qsTr("Spanish")},
                                    {value: "de", label: qsTr("German")}, {value: "ru", label: qsTr("Russian")}, {value: "ja", label: qsTr("Japanese")},
                                    {value: "it", label: qsTr("Italian")}, {value: "pt", label: qsTr("Portuguese")}, {value: "zh", label: qsTr("Chinese")},
                                    {value: "ar", label: qsTr("Arabic")}, {value: "pl", label: qsTr("Polish")}, {value: "uk", label: qsTr("Ukrainian")},
                                    {value: "nl", label: qsTr("Dutch")}, {value: "ko", label: qsTr("Korean")}, {value: "tr", label: qsTr("Turkish")}]
                            Component.onCompleted: currentIndex = indexOfValue(Settings.ai_translate_target)
                            // a new language rebuilds the list: show the chosen language again
                            onModelChanged: Qt.callLater(() => currentIndex = indexOfValue(Settings.ai_translate_target))
                            onActivated: Settings.ai_translate_target = currentValue
                        }
                    }
                    SettingRow {
                        label: qsTr("Turn AI off after (minutes without use)")
                        description: qsTr("Used when AI mode is On.")
                        SpinBox {
                            from: 1; to: 240
                            value: Settings.ai_idle_minutes
                            onValueModified: Settings.ai_idle_minutes = value
                        }
                    }
                    SettingRow {
                        label: qsTr("AI model")
                        description: qsTr("Advanced. Any Ollama model name. Leave empty for the small, fast default.")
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
                SectionTitle { text: qsTr("Exam mode") }
                Card {
                    SettingRow {
                        label: qsTr("Exam mode")
                        description: qsTr("Turns off every AI feature so the app is allowed in tests. Word prediction and reading aloud keep working. \"EXAM MODE\" is shown on the word bar. The password chosen when turning it on is needed to turn it off.")
                        ToggleSwitch {
                            checkable: false
                            checked: Settings.exam_mode
                            onClicked: Settings.exam_mode ? examOff.open() : examOn.open()
                        }
                    }
                    Hint {
                        visible: Settings.exam_mode && Backend.examPasswordSet
                        text: qsTr("Locked with a password. Only the person who turned on exam mode can turn it off.")
                    }
                }
            }

            // ---------------------------------------------------------- About
            Page {
                SectionTitle { text: qsTr("About") }
                Card {
                    RowLayout {
                        spacing: Theme.px(12)
                        Image {
                            source: Theme.appIcon(Theme.px(48) * Screen.devicePixelRatio)
                            sourceSize: Qt.size(Theme.px(48), Theme.px(48))
                        }
                        ColumnLayout {
                            Body { text: "SimpleDislexic " + Backend.version; font.bold: true }  // no-tr
                            Hint { text: qsTr("A free, open-source word predictor. No account, no tracking - it works offline.") }
                        }
                    }
                    RowLayout {
                        PillButton {
                            readonly property string searchTitle: qsTr("Check for updates")
                            text: Backend.updateState === "checking" ? qsTr("Checking…") : searchTitle
                            enabled: Backend.updateState !== "checking"
                            onClicked: Backend.checkForUpdates()
                        }
                        PillButton {
                            text: qsTr("Show first-time setup again")
                            readonly property string searchTitle: text
                            onClicked: Settings.first_run_done = false
                        }
                    }
                    SettingRow {
                        label: qsTr("Tell me when an update is available")
                        description: qsTr("Checks GitHub once a day and shows a notification when a new version is out. Nothing about you or your writing is sent.")
                        ToggleSwitch {
                            objectName: "updateNotifySwitch"
                            checkable: false
                            checked: Settings.update_notify
                            onClicked: Settings.update_notify = !Settings.update_notify
                        }
                    }
                    Hint { text: qsTr("The app never updates itself and never needs an update to keep working.") }
                    Hint { text: qsTr("Licence: MIT. Word lists are built from the wordfreq project (CC BY-SA 4.0) and Wikipedia's list of common misspellings (CC BY-SA 4.0). Natural voices use Piper (GPL-3.0); each voice's credit is in NOTICE.md.") }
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
                iconName: "close"; tip: qsTr("Remove")
                implicitWidth: Theme.px(22); implicitHeight: Theme.px(22)
                iconSize: Theme.px(12)
                onClicked: chip.remove()
            }
        }
    }

    ColorDialog {
        id: colorDialog
        property string key: ""
        title: qsTr("Choose a colour")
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
        title: qsTr("Turn on AI mode?")
        message: Backend.aiWarning
        confirmText: qsTr("Turn on")
        onConfirmed: Settings.ai_mode = pending
    }
    component PasswordField: TextField {
        echoMode: TextInput.Password
        Layout.fillWidth: true
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSize
    }
    ConfirmDialog {
        id: examOn
        objectName: "examOnDialog"
        warning: true
        closeOnConfirm: false
        title: qsTr("Turn on exam mode?")
        message: qsTr("All local AI features will be turned off. Choose a password: it is needed to turn exam mode off, and it is deleted when exam mode is turned off.")
        confirmText: qsTr("Turn on exam mode")
        confirmEnabled: newPw.length >= 4 && repeatPw.length > 0
        onOpened: { newPw.clear(); repeatPw.clear(); examOnError.text = ""; newPw.forceActiveFocus() }
        onCancelled: { newPw.clear(); repeatPw.clear() }
        onConfirmed: {
            if (newPw.text !== repeatPw.text) { examOnError.text = qsTr("The passwords do not match."); return }
            const err = Backend.enableExamMode(newPw.text)
            if (err !== "") { examOnError.text = err; return }
            newPw.clear(); repeatPw.clear()
            examOn.accept()
        }
        PasswordField {
            id: newPw
            objectName: "examNewPassword"
            placeholderText: qsTr("Password")
            onTextEdited: examOnError.text = ""
            onAccepted: repeatPw.forceActiveFocus()
        }
        PasswordField {
            id: repeatPw
            objectName: "examRepeatPassword"
            placeholderText: qsTr("Type the password again")
            onTextEdited: examOnError.text = ""
            onAccepted: if (examOn.confirmEnabled) examOn.confirmed()
        }
        Hint { text: qsTr("At least 4 characters.") }
        Hint { id: examOnError; objectName: "examOnError"; text: ""; visible: text !== ""; color: Theme.danger }
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: Theme.px(4)
            implicitHeight: saveNote.implicitHeight + Theme.px(20)
            radius: Theme.radius
            color: Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.10)
            border.color: Theme.accent
            Text {
                id: saveNote
                objectName: "examSaveNote"
                anchors.fill: parent
                anchors.margins: Theme.px(10)
                text: qsTr("<b>Save the password</b> somewhere safe so you don't forget it. You will need it to turn exam mode off.")
                textFormat: Text.StyledText
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.smallSize
                color: Theme.text
            }
        }
    }
    ConfirmDialog {
        id: examOff
        objectName: "examOffDialog"
        warning: true
        closeOnConfirm: false
        title: qsTr("Turn off exam mode?")
        message: Backend.examPasswordSet
                 ? qsTr("Enter the password that was set when exam mode was turned on. AI features will be allowed again.")
                 : qsTr("AI features will be allowed again. Only do this if you are not in an exam.")
        confirmText: qsTr("Turn off exam mode")
        confirmEnabled: !Backend.examPasswordSet || offPw.length > 0
        onOpened: { offPw.clear(); examOffError.text = ""; if (Backend.examPasswordSet) offPw.forceActiveFocus() }
        onCancelled: offPw.clear()
        onConfirmed: {
            const err = Backend.disableExamMode(offPw.text)
            if (err !== "") { examOffError.text = err; offPw.selectAll(); return }
            offPw.clear()
            examOff.accept()
        }
        PasswordField {
            id: offPw
            objectName: "examPassword"
            visible: Backend.examPasswordSet
            placeholderText: qsTr("Password")
            onTextEdited: examOffError.text = ""
            onAccepted: if (examOff.confirmEnabled) examOff.confirmed()
        }
        Hint { id: examOffError; objectName: "examOffError"; text: ""; visible: text !== ""; color: Theme.danger }
    }
    ConfirmDialog {
        id: forgetDialog
        title: qsTr("Forget learned words?")
        message: qsTr("The predictor will forget which words you use most. This cannot be undone.")
        confirmText: qsTr("Forget")
        onConfirmed: Backend.clearLearning()
    }
}
