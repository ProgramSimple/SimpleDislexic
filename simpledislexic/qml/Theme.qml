pragma Singleton
import QtQuick
import SimpleDislexic

// Colours, sizes and animation timing for the whole app.
QtObject {
    id: theme

    readonly property bool custom: Settings.theme === "custom"
    readonly property var cc: Settings.custom_colors
    readonly property bool systemDark: Application.styleHints.colorScheme === Qt.ColorScheme.Dark
    readonly property bool dark: Settings.theme === "dark"
                                 || (Settings.theme === "system" && systemDark)
                                 || (custom && luminance(cc.background) < 0.5)

    function luminance(c) {
        const col = Qt.color(c)
        return 0.2126 * col.r + 0.7152 * col.g + 0.0722 * col.b
    }
    function mix(a, b, t) {
        const x = Qt.color(a), y = Qt.color(b)
        return Qt.rgba(x.r + (y.r - x.r) * t, x.g + (y.g - x.g) * t, x.b + (y.b - x.b) * t, 1)
    }

    // ---- palette ----
    readonly property color accent: custom ? cc.accent
                                    : (Backend.systemAccent && Backend.systemAccent !== "#000000"
                                       ? Backend.systemAccent : "#3b82f6")
    readonly property color background: custom ? cc.background : (dark ? "#1c1f24" : "#f3f4f6")
    readonly property color surface: custom ? cc.surface : (dark ? "#262a31" : "#ffffff")
    readonly property color surfaceAlt: mix(surface, text, dark ? 0.07 : 0.05)
    readonly property color text: custom ? cc.text : (dark ? "#eef1f5" : "#1b1f24")
    readonly property color subtext: mix(text, surface, 0.38)
    readonly property color border: mix(surface, text, dark ? 0.16 : 0.14)
    readonly property color highlight: custom ? cc.highlight : (dark ? "#ffd866" : "#b7791f")
    readonly property color hover: Qt.rgba(accent.r, accent.g, accent.b, dark ? 0.22 : 0.12)
    readonly property color onAccent: luminance(accent) > 0.6 ? "#111111" : "#ffffff"
    readonly property color danger: dark ? "#ff6b6b" : "#c62828"
    readonly property color exam: dark ? "#ff8a65" : "#d84315"

    // ---- size / type ----
    readonly property real scale: Settings.ui_scale
    function px(v) { return Math.round(v * scale) }
    readonly property string fontFamily: Settings.font_family !== "" ? Settings.font_family
                                                                     : Qt.application.font.family
    readonly property int fontSize: Math.round(Settings.font_size * scale)
    readonly property int smallSize: Math.max(9, Math.round(fontSize * 0.82))
    readonly property int titleSize: Math.round(fontSize * 1.25)
    readonly property real letterSpacing: Settings.dyslexia_spacing ? fontSize * 0.08 : 0
    readonly property real wordSpacing: Settings.dyslexia_spacing ? fontSize * 0.25 : 0
    readonly property int radius: px(Backend.platformName === "windows" ? 8 : 6)
    readonly property int spacing: px(8)

    // ---- motion ----
    readonly property bool animate: Settings.animations
    function ms(base) { return animate ? Math.round(base * Settings.animation_speed) : 0 }

    // The app's own icon: the smallest drawn size (icons.APP_ICON_SIZES) that
    // covers `pixels` device pixels, so small icons use the hand-drawn small PNGs.
    function appIcon(pixels) {
        const size = [16, 24, 32, 48, 64, 128, 256].find(s => s >= pixels) || 256
        return Qt.resolvedUrl("../data/icons/app-" + size + ".png")
    }
    // Monochrome icon drawn in `colour` (rendered by Python, see icons.py).
    function tinted(name, colour) { return "image://icons/" + name + "/" + String(colour).substring(1) }
}
