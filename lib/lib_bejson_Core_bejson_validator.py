"""
Library:         lib_bejson_Core_bejson_validator.py
Family:          Core
Module Purpose:  Structural validator for BEJSON 104, 104a and 104db (mandatory keys, Records_Type, Fields, Values, version-specific rules). MFDB rules live in the mfdb_validator module.
Architecture:    Format-level BEJSON layer that works on any BEJSON document (104, 104a, 104db) through positional Fields/Values and the field-map cache. It does not orchestrate MFDB and is not specific to 104db.
Format_Scope:    104 | 104a | 104db (generic)
Glossary:        BEJSON 104, 104a and 104db are the three file formats (Format_Version). 104db = ONE file holding 2+ entity types
                 (Record_Type_Parent discriminator, null-padding). MFDB is NOT a format and NOT 104db: it is a layer made of one 104a manifest
                 (104a.mfdb.bejson) plus dense 104 entity files linked by Parent_Hierarchy. MFDB-132 = an MFDB packed into one Chunked-104a document.
Version:         2.3.1
Release_Version: 300
Date:            2026-12-20
Author:          Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton
Format_Creator:  Elton Boehnen
RELATIONAL_ID:   6510f0c0-4bad-4bde-a3d6-a95ead7a8815
Changelog:
  2.3.0 (2026-12-20): Strict closed-set 6-type enforcement (only string, integer, number, boolean, array, object; 104a primitives only),
                      reject empty/non-list Fields and non-string/blank field names or types, reject NaN/Infinity on number,
                      validate Records_Type non-empty unique strings, enforce 104db Fields[0].type=="string", valid Record_Type_Parent
                      ownership, null-padding on non-applicable cells, and disallow Parent_Hierarchy in 104db.
"""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Set, Union

try:
    from lib_bejson_Core_bejson_errors import (
        E_INVALID_JSON,
        E_MISSING_MANDATORY_KEY,
        E_INVALID_FORMAT,
        E_INVALID_VERSION,
        E_INVALID_RECORDS_TYPE,
        E_INVALID_FIELDS,
        E_INVALID_VALUES,
        E_TYPE_MISMATCH,
        E_RECORD_LENGTH_MISMATCH,
        E_RESERVED_KEY_COLLISION,
        E_INVALID_RECORD_TYPE_PARENT,
        E_FILE_NOT_FOUND
    )
except ImportError as e:
    import logging
    logging.critical(f"[VALIDATOR] FATAL: Error registry unreachable: {e}")
    raise SystemExit(1)

VALID_VERSIONS = {"104", "104a", "104db"}
VALID_FIELD_TYPES = {"string", "integer", "number", "boolean", "array", "object"}
PRIMITIVE_FIELD_TYPES = frozenset({"string", "integer", "number", "boolean"})
MANDATORY_KEYS = ("Format", "Format_Version", "Format_Creator", "Records_Type", "Fields", "Values")
IN_MEMORY_ONLY_KEYS = frozenset({"_nesting_field_map", "_nestingFieldMap", "_bejson_source_sig"})  # other in-memory caches (never persisted)
FIELD_MAP_CACHE_KEY = "_bejson_field_map"  # in-memory only; legitimate on dict input, forbidden in files/strings

@dataclass
class ValidationResult:
    valid: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    current_file: str = ""

    # Records a validation error and marks the result invalid.
    def add_error(self, message: str):
        self.valid = False
        self.errors.append(message)

    # Records a non-fatal warning; the result stays valid.
    def add_warning(self, message: str):
        self.warnings.append(message)

    # Property alias for .valid so both result.valid and result.is_valid work.
    @property
    def is_valid(self) -> bool:
        return self.valid

class BEJSONValidationError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code

# Step 1: parses the input (JSON string, in-memory dict, or file path when is_file=True) and rejects invalid JSON.
def bejson_validator_check_json_syntax(input_data, res: ValidationResult, is_file=False):
    if is_file:
        path = Path(input_data)
        if not path.exists():
            raise BEJSONValidationError(f"File not found: {input_data}", E_FILE_NOT_FOUND)
        content = path.read_text(encoding='utf-8')
        res.current_file = str(path)
    else:
        content = input_data

    if isinstance(content, dict):
        return content
    try:
        return json.loads(content)
    except Exception as e:
        raise BEJSONValidationError(f"Invalid JSON: {e}", E_INVALID_JSON)

# Step 2: checks the six mandatory keys, Format == 'BEJSON', Format_Creator == 'Elton Boehnen', and a known Format_Version ('104', '104a', '104db'). Returns the version.
def bejson_validator_check_mandatory_keys(doc):
    if not isinstance(doc, dict):
        raise BEJSONValidationError("BEJSON root must be a JSON object", E_INVALID_FORMAT)
    for key in MANDATORY_KEYS:
        if key not in doc:
            raise BEJSONValidationError(f"Missing key: {key}", E_MISSING_MANDATORY_KEY)
    if doc["Format"] != "BEJSON":
        raise BEJSONValidationError("Invalid Format", E_INVALID_FORMAT)
    if doc["Format_Creator"] != "Elton Boehnen":
        raise BEJSONValidationError("Invalid Format_Creator: Must be 'Elton Boehnen'", E_INVALID_FORMAT)
    version = doc.get("Format_Version", "")
    if not isinstance(version, str) or version not in VALID_VERSIONS:
        raise BEJSONValidationError(f"Invalid version: {version}", E_INVALID_VERSION)
    return version

# Step 3: Records_Type must be a list of unique non-empty strings. 104 and 104a require exactly ONE type; 104db requires TWO or more.
def bejson_validator_check_records_type(doc, version):
    rt = doc["Records_Type"]
    if not isinstance(rt, list):
        raise BEJSONValidationError("Records_Type must be a list", E_INVALID_RECORDS_TYPE)
    count = len(rt)
    if version in ("104", "104a"):
        if count != 1:
            raise BEJSONValidationError(f"BEJSON {version} must have exactly 1 record type. Found {count}.", E_INVALID_RECORDS_TYPE)
    elif version == "104db":
        if count < 2:
            raise BEJSONValidationError("104db requires 2+ types", E_INVALID_RECORDS_TYPE)
    seen = set()
    for idx, entry in enumerate(rt):
        if not isinstance(entry, str) or not entry.strip():
            raise BEJSONValidationError(f"Records_Type[{idx}] must be a non-empty string", E_INVALID_RECORDS_TYPE)
        if entry in seen:
            raise BEJSONValidationError(f"Duplicate Records_Type entry '{entry}'", E_INVALID_RECORDS_TYPE)
        seen.add(entry)

# Step 4 (104db only; no-op for 104/104a): the first field must be named Record_Type_Parent (type 'string') and every row's column-0 value must be one of Records_Type.
def bejson_validator_check_record_type_parent(doc, version):
    if version != "104db": return True
    fields = doc["Fields"]
    if (
        not isinstance(fields, list)
        or not fields
        or not isinstance(fields[0], dict)
        or fields[0].get("name") != "Record_Type_Parent"
        or fields[0].get("type") != "string"
        or "Record_Type_Parent" in fields[0]
    ):
        raise BEJSONValidationError(
            "104db first field must be {'name': 'Record_Type_Parent', 'type': 'string'} without an owning Record_Type_Parent key",
            E_INVALID_RECORD_TYPE_PARENT,
        )
    valid_types = set(doc["Records_Type"])
    values = doc["Values"]
    if not isinstance(values, list):
        raise BEJSONValidationError("Values must be a list", E_INVALID_FORMAT)
    for i, record in enumerate(values):
        if not isinstance(record, list):
            raise BEJSONValidationError(f"Row {i} must be a list", E_RECORD_LENGTH_MISMATCH)
        if not record: continue
        rtp = record[0]
        if not isinstance(rtp, str) or rtp not in valid_types:
            raise BEJSONValidationError(f"Invalid Record_Type_Parent '{rtp}' at row {i}", E_INVALID_RECORD_TYPE_PARENT)
    return True

# Step 5: every field needs a non-empty string name and a lowercase type strictly from VALID_FIELD_TYPES (the 6 canonical types).
# 104a forbids non-primitive types (array/object). In 104db every field except Record_Type_Parent must carry a Record_Type_Parent property naming a valid entity in Records_Type.
def bejson_validator_check_fields_structure(doc, version):
    fields = doc["Fields"]
    if not isinstance(fields, list) or len(fields) == 0:
        raise BEJSONValidationError("Fields must be a non-empty list", E_INVALID_FIELDS)
    valid_types = set(doc["Records_Type"]) if version == "104db" else set()
    for i, f in enumerate(fields):
        if not isinstance(f, dict):
            raise BEJSONValidationError(f"Field {i} must be an object", E_INVALID_FIELDS)
        fname = f.get("name")
        ftype = f.get("type")
        if not isinstance(fname, str) or not fname.strip():
            raise BEJSONValidationError(f"Field {i} missing valid string name", E_INVALID_FIELDS)
        if not isinstance(ftype, str) or ftype not in VALID_FIELD_TYPES:
            raise BEJSONValidationError(
                f"Field '{fname}' (index {i}) has invalid type '{ftype}'. "
                f"Must be exactly one of {sorted(VALID_FIELD_TYPES)} (lowercase).",
                E_INVALID_FIELDS,
            )
        if version == "104a" and ftype not in PRIMITIVE_FIELD_TYPES:
            raise BEJSONValidationError(
                f"104a forbids complex type '{ftype}'. "
                "Use Format_Version \"104\" for schemas requiring array or object fields.",
                E_INVALID_FIELDS,
            )
        if version == "104db" and i > 0:
            owner = f.get("Record_Type_Parent")
            if not isinstance(owner, str) or owner not in valid_types:
                raise BEJSONValidationError(
                    f"Field '{fname}' missing or invalid Record_Type_Parent '{owner}' in 104db",
                    E_INVALID_RECORD_TYPE_PARENT,
                )
    return len(fields)

# Step 6: every row must have exactly one cell per field and each non-null cell must match its field type
# (string, integer, number, boolean, array, object; bool is not accepted as integer/number; NaN/Inf rejected).
# In 104db, fields owned by another Record_Type_Parent must be null (null-padding).
def bejson_validator_check_values(doc, version, fields_count):
    fields = doc["Fields"]
    values = doc["Values"]
    if not isinstance(values, list):
        raise BEJSONValidationError("Values must be a list", E_INVALID_FORMAT)
    for i, record in enumerate(values):
        if not isinstance(record, list):
            raise BEJSONValidationError(f"Values[{i}] must be a list", E_INVALID_VALUES)
        if len(record) != fields_count:
            raise BEJSONValidationError(f"Length mismatch at row {i}", E_RECORD_LENGTH_MISMATCH)
        row_entity = record[0] if version == "104db" and fields_count > 0 else None
        for j, val in enumerate(record):
            ftype = fields[j].get("type")
            fname = fields[j].get("name")
            if val is None:
                continue

            if version == "104db" and j > 0:
                fowner = fields[j].get("Record_Type_Parent")
                if fowner != row_entity:
                    raise BEJSONValidationError(
                        f"104db null-padding violation at row {i}, col {j} ({fname}): "
                        f"field belongs to '{fowner}', not '{row_entity}'; must be null",
                        E_TYPE_MISMATCH,
                    )

            # Strict closed-set 6-type value validation
            if ftype == "string":
                if not isinstance(val, str):
                    raise BEJSONValidationError(f"Type mismatch at row {i}, col {j} ({fname}): expected string", E_TYPE_MISMATCH)
            elif ftype == "integer":
                if not isinstance(val, int) or isinstance(val, bool):
                    raise BEJSONValidationError(f"Type mismatch at row {i}, col {j} ({fname}): expected integer", E_TYPE_MISMATCH)
            elif ftype == "number":
                if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(val):
                    raise BEJSONValidationError(
                        f"Type mismatch at row {i}, col {j} ({fname}): expected finite number, got {type(val).__name__}",
                        E_TYPE_MISMATCH,
                    )
            elif ftype == "boolean":
                if not isinstance(val, bool):
                    raise BEJSONValidationError(f"Type mismatch at row {i}, col {j} ({fname}): expected boolean", E_TYPE_MISMATCH)
            elif ftype == "array":
                if not isinstance(val, list):
                    raise BEJSONValidationError(f"Type mismatch at row {i}, col {j} ({fname}): expected array", E_TYPE_MISMATCH)
            elif ftype == "object":
                if not isinstance(val, dict):
                    raise BEJSONValidationError(f"Type mismatch at row {i}, col {j} ({fname}): expected object", E_TYPE_MISMATCH)
            else:
                raise BEJSONValidationError(
                    f"Field '{fname}' (col {j}) has invalid type '{ftype}'. "
                    f"Must be exactly one of {sorted(VALID_FIELD_TYPES)} (lowercase).",
                    E_INVALID_FIELDS,
                )

# Rejects a document whose Fields contain the same name twice (E_INVALID_FIELDS). Applies to 104, 104a and 104db.
def bejson_validator_check_field_names_unique(doc):
    seen = set()
    for i, f in enumerate(doc["Fields"]):
        fname = f.get("name")
        if fname in seen:
            raise BEJSONValidationError(f"Duplicate field name '{fname}' at index {i}", E_INVALID_FIELDS)
        seen.add(fname)

# Handles the reserved in-memory key _bejson_field_map.
def bejson_validator_check_field_map_cache(doc, persisted):
    """The field-map cache is an in-memory artifact. A persisted copy is hostile or stale; an
    in-memory copy must agree with Fields or downstream lookups read wrong columns."""
    if FIELD_MAP_CACHE_KEY not in doc: return
    if persisted:
        raise BEJSONValidationError(
            f"Reserved key '{FIELD_MAP_CACHE_KEY}' must not be persisted (in-memory cache only)", E_RESERVED_KEY_COLLISION)
    cached, fields = doc[FIELD_MAP_CACHE_KEY], doc["Fields"]
    expected = {(f.get("name") if isinstance(f, dict) else str(f)): i for i, f in enumerate(fields)}
    ok = isinstance(cached, dict) and dict(cached) == expected and len(expected) == len(fields)
    if not ok:
        raise BEJSONValidationError(f"In-memory '{FIELD_MAP_CACHE_KEY}' does not match Fields (stale or forged)", E_RESERVED_KEY_COLLISION)

# Step 7: custom top-level keys. 104 allows only Parent_Hierarchy beyond mandatory 6; 104db allows NO custom top-level keys (not even Parent_Hierarchy); 104a allows custom headers.
def bejson_validator_check_custom_headers(doc, version, persisted=True):
    mandatory_set = set(MANDATORY_KEYS)
    for key in doc:
        if key in mandatory_set or key == FIELD_MAP_CACHE_KEY:
            continue
        if key == "Parent_Hierarchy" and version in ("104", "104a"):
            if version == "104" and not isinstance(doc[key], str):
                raise BEJSONValidationError("Parent_Hierarchy must be a string in BEJSON 104", E_INVALID_FORMAT)
            continue
        if isinstance(key, str) and key.startswith("_"):
            if persisted or key not in IN_MEMORY_ONLY_KEYS:
                raise BEJSONValidationError(f"Reserved key collision: '{key}' uses the reserved '_' prefix", E_RESERVED_KEY_COLLISION)
            continue
        if version in ("104", "104db"):
            raise BEJSONValidationError(f"Custom key '{key}' forbidden in {version}", E_RESERVED_KEY_COLLISION)

# Runs all steps for a document, string or file and returns a ValidationResult (valid, errors, warnings).
def validate_bejson(input_data: Union[str, dict], is_file: bool = False) -> ValidationResult:
    """Thread-safe validation. Returns a ValidationResult object."""
    res = ValidationResult()
    try:
        doc = bejson_validator_check_json_syntax(input_data, res, is_file=is_file)
        version = bejson_validator_check_mandatory_keys(doc)
        persisted = is_file or not isinstance(input_data, dict)
        bejson_validator_check_custom_headers(doc, version, persisted)
        bejson_validator_check_records_type(doc, version)
        bejson_validator_check_record_type_parent(doc, version)
        fields_count = bejson_validator_check_fields_structure(doc, version)
        bejson_validator_check_field_names_unique(doc)
        bejson_validator_check_field_map_cache(doc, persisted)
        bejson_validator_check_values(doc, version, fields_count)
    except BEJSONValidationError as e:
        res.add_error(str(e))
    except Exception as e:
        res.add_error(f"Unexpected validation error: {e}")
    return res

# Runs validate_bejson and returns a human-readable report string.
def bejson_validator_get_report(input_data, is_file: bool = False) -> str:
    """Return a human-readable validation report string."""
    res = validate_bejson(input_data, is_file=is_file)
    lines = ["BEJSON Validation Report"]
    lines.append("  File: " + (res.current_file or "<string>"))
    lines.append("  Valid: " + str(res.valid))
    if res.errors:
        lines.append("  Errors:")
        for e in res.errors:
            lines.append("    - " + e)
    if res.warnings:
        lines.append("  Warnings:")
        for w in res.warnings:
            lines.append("    - " + w)
    return "\n".join(lines)

# String/file validation wrappers that raise BEJSONValidationError on the first error
def bejson_validator_validate_string(json_string):
    res = validate_bejson(json_string)
    if not res.valid:
        raise BEJSONValidationError(res.errors[0], E_INVALID_FORMAT)
    return True

def bejson_validator_validate_file(file_path):
    res = validate_bejson(file_path, is_file=True)
    if not res.valid:
        raise BEJSONValidationError(res.errors[0], E_INVALID_FORMAT)
    return True
