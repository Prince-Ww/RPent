# 测试 API 规划器处理异常小数、保留原始调用记录以及工具重试的行为。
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

"""Exercise the SDK's streamed tool validation and per-tool retry budget."""

import pytest
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from tests.unit_tests.rpent.planner.test_api_contracts import (
    FINISH_ARGS,
    capturing_toolkit,
    finish,
    solve,
)
from tests.unit_tests.rpent.planner.test_api_contracts import (
    local_tools as local_tools,
)


def _run_base_calls(tmp_path, arguments):
    toolkit = capturing_toolkit(tmp_path)
    received = []

    def move_base(lateral: float, steps: int):
        received.append((lateral, steps))
        return {"ok": True}

    toolkit.register("move_base", move_base)
    pending = iter(arguments)

    async def stream(messages, info):
        raw = next(pending, None)
        if raw is None:
            yield finish()
        else:
            yield {0: DeltaToolCall(name="move_base", json_args=raw)}

    result, _, _ = solve(tmp_path, FunctionModel(stream_function=stream), toolkit)
    return result, received, toolkit.state.planner_records()


def test_repaired_call_executes_once_and_keeps_raw_args_20261214(tmp_path, caplog):
    raw = '{"lateral": 00.6, "steps": 12}'
    result, received, records = _run_base_calls(tmp_path, [raw])
    assert result.error is None
    assert result.finish_result == {"_finish": True, **FINISH_ARGS}
    assert received == [(0.6, 12)]
    assert result.stats["tool_calls"] == 2
    call = records[0].tool_calls[0]
    assert call.arguments.data == raw
    assert call.status == "completed"
    assert "Repaired leading zeros" in caplog.text
    assert "move_base" in caplog.text


def test_repair_keeps_existing_decode_and_schema_validation_20261214(tmp_path):
    result, received, records = _run_base_calls(
        tmp_path,
        [
            '{"lateral": 00.6, "steps": "invalid"}',
            '{"lateral": -00.05, "steps": "12"}',
        ],
    )
    assert result.error is None
    assert received == [(-0.05, 12)]
    rejected = records[0].tool_calls[0]
    assert rejected.status == "not_executed"
    assert rejected.started_at is None
    assert "$.steps" in rejected.feedback.data["message"]


@pytest.mark.parametrize("recover", [True, False])
def test_three_tool_retries_only_execute_valid_calls_20261214(tmp_path, recover):
    invalid = '{"lateral": 01.6, "steps": 12}'
    last = '{"lateral": 0.6, "steps": 12}' if recover else invalid
    result, received, records = _run_base_calls(tmp_path, [invalid] * 3 + [last])
    assert all(record.tool_calls[0].started_at is None for record in records[:3])
    if recover:
        assert result.error is None
        assert received == [(0.6, 12)]
        assert result.finish_result == {"_finish": True, **FINISH_ARGS}
    else:
        assert received == []
        assert len(records) == 4
        assert "exceeded max retries count of 3" in result.error
        assert result.stop_reason == "planner_error"
