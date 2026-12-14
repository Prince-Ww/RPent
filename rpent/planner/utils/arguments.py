# Copyright 2026 The RPent Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Normalize raw JSON decimals and schema-directed tool arguments."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any

from jsonschema import Draft202012Validator

# Consume quoted strings whole, including escapes. Match only extra zeros
# before a complete decimal value in an object or array.
_STRING_OR_EXTRA_ZEROS = re.compile(
    r'"(?:[^"\\]|\\.)*"|(?P<prefix>[:,\[]\s*-?)0+(?=0\.[0-9]+\s*[,}\]])'
)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Non-JSON numeric constant: {value}")


def repair_json_decimals(arguments: str) -> str:
    """Remove extra zeros from unquoted decimals such as -00.6.

    Leave other syntax errors intact for the SDK's validation and retry path.
    """
    if "00." not in arguments:
        return arguments
    repaired = _STRING_OR_EXTRA_ZEROS.sub(
        lambda match: match["prefix"] or match[0], arguments
    )
    if repaired == arguments:
        return arguments
    try:
        json.loads(repaired, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        return arguments
    return repaired


def decode_json_arguments(
    arguments: dict[str, Any], validator: Draft202012Validator
) -> dict[str, Any]:
    """Decode strings rejected by explicit array or numeric schema types.

    Text-compatible fields stay unchanged. Return a copy to preserve the original
    model response; callers must still validate the complete decoded arguments.
    """
    decoded = deepcopy(arguments)
    while True:
        changed = False
        for error in list(validator.iter_errors(decoded)):
            if error.validator != "type" or not isinstance(error.instance, str):
                continue
            kinds = error.validator_value
            kinds = {kinds} if isinstance(kinds, str) else set(kinds)
            if "string" in kinds:
                continue
            kinds &= {"array", "number", "integer"}
            if not kinds:
                continue
            try:
                value = json.loads(error.instance, parse_constant=_reject_json_constant)
            except ValueError:
                continue
            if not any(validator.TYPE_CHECKER.is_type(value, kind) for kind in kinds):
                continue
            path = list(error.absolute_path)
            parent = decoded
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = value
            changed = True
        if not changed:
            return decoded
