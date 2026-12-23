import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import SimpleDislexic
import "components"

// The list of predicted (or similar) words.
ColumnLayout {
    id: root
    signal wordChosen(string word)
    property alias menuButton: moreButton
    spacing: Theme.px(2)

    RowLayout {
        Layout.fillWidth: true
        Text {
            text: Backend.similarMode ? qsTr("Similar words") : (Backend.fragment !== "" ? qsTr("Suggestions") : qsTr("Next word"))
            font.family: Theme.fontFamily
            font.pixelSize: Theme.smallSize
            font.bold: true
            color: Theme.subtext
            Layout.fillWidth: true
            Layout.leftMargin: Theme.px(4)
        }
        IconButton {
            id: moreButton
            iconName: "more"
            tip: qsTr("More actions")
            implicitWidth: Theme.px(28)
            implicitHeight: Theme.px(28)
        }
    }

    Text {
        visible: list.count === 0
        text: Backend.languageBusy ? Backend.languageMessage
              : (Backend.similarMode ? qsTr("No similar words found.")
                                     : qsTr("Start typing - word ideas will appear here."))
        font.family: Theme.fontFamily
        font.pixelSize: Theme.smallSize
        color: Theme.subtext
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
        Layout.margins: Theme.px(6)
    }

    ListView {
        id: list
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: count ? Theme.px(40) : 0
        clip: true
        model: Backend.suggestions
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.ms(140) } }

        delegate: ItemDelegate {
            id: row
            required property var modelData
            required property int index
            width: ListView.view.width
            height: Theme.px(40)
            focusPolicy: Qt.NoFocus
            padding: 0
            Accessible.name: modelData.word
            onClicked: root.wordChosen(modelData.word)

            background: Rectangle {
                radius: Theme.radius
                color: row.pressed ? Theme.hover : (row.hovered ? Qt.rgba(Theme.hover.r, Theme.hover.g, Theme.hover.b, Theme.hover.a * 0.6) : "transparent")
                Behavior on color { ColorAnimation { duration: Theme.ms(100) } }
            }
            contentItem: RowLayout {
                spacing: Theme.px(6)
                Rectangle {
                    Layout.leftMargin: Theme.px(4)
                    width: Theme.px(22); height: Theme.px(22); radius: Theme.px(5)
                    color: row.index === 0 ? Theme.accent : Theme.surfaceAlt
                    visible: row.index < 9
                    Text {
                        anchors.centerIn: parent
                        text: row.index + 1
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.smallSize
                        color: row.index === 0 ? Theme.onAccent : Theme.subtext
                    }
                }
                Text {
                    text: row.modelData.word
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSize + Theme.px(1)
                    font.letterSpacing: Theme.letterSpacing
                    font.bold: row.index === 0
                    color: row.modelData.kind === "fix" ? Theme.highlight : Theme.text
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
                IconButton {
                    iconName: row.modelData.favorite ? "star-filled" : "star"
                    tint: row.modelData.favorite ? Theme.highlight : Theme.subtext
                    tip: row.modelData.favorite ? qsTr("Remove from favourites") : qsTr("Add to favourites")
                    implicitWidth: Theme.px(28); implicitHeight: Theme.px(28)
                    visible: row.hovered || row.modelData.favorite
                    onClicked: Backend.setFavorite(row.modelData.word, !row.modelData.favorite)
                }
                IconButton {
                    iconName: "volume"
                    tip: qsTr("Read this word aloud")
                    implicitWidth: Theme.px(28); implicitHeight: Theme.px(28)
                    visible: Speech.available
                    onClicked: Backend.speak(row.modelData.word)
                }
            }
        }
    }
}
