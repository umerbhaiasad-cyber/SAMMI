import QtQuick
import QtQuick.Shapes

// The mockup's line icons (24 x 24 viewBox, stroke 1.7, round caps and joins), drawn as vector paths.
Item {
    id: icon
    property string name: "mic"
    property color color: Theme.ink2
    property real size: 18
    width: size
    height: size

    readonly property var paths: ({
        "chev": "M6 15l6-6 6 6",
        "mic": "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z M5 11a7 7 0 0 0 14 0 M12 18v3",
        "micoff": "M15 10V6a3 3 0 0 0-5.7-1.3 M9 9v3a3 3 0 0 0 5 2.2 M5 11a7 7 0 0 0 11.5 5.3 M19 11a7 7 0 0 1-0.6 2.8 M12 18v3 M4 4l16 16",
        "send": "M4 12l16-8-6 16-2.5-6.5z",
        "sliders": "M4 7h10 M18 7h2 M4 17h4 M12 17h8 M18 7a2 2 0 1 1-4 0a2 2 0 1 1 4 0 M12 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0",
        "history": "M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5 M3.5 3.5v5h5 M12 7.5V12l3 2",
        "min": "M6 12h12",
        "shot": "M6 6.5h12a3 3 0 0 1 3 3v7.5a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3V9.5a3 3 0 0 1 3-3z M15.4 13.2a3.4 3.4 0 1 1-6.8 0a3.4 3.4 0 1 1 6.8 0 M8.5 6.5L10 4h4l1.5 2.5",
        "vol": "M4 10v4h4l5 4V6l-5 4z M16.5 9a4 4 0 0 1 0 6 M19 6.5a7.5 7.5 0 0 1 0 11",
        "draft": "M6 5.5h12a2.5 2.5 0 0 1 2.5 2.5v8a2.5 2.5 0 0 1-2.5 2.5H6a2.5 2.5 0 0 1-2.5-2.5V8A2.5 2.5 0 0 1 6 5.5z M4 7l8 6 8-6",
        "trash": "M4 7h16 M9.5 7V4.5h5V7 M6.5 7l1 13h9l1-13",
        "shield": "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z M9 12l2 2 4-4",
        "chat": "M4 5.5h16v11H9.5L5 20v-3.5H4z",
        "list": "M8 6h12 M8 12h12 M8 18h12 M4 6h0.01 M4 12h0.01 M4 18h0.01",
        "close": "M6 6l12 12 M18 6L6 18",
        "power": "M12 3v8 M6.3 6.3a8 8 0 1 0 11.4 0",
        "check": "M5 12.5l4.5 4.5L19 7.5",
        "lock": "M7 11V8a5 5 0 0 1 10 0v3 M6 11h12v9H6z"
    })

    Shape {
        width: 24
        height: 24
        scale: icon.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        antialiasing: true
        ShapePath {
            strokeColor: icon.color
            strokeWidth: 1.7
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: icon.paths[icon.name] || "" }
        }
    }
}
