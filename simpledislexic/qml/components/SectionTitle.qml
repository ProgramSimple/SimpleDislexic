import QtQuick
import QtQuick.Layouts
import ".."

Text {
    objectName: "pageTitle"
    font.family: Theme.fontFamily
    font.pixelSize: Theme.titleSize
    font.bold: true
    color: Theme.text
    Layout.fillWidth: true
    Layout.topMargin: Theme.px(6)
    wrapMode: Text.WordWrap
}
