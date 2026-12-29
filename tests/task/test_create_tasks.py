import argparse
import json
import logging
from pathlib import Path
from unittest.mock import Mock

import pytest

from annofabcli.task import create_tasks, put_tasks


class CreateTaskMainWithoutConfirm(create_tasks.CreateTaskMain):
    def confirm_processing(self, _confirm_message: str) -> bool:
        return False


def test_get_task_creation_info_list_from_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text(
        "input_data_id,task_id,extra\ninput_data_001,task_001,a\ninput_data_002,task_001,b\ninput_data_003,task_002,c\n",
        encoding="utf-8",
    )

    actual = create_tasks.get_task_creation_info_list_from_csv(csv_file, common_metadata={"priority": 1})

    assert actual == [
        create_tasks.TaskCreationInfo(
            task_id="task_001",
            input_data_id_list=["input_data_001", "input_data_002"],
            metadata={"priority": 1},
        ),
        create_tasks.TaskCreationInfo(
            task_id="task_002",
            input_data_id_list=["input_data_003"],
            metadata={"priority": 1},
        ),
    ]


def test_get_task_creation_info_list_from_csv_with_missing_column(tmp_path: Path) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text("task_id\nfoo\n", encoding="utf-8")

    with pytest.raises(ValueError):
        create_tasks.get_task_creation_info_list_from_csv(csv_file)


def test_get_task_relation_dict_from_headerless_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text("task_001,input_data_001\ntask_001,input_data_002\n", encoding="utf-8")

    actual = put_tasks.get_task_relation_dict(csv_file)

    assert actual == {
        "task_001": ["input_data_001", "input_data_002"],
    }


def test_get_task_creation_info_list_from_csv_with_missing_input_data_id(tmp_path: Path) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text("task_id,input_data_id\ntask_001,\n", encoding="utf-8")

    with pytest.raises(ValueError):
        create_tasks.get_task_creation_info_list_from_csv(csv_file)


def test_get_task_creation_info_list_from_csv_with_too_many_input_data(tmp_path: Path) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text(
        "task_id,input_data_id\n" + "\n".join(f"task_001,input_data_{index:03d}" for index in range(201)) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        create_tasks.get_task_creation_info_list_from_csv(csv_file)


@pytest.mark.parametrize("csv_content", ["task_001,\n", ",input_data_001\n"])
def test_get_task_relation_dict_with_missing_id(tmp_path: Path, csv_content: str) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text(csv_content, encoding="utf-8")

    with pytest.raises(ValueError):
        put_tasks.get_task_relation_dict(csv_file)


def test_get_task_creation_info_list_from_csv_with_common_user_id(tmp_path: Path) -> None:
    csv_file = tmp_path / "task.csv"
    csv_file.write_text(
        "input_data_id,task_id\ninput_data_001,task_001\ninput_data_002,task_001\n",
        encoding="utf-8",
    )

    actual = create_tasks.get_task_creation_info_list_from_csv(csv_file, common_user_id="alice")

    assert actual == [
        create_tasks.TaskCreationInfo(
            task_id="task_001",
            input_data_id_list=["input_data_001", "input_data_002"],
            metadata={},
            user_id="alice",
        )
    ]


def test_get_metadata_from_json_args() -> None:
    actual = create_tasks.get_metadata_from_json_args('{"priority":1,"category":"foo","required":true}')

    assert actual == {"priority": 1, "category": "foo", "required": True}


def test_get_metadata_from_json_args_with_null_value() -> None:
    actual = create_tasks.get_metadata_from_json_args('{"foo": null}')

    assert actual == {"foo": None}


def test_get_task_creation_info_list_from_input_data_id_as_task_id_args() -> None:
    actual = create_tasks.get_task_creation_info_list_from_input_data_id_as_task_id_args(
        ["input_data_001", "input_data_002"],
        common_metadata={"priority": 1},
        common_user_id="alice",
    )

    assert actual == [
        create_tasks.TaskCreationInfo(
            task_id="input_data_001",
            input_data_id_list=["input_data_001"],
            metadata={"priority": 1},
            user_id="alice",
        ),
        create_tasks.TaskCreationInfo(
            task_id="input_data_002",
            input_data_id_list=["input_data_002"],
            metadata={"priority": 1},
            user_id="alice",
        ),
    ]


def test_get_task_creation_info_list_from_input_data_id_as_task_id_args_with_duplicate_input_data_id() -> None:
    with pytest.raises(ValueError):
        create_tasks.get_task_creation_info_list_from_input_data_id_as_task_id_args(["input_data_001", "input_data_001"])


def test_get_task_creation_info_list_from_json_args() -> None:
    actual = create_tasks.get_task_creation_info_list_from_json_args(
        """
        [
            {
                "task_id": "task_001",
                "input_data_id_list": ["input_data_001", "input_data_002"],
                "metadata": {"priority": 2},
                "user_id": "alice",
                "status": "not_started"
            },
            {
                "task_id": "task_002",
                "input_data_id_list": ["input_data_003"]
            }
        ]
        """,
        common_metadata={"priority": 1, "category": "foo"},
    )

    assert actual == [
        create_tasks.TaskCreationInfo(
            task_id="task_001",
            input_data_id_list=["input_data_001", "input_data_002"],
            metadata={"priority": 2, "category": "foo"},
            user_id="alice",
        ),
        create_tasks.TaskCreationInfo(
            task_id="task_002",
            input_data_id_list=["input_data_003"],
            metadata={"priority": 1, "category": "foo"},
        ),
    ]


def test_get_task_creation_info_list_from_json_args_with_common_user_id() -> None:
    actual = create_tasks.get_task_creation_info_list_from_json_args(
        """
        [
            {
                "task_id": "task_001",
                "input_data_id_list": ["input_data_001"],
                "user_id": null
            }
        ]
        """,
        common_user_id="alice",
    )

    assert actual == [
        create_tasks.TaskCreationInfo(
            task_id="task_001",
            input_data_id_list=["input_data_001"],
            metadata={},
            user_id="alice",
        ),
    ]


def test_get_task_creation_info_list_from_json_args_with_invalid_json() -> None:
    with pytest.raises(TypeError):
        create_tasks.get_task_creation_info_list_from_json_args('{"task_001": ["input_data_001"]}')


def test_get_task_creation_info_list_from_json_args_with_missing_input_data_id_list() -> None:
    with pytest.raises(TypeError):
        create_tasks.get_task_creation_info_list_from_json_args('[{"task_id": "task_001"}]')


def test_get_task_creation_info_list_from_json_args_with_null_metadata_value() -> None:
    actual = create_tasks.get_task_creation_info_list_from_json_args('[{"task_id": "task_001", "input_data_id_list": ["input_data_001"], "metadata": {"foo": null}}]')

    assert actual == [
        create_tasks.TaskCreationInfo(
            task_id="task_001",
            input_data_id_list=["input_data_001"],
            metadata={"foo": None},
        )
    ]


def test_get_task_creation_info_list_from_json_args_with_duplicate_task_id() -> None:
    with pytest.raises(ValueError):
        create_tasks.get_task_creation_info_list_from_json_args(
            """
            [
                {"task_id": "task_001", "input_data_id_list": ["input_data_001"]},
                {"task_id": "task_001", "input_data_id_list": ["input_data_002"]}
            ]
            """
        )


def test_get_task_creation_info_list_from_json_args_with_invalid_user_id() -> None:
    with pytest.raises(TypeError):
        create_tasks.get_task_creation_info_list_from_json_args('[{"task_id": "task_001", "input_data_id_list": ["input_data_001"], "user_id": 1}]')


def test_get_task_creation_info_list_from_json_args_with_too_many_input_data() -> None:
    input_data_id_list = [f"input_data_{index:03d}" for index in range(201)]

    with pytest.raises(ValueError):
        create_tasks.get_task_creation_info_list_from_json_args(json.dumps([{"task_id": "task_001", "input_data_id_list": input_data_id_list}]))


def test_get_task_creation_info_list_from_json_args_with_max_input_data_count() -> None:
    input_data_id_list = [f"input_data_{index:03d}" for index in range(200)]

    actual = create_tasks.get_task_creation_info_list_from_json_args(json.dumps([{"task_id": "task_001", "input_data_id_list": input_data_id_list}]))

    assert actual[0].input_data_id_list == input_data_id_list


def test_create_task_with_user_id() -> None:
    service = Mock()
    service.wrapper.get_task_or_none.return_value = None
    main_obj = create_tasks.CreateTaskMain(service, project_id="project1", parallelism=None)
    main_obj.project_member_repository = Mock()
    main_obj.project_member_repository.get_account_id_from_user_id.return_value = "account1"

    result = main_obj.create_task(
        create_tasks.TaskCreationInfo(
            task_id="task_001",
            input_data_id_list=["input_data_001"],
            metadata={},
            user_id="alice",
        ),
    )

    assert result is True
    service.api.put_task.assert_called_once_with("project1", "task_001", request_body={"input_data_id_list": ["input_data_001"]})
    service.wrapper.change_task_operator.assert_called_once_with("project1", "task_001", operator_account_id="account1")


def test_create_task_list_skips_existing_task(monkeypatch: pytest.MonkeyPatch) -> None:
    service = Mock()
    monkeypatch.setattr(create_tasks, "get_task_dict_in_bulk", lambda *_args: {"task_001": {"task_id": "task_001"}})
    main_obj = create_tasks.CreateTaskMain(service, project_id="project1", parallelism=None, all_yes=True)

    main_obj.create_task_list(
        [
            create_tasks.TaskCreationInfo(
                task_id="task_001",
                input_data_id_list=["input_data_001"],
                metadata={},
            ),
            create_tasks.TaskCreationInfo(
                task_id="task_002",
                input_data_id_list=["input_data_002"],
                metadata={},
            ),
        ]
    )

    service.api.put_task.assert_called_once_with("project1", "task_002", request_body={"input_data_id_list": ["input_data_002"]})


def test_create_task_list_logs_progress_every_100_tasks(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    service = Mock()
    bulk_call_task_id_list: list[list[str]] = []

    def get_task_dict_in_bulk_stub(_service: Mock, _project_id: str, task_id_list: list[str]) -> dict[str, dict[str, str]]:
        bulk_call_task_id_list.append(task_id_list)
        return {}

    monkeypatch.setattr(create_tasks, "get_task_dict_in_bulk", get_task_dict_in_bulk_stub)
    main_obj = create_tasks.CreateTaskMain(service, project_id="project1", parallelism=None, all_yes=True)

    task_creation_info_list = [
        create_tasks.TaskCreationInfo(
            task_id=f"task_{index:03d}",
            input_data_id_list=[f"input_data_{index:03d}"],
            metadata={},
        )
        for index in range(205)
    ]

    with caplog.at_level(logging.INFO):
        main_obj.create_task_list(task_creation_info_list)

    assert "100 / 205 件のタスクを処理しました。" in caplog.text
    assert "200 / 205 件のタスクを処理しました。" in caplog.text
    assert "205 / 205 件のタスクを処理しました。" in caplog.text
    assert "205 / 205 件のタスクを作成しました。（作成: 205件, スキップ: 0件, 失敗: 0件）" in caplog.text
    assert bulk_call_task_id_list == [
        [f"task_{index:03d}" for index in range(100)],
        [f"task_{index:03d}" for index in range(100, 200)],
        [f"task_{index:03d}" for index in range(200, 205)],
    ]


def create_task_creation_info_list(task_id_list: list[str]) -> list[create_tasks.TaskCreationInfo]:
    return [create_tasks.TaskCreationInfo(task_id=task_id, input_data_id_list=[f"input_{task_id}"], metadata={}) for task_id in task_id_list]


@pytest.mark.parametrize("parallelism", [None, 2])
@pytest.mark.parametrize(
    ("existing_task_ids", "failed_task_ids", "expected_summary"),
    [
        ({"foo"}, set(), "0 / 1 件のタスクを作成しました。（作成: 0件, スキップ: 1件, 失敗: 0件）"),
        (set(), set(), "1 / 1 件のタスクを作成しました。（作成: 1件, スキップ: 0件, 失敗: 0件）"),
        (set(), {"foo"}, "0 / 1 件のタスクを作成しました。（作成: 0件, スキップ: 0件, 失敗: 1件）"),
    ],
)
def test_create_task_list_logs_result_of_one_task(
    parallelism: int | None,
    existing_task_ids: set[str],
    failed_task_ids: set[str],
    expected_summary: str,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = Mock()
    service.api.put_task.side_effect = RuntimeError("task API failure") if failed_task_ids else None
    monkeypatch.setattr(create_tasks, "get_task_dict_in_bulk", lambda *_args: {task_id: {"task_id": task_id} for task_id in existing_task_ids})
    main_obj = create_tasks.CreateTaskMain(service, project_id="project1", parallelism=parallelism, all_yes=True)

    with caplog.at_level(logging.INFO):
        main_obj.create_task_list(create_task_creation_info_list(["foo"]))

    info_messages = [record.getMessage() for record in caplog.records if record.levelno == logging.INFO]
    assert info_messages == ["1 / 1 件のタスクを処理しました。", expected_summary]


@pytest.mark.parametrize("parallelism", [None, 2])
def test_create_task_list_counts_mixed_results_in_batches(parallelism: int | None, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id_list = [f"task_{index:03d}" for index in range(205)]
    existing_task_ids = {"task_000", "task_099", "task_100", "task_204"}
    failed_task_ids = {"task_001", "task_200"}

    def put_task_stub(_project_id: str, task_id: str, *, request_body: dict[str, object]) -> None:  # noqa: ARG001
        if task_id in failed_task_ids:
            raise RuntimeError("task API failure")

    service = Mock()
    service.api.put_task.side_effect = put_task_stub
    monkeypatch.setattr(
        create_tasks,
        "get_task_dict_in_bulk",
        lambda _service, _project_id, task_ids: {task_id: {"task_id": task_id} for task_id in task_ids if task_id in existing_task_ids},
    )
    main_obj = create_tasks.CreateTaskMain(service, project_id="project1", parallelism=parallelism, all_yes=True)

    with caplog.at_level(logging.INFO):
        main_obj.create_task_list(create_task_creation_info_list(task_id_list))

    info_messages = [record.getMessage() for record in caplog.records if record.levelno == logging.INFO]
    assert info_messages == [
        "100 / 205 件のタスクを処理しました。",
        "200 / 205 件のタスクを処理しました。",
        "205 / 205 件のタスクを処理しました。",
        "199 / 205 件のタスクを作成しました。（作成: 199件, スキップ: 4件, 失敗: 2件）",
    ]
    # スキップ対象以外のタスクに対して、1回ずつだけAPIを呼び出すこと
    called_task_ids = [call.args[1] for call in service.api.put_task.call_args_list]
    assert sorted(called_task_ids) == [task_id for task_id in task_id_list if task_id not in existing_task_ids]


def test_create_task_list_cancelled_by_confirm() -> None:
    service = Mock()
    main_obj = CreateTaskMainWithoutConfirm(service, project_id="project1", parallelism=None)

    main_obj.create_task_list(
        [
            create_tasks.TaskCreationInfo(
                task_id="task_001",
                input_data_id_list=["input_data_001"],
                metadata={},
            ),
        ]
    )

    service.api.put_task.assert_not_called()


def test_validate_with_parallelism_without_yes() -> None:
    args = argparse.Namespace(parallelism=2, yes=False)

    assert create_tasks.CreateTask.validate(args) is False


def test_validate_with_parallelism_and_yes() -> None:
    args = argparse.Namespace(parallelism=2, yes=True)

    assert create_tasks.CreateTask.validate(args) is True
