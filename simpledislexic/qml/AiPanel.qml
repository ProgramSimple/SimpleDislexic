import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import SimpleDislexic
import "components"

// Side panel with the result of an AI action.
Rectangle {
    id: root
    signal useText(string text)
    property bool canUse: false
    color: Theme.surfaceAlt
    radius: Theme.radius
    border.color: Theme.border

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.px(10)
        spacing: Theme.px(8)

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: Backend.aiTitle
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSize
                font.bold: true
                color: Theme.text
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            IconButton { iconName: "close"; tip: qsTr("Close"); onClicked: Backend.closeAiPanel() }
        }

        BusyIndicator {
            running: Backend.aiBusy && Backend.aiProgress < 0
            visible: running
            Layout.alignment: Qt.AlignHCenter
        }
        ProgressBar {
            visible: Backend.aiProgress >= 0
            value: Backend.aiProgress
            Layout.fillWidth: true
        }
        Text {
            visible: Backend.aiBusy
            text: Backend.aiProgress >= 0 ? qsTr("Downloading the AI model… %1%").arg(Math.round(Backend.aiProgress * 100))
                                          : qsTr("Thinking… (this can take a few seconds)")
            font.family: Theme.fontFamily
            font.pixelSize: Theme.smallSize
            color: Theme.subtext
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: Backend.aiText !== "" || Backend.aiError !== ""
            TextArea {
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                text: Backend.aiError !== "" ? Backend.aiError : Backend.aiText
                color: Backend.aiError !== "" ? Theme.danger : Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSize
                font.letterSpacing: Theme.letterSpacing
                font.wordSpacing: Theme.wordSpacing
                background: null
            }
        }
        Item { Layout.fillHeight: true; visible: Backend.aiBusy }

        PillButton {
            visible: Backend.aiNeedsModel && Backend.aiInstalled
            text: qsTr("Download AI model")
            primary: true
            Layout.fillWidth: true
            onClicked: Backend.downloadAiModel()
        }
        Text {
            visible: !Backend.aiInstalled && Backend.aiError !== ""
            text: qsTr("<a href='https://ollama.com/download'>Get Ollama (free)</a>")
            textFormat: Text.StyledText
            linkColor: Theme.accent
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSize
            onLinkActivated: (link) => Backend.openUrl(link)
        }

        Flow {
            Layout.fillWidth: true
            spacing: Theme.px(6)
            visible: Backend.aiText !== "" && !Backend.aiBusy && Backend.aiError === ""
            PillButton {
                text: qsTr("Use this")
                primary: true
                visible: root.canUse
                onClicked: root.useText(Backend.aiText)
            }
            PillButton { text: qsTr("Copy"); onClicked: Backend.copyText(Backend.aiText) }
            PillButton { text: qsTr("Read aloud"); visible: Speech.available; onClicked: Backend.speak(Backend.aiText) }
        }
    }
}
