import QtQuick

// Settings, in the Reactor style. Changes that matter go through the same rules as everywhere else: Start with
// Windows needs an exact typed YES; voice and privacy use the core's own typed commands (/voice, /privacy).
Item {
    id: view
    property var backend: null
    property var view_: ({})
    property bool voiceOn: true
    property string startup: "off"
    property bool reducedMotion: false
    property bool monitoring: true
    property var dexter: ({})
    signal showCore()

    GlassPanel { anchors.fill: parent; radius: 16; cut: 18; baseColor: Qt.rgba(4 / 255, 8 / 255, 22 / 255, 0.72) }
    PanelHeader { x: 24; y: 20; width: parent.width - 48; title: "Settings"; value: "M11 · RUNS FROM SOURCE" }

    component SettingRow: Item {
        id: row
        property string title
        property string detail
        property string status: ""
        property bool good: true
        default property alias actions: act.data
        width: parent ? parent.width : 900
        height: Math.max(64, txt.implicitHeight + 28)
        GlassPanel { anchors.fill: parent; radius: 14; edge: 0.6; pointerLight: true }
        Column {
            id: txt
            x: 20
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - act.width - 60
            spacing: 4
            Row {
                spacing: 10
                PlainText { text: row.title.toUpperCase(); font.family: Theme.fHud; font.pointSize: 9.375; font.letterSpacing: 1.9; color: Theme.ink }
                Rectangle {
                    visible: row.status !== ""
                    width: st.implicitWidth + 14; height: st.implicitHeight + 4; radius: height / 2
                    color: "transparent"; border.width: 1
                    border.color: row.good ? Qt.rgba(92 / 255, 242 / 255, 181 / 255, 0.45) : Theme.line2
                    anchors.verticalCenter: parent.verticalCenter
                    PlainText { id: st; anchors.centerIn: parent; text: row.status.toUpperCase(); font.pointSize: 7.125; font.weight: Font.Bold; font.letterSpacing: 1.3; color: row.good ? Theme.ok : Theme.mute }
                }
            }
            PlainText { width: parent.width; text: row.detail; font.pointSize: 9.375; color: Theme.ink2; wrapMode: Text.Wrap }
        }
        Row {
            id: act
            anchors.right: parent.right
            anchors.rightMargin: 16
            anchors.verticalCenter: parent.verticalCenter
            spacing: 10
        }
    }

    Flickable {
        x: 24; y: 64
        width: parent.width - 48
        height: parent.height - 88
        contentHeight: rows.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: rows
            width: parent.width
            spacing: 12
            SettingRow {
                title: "Start with Windows"
                status: view.startup === "on" ? "On" : view.startup === "other" ? "Needs repair" : view.startup === "unavailable" ? "Unavailable" : "Off"
                good: view.startup === "on"
                detail: "SAMMI starts hidden in the tray when you sign in and starts listening for “Hey SAMMI” after about 20 seconds. One entry for your Windows account only (HKCU Run); switching it off removes exactly that entry. Needs a typed YES."
                Pill {
                    visible: view.startup !== "unavailable"
                    variant: view.startup === "on" ? "danger" : "send"
                    text: view.startup === "on" ? "Switch off…" : view.startup === "other" ? "Repair…" : "Switch on…"
                    h: 40; padX: 18
                    onClicked: view.backend.requestStartup(view.startup !== "on")
                }
            }
            SettingRow {
                title: "Listening"
                status: view.view_.label || ""
                good: view.view_.mute_mode === "mute"
                detail: "Wake listening (“Hey SAMMI”) runs on this laptop only. Mute closes the microphone; Listen is the same as typing /wake on. Listening also pauses while the screen is locked and comes back when you unlock, if the lock paused it."
                Pill {
                    variant: view.view_.mute_mode === "listen" ? "listen" : "mute"
                    text: view.view_.mute_mode === "listen" ? "Listen" : "Mute"
                    icon: view.view_.mute_mode === "listen" ? "mic" : "micoff"
                    enabledState: view.view_.mute_mode !== "none" && view.view_.mute_mode !== undefined
                    h: 40; padX: 18
                    onClicked: view.view_.mute_mode === "listen" ? view.backend.listen() : view.backend.mute()
                }
            }
            SettingRow {
                title: "Voice replies"
                status: view.voiceOn ? "On" : "Off"
                good: view.voiceOn
                detail: "SAMMI speaks its replies with Microsoft Edge TTS (the reply text is sent for speech). Lists, previews and questions are never spoken. Same as typing /voice."
                Pill { variant: "chip"; text: view.voiceOn ? "Turn off" : "Turn on"; h: 40; padX: 18; enabledState: view.view_.can_type === true; onClicked: view.backend.submit("/voice") }
            }
            // Dexter plan Phase H (2026-11-27). Each button sends the same typed command Umer could type himself.
            SettingRow {
                title: "Your style"
                status: view.dexter.style || "mixed"
                detail: "How SAMMI greets you. Mixed: “sir” in greetings and the morning brief, friendly in chat. Sir: always formal. Bro: friend style. Same as typing /style."
                Pill { variant: view.dexter.style === "mixed" ? "send" : "chip"; text: "Mixed"; h: 40; padX: 14; enabledState: view.view_.can_type === true; onClicked: view.backend.setStyle("mixed") }
                Pill { variant: view.dexter.style === "sir" ? "send" : "chip"; text: "Sir"; h: 40; padX: 14; enabledState: view.view_.can_type === true; onClicked: view.backend.setStyle("sir") }
                Pill { variant: view.dexter.style === "bro" ? "send" : "chip"; text: "Bro"; h: 40; padX: 14; enabledState: view.view_.can_type === true; onClicked: view.backend.setStyle("bro") }
            }
            SettingRow {
                title: "Morning brief"
                status: view.dexter.brief ? "On" : "Off"
                good: view.dexter.brief === true
                detail: "Once a day in the morning, a few seconds after SAMMI starts: the time, the weather for your city, one top headline and today's reminders. Built on this laptop; only the city goes to Open-Meteo and nothing personal goes to the news feed. Same as /brief on or off."
                Pill { variant: "chip"; text: view.dexter.brief ? "Turn off" : "Turn on"; h: 40; padX: 18; enabledState: view.view_.can_type === true; onClicked: view.backend.submit(view.dexter.brief ? "/brief off" : "/brief on") }
                Pill { variant: "chip"; text: "Brief now"; h: 40; padX: 18; enabledState: view.view_.can_type === true; onClicked: { view.backend.submit("/brief"); view.showCore() } }
            }
            SettingRow {
                title: "Tips"
                status: view.dexter.tips ? "On" : "Off"
                good: view.dexter.tips === true
                detail: "Now and then, one short tip about something SAMMI can do, at most one every 10 minutes. Same as /tips on or off."
                Pill { variant: "chip"; text: view.dexter.tips ? "Turn off" : "Turn on"; h: 40; padX: 18; enabledState: view.view_.can_type === true; onClicked: view.backend.submit(view.dexter.tips ? "/tips off" : "/tips on") }
            }
            SettingRow {
                title: "Weather city"
                status: view.dexter.city || "Not set"
                good: (view.dexter.city || "") !== ""
                detail: "For “what's the weather” and the morning brief. Type /city and your city once, for example /city Lahore. Only the city name and its map position go to Open-Meteo (free, no account)."
                Pill { variant: "chip"; text: "Show /city"; h: 40; padX: 18; enabledState: view.view_.can_type === true; onClicked: { view.backend.submit("/city"); view.showCore() } }
            }
            SettingRow {
                title: "Privacy"
                detail: "What may go to Gemini with a question (profile, notes, history) is decided by /privacy, and changed only by typing. The answer appears in the conversation."
                Pill { variant: "chip"; icon: "shield"; text: "Show /privacy"; h: 40; padX: 18; enabledState: view.view_.can_type === true; onClicked: { view.backend.submit("/privacy"); view.showCore() } }
            }
            SettingRow {
                title: "This PC monitoring"
                status: view.monitoring ? "On" : "Off"
                good: view.monitoring
                detail: "CPU, memory, disk C:, SAMMI's own use, internet and battery, read with built-in Windows functions every 2 seconds only while this window is visible. Shown on screen only: never logged, stored or sent."
                Pill { variant: "chip"; text: view.monitoring ? "Turn off" : "Turn on"; h: 40; padX: 18; onClicked: view.backend.setMonitoring(!view.monitoring) }
            }
            SettingRow {
                title: "Reduced motion"
                status: view.reducedMotion ? "On" : "Off"
                good: true
                detail: "Slows the orb to a near-still glow and stops the rings, the grid and the scanning lights."
                Pill { variant: "chip"; text: view.reducedMotion ? "Turn off" : "Turn on"; h: 40; padX: 18; onClicked: view.backend.setReducedMotion(!view.reducedMotion) }
            }
            SettingRow {
                title: "Closing the window"
                detail: "The close button hides SAMMI to the tray; it keeps running. Quit from the tray menu, or here. A second start of SAMMI brings this window to the front."
                Pill { variant: "danger"; icon: "power"; text: "Quit SAMMI"; h: 40; padX: 18; onClicked: view.backend.quitApp() }
            }
            SettingRow {
                title: "About"
                detail: "SAMMI desktop (Milestone 11). The voice recorder /mic and the sensitive voice confirmation work only in the terminal program (python main.py). The diagnostics log sammi_runtime.log holds lifecycle codes only — never audio, commands or replies."
            }
        }
    }
}
