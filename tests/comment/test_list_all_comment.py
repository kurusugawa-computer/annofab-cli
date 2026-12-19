import csv
import json
from argparse import Namespace
from pathlib import Path
from unittest.mock import Mock

import pytest

from annofabcli.comment.list_all_comment import ListAllComment


@pytest.mark.parametrize("has_comments", [False, True])
def test_csv_groups_comment_author_columns(tmp_path: Path, *, has_comments: bool) -> None:
    comment = {
        "project_id": "project1",
        "task_id": "task1",
        "input_data_id": "input1",
        "comment_id": "comment1",
        "account_id": "account1",
        "comment_type": "inspection",
        "phrases": [],
        "comment": "example",
        "comment_node": {"_type": "Root", "status": "open"},
    }
    source = tmp_path / "comments.json"
    source.write_text(json.dumps([comment] if has_comments else []), encoding="utf-8")
    output = tmp_path / "comments.csv"
    service = Mock()
    service.wrapper.get_all_project_members.return_value = [{"account_id": "account1", "user_id": "user1", "username": "Example"}]
    args = Namespace(project_id="project1", task_id=None, comment_type=None, temp_dir=None, comment_json=source, exclude_reply=False, format="csv", output=output, yes=True)

    ListAllComment(service, Mock(), args).main()

    with output.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        header = reader.fieldnames or []
        account_index = header.index("account_id")
        assert header[account_index - 1 : account_index + 3] == ["comment_type", "account_id", "user_id", "username"]
        rows = list(reader)

    if has_comments:
        (row,) = rows
        assert (row["account_id"], row["user_id"], row["username"]) == ("account1", "user1", "Example")
        assert row["comment_node.status"] == "open"
    else:
        assert not rows
