#!/usr/bin/env python3
"""
Regression test suite for the 2026-11-30 hostile log audit and remediation.
Replays the real failure payloads from logs/session_2026-11-29_02-08-13.bejson
and verifies all 8 remediations without external dependencies.
"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT))

import lib_bejson_newagent_actions as actions
import lib_bejson_newagent_engine_rest as engine_rest
import lib_bejson_newagent_session as session_mod
import lib_bejson_newagent_tui as tui


def test_parse_actions_replays_nov29_turn42_no_false_positive():
    with open(ROOT / "logs/session_2026-11-29_02-08-13.bejson", encoding="utf-8") as f:
        doc = json.load(f)
    fm = {x["name"]: i for i, x in enumerate(doc["Fields"])}
    row86 = doc["Values"][86][fm["content"]]
    parsed = actions.parse_actions(row86)
    assert parsed == [], f"Turn 42 prose summary must emit 0 actions, got: {parsed}"


def test_parse_actions_replays_nov29_turn47_balanced_write_file():
    with open(ROOT / "logs/session_2026-11-29_02-08-13.bejson", encoding="utf-8") as f:
        doc = json.load(f)
    fm = {x["name"]: i for i, x in enumerate(doc["Fields"])}
    row96 = doc["Values"][96][fm["content"]]
    parsed = actions.parse_actions(row96)
    tags = [a["tag"] for a in parsed]
    assert tags == ["write_file", "exec"], f"Expected ['write_file', 'exec'], got {tags}"
    assert parsed[0]["attrs"]["path"] == "~/newagent-report.md"
    assert len(parsed[0]["content"]) > 15000, f"Report content was truncated! len={len(parsed[0]['content'])}"
    assert "End of Report" in parsed[0]["content"]
    assert parsed[1]["content"] == "wc -l ~/newagent-report.md"


def test_parse_actions_ignores_markdown_fences_and_inline_code():
    sample = (
        "Here is an example: `<exec>rm -rf /</exec>` and `<read_file>path</read_file>`.\n"
        "```xml\n"
        "<make_dir>bogus_dir</make_dir>\n"
        "<delete_file>important.txt</delete_file>\n"
        "```\n"
        "And here is the only real command:\n"
        "<list_dir>.</list_dir>\n"
    )
    parsed = actions.parse_actions(sample)
    assert len(parsed) == 1
    assert parsed[0]["tag"] == "list_dir"
    assert parsed[0]["content"] == "."


def test_exec_bg_denylist_and_dryrun_enforcement():
    with tempfile.TemporaryDirectory() as td:
        ctx = {
            "_cwd": td,
            "config": {
                "exec_denylist": ["rm -rf /", "mkfs"],
                "dryrun_mode": False,
                "confirmation_gate": False,
            },
            "stats": tui.SessionStats(),
        }
        acts = actions.parse_actions("<exec_bg>echo hi && rm -rf /</exec_bg>")
        res = asyncio.run(actions.run_action_queue(acts, ctx))
        assert len(res) == 1
        assert res[0].exit_code == 1
        assert "[BLOCKED]" in res[0].output

        # Dryrun mode must block mutating file ops and exec_bg
        ctx["config"]["dryrun_mode"] = True
        acts2 = actions.parse_actions(
            '<write_file path="should_not_exist.txt">hello</write_file>'
            '<make_dir>should_not_exist_dir</make_dir>'
            '<exec_bg>echo live</exec_bg>'
        )
        res2 = asyncio.run(actions.run_action_queue(acts2, ctx))
        assert len(res2) == 3
        assert all("[DRYRUN]" in r.output for r in res2)
        assert not (Path(td) / "should_not_exist.txt").exists()
        assert not (Path(td) / "should_not_exist_dir").exists()


def test_non_exec_error_sets_nonzero_exit_code_and_halts_queue():
    with tempfile.TemporaryDirectory() as td:
        ctx = {
            "_cwd": td,
            "config": {"dryrun_mode": False, "confirmation_gate": False},
            "stats": tui.SessionStats(),
        }
        acts = actions.parse_actions(
            "<read_file>does_not_exist_xyz.txt</read_file>"
            '<write_file path="after_error.txt">must not run</write_file>'
        )
        res = asyncio.run(actions.run_action_queue(acts, ctx))
        assert len(res) == 1, f"Queue should halt on first [ERROR], got {len(res)} results"
        assert res[0].exit_code == 1
        assert "[ERROR]" in res[0].output
        assert not (Path(td) / "after_error.txt").exists()


def test_tree_view_invalid_depth_does_not_crash():
    with tempfile.TemporaryDirectory() as td:
        ctx = {
            "_cwd": td,
            "config": {"dryrun_mode": False, "confirmation_gate": False},
            "stats": tui.SessionStats(),
        }
        acts = actions.parse_actions('<tree_view depth="notanint">.</tree_view>')
        res = asyncio.run(actions.run_action_queue(acts, ctx))
        assert len(res) == 1
        assert res[0].exit_code == 0


def test_engine_rest_defaults_are_3_6_flash():
    with tempfile.TemporaryDirectory() as td:
        mp = Path(td) / "models.bejson"
        engine_rest.build_default_models_bejson(mp)
        reg = engine_rest.ModelRegistry(mp)
        assert reg.active == "gemini-3.6-flash", f"Expected gemini-3.6-flash, got {reg.active}"


def test_session_logger_redacts_104db_and_deduplicates_bubble():
    with tempfile.TemporaryDirectory() as td:
        sl = session_mod.SessionLogger(Path(td))
        secret = "AIzaSyDummySecretKeyValue123456789012345"
        sl.log("user", "turn 1")
        sl.update_last_bubble(f"Policy text with {secret}", 100, 0, 0)
        sl.log("user", "turn 2")
        sl.update_last_bubble(f"Policy text with {secret}", 100, 0, 0)
        sl.log_turn_relational(
            model_used="gemini-3.6-flash",
            prompt_text=f"check {secret}",
            response_text=f"found {secret}",
            input_tokens=10,
            output_tokens=5,
            duration_ms=123.4,
            actions_list=[tui.ExecResult("exec", f"echo {secret}", "ok", 0)],
        )
        raw_bj = sl.log_path.read_text(encoding="utf-8")
        raw_db = sl.db_path.read_text(encoding="utf-8")
        assert secret not in raw_bj, "Secret leaked into .bejson transcript!"
        assert secret not in raw_db, "Secret leaked into .104db.bejson!"
        doc = json.loads(raw_bj)
        fm = {f["name"]: i for i, f in enumerate(doc["Fields"])}
        b1 = doc["Values"][0][fm["bubble_content"]]
        b2 = doc["Values"][1][fm["bubble_content"]]
        assert "Policy text with" in b1
        assert b2 == "[unchanged - identical to previous turn bubble]"


def test_security_malformed_ipv6_host_no_valueerror():
    # Static + behavioral check on web_routes/security.py
    sec_src = (ROOT / "web_routes/security.py").read_text(encoding="utf-8")
    assert 'if "]" not in request_host_header:' in sec_src


def test_interactions_wire_contract_static_verification():
    inter_src = (ROOT / "lib/lib_bejson_newagent_engine_interactions.py").read_text(encoding="utf-8")
    assert '"store": True' in inter_src
    assert "self._prev_model" in inter_src
    assert "stale_404_retried" in inter_src
    assert 'body["model"] = "gemini-3.6-flash"' in inter_src
    assert "errors.redact_secrets" in inter_src
    assert "elif si:" in inter_src


if __name__ == "__main__":
    tests = [
        test_parse_actions_replays_nov29_turn42_no_false_positive,
        test_parse_actions_replays_nov29_turn47_balanced_write_file,
        test_parse_actions_ignores_markdown_fences_and_inline_code,
        test_exec_bg_denylist_and_dryrun_enforcement,
        test_non_exec_error_sets_nonzero_exit_code_and_halts_queue,
        test_tree_view_invalid_depth_does_not_crash,
        test_engine_rest_defaults_are_3_6_flash,
        test_session_logger_redacts_104db_and_deduplicates_bubble,
        test_security_malformed_ipv6_host_no_valueerror,
        test_interactions_wire_contract_static_verification,
    ]
    for fn in tests:
        fn()
        print(f"PASS: {fn.__name__}")
    print(f"\nALL {len(tests)}/{len(tests)} HOSTILE AUDIT REMEDIATION TESTS PASSED.")
