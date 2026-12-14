# 测试工具参数中多余前导零的修复范围，确保文本和其他非法输入保持原样。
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

"""Regression cases for decimal tokens in raw tool arguments."""

import json
import sys

import pytest

from rpent.planner.utils.arguments import repair_json_decimals


@pytest.mark.parametrize(
    "raw, expected",
    [
        ('{"lateral": 00.6, "steps": 12}', {"lateral": 0.6, "steps": 12}),
        (
            '{"forward": 0.1, "lateral": 00.05, "turn": 0.1, "steps": 10}',
            {"forward": 0.1, "lateral": 0.05, "turn": 0.1, "steps": 10},
        ),
        (
            '{"forward": 00.15, "turn": 0.2, "steps": 12}',
            {"forward": 0.15, "turn": 0.2, "steps": 12},
        ),
        (
            '{"forward": 0.3, "turn": 00.3, "steps": 15}',
            {"forward": 0.3, "turn": 0.3, "steps": 15},
        ),
        (
            '{"forward": 0.1, "turn": 00.2, "steps": 10}',
            {"forward": 0.1, "turn": 0.2, "steps": 10},
        ),
        (
            '{"forward": 00.5, "lateral": 0.3, "turn": -0.4, "steps": 20}',
            {"forward": 0.5, "lateral": 0.3, "turn": -0.4, "steps": 20},
        ),
    ],
)
def test_repair_recorded_base_arguments_20261214(raw, expected):
    assert json.loads(repair_json_decimals(raw)) == expected


def test_repair_only_unquoted_decimals_in_nested_arguments_20261214():
    raw = (
        r'{"00.6": "编号00.6", "note": "say \"x\": 00.1, [00.9] \\ ", '
        r'"values": [-00.05, 100.01, {"z":000.2}, "00.6", 0.005, 1e-3]}'
    )
    fixed = repair_json_decimals(raw)
    assert fixed == raw.replace("-00.05", "-0.05").replace("000.2", "0.2")
    assert repair_json_decimals(fixed) == fixed


@pytest.mark.parametrize(
    "raw",
    [
        r'{"label":"[00.6, -00.1]", "path":"C:\\00.2", "x":100.6}',
        '{"x": 0.06, "y": -0.0, "label": "00.6"}',
        '{"x": 01.6}',
        '{"x": 00}',
        '{"x": 0001}',
        '{"x": 00.}',
        '{"x": 00.6e2}',
        '{"x": +00.6}',
        '{"x": 00.6, "y": 01}',
        '{"x": 00.6, "y": NaN}',
        '{"x": 00.6, "y":',
        '{"x": "unterminated, 00.6}',
    ],
)
def test_preserve_valid_json_and_unrelated_errors_20261214(raw):
    assert repair_json_decimals(raw) == raw


def test_preserve_arguments_too_deep_to_validate_20261214():
    depth = sys.getrecursionlimit() + 1
    raw = '{"values":' + "[" * depth + "00.6" + "]" * depth + "}"
    assert repair_json_decimals(raw) == raw
