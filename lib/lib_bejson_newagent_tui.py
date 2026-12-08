"""
Library:        lib_bejson_newagent_tui.py
Family:         NewAgent
Description:    TUI rendering, tri-color HUD, agent command pills, and session statistics.
Version:        1.4.0
Date:           2026-11-24
Author:         Elton Boehnen — boehnenelton2024@gmail.com
RELATIONAL_ID:  e1cb8381-d834-4d9a-a6cd-eeb5693ef592
"""

import html
import os
import re
import textwrap
from dataclasses import dataclass

VERSION = "1.4.0"


class C:
    RESET     = "\033[0m"
    BOLD      = "\033[1m"
    DIM       = "\033[2m"
    BLACK     = "\033[38;2;0;0;0m"
    BLACK_B   = "\033[1;38;2;0;0;0m"
    WHITE     = "\033[97m"
    WHITE_B   = "\033[1;97m"
    WHITE_DIM = "\033[2;97m"
    WHITE_BG  = "\033[48;2;255;255;255m"
    RED       = "\033[38;2;222;38;38m"
    RED_B     = "\033[1;38;2;222;38;38m"
    RED_BG    = "\033[48;2;222;38;38m"
    YELLOW    = "\033[38;2;240;185;11m"
    YELLOW_BG = "\033[48;2;240;185;11m"

    @staticmethod
    def strip(s: str) -> str:
        return re.sub(r"\033\[[^m]*m", "", s)


@dataclass
class ExecResult:
    action_type: str
    source: str
    output: str
    exit_code: int = 0
    cmd: str = ""


@dataclass
class SessionStats:
    turns: int = 0
    turns_sent: int = 0
    execs: int = 0
    key_slot: int = 0
    key_total: int = 0
    engine: str = "rest"
    input_tokens: int = 0
    output_tokens: int = 0


_ACTION_TAG_NAMES = (
    r"exec|read_file|write_file|edit_file|list_dir|tree_view|make_dir|delete_file|"
    r"copy_file|diff_file|restore_file|http_get|find_files|search_text|fuzzy_find|env_get|"
    r"checkpoint|checklist_create|checklist_check|checklist_add|checklist_view|"
    r"html_report|html_report_append|project_log|request_continue|"
    r"bejson_fields|bejson_add_field|bejson_delete_field|bejson_create_record|"
    r"bejson_delete_record|bejson_set_value|bejson_columns|bejson_create|context_set|"
    r"exec_bg|task_status|task_kill|task_list|job_task_done|agy_skill"
)

_ACTION_REGEX = re.compile(
    rf"<({_ACTION_TAG_NAMES})(?:\s+([^>]*?))?(?<!/)>(.*?)</\1>|"
    rf"<({_ACTION_TAG_NAMES})(?:\s+([^>]*?))?\s*/>",
    flags=re.DOTALL | re.IGNORECASE,
)

_RESULT_BLOCK_REGEX = re.compile(
    r"<(\w+)_result(?:\s+[^>]*?)?>(.*?)</\1_result>",
    flags=re.DOTALL | re.IGNORECASE,
)


def get_term_width() -> int:
    try:
        return os.get_terminal_size().columns
    except OSError:
        return 80


def truncate_string(s: str, max_len: int) -> str:
    s = " ".join(s.replace("\r", " ").replace("\n", " ").split())
    if max_len <= 1:
        return s[:max(0, max_len)]
    return s if len(s) <= max_len else s[:max_len - 1] + "…"


def wrap_and_cap(text: str, width: int, max_lines: int = 8) -> list[str]:
    """Word-wrap text to `width` columns, capped at `max_lines` lines total."""
    width = max(width, 10)
    lines: list[str] = []
    for para in text.splitlines() or [""]:
        wrapped = textwrap.wrap(para, width=width) or [""]
        lines.extend(wrapped)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        lines[-1] = (last[:width - 1] + "…") if len(last) >= width else (last + " …")
    return lines


def is_action_result_message(msg: dict) -> bool:
    """
    Return True if a history entry is an automated <*_result> payload sent back
    to the model after executing agent actions (not a real human user prompt).
    """
    if not isinstance(msg, dict):
        return False
    if msg.get("_origin") == "agent_exec":
        return True
    if msg.get("role") != "user":
        return False
    content = (msg.get("content") or "").strip()
    if not content:
        return False
    if not _RESULT_BLOCK_REGEX.search(content):
        return False
    remainder = _RESULT_BLOCK_REGEX.sub("", content).strip()
    return remainder == ""


def format_action_preview(action_dict: dict) -> tuple[str, str]:
    """Convert a parsed action dict from actions.parse_actions() into (tag, summary)."""
    tag = str(action_dict.get("tag", "action")).lower()
    attrs = action_dict.get("attrs") or {}
    content = (action_dict.get("content") or "").strip()

    if tag in ("exec", "exec_bg"):
        summary = content or attrs.get("cmd", "")
    elif attrs:
        parts = []
        for k in ("path", "src", "dest", "url", "query", "pattern", "label", "name", "id"):
            if k in attrs and attrs[k]:
                parts.append(f"{k}={attrs[k]}")
        if not parts:
            parts = [f"{k}={v}" for k, v in attrs.items() if v]
        summary = " ".join(parts)
        if content and tag not in ("write_file", "edit_file"):
            first_line = content.splitlines()[0].strip()
            if first_line:
                summary = f"{summary} :: {first_line}" if summary else first_line
    else:
        summary = content.splitlines()[0].strip() if content else ""

    return tag, html.unescape(summary)


def parse_display_segments(text: str) -> tuple[str, list[tuple[str, str]]]:
    """
    Split a model response into:
      - prose: clean human-readable narration (no raw XML tags)
      - actions: list of (tag, summary) tuples for distinct color-coded rendering
    """
    if not text:
        return "", []

    speak_blocks = [
        html.unescape(s.strip())
        for s in re.findall(r"<speak>(.*?)</speak>", text, flags=re.DOTALL | re.IGNORECASE)
        if s.strip()
    ]

    parsed_actions: list[tuple[str, str]] = []
    for m in _ACTION_REGEX.finditer(text):
        tag = (m.group(1) or m.group(4) or "").lower()
        attrs_raw = (m.group(2) or m.group(5) or "").strip()
        body = html.unescape((m.group(3) or "").strip())

        if tag in ("exec", "exec_bg"):
            summary = body
        else:
            attrs = dict(re.findall(r'([a-zA-Z_]+)="([^"]*)"', attrs_raw))
            summary_parts = [f"{k}={html.unescape(v)}" for k, v in attrs.items() if v]
            summary = " ".join(summary_parts)
            if body and tag not in ("write_file", "edit_file"):
                first = body.splitlines()[0].strip()
                if first:
                    summary = f"{summary} :: {first}" if summary else first
            elif not summary and body:
                summary = body.splitlines()[0].strip()

        parsed_actions.append((tag, summary))

    if speak_blocks:
        prose = "\n".join(speak_blocks)
    else:
        prose = re.sub(r"<[^>]+>.*?</[^>]+>|<[^>]+/?>", "", text, flags=re.DOTALL).strip()
        prose = html.unescape(prose)

    return prose, parsed_actions


def clean_display_tags(text: str, show_commands: bool = True) -> str:
    """
    Backwards-compatible plain-text extractor for callers outside refresh_ui().
    Never emits raw <exec> XML wrappers.
    """
    result_blocks = _RESULT_BLOCK_REGEX.findall(text or "")
    if result_blocks:
        if not show_commands:
            return ""
        formatted_res = []
        for tag, content in result_blocks:
            first_line = content.strip().splitlines()[0] if content.strip() else "(empty)"
            formatted_res.append(f"[{tag}_result] {first_line}")
        return "\n".join(formatted_res)

    prose, actions = parse_display_segments(text or "")
    if not show_commands:
        if prose:
            return prose
        return "[actions executed]" if actions else ""

    lines = []
    if prose:
        lines.append(prose)
    for tag, summary in actions:
        lines.append(f"[AGENT {tag.upper()}] {summary}".strip())
    return "\n".join(lines)


def _fmt_tokens(input_tok: int, output_tok: int) -> str:
    """Format token usage for the header bar. Returns empty string if both are zero."""
    if not input_tok and not output_tok:
        return ""

    def _abbr(n: int) -> str:
        return f"{n / 1000:.1f}k" if n >= 1000 else str(n)

    return f" ↑{_abbr(input_tok)} ↓{_abbr(output_tok)}"


def _render_agent_command_pill(tag: str, summary: str, width: int) -> str:
    """
    Render a single agent-triggered command pill using strict tri-color rules:
      - White bold text on #DE2626 red badge (AGENT)
      - Black bold text on #FFFFFF white badge (TAG)
      - Bold white command text on black terminal background
    """
    tag_upper = tag.upper()
    prefix_vis_len = 2 + len(" AGENT ") + 1 + len(f" {tag_upper} ") + 1
    cmd_budget = max(width - prefix_vis_len, 12)
    cmd_text = truncate_string(summary, cmd_budget) if summary else "(no args)"
    return (
        f"  {C.RED_BG}{C.WHITE_B} AGENT {C.RESET}"
        f" {C.WHITE_BG}{C.BLACK_B} {tag_upper} {C.RESET}"
        f" {C.WHITE_B}{cmd_text}{C.RESET}"
    )


def _render_hud_command_strip(
    width: int,
    exec_results: list[ExecResult],
    active_command: tuple[str, str] | str = "",
) -> str:
    """
    Render a 1-line HUD telemetry strip directly beneath the red header bar.
    Shows either the live running command or the most recent completed action.
    """
    if active_command:
        if isinstance(active_command, tuple):
            tag, summary = active_command
        else:
            tag, summary = "EXEC", str(active_command)
        badge = f"{C.RED_BG}{C.WHITE_B} RUNNING {C.RESET} {C.WHITE_BG}{C.BLACK_B} {tag.upper()} {C.RESET}"
        right = f"{C.WHITE_DIM}[LIVE]{C.RESET}"
        used = 1 + len(C.strip(badge)) + 1 + len(C.strip(right)) + 1
        cmd_str = truncate_string(summary, max(width - used, 10))
        pad = max(1, width - used - len(cmd_str))
        return f" {badge} {C.WHITE_B}{cmd_str}{C.RESET}{' ' * pad}{right}"

    if exec_results:
        last = exec_results[-1]
        ok = last.exit_code == 0
        state_badge = (
            f"{C.WHITE_BG}{C.BLACK_B} LAST OK {C.RESET}"
            if ok
            else f"{C.RED_BG}{C.WHITE_B} ERR:{last.exit_code} {C.RESET}"
        )
        tag_str = last.action_type.upper()
        cmd_src = last.cmd or last.source or "(none)"
        right = f"{C.WHITE_DIM}[{len(exec_results)} run{'s' if len(exec_results) != 1 else ''}]{C.RESET}"
        lead = f" {state_badge} {C.WHITE_B}{tag_str}{C.RESET}{C.WHITE_DIM} │ {C.RESET}"
        used = len(C.strip(lead)) + len(C.strip(right)) + 1
        cmd_str = truncate_string(cmd_src, max(width - used, 10))
        pad = max(1, width - used - len(cmd_str))
        return f"{lead}{C.WHITE}{cmd_str}{C.RESET}{' ' * pad}{right}"

    return ""


def refresh_ui(
    *,
    history: list[dict],
    exec_results: list[ExecResult],
    stats: SessionStats,
    cwd: str,
    status: str = "",
    history_rows: int = 6,
    dryrun: bool = False,
    input_mode: int = 0,
    agent_version: str = "",
    context_bloat: bool = False,
    show_outgoing_prompts: bool = True,
    show_response_commands: bool = True,
    active_command: tuple[str, str] | str = "",
) -> None:
    width = get_term_width()
    bar = "═" * width
    thin_bar = "─" * width

    # ── Clear terminal ──────────────────────────────────────────────────────────
    print("\033[2J\033[H", end="")

    # ── Header bar (White on #DE2626 Red) ──────────────────────────────────────
    ver = agent_version or VERSION
    engine_badge = f"[{stats.engine.upper()}]"
    badges = ""
    if dryrun:
        badges += f" {C.WHITE_BG}{C.BLACK_B}[DRYRUN]{C.RESET}{C.RED_BG}{C.WHITE_B}"
    if context_bloat:
        badges += f" {C.WHITE_BG}{C.RED_B}[CTX BLOAT]{C.RESET}{C.RED_BG}{C.WHITE_B}"
    if input_mode == 1:
        badges += " [STT]"
    elif input_mode == 2:
        badges += " [DLG]"

    token_info = _fmt_tokens(stats.input_tokens, stats.output_tokens)

    left  = f" NewAgent v{ver} {engine_badge}{badges}"
    right = f"T:{stats.turns} E:{stats.execs} K:{stats.key_slot}/{stats.key_total}{token_info} "

    left_visible  = C.strip(left)
    right_visible = C.strip(right)
    pad = max(0, width - len(left_visible) - len(right_visible))

    print(f"{C.RED_BG}{C.WHITE_B}{left}{' ' * pad}{right}{C.RESET}")

    # ── HUD Command Strip (live running or last agent action) ──────────────────
    hud_strip = _render_hud_command_strip(width, exec_results, active_command=active_command)
    if hud_strip:
        print(hud_strip)
    print(f"{C.WHITE_DIM}{bar}{C.RESET}")

    # ── History panel (skip system <*_result> turns so [YOU] never echoes agent cmds) ──
    renderable: list[dict] = [
        msg for msg in history
        if not is_action_result_message(msg)
    ]

    max_entries = history_rows * 2
    visible = renderable[-max_entries:]

    if not visible:
        print(f"{C.WHITE_DIM}  (no history){C.RESET}")
    else:
        content_width = max(width - 2, 20)
        last_idx = len(visible) - 1
        for idx, msg in enumerate(visible):
            role = msg.get("role", "")
            ts = msg.get("_ts", "")
            raw = msg.get("content", "")

            if role == "user":
                is_pending_outgoing = (idx == last_idx)
                if is_pending_outgoing and not show_outgoing_prompts:
                    continue
                outgoing_tag = f" {C.WHITE_BG}{C.BLACK_B} SENDING {C.RESET}" if is_pending_outgoing else ""
                print(f"{C.WHITE_DIM}{ts} {C.RESET}{C.WHITE_B}[YOU]{C.RESET}{outgoing_tag}")
                for line in wrap_and_cap(raw.strip(), content_width, max_lines=8):
                    print(f"  {C.WHITE}{line}{C.RESET}")
                print()
            else:
                prose, actions = parse_display_segments(raw)
                print(f"{C.WHITE_DIM}{ts} {C.RESET}{C.RED_B}[GEMINI]{C.RESET}")
                if prose:
                    for line in wrap_and_cap(prose, content_width, max_lines=8):
                        print(f"  {C.WHITE}{line}{C.RESET}")
                if show_response_commands and actions:
                    for tag, summary in actions:
                        print(_render_agent_command_pill(tag, summary, width))
                elif not prose and actions:
                    print(f"  {C.WHITE_DIM}[{len(actions)} agent action(s) hidden]{C.RESET}")
                print()

    # ── Exec output panel ──────────────────────────────────────────────────────
    if exec_results:
        recent = exec_results[-6:]
        panel_title = f" AGENT EXEC ({len(exec_results)}) "
        rule_fill = max(0, width - len(panel_title) - 2)
        print(
            f"{C.WHITE_DIM}──{C.RESET}"
            f"{C.WHITE_BG}{C.BLACK_B}{panel_title}{C.RESET}"
            f"{C.WHITE_DIM}{'─' * rule_fill}{C.RESET}"
        )
        for idx, r in enumerate(recent):
            is_latest = (idx == len(recent) - 1)
            icon = f"{C.WHITE_B}✓{C.RESET}" if r.exit_code == 0 else f"{C.RED_B}✗{C.RESET}"
            tag_label = r.action_type.upper()
            src = truncate_string(r.cmd or r.source, max(width - len(tag_label) - 10, 16))
            print(f"  {icon} {C.WHITE_B}{tag_label}{C.RESET}  {C.WHITE_DIM}{src}{C.RESET}")
            line_cap = 6 if is_latest else 3
            if r.output and r.output.strip():
                for line in wrap_and_cap(r.output, max(width - 8, 16), max_lines=line_cap):
                    print(f"      {C.WHITE_DIM}{line}{C.RESET}")

    # ── CWD & status bar ───────────────────────────────────────────────────────
    print(f"{C.WHITE_DIM}{bar}{C.RESET}")
    if status:
        if status.lower().startswith(("api error", "error", "message failed")):
            print(f"  {C.RED_BG}{C.WHITE_B} ERR {C.RESET} {C.WHITE_B}{status}{C.RESET}")
        else:
            print(f"  {C.WHITE_DIM}{status}{C.RESET}")
    print(f"  {C.WHITE_BG}{C.BLACK_B} DIR {C.RESET} {C.WHITE_B}{cwd}{C.RESET}")
    print(f"{C.WHITE_DIM}{thin_bar}{C.RESET}")
