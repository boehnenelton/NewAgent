# Advanced Terminal HUD Design Methodologies
## Function-Based HUDs, Feedback Displays, and Producer Architectures in Python and Bash

**Report Date:** 2026-11-30  
**Classification:** Technical Deep-Dive  
**Line Target:** 400+  
**Focus:** Most advanced methodologies for terminal HUD construction, real-time feedback, and event producers

---

## Executive Summary

Terminal HUDs have evolved from simple ANSI progress bars and clear-screen redraws into full reactive application frameworks. The current state-of-the-art centers on three pillars:

1. **Composable function-based rendering** that treats the screen as a pure function of state.
2. **Event-stream producers** that emit immutable updates rather than mutating shared objects.
3. **Partial-update compositors** that minimize terminal writes and eliminate flicker.

Python leads with Textual + Rich for high-level reactive apps and with libraries such as Dashing, in-TUI-tion, and Hermes-style operator consoles for specialized HUDs. Bash remains relevant for zero-dependency, script-embedded feedback loops using ANSI escapes, process substitution, and Tmux pane isolation.

The most advanced methodology is the **Event-Reducer-View** pattern:
- Producers emit append-only events.
- A pure reducer collapses events into immutable state.
- View functions project state into terminal segments.
- A compositor diffs and emits only changed regions.

This report dissects the architecture, catalogs the leading implementations, details feedback display techniques, outlines producer design, and provides a concrete implementation roadmap.

---

## 1. Historical Context and Evolution

### 1.1 Pre-2015: Curses and Raw ANSI

Early terminal dashboards relied on the `curses` library or direct ANSI escape sequences. Typical patterns included:

- Full-screen clear (`\033[2J\033[H`)
- Absolute cursor positioning
- Manual buffer management

These approaches suffered from flicker, poor Unicode support, and brittle layout code. Bash scripts commonly used `printf` with carriage returns (`\r`) for single-line progress indicators.

### 1.2 2015–2020: Blessed, Termui, and Blessed-Contrib

JavaScript and Go ecosystems introduced higher-level abstractions. Blessed (Node) and termui (Go) provided widget trees and automatic layout. Python equivalents remained limited to Urwid and prompt-toolkit.

### 1.3 2020–2024: Rich and Textual Dominance

Will McGugan’s Rich library introduced the Segment model: every piece of output is a (text, style) pair. Textual built a full application framework on top of that model, adding:

- CSS-like styling
- Reactive attributes
- Async event loop
- Mouse and keyboard bindings
- Web export via `textual serve`

Concurrently, specialized HUD projects emerged: Hermes TUI HUD, Termdash (Go), Dashing (Python), and visual status engines that drive terminal colors and titles from agent lifecycle hooks.

### 1.4 2025–2026: Event-Stream and Time-Travel HUDs

The newest generation treats the HUD as a pure projection of an event log. Libraries such as in-TUI-tion accept an NDJSON event stream, reduce it to immutable state, and render self-updating widgets with deterministic replay. This is the current advanced frontier.

---

## 2. Core Architectural Patterns

### 2.1 Function-Based Rendering

A pure function signature is preferred:

```python
def render(state: State, width: int, height: int) -> list[Segment]:
    ...
```

No side effects. The terminal is never written to inside the render path. All I/O occurs in a separate display driver that receives the segment list.

Advantages:
- Deterministic testing
- Easy snapshot testing
- Parallel rendering of independent panels
- Time-travel debugging by feeding historical states

### 2.2 Reactive State vs. Event Streams

Two dominant styles coexist:

**Reactive (Textual style)**  
Widgets declare reactive attributes. Changing an attribute triggers a watch method that updates the widget’s internal representation. The framework schedules a re-render of affected regions.

**Event-Stream (in-TUI-tion style)**  
The application never mutates state. Producers emit events. A reducer produces a new immutable state object. View models are pure projections. User input becomes intents that are also recorded as events.

The event-stream model is superior for auditability, replay, and distributed producers.

### 2.3 Compositor and Diff Engine

Textual’s compositor is the reference implementation:

1. Collect segment lists from every widget.
2. Find all horizontal cut points where any segment begins or ends.
3. Chop every segment list at those points.
4. Merge the chopped pieces, discarding overlaps according to z-order.
5. Emit only the changed runs of cells compared with the previous frame.

This eliminates full-screen redraws and produces flicker-free 30–60 FPS updates even on large layouts.

### 2.4 Layout Systems

Modern frameworks offer three layout primitives:

- **Binary tree splits** (HSplit / VSplit) — recursive, simple, flexible.
- **Grid** — fixed or flexible columns and rows.
- **Dock / Absolute** — for overlays and HUDs that must stay pinned.

Advanced HUDs combine them: a fixed header and footer with a flexible main area that itself contains nested splits.

---

## 3. Python Ecosystem Deep Dive

### 3.1 Textual + Rich (Primary Stack)

Textual is the production-grade choice for complex operator HUDs.

Key constructs:
- `App` — root container with CSS, bindings, and lifecycle hooks.
- `compose()` — declarative widget tree.
- `reactive` attributes with automatic watch methods.
- Workers for non-blocking I/O.
- Message bus for inter-widget communication.

Example skeleton for a multi-panel HUD:

```python
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Static, DataTable
from textual.reactive import reactive

class MetricPanel(Static):
    value = reactive(0.0)
    def watch_value(self, new: float) -> None:
        self.update(f"{new:.2f}")

class OperatorHUD(App):
    CSS = """
    #left { width: 1fr; }
    #right { width: 2fr; }
    """
    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="left"):
                yield MetricPanel(id="cpu")
                yield MetricPanel(id="mem")
            yield DataTable(id="log")
        yield Footer()
```

### 3.2 Dashing

Dashing focuses on high-density dashboards with sub-character resolution bars and Braille charts. It uses Blessed under the hood and is ideal when the primary need is visual density rather than rich interaction.

### 3.3 in-TUI-tion

This library embodies the event-stream methodology. The producer side is deliberately minimal:

```python
from intui import run_recorder

with run_recorder("run.ndjson") as rec, rec.run():
    with rec.task("compile", "Building"):
        rec.file_written("main.py")
        rec.diff("main.py", before=old, after=new)
```

The consumer side renders tasks, diffs, metrics, and a timeline with time-travel controls (pause, step, rewind).

### 3.4 Specialized Operator Consoles

Hermes TUI HUD and related projects demonstrate full-screen multi-tab operator interfaces with live logs, analytics, environment inspection, and theme switching (Neon Night, Matrix, Amber CRT). These are built on Textual and serve as reference architectures for complex multi-domain HUDs.

### 3.5 Low-Level Alternatives

- **prompt-toolkit** — excellent for line editing and REPL-style interfaces.
- **pyTermTk** — Qt-inspired widget set with true-color and Unicode support.
- **ratatui-py** — Python bindings to the high-performance Rust Ratatui engine.

---

## 4. Bash and Shell Methodologies

Bash cannot match Python’s reactivity, but it remains the tool of choice for zero-dependency scripts and system-level feedback.

### 4.1 ANSI Progress and Status Lines

Classic technique:

```bash
printf '\r[%s] %3d%%' "$(printf '#%.0s' $(seq 1 $((percent/2))))" "$percent"
```

Advanced variants use process substitution to drive a progress function while the main work continues:

```bash
main > >(progress_bar::process "Task" 100)
```

### 4.2 Full-Screen Redraw with tput

```bash
tput clear
tput cup 0 0
# draw header
tput cup 2 0
# draw body
```

This is still common in system monitors written in pure Bash.

### 4.3 Tmux Pane Isolation

A robust pattern for multi-step pipelines:

1. Create a Tmux session with two panes.
2. One pane runs the long-running process and appends to a log.
3. The second pane tails a progress file that the process updates with color-coded status lines.
4. On completion or error, the progress pane shows the final summary while the log remains available.

### 4.4 Spinner and Animation Libraries

Pure Bash spinner loops:

```bash
spin='|/-\'
i=0
while true; do
  printf '\r%s' "${spin:i++%${#spin}:1}"
  sleep 0.1
done
```

More sophisticated scripts use Unicode Braille patterns or half-block characters for denser progress indicators.

### 4.5 Limitations and When to Escalate

Bash is appropriate for:
- Single-purpose scripts
- System boot or install feedback
- Environments where Python is unavailable

Escalate to Python/Textual when:
- Multiple interactive panels are required
- Mouse support or complex key bindings are needed
- The HUD must survive window resize without full redraw
- Deterministic replay or audit trails are required

---

## 5. Feedback Display Techniques

### 5.1 Progress Indicators

Hierarchy of sophistication:

1. Single-line percentage + bar
2. Multi-line task list with individual bars
3. Hierarchical tasks with nested progress
4. Throughput + ETA with exponential smoothing
5. Animated spinners that respond to real throughput

alive-progress is the reference Python library for the higher tiers. It supports known-length, unknown-length, and manual modes, and produces stable ETAs.

### 5.2 Status Overlays and Toasts

Modern HUDs overlay transient messages without destroying the underlying layout. Implementation strategies:

- Dedicated toast region at the bottom of the screen
- Modal panels that capture focus
- Non-blocking notifications that fade after a timeout

### 5.3 Color Semantics and Accessibility

Standard semantic mapping:
- Green — success / healthy
- Yellow — warning / degraded
- Red — error / critical
- Cyan / Blue — informational / active
- Dim / Gray — inactive or historical

True-color (24-bit) terminals are now the baseline. Fallback to 256-color or 16-color palettes must be handled gracefully.

### 5.4 Density Techniques

- Braille patterns for 2×4 pixel cells
- Half-block characters (`▀▄`) for 2×1 resolution
- Sub-character gauges that fill partial cells
- Sparkline Unicode sequences

These techniques allow dense metric displays even on modest terminal sizes.

### 5.5 Live Metrics and Sparklines

Time-series data is best shown as compact sparklines rather than full charts when space is limited. Libraries such as Dashing and Termdash provide Braille-filled chart widgets for this purpose.

---

## 6. Producer Architectures

### 6.1 Synchronous vs. Asynchronous Producers

Synchronous producers block the event loop and are suitable only for short operations. Asynchronous producers (asyncio tasks, threads, or external processes) emit events without blocking the UI.

Textual’s `run_worker` is the recommended pattern for background work.

### 6.2 Event Schema Design

A minimal viable event schema:

```json
{"ts": 1733000000.123, "type": "task_start", "id": "build", "label": "Compile"}
{"ts": 1733000001.456, "type": "progress", "id": "build", "pct": 42}
{"ts": 1733000002.789, "type": "task_end", "id": "build", "status": "ok"}
```

Extensible fields for diffs, metrics, evidence, and custom domains.

### 6.3 Multi-Source Aggregation

Advanced HUDs ingest from multiple producers:

- System metrics (psutil, /proc)
- Application logs
- Network sockets
- External agent hooks
- User intents

A central event bus or reducer merges these streams into a coherent state.

### 6.4 Persistence and Replay

Writing every event to an append-only log (NDJSON or binary) enables:

- Deterministic replay for debugging
- Time-travel UI
- Post-mortem analysis
- Demo recordings

in-TUI-tion demonstrates this pattern cleanly.

---

## 7. Performance Considerations

### 7.1 Frame Budget

Target 30–60 FPS for interactive HUDs. On a typical 80×24 terminal this is trivial; on 200×60 high-DPI terminals the compositor and style resolution become the bottleneck.

### 7.2 Partial Updates

Never clear the entire screen unless the layout has fundamentally changed. Always diff against the previous frame.

### 7.3 Caching of Expensive Projections

View models that perform heavy computation (sorting large tables, calculating statistics) should be memoized or updated only when their input events arrive.

### 7.4 Terminal Capability Detection

Query the terminal for:
- Color support (truecolor, 256, 16)
- Unicode width handling
- Mouse protocol
- Alternate screen buffer support

Degrade gracefully when capabilities are missing.

---

## 8. Design Principles for Advanced HUDs

1. **State is immutable.**  
2. **Render is a pure function.**  
3. **Events are the only way state changes.**  
4. **Layout is declarative.**  
5. **Feedback is continuous and non-blocking.**  
6. **Every visual element has a semantic color and density appropriate to its importance.**  
7. **The HUD must remain usable at the minimum supported terminal size.**  
8. **Keyboard is primary; mouse is optional enhancement.**  
9. **Themes are data, not code.**  
10. **Producers never know about the display.**

---

## 9. Text-Based Architecture Diagram

```
+-------------------+       +-------------------+
|   External Data   |       |   User Input      |
|  (metrics, logs,  |       |  (keys, mouse)    |
|   agents, files)  |       |                   |
+---------+---------+       +---------+---------+
          |                           |
          v                           v
+---------+---------------------------+---------+
|              Event Bus / Queue                |
+---------+---------------------------+---------+
          |
          v
+---------+---------------------------+---------+
|           Pure Reducer (immutable)            |
+---------+---------------------------+---------+
          |
          v
+---------+---------------------------+---------+
|        Immutable Application State            |
+---------+---------------------------+---------+
          |
          v
+---------+---------------------------+---------+
|     View Model Projectors (pure)              |
+---------+---------------------------+---------+
          |
          v
+---------+---------------------------+---------+
|   Widget Tree / Segment Lists                 |
+---------+---------------------------+---------+
          |
          v
+---------+---------------------------+---------+
|        Compositor + Diff Engine               |
+---------+---------------------------+---------+
          |
          v
+---------+---------------------------+---------+
|     Terminal Driver (ANSI / OSC)              |
+-----------------------------------------------+
```

---

## 10. Actionable Suggestions

1. **Adopt Textual as the default framework** for any new interactive terminal HUD.  
   Impact: Immediate access to modern layout, reactivity, and web export.

2. **Design producers first.** Define the event schema before writing any UI code.  
   Impact: Clean separation, testable core, future-proof replay capability.

3. **Implement a pure render path.** Never write to the terminal inside business logic.  
   Impact: Deterministic tests, easy snapshot comparison, time-travel support.

4. **Use Braille and half-block techniques** for dense metric displays.  
   Impact: Higher information density without increasing terminal size requirements.

5. **Isolate long-running work in workers or external processes.**  
   Impact: UI remains responsive under load.

6. **Provide both full-screen and single-line modes.**  
   Impact: Usability in constrained environments (SSH, small panes).

7. **Ship multiple themes** and make theme selection a first-class runtime option.  
   Impact: Operator preference and accessibility.

8. **Log every event** to an append-only store.  
   Impact: Debugging, demos, compliance, post-mortems.

9. **Measure frame times** and keep the 95th percentile under 16 ms.  
   Impact: Smooth experience on large terminals.

10. **Document the minimum terminal size** and implement graceful degradation.  
    Impact: Prevents layout collapse and user frustration.

---

## 11. Implementation Roadmap

### Phase 0 — Foundations (1–2 days)
- Choose Textual + Rich.
- Define the core event schema.
- Implement a minimal reducer and pure render function.
- Write snapshot tests for the render path.

### Phase 1 — Basic HUD (3–5 days)
- Header, footer, and two-panel layout.
- CPU / memory / disk metrics via psutil.
- Simple progress bar and status line.
- Keyboard navigation between panels.

### Phase 2 — Feedback Systems (3–4 days)
- Hierarchical task progress.
- Toast / notification system.
- Color-semantic status indicators.
- Spinner and throughput display.

### Phase 3 — Event-Stream Integration (4–6 days)
- NDJSON event producer API.
- Reducer that supports task, metric, log, and diff events.
- Time-travel controls (pause, step, rewind).
- Persistence of event log.

### Phase 4 — Operator Features (5–7 days)
- Multi-tab layout (overview, logs, analytics, config).
- Theme engine.
- Command palette.
- Mouse support and focus management.

### Phase 5 — Hardening (ongoing)
- Resize handling.
- Capability detection and fallbacks.
- Performance profiling.
- Accessibility review.
- Packaging and documentation.

---

## 12. Comparative Analysis of Leading Approaches

| Approach              | Language | Strengths                          | Weaknesses                     | Best Use Case                  |
|-----------------------|----------|------------------------------------|--------------------------------|--------------------------------|
| Textual + Rich        | Python   | Full reactivity, CSS, web export   | Heavier dependency             | Complex interactive HUDs       |
| in-TUI-tion           | Python   | Event-stream, time-travel          | Newer, smaller ecosystem       | Agent / tool observability     |
| Dashing               | Python   | Dense visual charts                | Less interactive               | Metric-heavy dashboards        |
| Pure Bash + ANSI      | Bash     | Zero deps, universal               | Limited interactivity          | Scripts, installers            |
| Tmux + progress files | Bash     | Parallel monitoring                | Manual coordination            | Multi-step pipelines           |
| Termdash              | Go       | High performance, widgets          | Go ecosystem                   | Cross-language systems         |
| Ratatui (via FFI)     | Rust/Python | Extreme performance             | FFI complexity                 | High-FPS visualizations        |

---

## 13. Case Studies

### 13.1 Hermes Operator Console
Full-screen multi-tab TUI for AI agent management. Demonstrates live logs, analytics, environment inspection, and multiple visual themes. Built on Textual. Serves as a reference for professional operator interfaces.

### 13.2 in-TUI-tion Event Replay
Shows that a rich interactive experience can be driven entirely from an append-only event log. Time-travel and deterministic replay are first-class features rather than afterthoughts.

### 13.3 Bash System Monitor with Half-Block Pies
Pure Bash implementations that render 12×12 pixel pie charts using half-block characters prove that sophisticated visual feedback is possible without any external library.

### 13.4 VisualHUD for Agent Lifecycle
Hooks into Claude Code / Codex lifecycle events and drives terminal colors, titles, and background images. Demonstrates non-intrusive, ambient feedback that does not require a full-screen takeover.

---

## 14. Common Pitfalls and Anti-Patterns

1. **Full-screen clear on every frame** — causes flicker and loses scrollback.
2. **Mutating shared state from multiple threads** without synchronization.
3. **Hard-coding terminal dimensions** instead of querying and reacting to resize.
4. **Mixing rendering and business logic** in the same function.
5. **Ignoring Unicode width** — leads to broken layouts with CJK or emoji.
6. **Blocking the main loop** with synchronous I/O or long computation.
7. **Overly dense layouts** that become unreadable on smaller terminals.
8. **Theme colors that fail contrast checks**.
9. **No graceful degradation** when truecolor or mouse is unavailable.
10. **Producers that know about the UI** — creates tight coupling and prevents reuse.

---

## 15. Future Directions

- **Web-native export** of the same HUD (already possible with Textual).
- **Collaborative multi-user HUDs** over shared event buses.
- **AI-assisted layout and theme generation**.
- **Hardware-accelerated terminal rendering** via protocols such as Contour or Ghostty extensions.
- **Standardized event schemas** for cross-tool observability.
- **Integration with terminal multiplexers** beyond simple pane isolation.

---

## 16. Conclusion

The most advanced methodology for terminal HUD design is the combination of:

- Immutable event streams as the single source of truth,
- Pure function-based rendering,
- Segment-level compositing with differential updates,
- Declarative layout and reactive or projected view models.

Python with Textual provides the highest-leverage path for interactive, multi-panel, operator-grade HUDs. Bash retains a vital role for lightweight, dependency-free feedback in scripts and system tooling. The producers that feed these displays should emit structured, append-only events rather than mutating shared objects.

Teams that adopt this architecture gain deterministic testing, time-travel debugging, clean separation of concerns, and the ability to evolve the visual layer independently of the data sources. That is the current state of the art for terminal HUD systems in 2026.

---

## Appendix A — Minimal Textual HUD Skeleton

```python
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Static
from textual.reactive import reactive
from textual import work
import asyncio

class LiveMetric(Static):
    value = reactive(0.0)
    def watch_value(self, v: float) -> None:
        self.update(f"{v:6.1f}")

class MinimalHUD(App):
    CSS = """
    Screen { layout: vertical; }
    #metrics { height: 3; }
    #body { height: 1fr; }
    """
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="metrics"):
            yield LiveMetric(id="cpu", classes="metric")
            yield LiveMetric(id="mem", classes="metric")
        yield Static("Main content area", id="body")
        yield Footer()

    def on_mount(self) -> None:
        self.set_interval(1.0, self.refresh_metrics)

    @work(exclusive=True)
    async def refresh_metrics(self) -> None:
        # replace with real collection
        self.query_one("#cpu", LiveMetric).value = 42.0
        self.query_one("#mem", LiveMetric).value = 68.5

if __name__ == "__main__":
    MinimalHUD().run()
```

---

## Appendix B — Bash Progress Helper Pattern

```bash
#!/usr/bin/env bash
# progress_helper.sh

progress_bar() {
  local current=$1 total=$2 width=${3:-40}
  local filled=$(( current * width / total ))
  local empty=$(( width - filled ))
  printf '\r['
  printf '#%.0s' $(seq 1 $filled)
  printf ' %.0s' $(seq 1 $empty)
  printf '] %3d%%' $(( current * 100 / total ))
}

# Usage inside a loop:
# for i in $(seq 1 100); do
#   progress_bar $i 100
#   sleep 0.05
# done
# echo
```

---

## Appendix C — Recommended Event Schema (JSON Schema excerpt)

```json
{
  "type": "object",
  "required": ["ts", "type"],
  "properties": {
    "ts": { "type": "number" },
    "type": { "type": "string" },
    "id": { "type": "string" },
    "label": { "type": "string" },
    "pct": { "type": "number", "minimum": 0, "maximum": 100 },
    "status": { "enum": ["ok", "warn", "error"] },
    "payload": { "type": "object" }
  }
}
```

---

## Appendix D — References and Further Reading

- Textual documentation and blog posts on high-performance terminal algorithms
- Rich Segment and Renderable protocol
- in-TUI-tion repository and design notes
- Hermes TUI HUD and related operator consoles
- Dashing library
- Termdash (Go) design goals
- alive-progress library
- ANSI escape sequence references (OSC 8, OSC 9;4, OSC 1337)
- Tmux scripting and pane management patterns

---

**End of Part 1**


# Part 2: Synchronous Loops, CLI Agent HUD Feedback, and Terminal Delivery Systems
## Gemini CLI, Codex, Claude Code, and Unified Agent Status Architectures

**Report Date:** 2026-11-30  
**Classification:** Technical Deep-Dive — Part 2  
**Line Target:** 400+  
**Scope:** Synchronous agent loops, feedback delivery through terminal surfaces, Gemini CLI internals, Codex/Claude Code hooks, multi-agent status boards

---

## Executive Summary

Part 2 examines how modern CLI coding agents deliver continuous feedback while executing synchronous or near-synchronous agent loops. The dominant pattern is no longer a black-box spinner. Instead, agents emit structured lifecycle events that external or internal HUD layers consume and render as sticky status lines, dynamic window titles, background color stages, tool activity lists, context meters, and permission indicators.

Gemini CLI, Claude Code, and Codex CLI each expose different surfaces for this feedback:

- Gemini CLI provides native dynamic terminal titles, context progress indicators, subagent progress displays, and an Ink-based TUI with terminal-buffer modes.
- Claude Code exposes a rich hook system (UserPromptSubmit, Stop, Notification, PermissionRequest) plus transcript JSONL that third-party HUDs consume.
- Codex CLI supplies notify callbacks, hooks, and session JSONL that statusline tools and external dashboards tail.

The most advanced methodology for 2026 is the **lifecycle-hook + sticky-statusline + visual-stage** triad. A single agent loop produces events; a thin synchronous renderer (or background daemon) maps those events into terminal state without blocking the agent’s primary turn. External multi-agent boards aggregate those signals so an operator can see which of twelve parallel sessions needs attention.

This report details the loop mechanics, the concrete feedback channels used by Gemini CLI and its peers, the design of synchronous status renderers, and a production roadmap for building agent-aware HUDs.

---

## 1. The Synchronous Agent Loop

### 1.1 Definition

A synchronous agent loop is a single-threaded or single-process control cycle that:

1. Accepts a user turn.
2. Invokes the model.
3. Receives tool-call requests.
4. Executes or requests approval for tools.
5. Feeds results back into the model.
6. Repeats until the model emits a final response or a terminal condition.

The loop is “synchronous” from the user’s perspective because the CLI blocks or appears to block until the turn completes. Internally the implementation may use async I/O, but the UI feedback must still be delivered without introducing race conditions against the primary render path.

### 1.2 Why Feedback Is Hard

During a long turn the agent may:

- Call dozens of tools.
- Spawn subagents.
- Hit rate limits.
- Request permission for destructive actions.
- Stream tokens for minutes.

If the only visible signal is a spinning cursor, the operator loses situational awareness. The solution is to interleave structured status updates with the primary conversation stream.

### 1.3 Event Taxonomy of a Modern Loop

Typical events emitted by a production agent loop:

- TurnStart / UserPromptSubmit
- ModelThinking / StreamingToken
- ToolCallStart / ToolCallProgress / ToolCallEnd
- SubagentSpawn / SubagentProgress / SubagentComplete
- PermissionRequest / Elicitation
- ContextCompact / RateLimitHit
- TurnComplete / Stop / Error

Each event carries a minimal payload: session_id, timestamp, tool name, target path, token counts, elapsed time, status enum.

---

## 2. Gemini CLI Feedback Surfaces

### 2.1 Native Dynamic Terminal Titles

Gemini CLI updates the terminal window title in real time according to agent state:

- ◇ Ready — idle, waiting for input
- ✦ Working… or ✦ [Thought Subject] — model is generating or tools are running
- ✋ Action Required — permission or confirmation needed

This is implemented by a `computeTerminalTitle` function that receives the current StreamingState and confirmation flags. The title is written via OSC sequences so that the OS taskbar or terminal tab list reflects the state even when the window is not focused.

### 2.2 Context Window Progress Indicator

A progress bar is drawn into the top border of the input prompt area. As token usage rises toward the compression threshold (commonly 50 % of the model’s context window), the border fills with thicker line characters. The indicator is driven by a uiTelemetryService that reports live input/output token counts.

### 2.3 Subagent and Tool Result Displays

Gemini CLI ships dedicated React/Ink components:

- SubagentProgressDisplay
- SubagentGroupDisplay
- SubagentHistoryMessage
- ToolResultDisplay
- ThinkingMessage
- ShellToolMessage

These components support truncation from the top (showing the beginning of long outputs), JSON-to-Markdown conversion of tool results, and configurable maximum line counts. A recent architectural change introduced a SubagentState enum so progress can be rendered consistently across concurrent subagents.

### 2.4 Terminal Buffer and Flicker Reduction

Gemini CLI version 0.15+ introduced a TerminalBuffer mode that eliminates screen flicker, bouncing prompts, and visual artifacts during resize and streaming. The render path can be toggled between classic Ink and the new buffer architecture. Mouse support and persistent header lines were added in the same wave.

### 2.5 Extension and Hook Surface

Gemini CLI supports extensions that can install additional status modules. Community HUDs such as gemini-cli-hud register for SessionStart, AfterModel, and AfterTool events and render a bottom-sticky bar using DECSTBM scroll regions. The sticky bar remains visible while the main conversation scrolls above it.

Typical sticky-bar content:

- Active model name and subscription tier
- Context fill percentage and absolute tokens
- Token throughput (tok/s)
- Estimated cost (↑ input / ↓ output)
- Tool call summary (✓ Read ×8 | ✓ Bash ×4)
- GEMINI.md and extension counts
- Session elapsed time
- Git branch and dirty state

Because Gemini CLI currently lacks a first-class statusline API comparable to Claude Code, third-party HUDs either inject via Node ESM loader hooks or run as parallel tmux panes that poll `/stats` or stream-json output.

---

## 3. Claude Code and Codex Feedback Channels

### 3.1 Hook System

Claude Code exposes approximately 33 named hook events. The critical subset for HUD feedback is:

- UserPromptSubmit — turn has begun
- Stop / StopFailure / SessionEnd — turn finished
- Notification (with matchers permission_prompt, idle_prompt, elicitation_dialog)
- PermissionRequest

Hooks receive JSON on stdin containing session_id, cwd, and event-specific fields. They must exit 0 and write nothing that the agent will interpret as input. Async hooks are supported so the agent loop is not blocked.

Codex CLI provides a parallel but narrower surface:

- notify callback (historically only agent-turn-complete)
- hooks.json with UserPromptSubmit and Stop
- Approval hooks that can allow or deny before the normal prompt appears

### 3.2 Transcript and Session JSONL

Both systems write append-only JSONL logs:

- Claude Code: `~/.claude/projects/<project>/*.jsonl`
- Codex: `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`

External HUDs tail these files (or receive them via stdin in statusline mode) to reconstruct tool activity, subagent trees, todo progress, and token usage without any additional network calls.

### 3.3 Statusline Integration

Claude Code ships a native statusLine hook that third-party tools can occupy. Codex can be wrapped in a tmux split so a statusline process runs in a dedicated pane. The resulting single-line or multi-line HUD typically shows:

```
[Opus 4.6] ████████░░ 78% | main* | 2 CLAUDE.md | 5 MCPs | ⏱️ 23m | ◐ thinking
◐ Edit: auth.ts | ✓ Read ×4 | ✓ Grep ×3
◐ Explore [haiku]: Finding auth patterns (1m 32s)
▸ Fix authentication token refresh (2/5)
```

### 3.4 Visual Stage Engines

Tools such as VisualHUD and Terminal Agent Visual Signals map lifecycle events onto terminal appearance:

- Background color stages (orange = processing, red = permission needed, green = complete, purple = idle)
- Tab title icons and emoji faces
- Optional audible bells
- Session identity icons so twelve parallel terminals remain distinguishable

These engines run as lightweight shell scripts invoked by the agent’s hook system and therefore introduce zero latency into the primary loop.

---

## 4. Synchronous Status Renderers

### 4.1 Design Constraint

A status renderer that runs inside the same process as the agent must never block the event loop for more than a few milliseconds. Preferred techniques:

- Pre-computed segment lists
- Cached mtime checks on transcript files
- DECSTBM scroll-region writes that leave the main buffer untouched
- OSC sequences for title and color that the terminal applies asynchronously

### 4.2 Bottom-Sticky Bar Technique

The DECSTBM (Set Top and Bottom Margins) sequence partitions the screen so that the bottom N rows are reserved. The HUD writes only into those rows; the agent’s Ink or curses surface continues to scroll in the upper region. This eliminates the need for a full-screen compositor while still giving the operator a permanent status strip.

### 4.3 Parallel Pane Technique

When the agent does not expose an injectable statusline, the recommended pattern is a tmux or WezTerm split:

- Main pane runs the agent
- Secondary pane runs a watcher that tails JSONL or polls a stats endpoint and redraws a multi-line dashboard every 200–500 ms

The watcher is completely decoupled from the agent process; crashes or freezes in one do not affect the other.

### 4.4 Menu-Bar and External Board Aggregation

For multi-agent operator setups, local daemons aggregate signals from Claude, Codex, Gemini, and Ollama into a single macOS menu-bar or terminal board. Each provider is labeled with a confidence tag (official, high, medium, estimated) so the operator knows which numbers are authoritative.

---

## 5. Feedback Delivery Taxonomy

| Surface                  | Latency     | Coupling          | Primary Consumers          | Strengths                          | Limitations                     |
|--------------------------|-------------|-------------------|----------------------------|------------------------------------|---------------------------------|
| Dynamic window title     | < 50 ms     | Native            | OS taskbar, tab list       | Zero visual footprint              | Limited information density     |
| Sticky statusline        | 50–200 ms   | Hook / injection  | Operator eyes              | Always visible, high density       | Requires agent cooperation      |
| Background color stage   | < 100 ms    | Hook              | Peripheral vision          | Instant state recognition          | Color alone is low bandwidth    |
| Tool activity list       | 100–300 ms  | Transcript tail    | Statusline / pane          | Precise work-in-progress           | Can become noisy                |
| Context / cost meter     | 200–500 ms  | Telemetry service | Statusline                 | Prevents surprise compaction       | Requires accurate token counts  |
| Subagent tree            | 100–400 ms  | Event stream      | TUI component              | Hierarchical visibility            | Complex to render compactly     |
| External multi-agent board | 500 ms–2 s | File / socket     | Operator dashboard         | Cross-provider overview            | Higher latency, more setup      |

---

## 6. Implementation Patterns for Agent-Aware HUDs

### 6.1 Hook-Driven Stage Machine

```bash
# Pseudocode for a VisualHUD-style engine
case $EVENT in
  UserPromptSubmit) set_stage processing ;;
  PermissionRequest) set_stage permission ;;
  Stop) set_stage complete ;;
  idle_prompt) set_stage idle ;;
esac
apply_background_color
update_title_icon
```

### 6.2 Transcript Tailer

A Python or Node process opens the latest JSONL file, seeks to the last known offset, and parses new lines as they appear. Each tool_call or subagent event updates an in-memory activity list that is then rendered into the statusline.

### 6.3 DECSTBM Sticky Renderer

```text
1. Save cursor
2. Set scroll region to rows 1..H-N
3. Move to row H-N+1
4. Write status segments
5. Restore cursor
```

This sequence is atomic from the user’s perspective and does not disturb the agent’s own render buffer.

### 6.4 Unified Multi-Provider Adapter

A single binary accepts platform flags (`--platform=claude|codex|gemini`) and normalizes the divergent event shapes into a common internal model. The same renderer then produces either a single-line statusline or a multi-line TUI pane.

---

## 7. Gemini CLI Specific Architecture Notes

### 7.1 Ink + TerminalBuffer Dual Path

Gemini CLI’s UI is built on Ink (React for terminals). The newer TerminalBuffer path maintains an explicit cell buffer and only emits differential ANSI sequences. This removes the classic Ink flicker that occurred when the prompt jumped during streaming.

### 7.2 uiTelemetryService

Token counts, model name, and rate-limit state are published through a central telemetry service. Both the native progress border and third-party HUDs can subscribe to the same source of truth.

### 7.3 Extension Installation

Extensions can be installed with `/extensions install <url>`. A well-behaved HUD extension registers its hooks at install time and cleans them up on uninstall, keeping the user environment tidy.

### 7.4 Loading Phrases and Inline Thinking

Settings control whether the CLI shows witty loading phrases, full chain-of-thought blocks, or silent operation. These are orthogonal to the external HUD but affect the visual density the operator experiences inside the main conversation pane.

---

## 8. Codex and Claude Code Comparative Notes

Claude Code currently offers the richest native hook surface and the most mature statusline ecosystem. Codex is rapidly closing the gap with hooks.json and notify callbacks; its session JSONL is equally parseable. Gemini CLI’s strength is the polished first-party TUI and dynamic title system; its weakness is the still-evolving extension API for sticky statuslines.

Operators who run all three tools side-by-side therefore rely on unified adapters (coder-hud, ConsoleAgentHUD, VisualHUD) that present a consistent visual language regardless of the underlying agent.

---

## 9. Actionable Suggestions

1. **Instrument every agent loop with a minimal lifecycle event set** (start, tool, permission, stop).  
   Impact: Enables every downstream HUD without further agent changes.

2. **Prefer sticky statuslines over full-screen takeovers** for long-running sessions.  
   Impact: Preserves conversation history and reduces cognitive load.

3. **Drive terminal title and background color from the same stage machine.**  
   Impact: Peripheral awareness even when the window is unfocused.

4. **Cache transcript offsets and use mtime checks** so tailers remain cheap.  
   Impact: Sub-100 ms update latency on large history files.

5. **Normalize event schemas across Claude, Codex, and Gemini** inside any multi-agent board.  
   Impact: One renderer, three providers.

6. **Expose a confidence label** next to every numeric metric.  
   Impact: Operators trust the numbers.

7. **Keep the primary agent loop free of HUD rendering work.**  
   Impact: No additional latency or race conditions inside the model turn.

8. **Support both single-line and multi-line modes** so the same tool works in statusline slots and dedicated panes.  
   Impact: Flexible deployment.

9. **Document the exact OSC and DECSTBM sequences** used by the renderer.  
   Impact: Portability across terminal emulators.

10. **Provide a dry-run / offline mode** that replays a recorded JSONL session into the HUD.  
    Impact: Deterministic testing and demos.

---

## 10. Implementation Roadmap

### Phase 0 — Event Capture (1–2 days)
- Confirm which hooks or log files each target agent already emits.
- Write a minimal parser for the three JSONL formats.
- Emit a unified internal event stream.

### Phase 1 — Single-Line Status (2–3 days)
- Implement a DECSTBM or statusline-hook renderer.
- Show model, context bar, git branch, and session timer.
- Validate on Claude Code first (richest native support).

### Phase 2 — Activity Feed (2–3 days)
- Parse tool and subagent events.
- Render running / completed tool summaries.
- Add spinner glyphs and elapsed timers.

### Phase 3 — Visual Stages (1–2 days)
- Map events to background colors and title icons.
- Support iTerm2, WezTerm, and Windows Terminal OSC sequences.

### Phase 4 — Multi-Agent Board (3–5 days)
- Aggregate signals from concurrent sessions.
- Surface which session is waiting for permission.
- Add confidence tags and last-updated timestamps.

### Phase 5 — Gemini-Native Integration (2–4 days)
- Explore ESM loader injection or official extension API.
- Fall back to stream-json or /stats polling when necessary.
- Align visual language with the Claude/Codex HUDs.

### Phase 6 — Hardening
- Resize handling, color-capability detection, zero-dependency fallback.
- Performance budget: < 5 ms of CPU per update on a 10 k-line transcript.
- Packaging as both a standalone binary and a Claude/Gemini extension.

---

## 11. Text Architecture Diagram

```
User Prompt
     |
     v
+---------------------+
|  Agent Loop Core    |  (Gemini / Claude / Codex)
|  - model call       |
|  - tool execution   |
|  - permission gate  |
+----------+----------+
           |
           | lifecycle events
           | (hooks / JSONL / telemetry)
           v
+----------+----------+     +------------------+
|  Event Normalizer   |---->|  Stage Machine   |
+----------+----------+     +--------+---------+
           |                         |
           |                         | colors / titles
           v                         v
+----------+----------+     +------------------+
|  Status Renderer    |     |  Terminal OSC /  |
|  (sticky / pane)    |     |  DECSTBM writes  |
+----------+----------+     +------------------+
           |
           v
   Operator sees:
   - context meter
   - tool activity
   - permission state
   - multi-session board
```

---

## 12. Case Studies

### 12.1 gemini-cli-hud
Bottom-sticky bar injected via extension hooks. Uses DECSTBM, shows context, cost, tools, and GEMINI.md counts. Demonstrates that a polished HUD is possible even without a first-class statusline API.

### 12.2 claude-hud / coder-hud
Native statusline consumers for Claude Code with Codex and Gemini adapters. Multi-line mode surfaces tools, agents, and todos. Illustrates the value of a unified internal model.

### 12.3 VisualHUD / TAVS
Lifecycle-hook engines that change background color and tab title. Minimal code, maximum peripheral signal. Ideal for operators who run many parallel agent terminals.

### 12.4 ConsoleAgentHUD
Full-pane dashboard that tails Claude and Codex JSONL. Adds context heatmaps and git status. Shows the upper bound of what a dedicated monitoring pane can deliver.

---

## 13. Common Pitfalls

1. Blocking the agent loop while rendering status.
2. Writing to the main scroll region and fighting the agent’s own Ink/curses buffer.
3. Assuming every terminal supports truecolor or DECSTBM.
4. Parsing incomplete JSONL lines during a concurrent write.
5. Ignoring session_id and mixing state from parallel instances.
6. Over-updating (more than ~10 Hz) and causing terminal lag.
7. Hard-coding model context sizes instead of reading them from telemetry.
8. Failing to restore the terminal state on exit or crash.
9. Treating estimated token counts as authoritative without a confidence label.
10. Building a Gemini-only or Claude-only tool instead of a multi-provider adapter.

---

## 14. Future Directions

- Official statusline APIs in Gemini CLI comparable to Claude Code.
- Standardized CloudEvents or JSON Schema for agent lifecycle events.
- Hardware-accelerated terminal protocols that allow richer HUD graphics without flicker.
- Collaborative multi-user boards that aggregate agents across machines.
- Automatic confidence scoring of every metric based on its provenance.
- Integration of rate-limit and quota data into the same sticky surface that already shows context and tools.

---

## 15. Conclusion

Synchronous agent loops no longer need to be opaque. The combination of lifecycle hooks, transcript JSONL, dynamic terminal titles, sticky statuslines, and visual stage engines gives operators continuous, low-latency feedback while the agent works. Gemini CLI already ships strong first-party title and progress surfaces and is rapidly growing an extension ecosystem; Claude Code and Codex supply the richest hook and log surfaces for third-party HUDs.

The winning architecture for 2026 is a thin, synchronous (or near-synchronous) status renderer that consumes normalized events and writes only to reserved terminal regions or external panes. When that renderer is paired with a multi-provider normalizer, a single tool can present a coherent operational picture across every major CLI coding agent.

Teams that instrument their loops, expose clean events, and adopt sticky or peripheral feedback will reduce context-switching cost and make multi-agent workflows practical at scale.

---

## Appendix A — Minimal Hook Skeleton (Claude / Codex style)

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "~/.local/bin/agent-hud report working",
            "async": true
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "~/.local/bin/agent-hud report done",
            "async": true
          }
        ]
      }
    ],
    "Notification": [
      {
        "matcher": "permission_prompt|idle_prompt",
        "hooks": [
          {
            "type": "command",
            "command": "~/.local/bin/agent-hud report needs_you",
            "async": true
          }
        ]
      }
    ]
  }
}
```

---

## Appendix B — DECSTBM Sticky Write Pseudocode

```
rows, cols = get_terminal_size()
status_height = 2
# reserve bottom rows
print(f"\033[1;{rows - status_height}r", end="")
# move to first status row
print(f"\033[{rows - status_height + 1};1H", end="")
# clear and write
print("\033[2K" + status_line_1)
print("\033[2K" + status_line_2, end="")
# restore scroll region and cursor later on exit
```

---

## Appendix C — Unified Event Shape (illustrative)

```json
{
  "ts": 1733012345.678,
  "provider": "gemini|claude|codex",
  "session_id": "abc-123",
  "type": "tool_start|tool_end|permission|turn_start|turn_end|subagent",
  "model": "gemini-3-flash",
  "tool": "Read",
  "target": "src/auth.ts",
  "status": "running|ok|error",
  "tokens_in": 42000,
  "tokens_out": 1200,
  "elapsed_ms": 340
}
```

---

## Appendix D — Provider Capability Matrix (2026-11)

| Capability              | Gemini CLI          | Claude Code         | Codex CLI           |
|-------------------------|---------------------|---------------------|---------------------|
| Native dynamic title    | Yes                 | Limited             | Limited             |
| Native statusline hook  | Emerging / extension| Yes                 | Via notify / pane   |
| Rich hook events        | Extension surface   | ~33 events          | Growing             |
| Transcript JSONL        | Stream-json option  | Yes                 | Yes                 |
| Context meter           | Native border + HUD | Via HUD             | Via HUD             |
| Subagent progress UI    | Native components   | Via transcript HUD  | Via transcript HUD  |
| Background color stages | Via external engine | Via external engine | Via external engine |

---

**End of Part 2**

This report deliberately avoids re-covering the general terminal-HUD architecture, function-based rendering, or Python/Bash foundations detailed in Part 1. It focuses exclusively on the synchronous agent-loop feedback problem and the concrete delivery mechanisms used by Gemini CLI, Claude Code, Codex, and the surrounding HUD ecosystem.
