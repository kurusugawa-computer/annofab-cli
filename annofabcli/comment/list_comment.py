from __future__ import annotations

import argparse
import logging
from collections import Counter
from pathlib import Path
from typing import Any

import pandas
import requests
from annofabapi.models import Comment, CommentType, Task

import annofabcli.common.cli
from annofabcli.common.annofab.input_data import BULK_REQUEST_SIZE
from annofabcli.common.annofab.task import get_task_dict_in_bulk
from annofabcli.common.cli import ArgumentParser, CommandLine, build_annofabapi_resource_and_login
from annofabcli.common.enums import OutputFormat
from annofabcli.common.facade import AnnofabApiFacade
from annofabcli.common.utils import get_columns_with_priority, print_according_to_format, print_csv
from annofabcli.common.visualize import AddProps
from annofabcli.utils.iterables import batched

logger = logging.getLogger(__name__)


def create_reply_counter(comments: list[dict[str, Any]]) -> Counter[tuple[str, str, str]]:
    """
    返信コメントの回数を取得するcounterを生成します。

    """
    root_comment_id_counter = Counter((c["task_id"], c["input_data_id"], c["comment_node"]["root_comment_id"]) for c in comments if c["comment_node"]["_type"] == "Reply")
    return root_comment_id_counter


COMMENT_CSV_COLUMNS = (
    "project_id",
    "task_id",
    "input_data_id",
    "comment_id",
    "phase",
    "phase_stage",
    "comment_type",
    "account_id",
    "user_id",
    "username",
    "phrases",
    "comment",
    "created_datetime",
    "updated_datetime",
    "reply_count",
)
"""コメントCSVの先頭に出力する列。"""


def print_comment_csv(comments: list[dict[str, Any]], output: str | Path | None) -> None:
    """コメントの一覧をCSVで出力する。

    Args:
        comments: 出力するコメントの一覧。
        output: 出力先。Noneの場合は標準出力。

    Returns:
        None
    """
    df = pandas.json_normalize(comments) if comments else pandas.DataFrame(columns=COMMENT_CSV_COLUMNS)
    columns = get_columns_with_priority(df, prior_columns=COMMENT_CSV_COLUMNS)
    print_csv(df[columns], output=output)


class ListingComments(CommandLine):
    def get_comments(self, project_id: str, task_id: str, input_data_id: str) -> list[dict[str, Any]]:
        comments, _ = self.service.api.get_comments(project_id, task_id, input_data_id, query_params={"v": "2"})
        # 返信回数を算出する
        reply_counter = create_reply_counter(comments)
        for c in comments:
            key = (c["task_id"], c["input_data_id"], c["comment_id"])
            c["reply_count"] = reply_counter.get(key, 0)
        return comments

    def get_comment_list(self, project_id: str, task_id_list: list[str], *, comment_type: CommentType | None, exclude_reply: bool) -> list[dict[str, Any]]:
        all_comments: list[Comment] = []

        for task_id_batch in batched(task_id_list, BULK_REQUEST_SIZE):
            task_dict: dict[str, Task] = get_task_dict_in_bulk(self.service, project_id, task_id_batch)
            for task_id in task_id_batch:
                try:
                    task = task_dict.get(task_id)
                    if task is None:
                        logger.warning(f"タスク'{task_id}'は存在しないので、スキップします。")
                        continue

                    input_data_id_list = task["input_data_id_list"]
                    logger.debug(f"タスク '{task_id}' に紐づくコメントを取得します。input_dataの個数 = {len(input_data_id_list)}")
                    for input_data_id in input_data_id_list:
                        comments = self.get_comments(project_id, task_id, input_data_id)

                        if comment_type is not None:
                            comments = [e for e in comments if e["comment_type"] == comment_type.value]

                        if exclude_reply:
                            # 返信コメントを除外する
                            comments = [e for e in comments if e["comment_node"]["_type"] != "Reply"]

                        all_comments.extend(comments)

                except requests.HTTPError:
                    logger.warning(f"task_id='{task_id}'のタスクのコメントの取得に失敗しました。", exc_info=True)

        visualize = AddProps(self.service, project_id)
        all_comments = [visualize.add_properties_to_comment(e) for e in all_comments]

        return all_comments

    def main(self) -> None:
        args = self.args
        task_id_list = annofabcli.common.cli.get_list_from_args(args.task_id)
        comment_type = CommentType(args.comment_type) if args.comment_type is not None else None

        comment_list = self.get_comment_list(args.project_id, task_id_list, comment_type=comment_type, exclude_reply=args.exclude_reply)

        logger.info(f"コメントの件数: {len(comment_list)}")

        output_format = OutputFormat(args.format)
        if output_format == OutputFormat.CSV:
            print_comment_csv(comment_list, output=args.output)
        else:
            print_according_to_format(comment_list, output_format, output=args.output)


def main(args: argparse.Namespace) -> None:
    service = build_annofabapi_resource_and_login(args)
    facade = AnnofabApiFacade(service)
    ListingComments(service, facade, args).main()


def parse_args(parser: argparse.ArgumentParser) -> None:
    argument_parser = ArgumentParser(parser)

    argument_parser.add_project_id()
    argument_parser.add_task_id(
        required=True,
        help_message="対象のタスクのtask_idを指定します。",
    )

    parser.add_argument(
        "--comment_type",
        choices=[CommentType.INSPECTION.value, CommentType.ONHOLD.value],
        help=(f"コメントの種類で絞り込みます。\n\n * {CommentType.INSPECTION.value}: 検査コメント\n * {CommentType.ONHOLD.value}: 保留コメント\n"),
    )

    parser.add_argument("--exclude_reply", action="store_true", help="返信コメントを除外します。")

    argument_parser.add_format(
        choices=[
            OutputFormat.CSV,
            OutputFormat.JSON,
            OutputFormat.PRETTY_JSON,
            OutputFormat.COMMENT_ID_LIST,
        ],
        default=OutputFormat.CSV,
    )
    argument_parser.add_output()

    parser.set_defaults(subcommand_func=main)


def create_parser(subparsers: argparse._SubParsersAction | None = None) -> argparse.ArgumentParser:
    subcommand_name = "list"
    subcommand_help = "コメント一覧を出力します。"

    parser = annofabcli.common.cli.create_parser(subparsers, subcommand_name, subcommand_help, description=subcommand_help, epilog="すべてのプロジェクトメンバーロールで実行できます。")
    parse_args(parser)
    return parser
