"""
Tests for Semantic Keywords and Pointer Files Context Injection in NewAgent.
Validates:
1. resolve_triggered_action_path handles pointer files and pointer:// URIs.
2. chunk_skill_folder reads and chunks pointer files within character budgets.
3. Single-line pointer redirection ('pointer: <path>') resolves recursively.
4. scan_semantic_triggers and build_triggered_actions_section inject pointer file docs.
5. resolve_context_target resolves pointer files from Situational_Awareness and path/.
"""

import sys
import time
from pathlib import Path

REPO_ROOT_DIRECTORY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT_DIRECTORY / "lib"))

import lib_bejson_newagent_semantic_triggers as semantic_triggers_module
import lib_bejson_newagent_context_bubble as context_bubble_module


def test_resolve_triggered_action_pointer_file():
    action_target_path_string = "Context/Situational_Awareness/bejson_tool.md"
    resolved_pointer_file_path = semantic_triggers_module.resolve_triggered_action_path(
        action_target_path_string, project_root_path=REPO_ROOT_DIRECTORY
    )
    assert resolved_pointer_file_path is not None
    assert resolved_pointer_file_path.is_file()
    assert resolved_pointer_file_path.name == "bejson_tool.md"


def test_resolve_triggered_action_pointer_protocol():
    action_pointer_uri_string = "pointer://checklist_tool.md"
    resolved_pointer_file_path = semantic_triggers_module.resolve_triggered_action_path(
        action_pointer_uri_string, project_root_path=REPO_ROOT_DIRECTORY
    )
    assert resolved_pointer_file_path is not None
    assert resolved_pointer_file_path.is_file()
    assert resolved_pointer_file_path.name == "checklist_tool.md"


def test_chunk_pointer_file_direct():
    tool_file_path = REPO_ROOT_DIRECTORY / "Context" / "Situational_Awareness" / "init_tool.md"
    chunked_content_text = semantic_triggers_module.chunk_skill_folder(
        tool_file_path, budget_chars=2000
    )
    assert chunked_content_text is not None
    assert "Project Context & Ground Rules Tool" in chunked_content_text
    assert "context_set" in chunked_content_text


def test_chunk_pointer_redirection_file():
    pointer_redirection_file_path = REPO_ROOT_DIRECTORY / "path" / "bejson_pointer.md"
    chunked_content_text = semantic_triggers_module.chunk_skill_folder(
        pointer_redirection_file_path, budget_chars=2000
    )
    assert chunked_content_text is not None
    assert "BEJSON Action Tags" in chunked_content_text
    assert "bejson_create" in chunked_content_text


def test_semantic_trigger_fires_and_injects_pointer_file():
    triggers_file_path = REPO_ROOT_DIRECTORY / "config" / "semantic_triggers.bejson"
    cooldown_state_map: dict[str, float] = {}
    current_timestamp_float = time.time()

    scan_result_list = semantic_triggers_module.scan_semantic_triggers(
        user_message_text="Please use bejson create and set value action tags",
        semantic_triggers_path=triggers_file_path,
        cooldown_state=cooldown_state_map,
        now_timestamp=current_timestamp_float,
        global_default_cooldown_seconds=300,
    )

    fired_trigger_names_list = [
        trigger_result_item["trigger_name"]
        for trigger_result_item in scan_result_list
        if trigger_result_item["fired"]
    ]
    assert "BEJSON Action Tags Tool" in fired_trigger_names_list

    actions_section_text, actions_chars_used = semantic_triggers_module.build_triggered_actions_section(
        scan_result_list, budget_chars=8000
    )
    assert actions_chars_used > 0
    assert "Triggered: BEJSON Action Tags Tool" in actions_section_text
    assert "<bejson_create" in actions_section_text


def test_semantic_trigger_negative_condition_blocks_pointer_file():
    triggers_file_path = REPO_ROOT_DIRECTORY / "config" / "semantic_triggers.bejson"
    cooldown_state_map: dict[str, float] = {}
    current_timestamp_float = time.time()

    scan_result_list = semantic_triggers_module.scan_semantic_triggers(
        user_message_text="Please create record in sqlite database table",
        semantic_triggers_path=triggers_file_path,
        cooldown_state=cooldown_state_map,
        now_timestamp=current_timestamp_float,
        global_default_cooldown_seconds=300,
    )

    bejson_tool_result_entry = next(
        (
            trigger_candidate_dict
            for trigger_candidate_dict in scan_result_list
            if trigger_candidate_dict["trigger_name"] == "BEJSON Action Tags Tool"
        ),
        None,
    )
    assert bejson_tool_result_entry is not None
    assert not bejson_tool_result_entry["fired"]
    assert "sqlite" in bejson_tool_result_entry["evaluation"]["matched_negative"]


def test_resolve_context_target_situational_and_path():
    situational_directory_path = REPO_ROOT_DIRECTORY / "Context" / "Situational_Awareness"
    content_direct_text = context_bubble_module.resolve_context_target(
        "search_tool.md", situational_directory_path
    )
    assert content_direct_text is not None
    assert "Codebase Search & Inspection Tools" in content_direct_text

    content_pointer_text = context_bubble_module.resolve_context_target(
        "search_pointer.md", situational_directory_path
    )
    assert content_pointer_text is not None
    assert "Codebase Search & Inspection Tools" in content_pointer_text
