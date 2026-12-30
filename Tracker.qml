import QtQuick
import "Alerts.js" as Alerts
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import QtQuick.Shapes
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.gabrielforster.t3-code"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool popupOpen: false
  property bool showDevices: false
  property bool expandedAlerts: false
  property var history: new Map()
  readonly property bool attention: setting("attention", true)
  readonly property bool completions: setting("completions", false)
  readonly property bool notify: setting("notify", false)
  readonly property bool tracking: !!tools?.notify && (attention || completions)
  readonly property string notifier: decodeURIComponent(Qt.resolvedUrl("notify.py").toString().slice(7))
  onAggregateChanged: { history = new Map(); wasWorking = false }
  onTrackingChanged: history = new Map()
  property bool wasWorking: false
  property var tools: null
  readonly property bool canRead: !!tools?.python && !!tools?.data
  readonly property bool canStream: !!tools?.data && tools.live === "ok"
  readonly property string setupHint: !tools ? strings.t("loading") :
    !tools.python ? strings.t("python") : !tools.data ? strings.t("start") : ""
  property bool localOnly: false
  readonly property bool paired: !!tools?.paired && canRead
  readonly property bool aggregate: paired && !localOnly
  readonly property string machineHelper: decodeURIComponent(Qt.resolvedUrl("machines.py").toString().slice(7))
  readonly property bool incomplete: aggregate && !!threads?.unavailable?.length
  property var threads: undefined
  property string hostIcon: "desktop"
  property var savedDevices: undefined
  property var liveDevices: undefined
  readonly property bool watching: popupOpen && showDevices
  readonly property var devices: liveDevices || savedDevices
  property double now: Date.now()
  readonly property bool showRows: popupOpen && !showDevices
  readonly property var dataSet: showDevices ? devices : showRows ? threads?.groups : null
  // Share six visible row slots fairly. Short sections give spare slots
  // to longer ones, keeping all headings on screen at normal sizes.
  readonly property var slotsByGroup: {
    const sizes = {}
    const keys = Object.keys(dataSet || {})
    for (const key of keys) sizes[key] = 0
    let free = 6
    for (let pass = 0; pass < 6 && free; pass++) {
      for (const key of keys) {
        if (free && sizes[key] < dataSet[key].length) {
          sizes[key]++
          free--
        }
      }
    }
    return sizes
  }
  readonly property int inputCount: threads?.totals.input ?? 0
  readonly property int pending: threads ? threads.totals.pending : 0
  readonly property int working: threads ? threads.totals.working : 0
  readonly property int failed: threads ? threads.totals.failed : 0
  readonly property string priority: threads === null || failed ? "failed" : inputCount ? "input" : pending ? "pending" :
    working ? "working" : threads?.totals.done ? "done" : ""
  readonly property color ink: Commons.Color.popups.text
  readonly property color accent: Commons.Color.accent
  readonly property string helper: decodeURIComponent(Qt.resolvedUrl("tracker.py").toString().slice(7))
  readonly property string summary: setupHint || (!threads ? strings.t(threads === null ? "error" : "loading")
    : inputCount ? strings.t("inputSummary").arg(num(inputCount)).arg(num(pending)).arg(num(working)).arg(num(threads.totals.done))
    : strings.t("summary").arg(num(pending)).arg(num(working)).arg(num(threads.totals.done)))
  readonly property string deviceSummary: tools && !canStream ? (setupHint || strings.t(tools.live)) :
    !devices ? strings.t(devices === null ? "deviceError" : "loading")
    : liveDevices ? strings.t("live").arg(num(liveDevices.connected.length))
    : strings.t(liveDevices === null ? "unavailable" : "connecting")

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // Keep status colors distinct even when the theme has a monochrome accent.
  function tint(status, background) {
    const light = background.r * 0.299 + background.g * 0.587 + background.b * 0.114 > 0.55
    switch (status) {
      case "input": return light ? "#5145bb" : "#b3adff"
      case "pending": return light ? "#975700" : "#ffbe61"
      case "failed": return light ? "#bb2843" : "#ff808c"
      case "working": return light ? "#1164b4" : "#80bfff"
      case "connected":
      case "done": return light ? "#08764c" : "#63d7a2"
      default: return ink
    }
  }
  function num(n) { return Commons.I18n.formatNumber(n) }
  function close() { popupOpen = false }
  function age(ms) {
    let m = Math.floor((now - ms) / 60000)
    if (m < 1) return strings.t("now")
    if (m < 60) return strings.t("minutes").arg(num(m))
    if (m < 1440) return strings.t("hours").arg(num(Math.floor(m / 60)))
    return strings.t("days").arg(num(Math.floor(m / 1440)))
  }
  function decode(text) {
    try { return JSON.parse(text) } catch (_) { return null }
  }
  function sendAlert(summary, body, link) {
    Quickshell.execDetached(["python3", "-B", notifier, summary, body,
      root.tools?.links ? link : "", strings.t("openThread")])
  }
  function checkAlerts(next) {
    if (!next || !root.tools?.notify || root.bar?.sessionLocked) return
    const widgets = root.bar?.moduleWidgets?.(root.moduleName)
    if (widgets?.length && widgets[0] !== root) return
    let alerts = []
    if (tracking && next.groups && (!aggregate || next.hosts)) {
      const hosts = next.hosts || [{id: "local", rows: [].concat(...Object.values(next.groups))}]
      alerts = Alerts.changes(history, hosts, completions)
        .filter(row => attention || row.reason === "done")
    }
    if (alerts.length > 3) {
      sendAlert(strings.t("updates").arg(num(alerts.length)), strings.t("review"), "")
    } else {
      for (const row of alerts) {
        const context = [row.machine, row.detail].filter(Boolean).join(" · ")
        sendAlert(strings.t(row.reason), [row.title, context].filter(Boolean).join("\n"), row.link)
      }
    }
    if (!next.unavailable?.length) {
      if (!alerts.length && wasWorking && !next.totals.working && notify)
        sendAlert(strings.t("finished"), "", "")
      wasWorking = next.totals.working > 0
    }
  }
  function refresh() {
    now = Date.now()
    if (!canRead) return
    if (threadReader.running) threadReader.again = true
    else {
      threadReader.combined = aggregate
      threadReader.details = showRows || tracking
      threadReader.alerts = tracking && aggregate
      threadReader.running = true
    }
    if (watching && !liveDevices) deviceReader.running = true
  }
  onWatchingChanged: {
    liveDevices = undefined
    if (watching && canRead) deviceReader.running = true
    if (presence.running) presence.write(watching && canStream ? "open\n" : "close\n")
    else if (watching && canStream) presence.running = true
  }
  onPopupOpenChanged: if (popupOpen) { list.contentY = 0; probe.running = true }
  Process {
    id: probe
    command: ["bash", decodeURIComponent(Qt.resolvedUrl("check.sh").toString().slice(7))]
    running: true
    stdout: StdioCollector {
      onStreamFinished: {
        root.tools = root.decode(text)
        if (root.paired && !peerServer.running) peerServer.running = true
        if (!root.paired) peerServer.running = false
        if (!root.canRead) {
          root.threads = null
          root.savedDevices = null
        }
        if (!root.canStream) {
          presence.running = false
          root.liveDevices = null
        } else if (root.watching && !presence.running) {
          presence.running = true
        }
        root.refresh()
      }
    }
  }
  onShowDevicesChanged: { list.contentY = 0; if (popupOpen) refresh() }

  Timer {
    running: root.canRead
    repeat: true
    interval: root.popupOpen || root.working ? 5000 : 15000
    onTriggered: root.refresh()
  }
  Process {
    id: peerServer
    command: ["python3", "-B", root.machineHelper, "serve"]
    onExited: if (root.paired) serverRetry.restart()
  }
  Timer {
    id: serverRetry
    interval: 30000
    onTriggered: if (root.paired && !peerServer.running) peerServer.running = true
  }
  Process {
    id: threadReader
    property bool combined: false
    property bool details: false
    property bool alerts: false
    property bool again: false
    command: ["python3", "-B", combined ? root.machineHelper : root.helper, alerts ? "alerts" : details ? "details" : "summary"]
    onExited: {
      if (again) {
        again = false
        Qt.callLater(root.refresh)
      }
    }
    stdout: StdioCollector {
      onStreamFinished: {
        let next = root.decode(text)
        if (threadReader.combined !== root.aggregate) return
        root.checkAlerts(next)
        if (next) delete next.hosts
        if (JSON.stringify(root.threads) !== JSON.stringify(next)) root.threads = next
      }
    }
  }
  Process {
    id: deviceReader
    command: ["python3", root.helper, "devices"]
    stdout: StdioCollector {
      onStreamFinished: {
        const snapshot = root.decode(text)
        if (snapshot?.hostIcon) root.hostIcon = snapshot.hostIcon
        const next = snapshot?.groups ?? null
        if (JSON.stringify(root.savedDevices) !== JSON.stringify(next)) root.savedDevices = next
      }
    }
  }

  Process {
    id: presence
    command: ["node", decodeURIComponent(Qt.resolvedUrl("presence.mjs").toString().slice(7))]
    stdinEnabled: true
    onRunningChanged: if (running) write(root.watching ? "open\n" : "close\n")
    stdout: SplitParser {
      onRead: data => {
        if (!root.watching) return
        root.liveDevices = root.decode(data)
        if (root.canRead && !root.liveDevices) deviceReader.running = true
      }
    }
    onExited: {
      if (root.watching && root.canStream) {
        root.liveDevices = null
        if (root.canRead) deviceReader.running = true
        restartPresence.restart()
      }
    }
  }
  Timer {
    id: restartPresence
    interval: 5000
    onTriggered: if (root.watching && root.canStream && !presence.running) presence.running = true
  }

  function deviceGlyph(kind) {
    switch (kind === "host" ? root.hostIcon : kind) {
      case "mobile": return "󰄜"
      case "tablet": return "󰓶"
      case "desktop": return "󰍹"
      case "laptop": return "󰌢"
      case "server": return "󰒋"
      case "cloud": return "󰅣"
      case "linux": return "󰌽"
      case "mac-mini": return "󰦟"
      case "mac-studio": return "󰣳"
      default: return "󰖟"
    }
  }

  component RunningRing: Shape {
    id: ring
    required property color tint
    height: width
    ShapePath {
      fillColor: "transparent"
      strokeColor: ring.tint
      strokeWidth: Math.max(1.5, ring.width / 8)
      capStyle: ShapePath.RoundCap
      PathAngleArc {
        centerX: ring.width / 2
        centerY: ring.width / 2
        radiusX: ring.width * 0.42
        radiusY: radiusX
        startAngle: 0
        sweepAngle: 285
      }
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "T3"
    labelVisible: false
    fixedWidth: root.vertical ? barSize : strip.implicitWidth + 2 * scaledHorizontalMargin
    fixedHeight: barSize
    Row {
      id: strip
      anchors.centerIn: parent
      spacing: Style.space(6)
      scale: button.pressScale
      Rectangle {
        width: Style.space(20)
        height: width
        radius: Style.space(5)
        color: "#101115"
        border.color: "#42444c"
        Label {
          anchors.centerIn: parent
          text: "T3"
          font.bold: true
          color: "#fafafa"
        }
        Rectangle {
          visible: !!root.priority
          anchors.right: parent.right
          anchors.top: parent.top
          anchors.margins: -Style.space(2)
          width: Style.space(9)
          height: width
          radius: width / 2
          color: root.tint(root.priority, parent.color)
          border.color: parent.color
        }
      }
      Repeater {
        model: root.vertical ? [] : [
          { status: "input", icon: "󱜻", count: root.inputCount },
          { status: "pending", icon: "󰗖", count: root.pending - root.failed },
          { status: "failed", icon: "󰅚", count: root.failed },
          { status: "working", icon: "", count: root.working }
        ]
        Row {
          id: badge
          required property var modelData
          readonly property color tint: root.tint(modelData.status, Commons.Color.bar.background)
          anchors.verticalCenter: parent.verticalCenter
          visible: modelData.count > 0
          spacing: Style.space(3)
          RunningRing {
            anchors.verticalCenter: parent.verticalCenter
            visible: badge.modelData.status === "working"
            width: Style.space(11)
            tint: badge.tint
          }
          Label {
            visible: !!badge.modelData.icon
            width: Style.space(12)
            horizontalAlignment: Text.AlignHCenter
            color: badge.tint
            text: badge.modelData.icon
          }
          Label {
            color: badge.tint
            text: root.num(badge.modelData.count)
            font.bold: true
          }
        }
      }
      Label {
        anchors.verticalCenter: parent.verticalCenter
        visible: root.threads === null && !root.vertical
        color: root.tint("failed", Commons.Color.bar.background)
        text: "?"
      }
    }
    tooltipText: "T3 Code · " + root.summary + (root.incomplete ? " · " + strings.t("partial") : "")
    onPressed: function(mouseButton) {
      let devices = mouseButton === Qt.RightButton
      if (root.popupOpen && devices === root.showDevices) root.close()
      else { root.showDevices = devices; root.popupOpen = true }
    }
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: root.ink
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
    maximumLineCount: 1
  }
  component Action: Rectangle {
    signal clicked()
    property bool selected: false
    radius: Style.space(6)
    color: Util.alpha(selected ? root.accent : root.ink, hover.containsMouse ? 0.15 : selected ? 0.11 : 0)
    MouseArea {
      id: hover
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: parent.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
      onClicked: parent.clicked()
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: fittedContentWidth(Style.space(410))
    contentHeight: fittedContentHeight(header.height + Math.min(rows.height, Style.space(454)) + footer.height)

    Column {
      id: header
      width: parent.width
      spacing: Style.space(12)
      RowLayout {
        width: parent.width
        spacing: Style.space(12)
        Rectangle {
          implicitWidth: Style.space(42)
          implicitHeight: implicitWidth
          color: root.ink
          radius: Style.space(10)
          Label {
            anchors.centerIn: parent
            text: "T3"
            font.bold: true
            font.pixelSize: Style.font.heading
            color: Commons.Color.popups.background
          }
        }
        Column {
          Layout.fillWidth: true
          spacing: Style.space(3)
          Label { text: "T3 Code"; font.bold: true; font.pixelSize: Style.font.heading }
          Label {
            width: parent.width
            opacity: 0.74
            maximumLineCount: 2
            wrapMode: Text.WordWrap
            text: root.showDevices ? root.deviceSummary : root.summary
          }
        }
      }
      Row {
        width: parent.width
        Repeater {
          model: ["threads", "devices"]
          Action {
            required property int index
            required property string modelData
            width: parent.width / 2
            height: Style.space(32)
            selected: root.showDevices === (index === 1)
            onClicked: root.showDevices = index === 1
            Label {
              anchors.centerIn: parent
              text: strings.t(parent.modelData)
              font.bold: parent.selected
              color: parent.selected ? root.accent : root.ink
            }
          }
        }
      }
      Row {
        visible: root.paired && !root.showDevices
        width: parent.width
        Repeater {
          model: ["allMachines", "thisMachine"]
          Action {
            required property int index
            required property string modelData
            width: parent.width / 2
            height: Style.space(28)
            selected: root.localOnly === (index === 1)
            onClicked: {
              if (selected) return
              root.wasWorking = false
              root.localOnly = index === 1
              root.threads = undefined
              root.refresh()
            }
            Label {
              anchors.centerIn: parent
              text: strings.t(parent.modelData)
              color: parent.selected ? root.accent : root.ink
              font.bold: parent.selected
            }
          }
        }
      }
      Label {
        width: parent.width
        visible: root.incomplete && !root.showDevices
        text: strings.t("partial") + " · " + (root.threads?.unavailable ?? []).join(", ")
        color: root.tint("pending", Commons.Color.popups.background)
      }
    }

    Flickable {
      id: list
      anchors.top: header.bottom
      anchors.bottom: footer.top
      width: parent.width
      contentHeight: rows.height
      interactive: contentHeight > height
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      Column {
        id: rows
        width: list.width
        Label {
          visible: !root.dataSet || Object.values(root.dataSet).every(group => !group.length)
          width: parent.width
          height: Style.space(70)
          verticalAlignment: Text.AlignVCenter
          horizontalAlignment: Text.AlignHCenter
          opacity: 0.7
          text: root.dataSet ? strings.t(root.showDevices ? "noDevices" : "empty")
                             : root.showDevices ? root.deviceSummary : root.summary
        }
        Repeater {
          model: !root.showDevices ? ["input", "pending", "working", "done"] :
            root.liveDevices ? ["connected", "offline", "trusted"] : ["sessions", "trusted"]
          Column {
            id: section
            required property string modelData
            readonly property var entries: root.dataSet?.[modelData] ?? []
            readonly property int total: root.showDevices ? entries.length : (root.threads?.totals[modelData] ?? 0)
            readonly property color tint: root.tint(modelData === "pending" && root.failed === root.pending
                                                    ? "failed" : modelData, Commons.Color.popups.background)
            visible: entries.length > 0
            width: parent.width
            Label {
              leftPadding: Style.space(6)
              height: Style.space(34)
              verticalAlignment: Text.AlignVCenter
              text: strings.t(section.modelData) + "  " + root.num(section.total)
              font.bold: true
              color: section.tint
              width: parent.width
              Label {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                rightPadding: Style.space(8)
                visible: section.total > section.entries.length
                text: strings.t("latest").arg(root.num(section.entries.length))
                opacity: 0.7
                font.pixelSize: Style.font.bodySmall
              }
            }
            ListView {
              id: statusList
              width: parent.width
              height: (root.slotsByGroup[section.modelData] || 0) * Style.space(53)
              clip: true
              boundsBehavior: Flickable.StopAtBounds
              interactive: count > (root.slotsByGroup[section.modelData] || 0)
              // Keep scroll positions stable when a poll updates row data.
              model: section.entries.length
              currentIndex: -1
              cacheBuffer: 0
              Controls.ScrollBar.vertical: Controls.ScrollBar {
                policy: statusList.interactive ? Controls.ScrollBar.AlwaysOn : Controls.ScrollBar.AlwaysOff
                width: Style.space(8)
                minimumSize: 0.16
                contentItem: Rectangle {
                  radius: width / 2
                  color: Util.alpha(section.tint, parent.pressed ? 0.95 : 0.6)
                }
              }
              delegate: Action {
                id: row
                required property int index
                readonly property var modelData: section.entries[index] || {}
                width: statusList.width - (statusList.interactive ? Style.space(10) : 0)
                height: Style.space(53)
                enabled: !!modelData.link && !!root.tools?.links
                onClicked: {
                  Quickshell.execDetached(["xdg-open", modelData.link])
                  root.close()
                }
                RowLayout {
                  anchors.fill: parent
                  anchors.margins: Style.space(6)
                  spacing: Style.space(10)
                  RunningRing {
                    // The software shape renderer can paint beyond a clipped view.
                    visible: section.modelData === "working" &&
                      row.y + row.height / 2 - Style.space(8) >= statusList.contentY &&
                      row.y + row.height / 2 + Style.space(8) <= statusList.contentY + statusList.height
                    Layout.preferredWidth: Style.space(16)
                    Layout.preferredHeight: Style.space(16)
                    Layout.leftMargin: Style.space(3)
                    Layout.rightMargin: Style.space(3)
                    tint: section.tint
                  }
                  Label {
                    visible: section.modelData !== "working"
                    Layout.preferredWidth: Style.space(22)
                    horizontalAlignment: Text.AlignHCenter
                    font.pixelSize: Style.space(20)
                    color: row.modelData.reason === "failed" ? root.tint("failed", Commons.Color.popups.background) : section.tint
                    text: root.showDevices ? root.deviceGlyph(row.modelData.icon) :
                      section.modelData === "input" ? "󱜻" :
                      section.modelData === "done" ? "󰗡" :
                      row.modelData.reason === "failed" ? "󰅚" : "󰗖"
                  }
                  Column {
                    Layout.fillWidth: true
                    spacing: Style.space(3)
                    Label { width: parent.width; text: row.modelData.title; font.pixelSize: Style.font.subtitle }
                    Label {
                      width: parent.width
                      opacity: 0.68
                      font.pixelSize: Style.font.bodySmall
                      text: {
                        let d = row.modelData
                        let status = !root.showDevices ? strings.t(d.reason || "idle") :
                          section.modelData === "connected" ? strings.t("online") :
                          section.modelData === "trusted" ? strings.t("approved") :
                          d.at ? strings.t("seen") : strings.t("never")
                        const machine = d.machine ? root.deviceGlyph(d.icon) + " " + d.machine : ""
                        return [machine, d.detail, status].filter(Boolean).join(" · ")
                      }
                    }
                  }
                  Label {
                    color: section.modelData === "connected" ? section.tint : root.ink
                    opacity: section.modelData === "connected" ? 1 : 0.65
                    text: section.modelData === "connected" ? "●" :
                      row.modelData.at ? root.age(row.modelData.at * 1000) : ""
                  }
                  Label { visible: row.enabled; text: Commons.I18n.rightToLeft ? "‹" : "›"; font.pixelSize: Style.font.heading }
                }
              }
            }
          }
        }
      }
    }
    Column {
      id: footer
      anchors.bottom: parent.bottom
      width: parent.width
      Rectangle { width: parent.width; height: 1; color: Util.alpha(root.ink, 0.16) }
      Action {
        visible: !root.showDevices && !!root.tools?.notify
        width: parent.width
        height: Style.space(37)
        onClicked: root.expandedAlerts = !root.expandedAlerts
        Label { anchors.verticalCenter: parent.verticalCenter; leftPadding: Style.space(8); text: "󰂚   " + strings.t("notifications") }
        Label {
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          rightPadding: Style.space(8)
          text: (root.tracking || root.notify ? strings.t("on") : strings.t("off")) + (root.expandedAlerts ? "  ▴" : "  ▾")
          color: root.tracking || root.notify ? root.accent : root.ink
        }
      }
      Repeater {
        model: root.expandedAlerts && !root.showDevices && root.tools?.notify
          ? ["attention", "completions", "notify", "testAlert"] : []
        Action {
          required property string modelData
          readonly property bool test: modelData === "testAlert"
          readonly property bool active: !test && root[modelData]
          width: parent.width
          height: Style.space(32)
          onClicked: {
            if (test) root.sendAlert(strings.t("testAlert"), strings.t("sample"), "")
            else Quickshell.execDetached(["omarchy", "bar", "set", root.moduleName,
              modelData, active ? "false" : "true", "--json"])
          }
          Label {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - Style.space(40)
            leftPadding: Style.space(24)
            text: strings.t(parent.modelData)
            color: parent.test ? root.accent : root.ink
          }
          Label {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            rightPadding: Style.space(8)
            text: parent.test ? "›" : parent.active ? "󰔡" : "󰨙"
            color: parent.active ? root.accent : root.ink
            font.pixelSize: Style.font.heading
          }
        }
      }
      Action {
        width: parent.width
        height: Style.space(36)
        visible: !!root.tools?.launcher
        onClicked: { Quickshell.execDetached(["gtk-launch", root.tools.launcher]); root.close() }
        Label { anchors.verticalCenter: parent.verticalCenter; leftPadding: Style.space(8); text: "󰖟   " + strings.t("open") }
      }
    }
  }
}
