import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

// Bar switch for the computer-use MCP server (computer-use serve).
// Left-click: allow or stop agent desktop control. Stop writes the sticky STOPPED
// flag the server watches; resume removes it. Right-click: Eco vs Full mode.
// The icon lights up while an agent session holds the controller lock.
BarWidget {
  id: root
  moduleName: "io.github.phoenix-rysing.computer-use"

  readonly property string home: Quickshell.env("HOME") || ""
  readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || home + "/.local/state") + "/computer-use"
  readonly property string runtimeBase: Quickshell.env("XDG_RUNTIME_DIR") || ""

  property bool stopped: false
  property bool sessionActive: false
  property string mode: "eco"

  // One cheap probe: stop flag, mode file, and whether a live session holds
  // the controller lock (flock -n fails while it is held).
  Process {
    id: probe
    running: false
    command: ["sh", "-c",
      "d=\"$1\"; r=\"${2:-/run/user/$(id -u)}/computer-use\"; " +
      "[ -e \"$d/STOPPED\" ] && echo stopped=1 || echo stopped=0; " +
      "echo mode=$(cat \"$d/mode\" 2>/dev/null || echo eco); " +
      "if [ -e \"$r/controller.lock\" ] && ! flock -n \"$r/controller.lock\" true 2>/dev/null; then echo active=1; else echo active=0; fi",
      "probe", root.stateDir, root.runtimeBase]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.apply(text)
    }
  }

  Process {
    id: toggler
    running: false
    onExited: probe.running = true
  }

  Timer {
    interval: 1500
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: if (!probe.running) probe.running = true
  }

  function apply(output) {
    var lines = String(output || "").split("\n")
    for (var i = 0; i < lines.length; i++) {
      var kv = lines[i].split("=")
      if (kv[0] === "stopped") root.stopped = kv[1] === "1"
      else if (kv[0] === "active") root.sessionActive = kv[1] === "1"
      else if (kv[0] === "mode" && (kv[1] === "eco" || kv[1] === "full")) root.mode = kv[1]
    }
  }

  function run(argv) {
    if (toggler.running) return
    toggler.command = argv
    toggler.running = true
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    // mouse = allowed, mouse-off = stopped
    text: root.stopped ? "󰍾" : "󰍽"
    active: root.sessionActive && !root.stopped
    dimmed: root.stopped
    slotSize: Style.bar.statusSlot
    tooltipText: (root.stopped ? "Computer use: stopped (click to allow)"
                  : (root.sessionActive ? "Computer use: agent in control (click to stop)"
                                        : "Computer use: allowed (click to stop)"))
                 + "\nMode: " + (root.mode === "eco" ? "Eco, small screenshots" : "Full, full-size screenshots")
                 + " (right-click to switch)"

    onPressed: function(b) {
      if (b === Qt.RightButton) {
        root.run(["sh", "-c", "mkdir -p \"$1\" && printf %s \"$2\" > \"$1/mode\"", "mode",
                  root.stateDir, root.mode === "eco" ? "full" : "eco"])
      } else if (b === Qt.LeftButton) {
        if (root.stopped)
          root.run(["sh", "-c", "rm -f \"$1/STOPPED\"", "resume", root.stateDir])
        else
          root.run(["sh", "-c", "mkdir -p \"$1\" && echo 'Stopped from the bar.' > \"$1/STOPPED\"", "stop", root.stateDir])
      }
    }
  }

  Rectangle {
    visible: root.mode === "eco" && !root.stopped
    width: 5
    height: 5
    radius: 2.5
    color: "#46a758"
    anchors.right: button.right
    anchors.bottom: button.bottom
    anchors.rightMargin: 3
    anchors.bottomMargin: 4
  }
}
