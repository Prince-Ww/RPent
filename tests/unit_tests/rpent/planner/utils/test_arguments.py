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

"""Schema-directed decoding never reinterprets legitimate text arguments."""

import copy

import pytest
from jsonschema import Draft202012Validator

from rpent.planner.utils.arguments import decode_json_arguments


@pytest.mark.parametrize("text", ["[1, 2]", "0.08", "null", "true", '{"x": 1}'])
def test_decode_uses_nested_schema_types_and_preserves_text(text):
    schema = {
        "type": "object",
        "properties": {
            "label": {"type": "string"},
            "choice": {"type": ["string", "array"]},
            "records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "point": {
                            "type": ["array", "null"],
                            "items": {"type": "integer"},
                        },
                        "height": {"type": ["number", "null"]},
                        "label": {"type": "string"},
                    },
                },
            },
        },
    }
    arguments = {
        "label": text,
        "choice": "[1, 2]",
        "records": [{"point": '["350", "510"]', "height": "0.08", "label": text}],
    }
    original = copy.deepcopy(arguments)
    validator = Draft202012Validator(schema)
    decoded = decode_json_arguments(arguments, validator)
    assert validator.is_valid(decoded)
    assert decoded == {
        "label": text,
        "choice": "[1, 2]",
        "records": [{"point": [350, 510], "height": 0.08, "label": text}],
    }
    assert arguments == original


@pytest.mark.parametrize(
    "value",
    ["[1]", "[1, 2, 3]", '[1, "bad"]', "[true, 2]", "[1, NaN]", "(1, 2)", "1, 2"],
)
def test_invalid_array_values_still_fail_full_schema(value):
    validator = Draft202012Validator(
        {
            "type": "object",
            "properties": {
                "point": {
                    "type": ["array", "null"],
                    "items": {"type": "integer", "minimum": 0},
                    "minItems": 2,
                    "maxItems": 2,
                }
            },
        }
    )
    decoded = decode_json_arguments({"point": value}, validator)
    assert not validator.is_valid(decoded)


@pytest.mark.parametrize(
    "value", ["true", "null", "NaN", "Infinity", "01", "[1]", "-1", "1.5"]
)
def test_numeric_decoding_keeps_type_and_range_constraints(value):
    validator = Draft202012Validator(
        {
            "type": "object",
            "properties": {"count": {"type": "integer", "minimum": 0}},
        }
    )
    decoded = decode_json_arguments({"count": value}, validator)
    assert not validator.is_valid(decoded)


def test_refs_and_additional_properties_keep_their_schema_constraints():
    validator = Draft202012Validator(
        {
            "$defs": {"count": {"type": "integer", "minimum": 0}},
            "type": "object",
            "properties": {"count": {"$ref": "#/$defs/count"}},
            "additionalProperties": False,
        }
    )
    assert decode_json_arguments({"count": "3"}, validator) == {"count": 3}
    decoded = decode_json_arguments({"count": "3", "extra": "[1, 2]"}, validator)
    assert decoded == {"count": 3, "extra": "[1, 2]"}
    assert not validator.is_valid(decoded)


def test_non_numeric_types_and_valid_native_arguments_remain_unchanged():
    validator = Draft202012Validator(
        {
            "type": "object",
            "properties": {
                "point": {"type": ["array", "null"], "items": {"type": "integer"}},
                "flag": {"type": "boolean"},
                "payload": {"type": "object"},
            },
        }
    )
    arguments = {"point": [1, 2], "flag": "true", "payload": '{"x": 1}'}
    assert decode_json_arguments(arguments, validator) == arguments
    valid = {"point": None, "flag": True, "payload": {"x": "[1, 2]"}}
    assert decode_json_arguments(valid, validator) == valid
