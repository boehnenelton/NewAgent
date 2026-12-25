"""
Library:        lib_bejson_newagent_engine_rest.py
Family:         NewAgent
Description:    REST API prompter with rotating key and cooldown registry.
                Key/model/cooldown registries routed through the canonical
                Core BEJSON library (atomic write + validation + field-map
                access) instead of hand-rolled json.load/dump.
Version:        1.27.0
Date:           2026-11-30
Author:         Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton
RELATIONAL_ID:  aaf35fbc-713c-4814-aae1-6031113a7c2f

CHANGELOG:
- 1.26.0 (2026-10-17): Policy §7.3 remediation — removed redundant `print()` in
  `sync_keys_from_env_sources()` (`logger.warning` already logs to stderr and `agent.py`
  records the full diagnostic into the session transcript).
- 1.25.0 (2026-10-16): Key caches (config/keys*.bejson) no longer hold plaintext secrets. Rows store
  "ENV:<var_name>"; real values are resolved from secureenv_file.json on every load and live in memory only.
  Legacy plaintext caches are rewritten on first load (scrub_key_file). Rotated keys (value no longer matches
  the row key_hash) load as unusable placeholders and sync adds the new key as a fresh row.
- 1.24.0 (2026-10-16): OpenRouter request no longer sends Gemini-only `include_thoughts`; sends
  reasoning={'exclude': True} instead. New _strip_inline_reasoning() applied to OpenRouter
  responses (removes <think> blocks / lone </think> leaks from message.content).
- 1.23.0 (2026-10-16): _parse_openai_compat_response() now coerces None content to ""
  and converts any structured message.tool_calls entries into <|tool_call_start|>...<|tool_call_end|>
  blocks so parse_actions() can execute them.
- 1.22.1 (2026-10-14): Removed hardcoded stale User-Agent version string from the OpenRouter catalog fetch.
- 1.22.0 (2026-10-14): sync_keys_from_env_file(): key ledger is authoritative -- active rows whose hash is flagged bad/revoked/leaked are deactivated on sync.
- 1.21.0 (2026-10-14): Added is_openrouter_free_model(), fetch_openrouter_free_models(),
  and sync_openrouter_free_models_to_catalog() matching CLI_AI's dynamic free-tier discovery
  logic (zero pricing prompt/completion and :free/-free suffixes).
- 1.20.0 (2026-10-14): Fixed provider key sync in _get_key_registry() to call
  sync_keys_from_env_sources() instead of sync_keys_from_env_file() on the non-existent
  legacy env_file_path. Updated PROVIDER_ENV_KEY_PREFIX["openrouter"] to "OPENROUTER_KEY_"
  for correct suffix sorting.
- 1.19.0 (2026-10-13): Audit remediation. (1) Provider error bodies are
  passed through errors.redact_secrets before logging/key_usage/last_error
  (Google echoes the full key in 'Consumer ...suspended' 403s). (2) New
  KeyRegistry.is_permanent_auth_failure(); a 401/403 saying the key is
  suspended/revoked/invalid deactivates it immediately instead of after 3
  strikes. Note: the audit's 'consecutive: 1' stall is agent.py's
  turn-level counter, not KeyRegistry._fail_counts; per-key counting in
  set_cooldown() was already correct (covered by new regression tests).
- 1.18.0 (2026-10-10): Integrated OpenRouter into PROVIDER_ADAPTERS.
  Rewrote KeyRegistry to track keys by SHA-256 hash instead of prefixes.
  Added key flagging (e.g. leaked, paid) and persistent ledger memory
  via lib_bejson_newagent_key_ledger.py.
- 1.17.1 (2026-09-29): Remediation pass, audit finding #10 (Cosmetic --
  positional indexing against an in-memory literal). The audit itself
  scored this LOW/cosmetic and only recommended fixing it "next time this
  file is touched for other reasons" -- it was, repeatedly, in 1.17.0.
  `known_profiles = {row[1]: row[6] for row in DEFAULT_MODEL_CATALOG}`
  now builds a name->index map from the existing _CATALOG_FIELDS schema
  (already defined 3 lines from DEFAULT_MODEL_CATALOG's own declaration)
  instead of bare literals 1/6. Verified: standalone check confirms
  gemini-3.5-flash-lite -> 'v3' and qwen3.6-35b -> 'legacy' still resolve
  correctly; py_compile clean.
- 1.17.0 (2026-09-18): Remediation pass -- CRITICAL fix, Elton's live
  report of keys "shooting out like a thousand a second" and getting
  rate-limited. Root cause confirmed against his real config/key_state.
  bejson (17 keys all landed on cooldown within a 44-second window):
  KeyRegistry.next_key(), when EVERY key was simultaneously on cooldown,
  fell through to returning the soonest-to-expire key IMMEDIATELY -- still
  on cooldown, guaranteed to fail. prompt()'s retry loop fired it with
  zero delay (the 429 branch never slept at all), so the loop hammered
  doomed requests back-to-back with no pacing, AND each hit incremented
  that key's fail_count, risking auto-deactivating perfectly healthy keys
  (AUTO_DEACTIVATE_THRESHOLD=3) purely for being least-bad during an
  all-keys-cooldown window. next_key() now waits for the soonest key's
  actual cooldown (capped at new NEXT_KEY_MAX_WAIT=30s) and only returns
  a key once it's genuinely available, or None if the wait would exceed
  the cap -- never fires a doomed request blind. prompt()'s "No API keys
  available" RuntimeError (misleading during a rate-limit episode, sent
  Elton chasing a config/env-sync bug for this before) now distinguishes
  "not configured" from "all cooling down, waited, still not ready".
  Also folds in audit finding #6 (fixed retry delay, not exponential
  backoff+jitter): new _backoff_delay() (full-jitter exponential, base
  NETWORK_ERROR_RETRY_DELAY=2s, capped NETWORK_ERROR_RETRY_MAX_DELAY=30s)
  replaces the flat 2s sleep on network-level failures. engine_interactions.
  py 's parallel next_key() call site (shares this same KeyRegistry) gets
  the same clearer error-message split. Verified: 3 standalone behavioral
  tests against the extracted next_key() logic -- short cooldown (waits
  the actual remaining time, returns the key), cooldown beyond the cap
  (returns None promptly, does not block ~999s), and a healthy key
  present (returns it immediately, zero wait, normal round-robin
  unaffected) -- all pass; py_compile clean on both touched files.
- 1.16.5 (2026-08-20): Audit follow-up on Elton's 1.16.4 fix (below).
  Regression-tested it directly: reproduced the exact multi-source scenario
  (secure file with 21 real keys + paths file with 0 GEMINI_KEY_* rows,
  matching Elton's actual device) and confirmed all 21 keys now survive.
  Also found and fixed a secondary issue while testing: total_added counts
  NEWLY added keys, not total active keys, so a fully-idempotent re-run
  (every key already synced, nothing new to add) still tripped the "Synced
  0 keys" alarm even though nothing was actually wrong -- misleading, not
  a correctness bug, but exactly the kind of noise that makes a real
  failure harder to spot. sync_keys_from_env_sources() now checks
  keys.bejson's actual current active-key count for key_prefix before
  firing the alarm; only fires when there are genuinely zero active keys
  for that prefix, not just zero newly-added ones this run. Verified: the
  original multi-source regression test still passes 21/21 after this
  change; a second idempotent call to sync_keys_from_env_sources no longer
  fires the alarm; a genuine zero-active-keys failure still fires it
  correctly; a real single-key revocation (removed from a non-empty
  source) still correctly drops the active count by exactly one.
- 1.16.4 (2026-08-20): Elton found and fixed the actual root cause of the
  whole env-sync-0-keys saga himself, in config/session audit work he did
  directly on his device: sync_keys_from_env_sources() (1.16.0, pkg073)
  calls sync_keys_from_env_file() once per resolved source in a loop. Each
  call's deactivate/reactivate pass (present since 2026-07-23, well before
  any of this migration work) used to be gated behind an early return on
  empty candidate_rows -- but that early return was removed in 1.16.3
  specifically so the new diagnostics param could report "0 matching rows"
  for that source. Removing it meant a source with ZERO matching
  GEMINI_KEY_* rows (Elton's real paths.json) now fell through into the
  deactivate loop and deactivated every key added by an EARLIER source in
  the same sync_keys_from_env_sources call (his real secureenv_file.json,
  with 21 genuine keys) -- because from that second source's narrow view,
  none of those 21 keys' values were present in ITS candidate list, so
  they looked revoked. Fix: wrapped the deactivate/reactivate block in
  `if candidate_rows:` so a source contributing zero candidates can never
  affect keys that came from a different source. This means the actual
  0-keys failure Elton was chasing across pkg075/081/082/084/085 was, by
  the time of 1.16.3, a regression I introduced myself while trying to
  improve the diagnostics for an EARLIER, different cause of the same
  symptom -- worth being direct about rather than glossing over.
- 1.16.3 (2026-08-20): Comparing Elton's PKG70 (worked -- old single
  env_file_path scheme) against his live PKG84 device state pinned the
  break to the migration window, and his live session log
  (session_2026-08-20_02-09-05) showed exactly why the pkg075/082
  diagnostics weren't enough: exists=True on BOTH resolved files, yet
  total_added still came back 0 -- proving a file existing isn't the same
  as it actually producing keys once opened, and the real per-file reason
  was only ever going to logger.warning() (stderr), never the session
  transcript. sync_keys_from_env_file() gained an optional diagnostics
  list param -- every "returning 0 for a substantive reason" branch
  (env_file not found, failed to load/parse, failed validate_bejson, or
  loaded+valid but zero rows actually match key_prefix with a non-empty
  value) now appends a plain-language explanation instead of only logging
  it. sync_keys_from_env_sources() now returns (total_added, detail)
  instead of a bare int -- checked all 3 call sites first and confirmed
  none of them captured the return value, so this doesn't break anything
  despite the prior version's docstring promising contract stability;
  agent.py now captures detail and logs it straight into the session
  transcript instead of recomputing only describe_env_sources() (which
  can't see per-file failure reasons at all). webagent.py/cliagent.py
  updated to the new 2-tuple return (neither has a SessionLogger to log
  detail into, so no further change needed there). Verified 4 scenarios
  end-to-end: nothing exists at all, exists+valid+zero-matching-rows
  (Elton's most likely actual case, given PKG70's old env_file.json
  demonstrably HAD real key values and the new split files may simply
  never have had them copied over), malformed JSON, and a real successful
  sync -- all report the correct specific reason, and a full
  SessionLogger round-trip confirms the exact per-file reason now lands in
  the transcript content, not just stderr.
- 1.16.2 (2026-08-19): The pkg075 WARNING-log diagnostic proved
  insufficient on Elton's actual device -- the failure recurred on pkg081,
  and his uploaded session_2026-08-18_15-21-53.md confirmed 0 keys / env:0
  again, but the diagnostic itself was nowhere in that file, because
  logger.warning() only ever reaches stderr, and he shares session .md
  files with me, not terminal scrollback. Added a plain print() alongside
  the existing logger.warning() as immediate belt-and-suspenders console
  visibility. The real fix is in agent.py -- see its own changelog -- which
  now bakes this same diagnostic into the session transcript itself once
  the logger exists, so it survives into the actual artifact that gets
  shared, not just whichever terminal happened to be watching at boot.
- 1.16.1 (2026-08-16): sync_keys_from_env_sources() now logs a WARNING
  via lib_bejson_newagent_env.describe_env_sources(config) whenever a sync
  run adds 0 keys, instead of failing silently and only surfacing as a
  generic "No API keys available for provider 'gemini'" several turns
  later when the key registry is actually used. Response to Elton's report
  of exactly that failure mode on a live device post-migration.
- 1.16.0 (2026-08-16): Added sync_keys_from_env_sources() -- thin wrapper
  that resolves the new split env_secure_file_path/env_paths_file_path
  (falling back to legacy env_file_path only if neither exists, via
  lib_bejson_newagent_env.resolve_env_bejson_sources) and calls the
  existing sync_keys_from_env_file() once per resolved source, summing
  added counts. sync_keys_from_env_file() itself is untouched -- still
  single-file, still the same dedupe/deactivate/reactivate contract --
  callers (webagent.py, agent.py, cliagent.py) now call the new wrapper
  with config instead of passing one hardcoded path.
"""

import json
import logging
import random
import re
import uuid
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from lib_bejson_Core_bejson_core import (
    bejson_core_create_104a,
    bejson_core_atomic_write,
    bejson_core_load_file,
    bejson_core_get_field_map,
)
from lib_bejson_Core_bejson_validator import validate_bejson
import lib_bejson_newagent_errors as errors
import lib_bejson_newagent_env as newagent_env
from lib_bejson_newagent_key_ledger import (
    BLOCKING_FLAGS,
    KeyLedger,
    KeyUsageTracker,
    key_ledger_format_flags,
    key_ledger_hash_key,
    key_ledger_is_blocked_flags,
    key_ledger_parse_flags,
    key_ledger_short_hash,
)

VERSION = "1.27.0"
RELATIONAL_ID = "aaf35fbc-713c-4814-aae1-6031113a7c2f"
logger = logging.getLogger(__name__)

COOLDOWN_429 = 60
COOLDOWN_AUTH = 86400
COOLDOWN_TRANSIENT = 15  # server-side 500/502/503/504 -- brief, not key-specific, resolves fast usually
NETWORK_ERROR_RETRY_DELAY = 2  # seconds -- base for exponential backoff, see _backoff_delay()
NETWORK_ERROR_RETRY_MAX_DELAY = 30  # seconds -- backoff ceiling
NEXT_KEY_MAX_WAIT = 30  # seconds -- see KeyRegistry.next_key()


def _backoff_delay(attempt: int, base: float = NETWORK_ERROR_RETRY_DELAY,
                    max_delay: float = NETWORK_ERROR_RETRY_MAX_DELAY) -> float:
    """Exponential backoff with full jitter (audit finding #6 -- the
    network-error retry delay was a fixed NETWORK_ERROR_RETRY_DELAY
    regardless of attempt number, which under a sustained outage means
    every concurrent caller retries in lockstep at the same fixed
    cadence, a classic thundering-herd pattern. random.uniform(0, cap)
    is the standard 'full jitter' shape (AWS architecture blog's
    recommended default over fixed or equal-jitter backoff)."""
    cap = min(max_delay, base * (2 ** attempt))
    return random.uniform(0, cap)

_KEY_FIELDS = [
    {"name": "api_key", "type": "string"},
    {"name": "label", "type": "string"},
    {"name": "is_active", "type": "boolean"},
    {"name": "flag", "type": "string"},
    {"name": "uuid", "type": "string"},
    {"name": "slot", "type": "number"},
    {"name": "key_hash", "type": "string"},
]
_STATE_FIELDS = [
    {"name": "key_prefix", "type": "string"},
    {"name": "unavailable_until", "type": "number"},
    {"name": "fail_count", "type": "number"},
]
_MODEL_FIELDS = [
    {"name": "setting_name", "type": "string"},
    {"name": "setting_value", "type": "string"},
]
_CATALOG_FIELDS = [
    {"name": "model_number", "type": "number"},
    {"name": "model_string", "type": "string"},
    {"name": "display_name", "type": "string"},
    {"name": "tier", "type": "string"},
    {"name": "status", "type": "string"},
    {"name": "notes", "type": "string"},
    {"name": "api_profile", "type": "string"},
    {"name": "provider", "type": "string"},
]

# Reference catalog for the /model menu. Numbers are stable menu keys, not
# API version numbers -- do not renumber existing rows when appending new
# models, or a user's muscle-memory menu number silently points elsewhere.
DEFAULT_MODEL_CATALOG: list[list] = [
    [1, "gemini-2.5-flash", "Gemini 2.5 Flash", "flash", "GA",
     "Prior default; balanced multimodal workhorse.", "legacy", "gemini"],
    [2, "gemini-2.5-flash-lite", "Gemini 2.5 Flash-Lite", "flash-lite", "GA",
     "Cheapest tier, $0.10/$0.40 per 1M tokens.", "legacy", "gemini"],
    [3, "gemini-2.5-pro", "Gemini 2.5 Pro", "pro", "GA",
     "Prior-gen flagship, deep reasoning and coding.", "legacy", "gemini"],
    [4, "gemini-3.1-pro", "Gemini 3.1 Pro", "pro", "GA",
     "Feb 2026 flagship; strongest pure reasoning (GPQA, SWE-bench).", "legacy", "gemini"],
    [5, "gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite", "flash-lite", "GA",
     "Replacement for the shut-down 2.0 Flash-Lite.", "legacy", "gemini"],
    [6, "gemini-3.5-flash", "Gemini 3.5 Flash", "flash", "GA",
     "May 2026 GA; near-Pro agentic performance.", "legacy", "gemini"],
    [7, "gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite", "flash-lite", "GA",
     "Added 2026-07-22 (released 2026-07-21). Fastest/cheapest 3.x tier, "
     "350 tok/s, $0.30/$2.50 per 1M. Gemini 3.x request rules apply: "
     "thinking_level replaces thinking_budget; no temperature/top_p/top_k/candidate_count.", "v3", "gemini"],
    [8, "gemini-3.6-flash", "Gemini 3.6 Flash", "flash", "GA",
     "Added 2026-07-22 (released 2026-07-21). Successor to 3.5 Flash, 17% fewer "
     "output tokens, $1.50/$7.50 per 1M. Same Gemini 3.x request rules as row 7.", "v3", "gemini"],
    [9, "gemini-3.7-flash", "Gemini 3.7 Flash", "flash", "GA",
     "High-efficiency agentic model for multi-step reasoning, coding, and tool calling.", "v3", "gemini"],
    [10, "gemini-3.8-flash", "Gemini 3.8 Flash", "flash", "GA",
     "Flagship agentic flash model; customizable thinkingLevel parameter.", "v3", "gemini"],
    [11, "gemini-4-argon", "Gemini 4 Argon", "pro", "GA",
     "Gemini 4 frontier reasoning, coding, and autonomous agent model.", "v3", "gemini"],
    [12, "gemini-4-neon", "Gemini 4 Neon", "flash", "GA",
     "Gemini 4 high-speed next-gen model with deep reasoning.", "v3", "gemini"],
    [13, "gemini-4-hydrogen", "Gemini 4 Hydrogen", "flash-lite", "GA",
     "Gemini 4 ultra-fast high-throughput lightweight tier.", "v3", "gemini"],
    [14, "gemini-4-carbon", "Gemini 4 Carbon", "pro", "preview",
     "Gemini 4 extended-context multimodal deep reasoning preview model.", "v3", "gemini"],
    [15, "gemini-flash-latest", "Gemini Flash Latest", "flash", "GA",
     "Dynamic pointer to Google's latest production Flash tier model.", "v3", "gemini"],
    [16, "gemini-flash-lite-latest", "Gemini Flash-Lite Latest", "flash-lite", "GA",
     "Dynamic pointer to Google's latest production Flash-Lite tier model.", "v3", "gemini"],
    [17, "gemini-pro-latest", "Gemini Pro Latest", "pro", "GA",
     "Dynamic pointer to Google's latest production Pro tier model.", "v3", "gemini"],
    [18, "gemma-4-31b-it", "Gemma 4 31B IT", "flash", "GA",
     "Google open-weights instruction-tuned 31B parameter model.", "v3", "gemini"],
    [19, "qwen3.6-35b", "Qwen 3.6 35B (Provocative)", "flash", "beta",
     "OpenAI-compatible beta host, 262k context, thinking off by default. "
     "1,000,000 free tokens for first 100 users, key valid through 2026-08-27.",
     "legacy", "provocative"],
    [20, "anthropic/claude-sonnet-5.5", "Claude Sonnet 5.5 (OpenRouter)", "pro", "GA",
     "OpenRouter Claude Sonnet 5.5 flagship.", "legacy", "openrouter"],
    [21, "liquid/lfm-2.5-2.6b:free", "Liquid LFM 2.5 2.6B Free (OpenRouter)", "flash", "GA",
     "OpenRouter free model tier.", "legacy", "openrouter"],
]

# Per-provider wiring for the OpenAI-compatible (non-Gemini) adapter path.
# base_url: fixed REST endpoint root (no trailing slash).
# env_key_prefix: var_name (or var_name prefix, for numbered GEMINI_KEY_1..N
# style pools) this provider's key(s) are sourced from in env_file.json via
# sync_keys_from_env_file().
PROVIDER_BASE_URL = {
    "provocative": "https://inference.provocative.earth/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}
PROVIDER_ENV_KEY_PREFIX = {
    "provocative": "ProvocativeAI",
    "openrouter": "OPENROUTER_KEY_",
}

# Model-registry API profiles: each profile is a pure function that takes the
# baseline generation params (raw values, sourced from config.py's gen_*
# settings) and shapes them into the generationConfig JSON actually valid for
# a model recognized as that profile. A model whose catalog api_profile
# doesn't match a key here falls back to "legacy" (get_generation_config
# below), so an unrecognized/future model still gets a working baseline call
# rather than no generationConfig at all.
def _apply_legacy_profile(params: dict) -> dict:
    return {
        "temperature": params["temperature"],
        "topP": params["top_p"],
        "topK": params["top_k"],
        "candidateCount": params["candidate_count"],
        "thinkingConfig": {"thinkingBudget": params["thinking_budget"]},
    }


def _apply_v3_profile(params: dict) -> dict:
    # Gemini 3.x request rules: thinking_level replaces thinking_budget, and
    # temperature/topP/topK/candidateCount are not accepted on these models.
    return {
        "thinkingConfig": {"thinkingLevel": params["thinking_level"]},
    }


MODEL_API_PROFILES = {
    "legacy": _apply_legacy_profile,
    "v3": _apply_v3_profile,
}


def get_model_api_profile(catalog_rows: list[dict], model_string: str) -> str:
    """Look up model_string's api_profile in the loaded catalog. Falls back
    to 'legacy' for any model not present in the catalog (hand-typed via
    /model <literal-id>, or catalog not yet built) so requests still carry a
    working baseline generationConfig instead of silently sending none."""
    for row in catalog_rows:
        if row.get("model_string") == model_string:
            return row.get("api_profile") or "legacy"
    return "legacy"


def build_generation_config(catalog_rows: list[dict], model_string: str, config: dict) -> dict:
    """Baseline generation params (from config.py's gen_* settings) shaped
    into the correct generationConfig JSON for whichever api_profile the
    model registry recognizes model_string as."""
    params = {
        "temperature": config.get("gen_temperature", 0.7),
        "top_p": config.get("gen_top_p", 0.95),
        "top_k": config.get("gen_top_k", 40),
        "candidate_count": config.get("gen_candidate_count", 1),
        "thinking_budget": config.get("gen_thinking_budget", -1),
        "thinking_level": config.get("gen_thinking_level", "high"),
    }
    profile = get_model_api_profile(catalog_rows, model_string)
    shaper = MODEL_API_PROFILES.get(profile, _apply_legacy_profile)
    return shaper(params)


# --- Provider adapters ------------------------------------------------
# Each adapter answers three questions the request/response handling used
# to have hardcoded to Gemini's wire format: how to build the outgoing
# request for a given key+model+turn, how to pull the reply text/usage back
# out of a successful response, and whether it needs a key at all. The
# retry loop's HTTP call and status-code branching (429/401/403/5xx/network)
# stays provider-agnostic and untouched -- only request-building and
# response-parsing are swapped per provider.

def _build_gemini_request(key, model, history, system_instruction, config, catalog_rows, provider):
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={key}"
    )
    contents = []
    for msg in history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})

    generation_config = build_generation_config(catalog_rows, model, config)
    payload = {"contents": contents, "generationConfig": generation_config}
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
    headers = {"Content-Type": "application/json"}
    return url, headers, payload


def sanitize_model_response(text: str, max_repeat_count: int = 5, max_length: int = 131072) -> str:
    """
    Circuit breaker to guard against catastrophic model repetition loops,
    runaway hallucinated tags (e.g. repeated </exec_command> thousands of times),
    and pathologically large responses that would poison conversation context.
    """
    if not text:
        return ""

    # 1. Hard cap first to avoid buffer exhaustion
    if len(text) > max_length:
        text = text[:max_length] + f"\n\n... [OUTPUT TRUNCATED: response exceeded {max_length} characters] ..."

    # 2. Strict O(N) line-by-line repetition collapse
    lines = text.split("\n")
    if len(lines) > 8:
        collapsed = []
        repeat_line = None
        count = 0
        for line in lines:
            stripped = line.strip()
            if stripped and stripped == repeat_line:
                count += 1
                if count <= max_repeat_count:
                    collapsed.append(line)
            else:
                if count > max_repeat_count:
                    collapsed.append(
                        f"... [REPETITION LOOP COLLAPSED: {count - max_repeat_count} repeated lines stripped] ..."
                    )
                repeat_line = stripped if stripped else None
                count = 1 if stripped else 0
                collapsed.append(line)
        if count > max_repeat_count:
            collapsed.append(
                f"... [REPETITION LOOP COLLAPSED: {count - max_repeat_count} repeated lines stripped] ..."
            )
        lines = collapsed

    # 3. Strict O(N) multi-line cyclic repeating pattern collapse
    for window_size in (2, 3):
        if len(lines) < window_size * 4:
            continue
        new_lines = []
        idx = 0
        while idx < len(lines):
            pattern = lines[idx:idx + window_size]
            if not any(pattern):
                new_lines.append(lines[idx])
                idx += 1
                continue
            repeat_cnt = 0
            while idx + (repeat_cnt + 1) * window_size <= len(lines) and lines[idx + repeat_cnt * window_size : idx + (repeat_cnt + 1) * window_size] == pattern:
                repeat_cnt += 1
            if repeat_cnt > max_repeat_count:
                new_lines.extend(pattern * max_repeat_count)
                new_lines.append(
                    f"... [REPETITION PATTERN COLLAPSED: {repeat_cnt - max_repeat_count} cycles stripped] ..."
                )
                idx += repeat_cnt * window_size
            else:
                new_lines.append(lines[idx])
                idx += 1
        lines = new_lines

    return "\n".join(lines)


def _parse_gemini_response(data: dict) -> tuple[str, dict]:
    candidates = data.get("candidates")
    if not candidates:
        raise errors.EngineParseError(
            f"REST response had no candidates. promptFeedback={data.get('promptFeedback')}"
        )
    try:
        text = candidates[0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as shape_exc:
        raise errors.EngineParseError(
            f"REST response shape did not match expected candidates[0].content.parts[0].text: {shape_exc}"
        ) from shape_exc
    text = sanitize_model_response(text)
    usage = data.get("usageMetadata", {})
    return text, usage


def _build_openai_compat_request(key, model, history, system_instruction, config, catalog_rows, provider):
    base_url = PROVIDER_BASE_URL[provider]
    url = f"{base_url}/chat/completions"
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    for msg in history:
        role = "user" if msg["role"] == "user" else "assistant"
        messages.append({"role": role, "content": msg["content"]})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": config.get("gen_temperature", 0.7),
        "top_p": config.get("gen_top_p", 0.95),
    }
    max_tokens = config.get("gen_max_output_tokens")
    if max_tokens:
        payload["max_tokens"] = max_tokens

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    return url, headers, payload


def _parse_openai_compat_response(data: dict) -> tuple[str, dict]:
    choices = data.get("choices")
    if not choices:
        raise errors.EngineParseError(
            f"REST response had no choices. body={data}"
        )
    try:
        msg = choices[0]["message"]
        text = msg.get("content") if isinstance(msg, dict) else msg["content"]
    except (KeyError, IndexError, TypeError) as shape_exc:
        raise errors.EngineParseError(
            f"REST response shape did not match expected choices[0].message.content: {shape_exc}"
        ) from shape_exc
    if text is None:
        text = ""
    if isinstance(msg, dict) and isinstance(msg.get("tool_calls"), list):
        tc_blocks = []
        for tc in msg["tool_calls"]:
            if isinstance(tc, dict):
                tc_blocks.append(f"<|tool_call_start|>{json.dumps(tc)}<|tool_call_end|>")
        if tc_blocks:
            text = (text + "\n" + "\n".join(tc_blocks)).strip()
    text = sanitize_model_response(text)
    usage = data.get("usage", {})
    return text, usage


def _build_openrouter_request(key, model, history, system_instruction, config, catalog_rows, provider):
    base_url = PROVIDER_BASE_URL[provider]
    url = f"{base_url}/chat/completions"
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    for msg in history:
        role = "user" if msg["role"] == "user" else "assistant"
        messages.append({"role": role, "content": msg["content"]})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": config.get("gen_temperature", 0.7),
        "top_p": config.get("gen_top_p", 0.95),
    }
    max_tokens = config.get("gen_max_output_tokens")
    if max_tokens:
        payload["max_tokens"] = max_tokens
        
    # OpenRouter reasoning control. `include_thoughts` is a Gemini parameter, not an
    # OpenRouter one (it was silently ignored); OpenRouter's unified knob is the
    # `reasoning` object. NewAgent only consumes message.content, so ask OpenRouter
    # not to return the reasoning trace at all.
    payload["reasoning"] = {"exclude": True}

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
        "HTTP-Referer": "https://github.com/boehnenelton/NewAgent",
        "X-Title": "NewAgent CLI"
    }
    return url, headers, payload

_THINK_BLOCK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.DOTALL | re.IGNORECASE)
_THINK_LONE_CLOSE_RE = re.compile(r"^.*?</think(?:ing)?>", re.DOTALL | re.IGNORECASE)


def _strip_inline_reasoning(text: str) -> str:
    """Remove chain-of-thought that some OpenRouter providers leak into
    message.content (nemotron-3-super: 'Let's respond: ... Response: Hi!...'
    reached the transcript in session_2026-10-15_18-17-06). Handles complete
    <think>..</think> blocks and a lone trailing </think> (opening tag eaten
    upstream). Plain-prose leaks with no tag cannot be detected safely and are
    left alone."""
    if not text or "think" not in text.lower():
        return text
    cleaned = _THINK_BLOCK_RE.sub("", text)
    if re.search(r"</think(?:ing)?>", cleaned, re.IGNORECASE):
        cleaned = _THINK_LONE_CLOSE_RE.sub("", cleaned, count=1)
    return cleaned.strip()


def _parse_openrouter_response(data: dict) -> tuple[str, dict]:
    text, usage = _parse_openai_compat_response(data)
    return _strip_inline_reasoning(text), usage

PROVIDER_ADAPTERS = {
    "gemini": {
        "build_request": _build_gemini_request,
        "parse_response": _parse_gemini_response,
        "requires_auth": True,
    },
    "provocative": {
        "build_request": _build_openai_compat_request,
        "parse_response": _parse_openai_compat_response,
        "requires_auth": True,
    },
    "openrouter": {
        "build_request": _build_openrouter_request,
        "parse_response": _parse_openrouter_response,
        "requires_auth": True,
    },
}


def _attempt_trailing_garbage_recovery(path: Path) -> Optional[dict]:
    """Salvage a file where bejson_core_load_file's json.load() failed with
    'Extra data' -- a complete, valid JSON document followed by leftover
    bytes from some prior write that didn't go through
    bejson_core_atomic_write (which is a true temp-file+os.replace swap and
    cannot itself produce this). Observed in the wild on
    config/gemini_catalog.bejson: a fully valid document, then the tail end
    of an older, longer version of the last row. Uses raw_decode to parse
    only the first complete value and ignore everything after it, then
    immediately re-persists the clean result via the real atomic writer so
    the corruption doesn't recur on the next load."""
    try:
        raw_text = path.read_text(encoding="utf-8")
    except Exception:
        return None
    try:
        obj, end_idx = json.JSONDecoder().raw_decode(raw_text)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(obj, dict):
        return None
    trailing = raw_text[end_idx:].strip()
    if not trailing:
        return None  # nothing to recover from -- original failure was something else
    logger.warning(
        "[Engine_REST] %s had %d byte(s) of trailing garbage after a complete valid "
        "document -- self-heal recovery: salvaging the valid portion and rewriting.",
        path, len(trailing),
    )
    if bejson_core_atomic_write(str(path), obj):
        # WARNING, not INFO: this runs during early bootstrap before
        # logging.basicConfig() executes, so Python's default lastResort
        # handler (WARNING+ only) would otherwise silently swallow this —
        # leaving the user staring at "Failed to load" with no visible
        # confirmation that it already self-healed a moment later.
        logger.warning("[Engine_REST] %s repaired and rewritten cleanly.", path)
    else:
        logger.error("[Engine_REST] %s recovered in-memory but rewrite failed -- corruption will recur on next load.", path)
    return obj


# ── env-sourced key references (pkg129) ────────────────────────────────────
# Policy: API keys live ONLY in secureenv_file.json. The key cache files
# (config/keys*.bejson) used to hold a plaintext copy of every env key, and that
# copy was shipped inside the project archive (13 OpenRouter + 11 Gemini keys
# leaked into an uploaded zip). The cache now stores "ENV:<var_name>" instead of
# the secret; the real value is looked up in the env file on every load and held
# in memory only. Nothing secret is ever written under the project directory.
KEY_REF_PREFIX = "ENV:"
_PLACEHOLDER_KEY_PREFIX = "REDACTED_KEY_PLACEHOLDER"
_SANCTIONED_ENV_FILES = (
    Path("/storage/emulated/0/.env/secure/secureenv_file.json"),
    Path("/storage/emulated/0/.env/user/paths.json"),
)
_env_source_paths: list[Path] = []
_env_lookup_cache: dict = {"sig": None, "map": {}}


def _register_env_sources(paths: Iterable[Path]) -> None:
    for p in paths:
        p = Path(p)
        if p not in _env_source_paths:
            _env_source_paths.append(p)


def _env_value_map() -> dict[str, str]:
    """var_name -> var_value across every known env source (mtime-cached)."""
    sources = [p for p in list(_env_source_paths) + list(_SANCTIONED_ENV_FILES) if p.exists()]
    sig = tuple((str(p), p.stat().st_mtime_ns) for p in sources)
    if _env_lookup_cache["sig"] == sig:
        return _env_lookup_cache["map"]
    out: dict[str, str] = {}
    for p in sources:
        try:
            with open(p, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            names = [f.get("name") for f in d.get("Fields", [])]
            ni, vi = names.index("var_name"), names.index("var_value")
            for row in d.get("Values", []):
                if len(row) > max(ni, vi) and isinstance(row[ni], str) and isinstance(row[vi], str) and row[vi]:
                    out.setdefault(row[ni], row[vi].strip())
        except Exception as exc:  # never log values; path + error type only
            logger.warning("[KeyRegistry] could not read env source %s: %s", p, type(exc).__name__)
    _env_lookup_cache["sig"] = sig
    _env_lookup_cache["map"] = out
    return out


def _keyfile_resolve(doc: dict) -> dict:
    """In-memory: turn ENV:<label> references into real values (env file is the
    only source). A reference whose env var is gone, or whose value no longer
    matches the row's recorded key_hash (key rotated under the same name), becomes
    an unusable placeholder instead of silently adopting the new key's flags."""
    try:
        fmap = bejson_core_get_field_map(doc)
    except Exception:
        return doc
    ki, hi = fmap.get("api_key"), fmap.get("key_hash")
    if ki is None:
        return doc
    env_map = None
    for row in doc.get("Values", []):
        if len(row) <= ki or not isinstance(row[ki], str):
            continue
        v = row[ki].strip()
        if v.startswith(KEY_REF_PREFIX):
            label = v[len(KEY_REF_PREFIX):]
            env_map = env_map if env_map is not None else _env_value_map()
            real = env_map.get(label, "")
            expected = row[hi] if hi is not None and len(row) > hi else ""
            if real and (not expected or key_ledger_hash_key(real) == expected):
                row[ki] = real
            else:
                row[ki] = f"{_PLACEHOLDER_KEY_PREFIX}:{label}"
        elif v.startswith(_PLACEHOLDER_KEY_PREFIX + ":"):
            row[ki] = v
    return doc


def _keyfile_to_refs(doc: dict) -> tuple[dict, bool]:
    """Copy of doc with every env-sourced secret replaced by ENV:<label>.
    Returns (copy, changed)."""
    import copy
    out = copy.deepcopy(doc)
    out.pop("_bejson_field_map", None)
    fmap = bejson_core_get_field_map(out)
    ki, li = fmap.get("api_key"), fmap.get("label")
    changed = False
    if ki is None or li is None:
        return out, False
    env_map = None
    for row in out.get("Values", []):
        if len(row) <= max(ki, li) or not isinstance(row[ki], str) or not isinstance(row[li], str):
            continue
        v, label = row[ki].strip(), row[li].strip()
        if v.startswith(_PLACEHOLDER_KEY_PREFIX + ":"):
            row[ki] = KEY_REF_PREFIX + v[len(_PLACEHOLDER_KEY_PREFIX) + 1:]
            changed = True
        elif v and not v.startswith(KEY_REF_PREFIX) and label:
            env_map = env_map if env_map is not None else _env_value_map()
            if env_map.get(label) == v:
                row[ki] = KEY_REF_PREFIX + label
                changed = True
    return out, changed


def _keyfile_write(path, doc: dict) -> bool:
    """Atomic write of a key cache with secrets stripped to ENV: references."""
    safe, _ = _keyfile_to_refs(doc)
    return bejson_core_atomic_write(str(path), safe)


def scrub_key_file(path) -> bool:
    """One-shot migration: rewrite a legacy plaintext key cache as ENV: refs.
    Returns True if the file was rewritten."""
    path = Path(path)
    if not path.exists():
        return False
    doc = bejson_core_load_file(str(path))
    if not isinstance(doc, dict):
        return False
    safe, changed = _keyfile_to_refs(doc)
    if not changed:
        return False
    if bejson_core_atomic_write(str(path), safe):
        logger.warning("[KeyRegistry] %s: plaintext keys replaced with ENV: references "
                       "(secrets now live only in the env file).", path.name)
        return True
    return False


def _load_validated(path: Path) -> Optional[dict]:
    doc = bejson_core_load_file(str(path))
    if doc is None:
        doc = _attempt_trailing_garbage_recovery(path)
        if doc is None:
            return None
    if not isinstance(doc, dict):
        return None
    result = validate_bejson(doc, is_file=False)
    if not result.valid:
        logger.warning("[Engine_REST] %s failed structural validation: %s", path, result.errors)
    return doc


class KeyRegistry:
    """Rotating API-key registry.

    2026-10-10 rework (Elton): every keys.bejson row now carries
      flag     -- comma-separated flags, e.g. "paid", "paid,primary", "leaked"
      uuid     -- immutable per-row UUID (backfilled if missing)
      slot     -- stable slot number (backfilled as max+1 if missing)
      key_hash -- FULL sha256 hex of the key text (old 12-char hashes are
                  upgraded in place; the 12-char display prefix is unchanged)
    and the registry consults a permanent hash-only ledger
    (config/key_ledger.bejson) so a key flagged leaked/bad/revoked stays
    blocked -- and gets loudly reported -- even if it is deleted from
    keys.bejson and later shows back up in the env file. Per-key success /
    failure counts and the last failure reason are tracked by hash in
    config/key_usage.bejson.

    required_flags: only rotate keys carrying ALL of these flags (e.g.
                    {"paid"} for a program that must only use paid keys).
    excluded_flags: never rotate keys carrying ANY of these flags (in
                    addition to the always-blocking leaked/bad/revoked).
    """

    AUTO_DEACTIVATE_THRESHOLD = 3  # consecutive failures on the SAME key ->
                                   # automatically pluck it from rotation,
                                   # rather than let it keep eating retries
                                   # and consecutive-turn-failure counts
                                   # until the circuit breaker trips.
    PLACEHOLDER_PREFIX = "REDACTED_KEY_PLACEHOLDER"

    def __init__(
        self,
        keys_path: Path,
        state_path: Path,
        required_flags: Optional[Iterable[str]] = None,
        excluded_flags: Optional[Iterable[str]] = None,
    ) -> None:
        self.keys_path = Path(keys_path)
        self.state_path = Path(state_path)
        self.required_flags: set[str] = key_ledger_parse_flags(",".join(required_flags or []))
        self.excluded_flags: set[str] = key_ledger_parse_flags(",".join(excluded_flags or []))
        self.keys: list[str] = []
        self._index: int = 0
        self._cooldowns: dict[str, float] = {}
        self._fail_counts: dict[str, int] = {}
        self.key_metadata: dict[str, dict] = {}
        self._hash_to_key: dict[str, str] = {}
        self.ledger = KeyLedger(self.keys_path.parent)
        self.usage = KeyUsageTracker(self.keys_path.parent)
        self._load_keys()
        self._load_state()

    # ── loading / migration ─────────────────────────────────────────────

    def _load_keys(self) -> None:
        if not self.keys_path.exists():
            return
        scrub_key_file(self.keys_path)
        doc = _load_validated(self.keys_path)
        if doc is None:
            logger.error("[KeyRegistry] Failed to load keys from %s", self.keys_path)
            return
        doc = _keyfile_resolve(doc)
        fmap = bejson_core_get_field_map(doc)
        if "api_key" not in fmap:
            logger.error("[KeyRegistry] %s has no api_key field", self.keys_path)
            return

        known_names = [f["name"] for f in _KEY_FIELDS]
        extra_fields = [f for f in doc.get("Fields", []) if f.get("name") not in known_names]
        out_fields = list(_KEY_FIELDS) + extra_fields
        out_names = [f["name"] for f in out_fields]

        records: list[dict] = []
        for raw_row in doc.get("Values", []):
            rec = {}
            for name in out_names:
                idx = fmap.get(name)
                value = raw_row[idx] if idx is not None and idx < len(raw_row) else None
                if isinstance(value, str):
                    value = value.strip()  # boundary-layer sanitization
                rec[name] = value
            records.append(rec)

        # Backfill uuid / slot / full hash; remember whether a rewrite is needed.
        needs_rewrite = list(doc.get("Fields", [])) != out_fields
        used_slots = [r["slot"] for r in records if isinstance(r.get("slot"), (int, float)) and r["slot"]]
        next_slot = int(max(used_slots)) + 1 if used_slots else 1
        for rec in records:
            key_val = rec.get("api_key")
            if not isinstance(key_val, str) or not key_val:
                continue
            if key_val.startswith(self.PLACEHOLDER_PREFIX):
                continue  # unresolved ENV: ref -- keep its recorded hash
            full_hash = key_ledger_hash_key(key_val)
            if rec.get("key_hash") != full_hash:
                rec["key_hash"] = full_hash
                needs_rewrite = True
            if not rec.get("uuid"):
                rec["uuid"] = str(uuid.uuid4())
                needs_rewrite = True
            if not isinstance(rec.get("slot"), (int, float)) or not rec["slot"]:
                rec["slot"] = next_slot
                next_slot += 1
                needs_rewrite = True
            if rec.get("flag") is None:
                rec["flag"] = ""
                needs_rewrite = True
            if rec.get("is_active") is None:
                rec["is_active"] = True
                needs_rewrite = True

        if needs_rewrite:
            new_doc = bejson_core_create_104a(
                "ApiKey", out_fields, [[rec.get(n) for n in out_names] for rec in records],
            )
            if _keyfile_write(self.keys_path, new_doc):
                logger.warning("[KeyRegistry] Migrated %s: backfilled uuid/slot/flag/full key_hash.", self.keys_path.name)
            else:
                logger.error("[KeyRegistry] Migration write failed for %s (continuing in memory)", self.keys_path)

        ledger_dirty = False
        for rec in records:
            key_val = rec.get("api_key")
            if not isinstance(key_val, str) or not key_val:
                continue
            full_hash = rec["key_hash"]
            row_flags = key_ledger_parse_flags(rec.get("flag"))
            is_placeholder = key_val.startswith(self.PLACEHOLDER_PREFIX)
            if not is_placeholder:
                # keys.bejson flags flow INTO the permanent ledger; ledger
                # flags (e.g. leaked, set long ago) flow back into the
                # effective flag set even if the keys.bejson row is blank.
                ledger_dirty |= self.ledger.observe(
                    full_hash, rec.get("uuid") or "", rec.get("label") or "", row_flags, save=False,
                )
                effective_flags = row_flags | self.ledger.flags_for(full_hash)
            else:
                effective_flags = row_flags | {"placeholder"}
            is_active = rec.get("is_active") is not False
            blocked = key_ledger_is_blocked_flags(effective_flags)
            usable = (
                is_active and not blocked and not is_placeholder
                and self.required_flags <= effective_flags
                and not (self.excluded_flags & effective_flags)
            )
            if blocked and is_active:
                logger.warning(
                    "[KeyRegistry] SECURITY: key slot %s (%s, hash %s) is flagged %s but is "
                    "still present and active in %s -- EXCLUDED from rotation. Remove it from "
                    "your env file.",
                    rec.get("slot"), rec.get("label"), key_ledger_short_hash(full_hash),
                    ",".join(sorted(effective_flags & BLOCKING_FLAGS)), self.keys_path.name,
                )
            if usable:
                self.keys.append(key_val)
            self._hash_to_key[full_hash] = key_val
            self.key_metadata[key_val] = {
                "flag": key_ledger_format_flags(effective_flags),
                "flags": effective_flags,
                "uuid": rec.get("uuid") or "",
                "slot": rec.get("slot") or 0,
                "label": rec.get("label") or "",
                "key_hash": full_hash,
                "is_active": is_active,
                "usable": usable,
            }
        if ledger_dirty:
            self.ledger.save()

        filter_note = ""
        if self.required_flags or self.excluded_flags:
            filter_note = f" (required={sorted(self.required_flags)} excluded={sorted(self.excluded_flags)})"
        logger.info("[KeyRegistry] Loaded %d usable key(s)%s", len(self.keys), filter_note)

    def _full_hash(self, key: str) -> str:
        meta = self.key_metadata.get(key)
        if meta and meta.get("key_hash"):
            return meta["key_hash"]
        return key_ledger_hash_key(key)

    def _get_key_hash(self, key: str) -> str:
        """12-char display hash -- safe for logs/UI. Never a raw key fragment."""
        return key_ledger_short_hash(self._full_hash(key))

    def _load_state(self) -> None:
        if not self.state_path.exists():
            return
        doc = _load_validated(self.state_path)
        if doc is None:
            logger.warning("[KeyRegistry] Could not load state from %s", self.state_path)
            return
        fmap = bejson_core_get_field_map(doc)
        key_idx = fmap["key_prefix"]
        until_idx = fmap["unavailable_until"]
        fail_idx = fmap.get("fail_count")  # may be absent in older state files
        migrated_legacy = 0
        dropped = 0
        for row in doc.get("Values", []):
            if len(row) <= max(key_idx, until_idx):
                continue
            ident = row[key_idx].strip() if isinstance(row[key_idx], str) else row[key_idx]
            # 2026-10-10: state rows are keyed by full key hash. Older files
            # stored the RAW API KEY here -- those rows are converted on the
            # next save, and rows for keys no longer on file are dropped so
            # no plaintext key lingers in key_state.bejson.
            key = self._hash_to_key.get(ident)
            if key is None and ident in self.key_metadata:
                key = ident
                migrated_legacy += 1
            if key is None:
                dropped += 1
                continue
            self._cooldowns[key] = float(row[until_idx])
            if fail_idx is not None and len(row) > fail_idx:
                self._fail_counts[key] = int(row[fail_idx])
        if migrated_legacy or dropped:
            logger.warning(
                "[KeyRegistry] key_state migrated to hash identity (%d raw-key row(s) converted, "
                "%d orphan row(s) dropped).", migrated_legacy, dropped,
            )
            self._save_state()

    def _save_state(self) -> None:
        all_keys = set(self._cooldowns) | set(self._fail_counts)
        doc = bejson_core_create_104a(
            "KeyState", list(_STATE_FIELDS),
            [[self._full_hash(k), self._cooldowns.get(k, 0.0), self._fail_counts.get(k, 0)] for k in all_keys],
        )
        if not bejson_core_atomic_write(str(self.state_path), doc):
            logger.error("[KeyRegistry] Atomic write failed for %s", self.state_path)

    # ── rotation ────────────────────────────────────────────────────────

    def _is_available(self, key: str) -> bool:
        until = self._cooldowns.get(key, 0.0)
        return time.time() >= until

    def next_key(self) -> Optional[str]:
        """Round-robins to the next available (not-on-cooldown) key.

        FIX (Remediation pkg, critical): previously, when EVERY key was
        simultaneously on cooldown, this fell through to `best = min(...,
        key=unavailable_until)` and returned that key IMMEDIATELY -- still
        on cooldown, guaranteed to fail again. The caller (prompt()) fired
        the request with zero delay, and the 429 branch had no sleep at
        all, so the retry loop hammered doomed requests back-to-back with
        no pacing whatsoever -- exactly the "shooting out like a thousand
        a second" behavior reported, and each hit also incremented that
        key's fail_count, so a perfectly healthy key could get permanently
        auto-deactivated (AUTO_DEACTIVATE_THRESHOLD=3) purely for being the
        least-bad pick during a window where every key was cooling down.
        Confirmed in the wild: config/key_state.bejson showed 17 keys all
        landing on cooldown within a 44-second window.

        Now: if no key is immediately available, waits for the
        soonest-to-expire key's actual cooldown, capped at
        NEXT_KEY_MAX_WAIT seconds. If that key becomes available within
        the cap, returns it (now genuinely ready). If the wait would
        exceed the cap, returns None instead of firing a doomed request --
        the caller treats None as "not ready", not "misconfigured".
        """
        if not self.keys:
            return None
        for _ in range(len(self.keys)):
            key = self.keys[self._index % len(self.keys)]
            self._index = (self._index + 1) % len(self.keys)
            if self._is_available(key):
                return key

        best = min(self.keys, key=lambda k: self._cooldowns.get(k, 0.0))
        self._index = (self.keys.index(best) + 1) % len(self.keys)
        wait = self._cooldowns.get(best, 0.0) - time.time()
        if wait <= 0:
            return best  # expired between the scan above and here
        if wait > NEXT_KEY_MAX_WAIT:
            logger.warning(
                "[KeyRegistry] All %d key(s) on cooldown; soonest ready in "
                "%.1fs, past the %ds wait cap -- returning no key rather "
                "than firing a doomed request.",
                len(self.keys), wait, NEXT_KEY_MAX_WAIT,
            )
            return None
        logger.warning(
            "[KeyRegistry] All %d key(s) on cooldown; waiting %.1fs for "
            "key %s to become available instead of firing a doomed request.",
            len(self.keys), wait, self._get_key_hash(best),
        )
        time.sleep(wait)
        return best if self._is_available(best) else None

    @property
    def active_slot(self) -> int:
        return max(0, (self._index - 1) % max(len(self.keys), 1)) + 1

    # ── outcome tracking ────────────────────────────────────────────────

    def _usage_ids(self, key: str) -> tuple[str, str, str]:
        meta = self.key_metadata.get(key, {})
        return self._full_hash(key), meta.get("uuid", ""), meta.get("label", "")

    def record_failure(self, key: str, status: Optional[int] = None, reason: str = "") -> None:
        """Record a failure against this key in key_usage.bejson without
        touching cooldowns (e.g. HTTP 400, which is request-shaped)."""
        key_hash, key_uuid, label = self._usage_ids(key)
        self.usage.record_failure(key_hash, status, reason, key_uuid, label)

    def set_cooldown(self, key: str, seconds: float, status: Optional[int] = None, reason: str = "") -> None:
        self._cooldowns[key] = time.time() + seconds
        self._fail_counts[key] = self._fail_counts.get(key, 0) + 1
        self._save_state()
        self.record_failure(key, status, reason)

        if self._fail_counts[key] >= self.AUTO_DEACTIVATE_THRESHOLD:
            logger.warning(
                "[KeyRegistry] Key %s failed %d consecutive times -- "
                "auto-deactivating (plucking from rotation) rather than "
                "letting it keep costing retries and consecutive-turn "
                "failures toward the circuit breaker.",
                self._get_key_hash(key), self._fail_counts[key],
            )
            self.deactivate_key(
                key, reason=f"auto-deactivated after {self._fail_counts[key]} consecutive failures "
                            f"(last: {status if status is not None else 'n/a'} {reason[:120]})",
            )

    @staticmethod
    def is_permanent_auth_failure(error_body: str) -> bool:
        """True when a 401/403 body says the key itself is dead (suspended,
        revoked, invalid) rather than a transient/permission-scoped refusal."""
        body = (error_body or "").lower()
        return any(m in body for m in (
            "has been suspended", "api_key_invalid", "api key not valid",
            "api key expired", "key has been revoked",
        ))

    def set_transient_cooldown(self, key: str, seconds: float, status: Optional[int] = None, reason: str = "") -> None:
        """For failures that say nothing about whether THIS KEY is good --
        a transient server-side error (500/502/503/504) or a network-level
        failure (DNS, timeout, no connectivity) hits every key identically,
        regardless of which one happens to be tried. Using set_cooldown()
        for these was a real bug: three Google-side 503s in a row would
        auto-deactivate a perfectly healthy key for a problem that was
        never the key's fault. This skips the key briefly (avoid hammering
        it while it's failing) without touching _fail_counts at all."""
        self._cooldowns[key] = time.time() + seconds
        self._save_state()
        self.record_failure(key, status, reason)

    def mark_success(self, key: str) -> None:
        """Call this after a key actually succeeds. Resets its failure
        streak and clears any lingering cooldown early -- nothing called
        this before, so a key's fail count never reset even after it
        started working again, and a cooldown only ever expired by time
        passing rather than being cleared the moment it proved itself."""
        self._fail_counts[key] = 0
        self.clear_cooldown(key)
        key_hash, key_uuid, label = self._usage_ids(key)
        self.usage.record_success(key_hash, key_uuid, label)

    def clear_cooldown(self, key: str) -> None:
        self._cooldowns.pop(key, None)
        self._save_state()

    # ── lookup / admin ──────────────────────────────────────────────────

    def find_key_by_suffix(self, identifier: str) -> Optional[str]:
        """Match an ACTIVE key by hash prefix (or legacy raw suffix)."""
        identifier = identifier.strip()
        if not identifier:
            return None
        matches = [k for k in self.keys if k.endswith(identifier) or self._full_hash(k).startswith(identifier.lower())]
        if len(matches) == 1:
            return matches[0]
        return None  # no match, or ambiguous

    def find_known_keys(self, identifier: str) -> list[str]:
        """Match ANY key on file (active or not) by hash prefix, uuid,
        label (e.g. GEMINI_KEY_3), or slot ("7" / "slot:7")."""
        ident = (identifier or "").strip()
        if not ident:
            return []
        slot_text = ident.split(":", 1)[1] if ident.lower().startswith("slot:") else ident
        hits = []
        for key, meta in self.key_metadata.items():
            if (
                (len(ident) >= 6 and meta["key_hash"].startswith(ident.lower()))
                or meta["uuid"] == ident
                or (slot_text.isdigit() and int(meta["slot"] or 0) == int(slot_text))
            ):
                hits.append(key)
        if not hits:
            hits = [k for k, m in self.key_metadata.items() if m["label"] == ident and m["is_active"]]
        return hits

    def _rewrite_key_row(self, key: str, mutate) -> bool:
        doc = _load_validated(self.keys_path)
        if doc is None:
            logger.error("[KeyRegistry] could not load %s", self.keys_path)
            return False
        doc = _keyfile_resolve(doc)
        fmap = bejson_core_get_field_map(doc)
        key_idx = fmap["api_key"]
        found = False
        for row in doc.get("Values", []):
            if len(row) > key_idx and isinstance(row[key_idx], str) and row[key_idx].strip() == key:
                while len(row) < len(doc.get("Fields", [])):
                    row.append(None)
                mutate(row, fmap)
                found = True
                break
        if not found:
            logger.warning("[KeyRegistry] key %s not found in %s", self._get_key_hash(key), self.keys_path)
            return False
        doc.pop("_bejson_field_map", None)
        if not _keyfile_write(self.keys_path, doc):
            logger.error("[KeyRegistry] atomic write failed for %s", self.keys_path)
            return False
        return True

    def flag_key(self, key: str, add: Iterable[str] = (), remove: Iterable[str] = (), note: str = "") -> bool:
        """Add/remove flags on a key in keys.bejson AND the permanent ledger.
        Adding a blocking flag (leaked/bad/revoked) also sets is_active=False
        and pulls the key from rotation immediately. Removing a flag never
        auto-reactivates -- that stays an explicit, manual decision."""
        add_set = key_ledger_parse_flags(",".join(add))
        remove_set = key_ledger_parse_flags(",".join(remove))
        meta = self.key_metadata.get(key)
        if meta is None:
            return False
        key_hash = meta["key_hash"]
        new_flags = (meta["flags"] - {"placeholder"} | add_set) - remove_set
        flag_text = key_ledger_format_flags(new_flags)
        blocking = key_ledger_is_blocked_flags(new_flags)

        def _mutate(row, fmap):
            row[fmap["flag"]] = flag_text
            if blocking:
                row[fmap["is_active"]] = False

        if not self._rewrite_key_row(key, _mutate):
            return False
        self.ledger.set_flags(key_hash, new_flags, note)
        meta["flags"] = new_flags
        meta["flag"] = flag_text
        if blocking:
            meta["is_active"] = False
            meta["usable"] = False
            if key in self.keys:
                self.keys.remove(key)
                self._index = 0 if not self.keys else self._index % len(self.keys)
        logger.warning("[KeyRegistry] Key %s flags now '%s'%s", self._get_key_hash(key), flag_text,
                       " -- removed from rotation" if blocking else "")
        return True

    def deactivate_key(self, key: str, reason: str = "") -> bool:
        """Set is_active=False on this key's row in keys.bejson (the existing
        mechanism _load_keys() already respects -- see the 2026-07-23
        bugfix comment there) and remove it from the in-memory rotation
        immediately, so a revoked/rate-limited key stops being retried
        without waiting for a restart. Keeps the row (doesn't delete it) so
        the label and history aren't lost -- this is a soft deactivation,
        matching how a person would want to un-revoke it later by hand.
        """
        def _mutate(row, fmap):
            row[fmap["is_active"]] = False

        if not self._rewrite_key_row(key, _mutate):
            return False

        if key in self.keys:
            self.keys.remove(key)
        if key in self.key_metadata:
            self.key_metadata[key]["is_active"] = False
            self.key_metadata[key]["usable"] = False
        self._cooldowns.pop(key, None)
        self._index = 0 if not self.keys else self._index % len(self.keys)
        self._save_state()
        if reason:
            key_hash = self._full_hash(key)
            self.ledger.set_flags(key_hash, self.ledger.flags_for(key_hash), f"deactivated: {reason}")
        logger.warning("[KeyRegistry] Key %s deactivated (is_active=False, removed from rotation).", self._get_key_hash(key))
        return True

class ModelRegistry:
    def __init__(self, models_path: Path, default: str = "gemini-3.6-flash") -> None:
        self.models_path = models_path
        self._active_model = default
        self._load()

    def _load(self) -> None:
        if not self.models_path.exists():
            return
        doc = _load_validated(self.models_path)
        if doc is None:
            return
        fmap = bejson_core_get_field_map(doc)
        name_idx = fmap["setting_name"]
        value_idx = fmap["setting_value"]
        for row in doc.get("Values", []):
            if len(row) > max(name_idx, value_idx) and row[name_idx] == "active_model":
                self._active_model = row[value_idx]
                break

    @property
    def active(self) -> str:
        return self._active_model

    def set_active(self, model_id: str) -> None:
        self._active_model = model_id
        doc = bejson_core_create_104a(
            "ModelConfig", list(_MODEL_FIELDS), [["active_model", model_id]]
        )
        if not bejson_core_atomic_write(str(self.models_path), doc):
            logger.error("[ModelRegistry] Atomic write failed for %s", self.models_path)

class RestPrompter:
    def __init__(
        self,
        key_reg: KeyRegistry,
        model_reg: ModelRegistry,
        catalog_path: Path,
        config: dict,
        timeout: int = 90,
        max_retries: int = 3,
        logs_dir: Optional[Path] = None,
    ) -> None:
        self.key_reg = key_reg
        self.model_reg = model_reg
        self.catalog_path = catalog_path
        self.config = config
        self.timeout = timeout
        self.max_retries = max_retries
        # One KeyRegistry per provider that needs auth. Gemini's is the one
        # the caller already built and passed in (unchanged call sites in
        # agent.py/cliagent.py/webagent.py). Any other provider's registry
        # is built lazily here, in the same config/ directory as Gemini's
        # keys.bejson, and synced from env_file.json on first use --
        # callers never need to know a second provider exists.
        self._key_registries: dict[str, KeyRegistry] = {"gemini": key_reg}
        # audit Part 1/III — diagnostic hook target; caller passes the real
        # LOGS_DIR so this doesn't depend on process cwd (portability §3.7/3.8)
        self.logs_dir = Path(logs_dir) if logs_dir else Path("logs")

    _DEBUG_DUMP_KEEP = 5  # keep last N timestamped dumps, prune older ones

    def _debug_dump_raw_response(self, data: dict) -> None:
        """Gated behind config['debug_mode'] (policy §3.9 debug switch). Not
        wired to any BEJSON validation — confirmed the REST engine's API
        response never passes through validate_bejson anywhere in this file;
        that only touches local registry files (keys.bejson, env_file.json,
        etc). This is pure diagnostic visibility for whatever the actual
        failure turns out to be.

        Timestamped + rotated (keep last _DEBUG_DUMP_KEEP): a single
        raw_api_debug.json got silently overwritten by the next failure,
        destroying the evidence of the first one before anyone could read it.
        """
        if not self.config.get("debug_mode"):
            return
        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            timestamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
            self._debug_dump_counter = getattr(self, "_debug_dump_counter", 0) + 1
            dump_path = self.logs_dir / f"raw_api_debug_{timestamp}_{self._debug_dump_counter:06d}.json"
            redacted_text = redact_secrets(json.dumps(data, indent=2))
            dump_path.write_text(redacted_text, encoding="utf-8")

            existing = sorted(
                self.logs_dir.glob("raw_api_debug_*.json"),
                key=lambda p: p.name,
            )
            for stale in existing[:-self._DEBUG_DUMP_KEEP]:
                try:
                    stale.unlink()
                except OSError as unlink_exc:
                    logger.warning("[Engine_REST] Failed to prune stale debug dump %s: %s", stale, unlink_exc)
        except Exception as exc:
            logger.warning("[Engine_REST] debug_mode raw response dump failed: %s", exc)

    def _debug_dump_request_error(self, payload: dict, status: int, error_body: str) -> None:
        """Gated behind config['debug_mode'], same as _debug_dump_raw_response.
        This is the genuinely missing half of that mechanism: the SUCCESS path
        has always dumped the response, but nothing has ever dumped the
        REQUEST + error body on an HTTPError -- meaning every prior HTTP 400
        in this project's history (including the two previous attempts to
        'fix' it) happened with zero visibility into what was actually
        malformed. Fixing the observability gap instead of guessing again."""
        if not self.config.get("debug_mode"):
            return
        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            timestamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
            self._debug_dump_counter = getattr(self, "_debug_dump_counter", 0) + 1
            dump_path = self.logs_dir / f"raw_api_error_{timestamp}_{self._debug_dump_counter:06d}.json"
            redacted_err = redact_secrets(
                json.dumps({"status": status, "request_payload": payload, "error_response_body": error_body}, indent=2)
            )
            dump_path.write_text(redacted_err, encoding="utf-8")

            existing = sorted(self.logs_dir.glob("raw_api_error_*.json"), key=lambda p: p.name)
            for stale in existing[:-self._DEBUG_DUMP_KEEP]:
                try:
                    stale.unlink()
                except OSError as unlink_exc:
                    logger.warning("[Engine_REST] Failed to prune stale error dump %s: %s", stale, unlink_exc)
        except Exception as exc:
            logger.warning("[Engine_REST] debug_mode request/error dump failed: %s", exc)

    def _get_key_registry(self, provider: str) -> KeyRegistry:
        """Return the KeyRegistry for provider, building + env-syncing it on
        first use if it isn't Gemini's (already built by the caller)."""
        reg = self._key_registries.get(provider)
        if reg is not None:
            return reg

        config_dir = self.key_reg.keys_path.parent
        keys_path = config_dir / f"keys_{provider}.bejson"
        state_path = config_dir / f"key_state_{provider}.bejson"
        env_key_prefix = PROVIDER_ENV_KEY_PREFIX.get(provider, "")
        if env_key_prefix:
            sync_keys_from_env_sources(keys_path, self.config, key_prefix=env_key_prefix)
        reg = KeyRegistry(keys_path, state_path)
        self._key_registries[provider] = reg
        return reg

    def _resolve_provider(self, catalog_rows: list[dict], model: str) -> str:
        """Look up model's provider column in the catalog. Defaults to
        'gemini' for any model not present (hand-typed via /model <literal-id>,
        or a pre-provider-column catalog row) so every existing model keeps
        working exactly as before -- additive, not breaking."""
        for row in catalog_rows:
            if row.get("model_string") == model:
                return row.get("provider") or "gemini"
        return "gemini"

    def _build_request(self, key: Optional[str], history: list[dict], system_instruction: str):
        """Shared by prompt() and prompt_cancellable() -- one place builds
        the URL/headers/payload for whichever provider the active model
        resolves to, so a future change to either doesn't risk the two call
        paths drifting apart."""
        model = self.model_reg.active
        catalog_rows = load_model_catalog(self.catalog_path)
        provider = self._resolve_provider(catalog_rows, model)
        adapter = PROVIDER_ADAPTERS.get(provider, PROVIDER_ADAPTERS["gemini"])
        url, headers, payload = adapter["build_request"](
            key, model, history, system_instruction, self.config, catalog_rows, provider
        )
        return provider, adapter, url, headers, payload

    def prompt(
        self,
        history: list[dict],
        system_instruction: str = "",
    ) -> tuple[str, dict]:
        # send_delay_seconds existed in config but was never actually wired
        # to anything -- changing it did nothing. Applied once per turn here,
        # not per retry attempt (retries already have their own cooldown
        # pacing via COOLDOWN_429/COOLDOWN_AUTH/COOLDOWN_TRANSIENT).
        send_delay = self.config.get("send_delay_seconds", 0)
        if send_delay:
            time.sleep(send_delay)

        model = self.model_reg.active
        catalog_rows = load_model_catalog(self.catalog_path)
        provider = self._resolve_provider(catalog_rows, model)
        adapter = PROVIDER_ADAPTERS.get(provider, PROVIDER_ADAPTERS["gemini"])
        key_registry = self._get_key_registry(provider) if adapter["requires_auth"] else None

        last_error = ""
        last_was_parse_error = False
        for attempt in range(self.max_retries):
            key = None
            if adapter["requires_auth"]:
                key = key_registry.next_key()
                if not key:
                    # FIX (Remediation pkg): next_key() now distinguishes
                    # "no keys configured at all" from "keys exist but are
                    # all cooling down past the wait cap" -- the old
                    # message ("No API keys available") was misleading in
                    # the second, far more common case and sent Elton
                    # chasing a config/env-sync bug for a rate-limit
                    # situation instead.
                    if not key_registry.keys:
                        raise RuntimeError(f"No API keys configured for provider '{provider}'.")
                    raise RuntimeError(
                        f"All API keys for provider '{provider}' are rate-limited/cooling down "
                        f"(waited up to {NEXT_KEY_MAX_WAIT}s for the soonest one; still not ready)."
                    )

            _, _, url, headers, payload = self._build_request(key, history, system_instruction)
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            # FIX 2026-10-10: was self._get_key_hash(key) -- RestPrompter has no
            # such method (it lives on KeyRegistry), so EVERY REST prompt raised
            # AttributeError before the request was even sent.
            key_tail = key_registry._get_key_hash(key) if (key and key_registry) else "n/a"
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    self._debug_dump_raw_response(data)
                    text, usage = adapter["parse_response"](data)
                    if key_registry:
                        key_registry.mark_success(key)
                    return text, usage
            except urllib.error.HTTPError as exc:
                status = exc.code
                if status == 400:
                    # A prior fix attempt logged "rotating key and resending"
                    # here, but key rotation was already happening every
                    # attempt regardless of error type (key = next_key() runs
                    # at the top of this loop unconditionally) -- that log
                    # line described existing behavior, it didn't add any.
                    # Confirmed via live logs (session_2026-07-26_16-48-32.md)
                    # that this "fix" did not stop 400s from exhausting all
                    # retries. The actual gap: nothing has ever captured the
                    # outgoing request or the error response body for a 400,
                    # on any prior attempt, so root cause has never once been
                    # visible. Fixing that instead of guessing a third time.
                    try:
                        error_body = exc.read().decode("utf-8", errors="replace")
                    except Exception:
                        error_body = f"(could not read error body: {exc.reason})"
                    error_body = errors.redact_secrets(error_body)
                    self._debug_dump_request_error(payload, status, error_body)
                    logger.warning(
                        "[Engine_REST] HTTP 400 Bad Request on attempt %d/%d (provider %s, key ...%s): %s. "
                        "Request+response dumped to logs/raw_api_error_*.json if debug_mode is on.",
                        attempt + 1, self.max_retries, provider, key_tail, error_body[:200],
                    )
                    last_error = f"Bad Request (400) on key {key_tail}: {error_body[:200]}"
                    if key_registry:
                        key_registry.record_failure(key, status, error_body[:200])
                elif status in (429, 401, 403):
                    try:
                        error_body = exc.read().decode("utf-8", errors="replace")
                    except Exception:
                        error_body = str(exc.reason)
                    # 2026-10-13 audit fix: provider error bodies echo the full
                    # API key ("Consumer 'api_key:AQ....' has been suspended");
                    # scrub before it reaches logs, key_usage or last_error.
                    error_body = errors.redact_secrets(error_body)
                    if key_registry:
                        key_registry.set_cooldown(
                            key, COOLDOWN_429 if status == 429 else COOLDOWN_AUTH,
                            status=status, reason=error_body[:300],
                        )
                        # A suspended/revoked key never recovers on its own --
                        # waiting for 3 strikes just burns retries on it.
                        if status in (401, 403) and key_registry.is_permanent_auth_failure(error_body):
                            key_registry.deactivate_key(
                                key, reason=f"permanent auth failure ({status}): {error_body[:120]}",
                            )
                    if status == 429:
                        last_error = f"Rate-limited (429) on key {key_tail}"
                    else:
                        last_error = f"Auth error ({status}) on key {key_tail}: {error_body[:160]}"
                elif status in (500, 502, 503, 504):
                    # Server-side/transient -- the provider's servers, not
                    # this key. Every key would fail identically right now.
                    # Skip it briefly so the next attempt (different key,
                    # per next_key()'s round-robin) isn't wasted retrying
                    # the exact same one immediately, but do NOT count this
                    # toward auto-deactivation.
                    if key_registry:
                        key_registry.set_transient_cooldown(key, COOLDOWN_TRANSIENT, status=status, reason="server-side")
                    last_error = f"Server error ({status}) — not key-specific"
                elif status == 404:
                    # FIX 2026-10-25 (Elton Boehnen): 404 = the MODEL/provider
                    # endpoint is missing (e.g. OpenRouter -> Nvidia "Function
                    # ... Not found for account"), identical on every key.
                    # It used to fall through to the 'unexpected' branch,
                    # which counted it against each key and auto-deactivated
                    # the entire rotation in under a second. No key penalty;
                    # surface the provider detail and stop retrying.
                    try:
                        error_body = exc.read().decode("utf-8", errors="replace")
                    except Exception:
                        error_body = str(exc.reason)
                    error_body = errors.redact_secrets(error_body)
                    logger.error(
                        "[Engine_REST] HTTP 404 for model '%s' (provider %s) -- model/endpoint "
                        "unavailable, not a key problem. Switch models. Body: %s",
                        model, provider, error_body[:300],
                    )
                    last_error = (
                        f"Model '{model}' unavailable (HTTP 404, not key-specific) -- "
                        f"switch models. Provider said: {error_body[:200]}"
                    )
                    break
                else:
                    # Truly unexpected status -- cautious default: still
                    # penalize, since an unrecognized code could genuinely
                    # be key-related and under-reacting risks looping on a
                    # bad key forever. Known-transient codes are handled
                    # above specifically so they don't hit this path.
                    if key_registry:
                        key_registry.set_cooldown(key, COOLDOWN_429, status=status, reason=f"unexpected HTTP {status}")
                    last_error = f"HTTP {status}"
                last_was_parse_error = False
            except errors.EngineParseError as exc:
                last_error = str(exc)
                last_was_parse_error = True
            except Exception as exc:
                # Network-level failure (DNS, timeout, no connectivity) --
                # never even reached Google's servers, so this says nothing
                # about any key. Cycling through 17 keys in immediate
                # succession during a real outage is pure wasted motion (all
                # of them fail identically) -- brief sleep instead, no
                # per-key penalty at all.
                last_error = str(exc)
                last_was_parse_error = False
                if attempt < self.max_retries - 1:
                    time.sleep(_backoff_delay(attempt))

        if last_was_parse_error:
            raise errors.EngineParseError(f"All retries exhausted. Last error: {last_error}")
        raise RuntimeError(f"All retries exhausted. Last error: {last_error}")

def health_check_ping(prompter: "RestPrompter") -> tuple[bool, str]:
    """One minimal, single-attempt API call at startup so a bad key or an
    unavailable model surfaces immediately, instead of mid-conversation on
    the first real turn. Deliberately does not reuse the caller's configured
    max_retries — a real conversational failure should retry across keys,
    but a startup health check should fail fast and report, not spend the
    same retry budget masking a problem the user needs to see right away.
    """
    hc_timeout = int(prompter.config.get("health_check_timeout_seconds", 30) or 30)
    probe = RestPrompter(
        prompter.key_reg, prompter.model_reg, prompter.catalog_path,
        prompter.config, timeout=hc_timeout, max_retries=1, logs_dir=prompter.logs_dir,
    )
    try:
        probe.prompt([{"role": "user", "content": "ping"}], "")
        return True, f"Health check OK (model: {prompter.model_reg.active})"
    except Exception as exc:
        return False, f"Health check FAILED (model: {prompter.model_reg.active}): {exc}"


def build_default_keys_bejson(path: Path) -> None:
    if path.exists():
        return
    doc = bejson_core_create_104a("ApiKey", list(_KEY_FIELDS), [])
    if not bejson_core_atomic_write(str(path), doc):
        logger.error("[Engine_REST] Atomic write failed for %s", path)

def sync_keys_from_env_file(
    keys_path: Path,
    env_file_path: Path,
    key_prefix: str = "GEMINI_KEY_",
    diagnostics: list[str] = None,
) -> int:
    """
    Pull API keys out of a GlobalEnv BEJSON 104a env file (var_name /
    var_value / var_type rows) whose var_name starts with key_prefix, and
    merge any not already present into keys_path. Also deactivates (is_active
    = False) any keys.bejson row whose label came from this key_prefix but
    whose value is no longer present in env_file (revoked key), and
    reactivates one that reappears. Never touches a row whose label doesn't
    match key_prefix (a hand-added key is never auto-deactivated). Idempotent
    — safe to call on every startup; never duplicates a key already on file,
    never logs key material.

    Returns the number of newly added keys (deactivate/reactivate counts are
    logged, not returned, to keep the existing call-site contract stable).
    Returns 0 (with a logged warning, not a raised exception) if
    env_file_path is missing, unreadable, or fails structural validation — a
    missing env file on a given device must not prevent the agent from
    starting with whatever keys are already in keys_path.

    2026-08-20: added the optional diagnostics list. Elton's real device
    showed exists=True for both env sources in the outer describe_env_
    sources() diagnostic (added 2026-08-16) yet still synced 0 keys total --
    that diagnostic only reports whether a path exists, not why a file that
    DOES exist still yielded nothing once opened. The actual reason (parse
    failure, structural-validation failure, zero matching rows) was only
    ever going to logger.warning() -- stderr, not the session transcript
    Elton actually shares. If a caller passes a list here, every "returning
    0 for a substantive reason" branch below appends a plain-language
    explanation to it instead of (or in addition to) just logging it.
    """
    env_file_path = Path(env_file_path)
    if not env_file_path.exists():
        logger.warning("[Engine_REST] env_file not found at %s — skipping key sync", env_file_path)
        if diagnostics is not None:
            diagnostics.append(f"{env_file_path}: does not exist")
        return 0

    env_doc = bejson_core_load_file(str(env_file_path))
    if not isinstance(env_doc, dict):
        logger.warning("[Engine_REST] Could not load env_file at %s — skipping key sync", env_file_path)
        if diagnostics is not None:
            diagnostics.append(f"{env_file_path}: exists but failed to load as JSON/BEJSON (see stderr for the parse error)")
        return 0
    result = validate_bejson(env_doc, is_file=False)
    if not result.valid:
        logger.warning(
            "[Engine_REST] env_file %s failed structural validation: %s — skipping key sync",
            env_file_path, result.errors,
        )
        if diagnostics is not None:
            diagnostics.append(f"{env_file_path}: loaded but failed validate_bejson: {'; '.join(result.errors)}")
        return 0

    env_fmap = bejson_core_get_field_map(env_doc)
    name_idx = env_fmap["var_name"]
    value_idx = env_fmap["var_value"]

    def _suffix_sort_key(row: list) -> int:
        name = row[name_idx] if len(row) > name_idx else ""
        tail = name[len(key_prefix):]
        return int(tail) if tail.isdigit() else 0

    candidate_rows = sorted(
        (
            row for row in env_doc.get("Values", [])
            if len(row) > max(name_idx, value_idx)
            and isinstance(row[name_idx], str)
            and row[name_idx].startswith(key_prefix)
            and row[value_idx]
        ),
        key=_suffix_sort_key,
    )
    # NOTE: no early-return on empty candidate_rows here (there used to be
    # one) -- if every GEMINI_KEY_* entry has been removed from env_file,
    # that's exactly the case pruning below needs to still run for.
    if not candidate_rows and diagnostics is not None:
        total_rows = len(env_doc.get("Values", []))
        diagnostics.append(
            f"{env_file_path}: loaded and valid, {total_rows} total row(s), "
            f"but none match var_name starting with '{key_prefix}' with a non-empty var_value"
        )

    _register_env_sources([env_file_path])
    existing_doc = None
    if keys_path.exists():
        scrub_key_file(keys_path)
        existing_doc = bejson_core_load_file(str(keys_path))
        if isinstance(existing_doc, dict):
            existing_doc = _keyfile_resolve(existing_doc)
    if not isinstance(existing_doc, dict):
        existing_doc = bejson_core_create_104a("ApiKey", list(_KEY_FIELDS), [])

    existing_fmap = bejson_core_get_field_map(existing_doc)
    key_idx = existing_fmap["api_key"]
    label_idx = existing_fmap["label"]
    active_idx = existing_fmap["is_active"]
    existing_rows = existing_doc.get("Values", [])
    existing_values = {r[key_idx] for r in existing_rows if len(r) > key_idx}

    field_idx = {f["name"]: i for i, f in enumerate(_KEY_FIELDS)}
    candidate_values = {row[value_idx] for row in candidate_rows}

    # 2026-10-10: permanent hash ledger -- a key flagged leaked/bad/revoked
    # is never re-added or reactivated, even if it was deleted from
    # keys.bejson long ago and has now crept back into the env file.
    key_ledger = KeyLedger(Path(keys_path).parent)
    blocked_seen = 0

    def _ledger_blocks(value: str, label: str) -> bool:
        nonlocal blocked_seen
        value_hash = key_ledger_hash_key(value)
        if not key_ledger.is_blocked(value_hash):
            return False
        blocked_seen += 1
        flags = ",".join(sorted(key_ledger.flags_for(value_hash) & BLOCKING_FLAGS))
        msg = (f"SECURITY: {label} in {env_file_path.name} matches a key previously flagged "
               f"'{flags}' (hash {key_ledger_short_hash(value_hash)}) -- NOT loaded. Remove it from the env file.")
        logger.warning("[Engine_REST] %s", msg)
        if diagnostics is not None:
            diagnostics.append(msg)
        return True

    existing_slots = []
    slot_idx_existing = existing_fmap.get("slot")
    if slot_idx_existing is not None:
        existing_slots = [r[slot_idx_existing] for r in existing_rows
                          if len(r) > slot_idx_existing and isinstance(r[slot_idx_existing], (int, float))]
    next_slot = int(max(existing_slots)) + 1 if existing_slots else len(existing_rows) + 1

    added = 0
    for row in candidate_rows:
        value = row[value_idx]
        if value in existing_values:
            continue
        if _ledger_blocks(value, row[name_idx]):
            continue
        new_row = [None] * len(_KEY_FIELDS)
        new_row[field_idx["api_key"]] = value
        new_row[field_idx["label"]] = row[name_idx]
        new_row[field_idx["is_active"]] = True
        
        new_row[field_idx["flag"]] = ""
        new_row[field_idx["uuid"]] = str(uuid.uuid4())
        new_row[field_idx["slot"]] = next_slot
        next_slot += 1
        new_row[field_idx["key_hash"]] = key_ledger_hash_key(value)

        existing_rows.append(new_row)
        existing_values.add(value)
        added += 1

    # BUGFIX 2026-07-23: previously sync only ever added keys -- a key
    # revoked/removed from env_file stayed active in keys.bejson forever,
    # permanently hitting rate limits/auth-cooldown instead of ever being
    # skipped. Deactivate any row whose label came from THIS key_prefix
    # (never touches a hand-added key with a different label) and whose
    # value is no longer present in env_file. Reactivate one that
    # reappears, in case a key was temporarily pulled and restored.
    #
    # BUGFIX 2026-08-20: only run the deactivate/reactivate pass when
    # this source file actually contained at least one row matching
    # key_prefix. A file that has ZERO matching rows (e.g. paths.json
    # which holds path vars, not API keys) has no authority to revoke
    # keys that another source (secureenv_file.json) contributed. The
    # multi-source wrapper calls this function once per source; without
    # this guard, the second call (paths.json, 0 GEMINI_KEY_* rows)
    # would deactivate every key the first call just added/reactivated.
    deactivated = 0
    reactivated = 0
    if candidate_rows:
        for r in existing_rows:
            if len(r) <= max(key_idx, label_idx, active_idx):
                continue
            label = r[label_idx]
            if not isinstance(label, str) or not label.startswith(key_prefix):
                continue
            is_env_key_still_present = r[key_idx] in candidate_values
            currently_active = r[active_idx] is not False
            if is_env_key_still_present and not currently_active:
                if _ledger_blocks(r[key_idx], label):
                    continue
                r[active_idx] = True
                reactivated += 1
            elif not is_env_key_still_present and currently_active:
                r[active_idx] = False
                deactivated += 1

    # 2026-10-13 audit P0-4: the ledger is authoritative. A row that is still
    # active but whose key hash carries a blocking flag (bad/revoked/leaked)
    # is taken out of rotation here regardless of what the env file says.
    # Un-flagging in the ledger is the only way back in.
    for r in existing_rows:
        if len(r) <= max(key_idx, label_idx, active_idx) or r[active_idx] is False:
            continue
        if isinstance(r[key_idx], str) and r[key_idx] and _ledger_blocks(r[key_idx], str(r[label_idx])):
            r[active_idx] = False
            deactivated += 1

    if added == 0 and deactivated == 0 and reactivated == 0:
        return 0

    doc = bejson_core_create_104a("ApiKey", list(_KEY_FIELDS), existing_rows)
    if not _keyfile_write(keys_path, doc):
        logger.error("[Engine_REST] Atomic write failed for %s", keys_path)
        return 0

    logger.info(
        "[Engine_REST] Key sync (prefix=%s): %d added, %d deactivated, %d reactivated",
        key_prefix, added, deactivated, reactivated,
    )
    return added

def sync_keys_from_env_sources(
    keys_path: Path,
    config: dict,
    key_prefix: str = "GEMINI_KEY_",
) -> tuple[int, str]:
    """
    New split-scheme entry point. Resolves env_secure_file_path +
    env_paths_file_path (or the legacy env_file_path fallback) via
    lib_bejson_newagent_env.resolve_env_bejson_sources(), then calls
    sync_keys_from_env_file() once per resolved source. GEMINI_KEY_* rows
    live in the secure file in practice, but this doesn't assume that --
    every resolved source is checked, so a key mistakenly placed in the
    paths file is still picked up.

    Returns (total_added, detail) -- detail is "" when total_added > 0,
    otherwise a human-readable explanation of why every resolved source
    yielded nothing. Changed from a bare int 2026-08-20: checked all 3
    call sites (agent.py/webagent.py/cliagent.py) first and confirmed none
    of them captured the return value, so this doesn't actually break
    anything despite the earlier docstring's promise to keep the contract
    stable -- but agent.py now captures and logs `detail` into the session
    transcript, which is the whole point of this change (see below).

    2026-08-20: the describe_env_sources() diagnostic (2026-08-16) reported
    exists=True on both of Elton's real files, yet total still came back 0
    -- proving a file existing isn't the same as it actually yielding keys
    once opened, and the real per-file reason (parse failure, validation
    failure, zero matching rows -- see sync_keys_from_env_file's new
    diagnostics param) was only ever reaching stderr via logger.warning,
    never the session transcript. Now collects those per-file reasons and
    folds them into `detail`.
    """
    total_added = 0
    per_file_diagnostics: list[str] = []
    _register_env_sources(newagent_env.resolve_env_bejson_sources(config))
    for src in newagent_env.resolve_env_bejson_sources(config):
        total_added += sync_keys_from_env_file(keys_path, src, key_prefix, diagnostics=per_file_diagnostics)
    detail = ""
    if total_added == 0:
        # 2026-08-20: total_added counts NEWLY added keys, not total active
        # keys -- an idempotent re-run where every key from env_file was
        # already in keys.bejson correctly reports total_added == 0 too,
        # which used to fire this same "Synced 0 keys" alarm even though
        # nothing is actually wrong. Check keys.bejson's real current
        # active count for this key_prefix before crying wolf.
        existing_active = 0
        if keys_path.exists():
            existing_doc = bejson_core_load_file(str(keys_path))
            if isinstance(existing_doc, dict):
                fmap = bejson_core_get_field_map(existing_doc)
                label_i, active_i = fmap["label"], fmap["is_active"]
                existing_active = sum(
                    1 for r in existing_doc.get("Values", [])
                    if len(r) > max(label_i, active_i)
                    and isinstance(r[label_i], str) and r[label_i].startswith(key_prefix)
                    and r[active_i] is not False
                )
        if existing_active == 0:
            diag = newagent_env.describe_env_sources(config)
            file_detail = " | ".join(per_file_diagnostics) if per_file_diagnostics else "(all resolved sources yielded keys=0 with no specific reason recorded)"
            detail = f"{diag} DETAIL: {file_detail}"
            logger.warning("[EnvSync] Synced 0 keys. %s", detail)
    return total_added, detail

def build_default_models_bejson(path: Path, default_model: str = "gemini-3.6-flash") -> None:
    if path.exists():
        return
    doc = bejson_core_create_104a(
        "ModelConfig", list(_MODEL_FIELDS), [["active_model", default_model]]
    )
    if not bejson_core_atomic_write(str(path), doc):
        logger.error("[Engine_REST] Atomic write failed for %s", path)

def build_default_model_catalog(path: Path) -> None:
    """Seed the numbered Gemini model catalog on first run. Never overwrites
    an existing file -- if Elton has already edited/reordered it, that copy wins."""
    if path.exists():
        return
    doc = bejson_core_create_104a(
        "GeminiModelCatalog", list(_CATALOG_FIELDS),
        [list(row) for row in DEFAULT_MODEL_CATALOG],
    )
    if not bejson_core_atomic_write(str(path), doc):
        logger.error("[Engine_REST] Atomic write failed for %s", path)


def backfill_model_catalog_api_profile(path: Path) -> None:
    """Pre-pkg031 catalog files (from an install that ran build_default_model_
    catalog before api_profile existed) have 6-field rows. Without this, every
    row would silently read api_profile=None -> fall back to 'legacy', which
    would send temperature/topP/topK/candidateCount + thinkingBudget to the
    two 3.x rows (model_string gemini-3.5-flash-lite / gemini-3.6-flash) --
    exactly the malformed-request risk this feature exists to prevent. Adds
    the missing field + backfills each existing row's value from
    DEFAULT_MODEL_CATALOG by model_string match (falls back to 'legacy' only
    for a row with no match there, e.g. one Elton added by hand). Leaves
    every other already-stored value (including hand-edited notes/tier/
    status on known rows) untouched. No-ops if the file doesn't exist yet or
    already has the field."""
    if not path.exists():
        return
    doc = _load_validated(path)
    if doc is None:
        return
    fmap = bejson_core_get_field_map(doc)
    if "api_profile" in fmap:
        return

    _catalog_fmap = {f["name"]: i for i, f in enumerate(_CATALOG_FIELDS)}
    known_profiles = {
        row[_catalog_fmap["model_string"]]: row[_catalog_fmap["api_profile"]]
        for row in DEFAULT_MODEL_CATALOG
    }
    model_idx = fmap["model_string"]
    rows = doc.get("Values", [])
    for row in rows:
        model_string = row[model_idx] if len(row) > model_idx else None
        row.append(known_profiles.get(model_string, "legacy"))

    doc["Fields"] = list(_CATALOG_FIELDS)
    doc["Values"] = rows
    if not bejson_core_atomic_write(str(path), doc):
        logger.error("[Engine_REST] Atomic write failed for %s", path)
    else:
        logger.info("[Engine_REST] Backfilled api_profile onto %d catalog row(s)", len(rows))

def backfill_model_catalog_provider(path: Path) -> None:
    """Same migration pattern as backfill_model_catalog_api_profile: a
    catalog file written before the 'provider' column existed has 7-field
    rows and would silently read provider=None -> fall back to 'gemini' at
    lookup time anyway, but this backfill makes that explicit on disk
    instead of leaving it implicit. No-ops if the file doesn't exist yet or
    already has the field. Every row backfilled this way is 'gemini' --
    a row for any other provider only ever gets added by explicit new data
    (e.g. the qwen3.6-35b/provocative row), never inferred here."""
    if not path.exists():
        return
    doc = _load_validated(path)
    if doc is None:
        return
    fmap = bejson_core_get_field_map(doc)
    if "provider" in fmap:
        return

    rows = doc.get("Values", [])
    for row in rows:
        row.append("gemini")

    doc["Fields"] = list(_CATALOG_FIELDS)
    doc["Values"] = rows
    if not bejson_core_atomic_write(str(path), doc):
        logger.error("[Engine_REST] Atomic write failed for %s", path)
    else:
        logger.info("[Engine_REST] Backfilled provider onto %d catalog row(s)", len(rows))


def load_model_catalog(path: Path) -> list[dict]:
    """Return catalog rows as dicts keyed by field name, sorted by model_number."""
    if not path.exists():
        return []
    doc = _load_validated(path)
    if doc is None:
        return []
    fmap = bejson_core_get_field_map(doc)
    rows = []
    for row in doc.get("Values", []):
        entry = {name: row[idx] for name, idx in fmap.items() if idx < len(row)}
        rows.append(entry)
    rows.sort(key=lambda r: r.get("model_number", 0))
    return rows


def check_catalog_key_expiry(catalog: list[dict], warn_within_days: int = 7) -> list[str]:
    """FIX (2026-08-31, audit F-46): a temporary/beta provider key's expiry
    date used to only ever live as free text inside a catalog row's own
    notes column (e.g. "...key valid through 2026-08-27.") -- readable by
    a person scanning the catalog by eye, but nothing in code ever parsed
    it or warned about it. Reads the key_valid_through field (added
    alongside this fix; empty for any row with no known expiry -- most
    entries are standard GA models with no such date at all) and returns
    a list of human-readable warning strings for anything already
    expired or expiring within warn_within_days. An unparseable date
    string is reported as its own warning rather than silently ignored
    or raising -- a typo'd date is exactly the kind of thing this check
    exists to catch, not something it should quietly swallow.
    """
    warnings = []
    today = datetime.now().date()
    for row in catalog:
        raw_date = (row.get("key_valid_through") or "").strip()
        if not raw_date:
            continue
        try:
            expiry = datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            warnings.append(
                f"{row.get('display_name', row.get('model_string', '?'))}: "
                f"key_valid_through value '{raw_date}' isn't a valid YYYY-MM-DD date -- check the catalog entry."
            )
            continue
        days_left = (expiry - today).days
        name = row.get("display_name") or row.get("model_string") or "?"
        if days_left < 0:
            warnings.append(f"{name}: key EXPIRED {-days_left} day(s) ago ({raw_date}) -- this provider will likely fail.")
        elif days_left <= warn_within_days:
            warnings.append(f"{name}: key expires in {days_left} day(s) ({raw_date}) -- plan a replacement soon.")
    return warnings


def is_openrouter_free_model(model: dict) -> bool:
    """Check if an OpenRouter model record is 100% free tier.
    Matches CLI_AI's detection logic:
    1. Authoritative check: prompt_cost == 0.0 and completion_cost == 0.0 in pricing object.
    2. Fallback check: model ID ends with ':free' or '-free', or is 'openrouter/free'.
    Excludes non-text/per-request non-zero charges (e.g. music/image generation).
    """
    model_id = str(model.get("id", ""))
    if model_id.endswith(":free") or model_id.endswith("-free") or model_id == "openrouter/free":
        return True

    pricing = model.get("pricing") or {}
    try:
        prompt_cost = float(pricing.get("prompt", "1") or "1")
        completion_cost = float(pricing.get("completion", "1") or "1")
        desc = (model.get("description") or "").lower()
        if prompt_cost == 0.0 and completion_cost == 0.0:
            if "priced at" not in desc and "$0." not in desc and "per song" not in desc and "per image" not in desc:
                return True
    except (TypeError, ValueError):
        pass
    return False


def fetch_openrouter_free_models(api_key: Optional[str] = None, timeout: float = 15.0) -> list[dict]:
    """Pull live model catalog from OpenRouter GET https://openrouter.ai/api/v1/models
    and filter for free-tier models only. Returns a list of dicts:
    [{'id': str, 'name': str, 'description': str, 'context_length': int}]
    """
    url = "https://openrouter.ai/api/v1/models"
    headers = {"User-Agent": "NewAgent"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = data.get("data", [])
            free_models = []
            for m in models:
                if m.get("id") and is_openrouter_free_model(m):
                    free_models.append({
                        "id": m["id"],
                        "name": m.get("name") or m["id"],
                        "description": m.get("description") or "OpenRouter free model tier.",
                        "context_length": m.get("context_length") or 0,
                    })
            return free_models
    except Exception as e:
        logger.warning(f"[OpenRouter] Failed to fetch live models: {e}")
        return []


def sync_openrouter_free_models_to_catalog(catalog_path: Path, api_key: Optional[str] = None) -> tuple[bool, int, str]:
    """Dynamically pull live free models from OpenRouter and sync them into
    the BEJSON 104a catalog at catalog_path.
    Preserves all Gemini and static non-free rows, replacing only the
    ephemeral/free OpenRouter entries.
    Returns (success: bool, count: int, message: str).
    """
    if not catalog_path.exists():
        return False, 0, f"Catalog file not found: {catalog_path}"

    doc = bejson_core_load_file(str(catalog_path))
    if not isinstance(doc, dict) or "Values" not in doc:
        return False, 0, f"Invalid BEJSON catalog at {catalog_path}"

    fmap = bejson_core_get_field_map(doc)
    required_fields = ["model_number", "model_string", "display_name", "tier", "status", "notes", "api_profile", "provider", "key_valid_through"]
    for rf in required_fields:
        if rf not in fmap:
            return False, 0, f"Missing required catalog field: {rf}"

    # Fetch live free models from OpenRouter
    free_models = fetch_openrouter_free_models(api_key=api_key)
    if not free_models:
        return False, 0, "Failed to fetch live models from OpenRouter or no free models returned."

    # Preserved rows are the core static catalog entries (rows 1-10: Gemini 1-8, Provocative 9, Claude 10)
    preserved_rows = []
    seen_strings = set()
    for row in doc.get("Values", []):
        num = row[fmap["model_number"]] if fmap["model_number"] < len(row) else 0
        prov = row[fmap["provider"]] if fmap["provider"] < len(row) else ""
        m_str = str(row[fmap["model_string"]] if fmap["model_string"] < len(row) else "")
        if (prov != "openrouter" or m_str == "anthropic/claude-sonnet-5.5" or num <= 10) and m_str not in seen_strings:
            preserved_rows.append(row)
            seen_strings.add(m_str)

    # Sort preserved rows by model_number
    preserved_rows.sort(key=lambda r: r[fmap["model_number"]])
    max_num = max(r[fmap["model_number"]] for r in preserved_rows) if preserved_rows else 0

    # Build new rows for free models
    num_fields = len(doc.get("Fields", []))
    new_rows = list(preserved_rows)
    for m in free_models:
        if m["id"] in seen_strings:
            continue
        seen_strings.add(m["id"])
        max_num += 1
        new_row = [None] * num_fields
        new_row[fmap["model_number"]] = max_num
        new_row[fmap["model_string"]] = m["id"]
        raw_name = m["name"]
        disp_name = raw_name if "(free)" in raw_name.lower() or "(OpenRouter)" in raw_name else f"{raw_name} (OpenRouter)"
        new_row[fmap["display_name"]] = disp_name
        new_row[fmap["tier"]] = "flash"
        new_row[fmap["status"]] = "GA"
        notes = (m.get("description") or "OpenRouter free model tier.").replace("\n", " ")
        if len(notes) > 120:
            notes = notes[:117] + "..."
        new_row[fmap["notes"]] = notes
        new_row[fmap["api_profile"]] = "legacy"
        new_row[fmap["provider"]] = "openrouter"
        new_row[fmap["key_valid_through"]] = ""
        new_rows.append(new_row)

    doc["Values"] = new_rows
    if not bejson_core_atomic_write(str(catalog_path), doc):
        return False, 0, f"Failed to atomically write updated catalog to {catalog_path}"

    return True, len(free_models), f"Synced {len(free_models)} free OpenRouter models into catalog"
