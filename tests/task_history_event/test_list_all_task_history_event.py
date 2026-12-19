import csv
import json
from argparse import Namespace
from pathlib import Path
from unittest.mock import Mock

import pytest

from annofabcli.task_history_event.list_all_task_history_event import ListTaskHistoryEventWithJson


@pytest.mark.parametrize("has_request", [False, True])
def test_csv_groups_event_and_request_users(tmp_path: Path, *, has_request: bool) -> None:
    event = {
        "project_id": "project1",
        "task_id": "task1",
        "account_id": "account1",
        "request": {"account_id": "account2", "status": "working"} if has_request else None,
    }
    source = tmp_path / "events.json"
    source.write_text(json.dumps([event]), encoding="utf-8")
    output = tmp_path / "events.csv"
    service = Mock()
    service.wrapper.get_all_project_members.return_value = [
        {"account_id": "account1", "user_id": "user1", "username": "User 1"},
        {"account_id": "account2", "user_id": "user2", "username": "User 2"},
    ]
    args = Namespace(project_id="project1", task_id=None, task_history_event_json=source, temp_dir=None, format="csv", output=output, yes=True)

    ListTaskHistoryEventWithJson(service, Mock(), args).main()

    with output.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        header = reader.fieldnames or []
        event_columns = ["account_id", "user_id", "username"]
        request_columns = ["request.account_id", "request.user_id", "request.username"]
        for columns in (event_columns, request_columns):
            index = header.index(columns[0])
            assert header[index : index + 3] == columns
        (row,) = reader

    assert [row[column] for column in event_columns] == ["account1", "user1", "User 1"]
    expected_request = ["account2", "user2", "User 2"] if has_request else ["", "", ""]
    assert [row[column] for column in request_columns] == expected_request
