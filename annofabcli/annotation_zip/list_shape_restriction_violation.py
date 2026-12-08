from __future__ import annotations

import argparse
import json
import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from annofabapi.models import ProjectMemberRole
from annofabapi.parser import SimpleAnnotationParser
from annofabapi.util.annotation_specs import get_message_with_lang
from annofabapi.util.page import create_image_editor_url
from shapely.geometry import Polygon

import annofabcli.common.cli
from annofabcli.annotation_zip.list_segmentation_annotation import SEGMENTATION_DATA_TYPES, calculate_segmentation_properties
from annofabcli.common.annofab.annotation_zip import lazy_parse_simple_annotation_by_input_data
from annofabcli.common.cli import COMMAND_LINE_ERROR_STATUS_CODE, ArgumentParser, CommandLineWithoutWebapi, build_annofabapi_resource_and_login, get_list_from_args
from annofabcli.common.download import DownloadingFile
from annofabcli.common.enums import OutputFormat
from annofabcli.common.exceptions import AnnofabCliException
from annofabcli.common.facade import AnnofabApiFacade

logger = logging.getLogger(__name__)

COLUMNS = (
    "project_id",
    "task_id",
    "input_data_id",
    "annotation_id",
    "label_name",
    "annotation_type",
    "field_id",
    "restriction_type",
    "actual_value",
    "restriction",
    "annotation_editor_url",
)
"""違反一覧の出力列。"""

SIZE_RESTRICTION_TYPES = {"MinimumSize2d", "MinimumSize2dWithDefaultInsertPosition"}
"""幅と高さを検証する制約の種類。"""

SHAPE_RESTRICTION_TYPES = SIZE_RESTRICTION_TYPES | {"VertexCountMinMax", "MinimumArea2d"}
"""検証対象の制約の種類。"""


def measure_size(data: dict[str, Any], parser: SimpleAnnotationParser) -> dict[str, int]:
    """アノテーションの外接矩形の幅と高さを計測する。

    Args:
        data: アノテーションの形状データ。
        parser: 外部マスクを読み込むためのパーサー。

    Returns:
        ピクセル単位の幅と高さ。
    """
    data_type = data["_type"]
    if data_type == "BoundingBox":
        left_top = data["left_top"]
        right_bottom = data["right_bottom"]
        return {"width": abs(right_bottom["x"] - left_top["x"]), "height": abs(right_bottom["y"] - left_top["y"])}
    if data_type == "Points":
        points = data["points"]
        xs = [point["x"] for point in points]
        ys = [point["y"] for point in points]
        return {"width": max(xs) - min(xs), "height": max(ys) - min(ys)}
    if data_type in SEGMENTATION_DATA_TYPES:
        data_uri = data["data_uri"]
        if not data_uri or data_uri in {".", ".."} or "/" in data_uri or "\\" in data_uri:
            raise ValueError(f"マスクのファイル名'{data_uri}'が不正です。")
        with parser.open_outer_file(data_uri) as mask:
            _, _, width, height = calculate_segmentation_properties(mask)
        return {"width": width or 0, "height": height or 0}

    raise ValueError(f"形状種別'{data_type}'の幅と高さを計測できません。")


def get_violated_value(restriction: dict[str, Any], data: dict[str, Any], size: dict[str, int] | None) -> dict[str, int] | int | float | None:
    """制約に違反した場合の計測値を返す。

    Args:
        restriction: ラベルに設定された形状制約。
        data: アノテーションの形状データ。
        size: サイズ計測が必要な場合の外接矩形の幅と高さ。

    Returns:
        違反した場合の幅と高さ、頂点数、または面積。制約を満たす場合はNone。
    """
    restriction_type = restriction["_type"]
    if restriction_type in SIZE_RESTRICTION_TYPES:
        assert size is not None
        width_below_min = size["width"] < restriction["min_width"]
        height_below_min = size["height"] < restriction["min_height"]
        rule = restriction["min_warn_rule"]["_type"]
        if rule == "And":
            return size if width_below_min and height_below_min else None
        if rule == "Or":
            return size if width_below_min or height_below_min else None
        raise ValueError(f"最小サイズ制約の判定条件'{rule}'に対応していません。")

    if restriction_type == "VertexCountMinMax":
        count = len(data["points"])
        minimum = restriction.get("min")
        maximum = restriction.get("max")
        return count if (minimum is not None and count < minimum) or (maximum is not None and count > maximum) else None

    if data["_type"] == "BoundingBox":
        assert size is not None
        area = size["width"] * size["height"]
    else:
        points = data["points"]
        area = Polygon([(point["x"], point["y"]) for point in points]).area if len(points) >= 3 else 0
    return area if area < restriction["min_area"] else None


def iter_detail_violations(
    annotation: dict[str, Any],
    detail: dict[str, Any],
    restrictions: dict[str, dict[str, Any]],
    annotation_type: str,
    label_name: str,
    parser: SimpleAnnotationParser,
) -> Iterator[dict[str, Any]]:
    """アノテーションと制約の組ごとの違反行を生成する。

    Args:
        annotation: 入力データ単位のアノテーションJSON。
        detail: 検証対象のアノテーション。
        restrictions: フィールドIDをキーとする適用対象の形状制約。
        annotation_type: アノテーション仕様上の種別。
        label_name: 出力するラベル名。
        parser: 外部マスクを読み込むためのパーサー。

    Returns:
        違反行のイテレータ。
    """
    project_id = annotation["project_id"]
    task_id = annotation["task_id"]
    input_data_id = annotation["input_data_id"]
    annotation_id = detail["annotation_id"]
    data = detail["data"]
    needs_size = any(restriction["_type"] in SIZE_RESTRICTION_TYPES or (restriction["_type"] == "MinimumArea2d" and data["_type"] == "BoundingBox") for restriction in restrictions.values())
    size = measure_size(data, parser) if needs_size else None
    for field_id, restriction in restrictions.items():
        actual_value = get_violated_value(restriction, data, size)
        if actual_value is not None:
            yield {
                "project_id": project_id,
                "task_id": task_id,
                "input_data_id": input_data_id,
                "annotation_id": annotation_id,
                "label_name": label_name,
                "annotation_type": annotation_type,
                "field_id": field_id,
                "restriction_type": restriction["_type"],
                "actual_value": actual_value,
                "restriction": restriction,
                "annotation_editor_url": create_image_editor_url(project_id, task_id, input_data_id=input_data_id, annotation_id=annotation_id),
            }


class ListShapeRestrictionViolation(CommandLineWithoutWebapi):
    """アノテーションZIPに対する形状制約の検証結果を出力する。"""

    def run(self, annotation_path: Path, labels: dict[str, dict[str, Any]]) -> None:
        """対象のラベルとタスクを検証し、形状制約の違反一覧を出力する。

        Args:
            annotation_path: アノテーションZIPまたは展開ディレクトリ。
            labels: 英語名をキーとする検証対象ラベルのV3仕様。

        Returns:
            None。
        """
        task_ids = set(get_list_from_args(self.args.task_id)) if self.args.task_id is not None else None
        restrictions_by_label = {name: {field_id: value for field_id, value in label["field_values"].items() if value["_type"] in SHAPE_RESTRICTION_TYPES} for name, label in labels.items()}
        display_names = {name: get_message_with_lang(label["label_name"], "ja-JP") or name for name, label in labels.items()} if self.args.use_japanese_name else {}
        rows: list[dict[str, Any]] = []
        failures = 0
        processed_inputs = 0
        skipped_segmentations = 0
        for parser in lazy_parse_simple_annotation_by_input_data(annotation_path):
            if task_ids is not None and parser.task_id not in task_ids:
                continue
            processed_inputs += 1
            logger.debug(f"{processed_inputs}件目の入力データ'{parser.json_file_path}'を検証します。")
            if processed_inputs % 100 == 0:
                logger.info(f"入力データ{processed_inputs}件を処理しています。")
            try:
                annotation = parser.load_json()
                details = annotation["details"]
            except Exception:
                logger.warning(f"入力データ'{parser.json_file_path}'の読み込みに失敗しました。", exc_info=True)
                failures += 1
                continue
            if not isinstance(details, list):
                logger.warning(f"入力データ'{parser.json_file_path}'のアノテーションの一覧が配列ではありません。")
                failures += 1
                continue

            for detail in details:
                try:
                    label_name = detail["label"]
                    if self.args.label_name is not None and label_name not in labels:
                        continue
                    restrictions = restrictions_by_label[label_name]
                    if not restrictions:
                        continue
                    data = detail["data"]
                    if self.args.skip_segmentation and data["_type"] in SEGMENTATION_DATA_TYPES:
                        skipped_segmentations += 1
                        continue
                    rows.extend(iter_detail_violations(annotation, detail, restrictions, labels[label_name]["annotation_type"], display_names.get(label_name, label_name), parser))
                except Exception:
                    logger.warning(
                        f"入力データ'{parser.json_file_path}'のアノテーションの検証に失敗しました。 annotation_id='{detail.get('annotation_id') if isinstance(detail, dict) else None}'",
                        exc_info=True,
                    )
                    failures += 1

        logger.info(f"形状制約の検証が完了しました。入力データ{processed_inputs}件、塗りつぶしのサイズ検証を省略した件数{skipped_segmentations}件、失敗{failures}件、違反{len(rows)}件。")
        self.print_violations(rows)
        if failures:
            raise AnnofabCliException(f"{failures}件の読み込みまたは検証に失敗しました。出力には判定できた違反のみ含まれます。")

    def print_violations(self, rows: list[dict[str, Any]]) -> None:
        """指定された形式で違反一覧を出力する。

        Args:
            rows: 違反一覧。

        Returns:
            None。
        """
        if self.str_format == OutputFormat.CSV.value:
            rows = [{**row, "actual_value": json.dumps(row["actual_value"], ensure_ascii=False), "restriction": json.dumps(row["restriction"], ensure_ascii=False)} for row in rows]
        self.print_according_to_format(rows, csv_columns=COLUMNS)


def select_labels(annotation_specs: dict[str, Any], label_names: list[str] | None) -> dict[str, dict[str, Any]]:
    """アノテーション仕様から検証対象のラベルを選ぶ。

    Args:
        annotation_specs: アノテーション仕様。
        label_names: 対象ラベルの英語名。Noneの場合は全ラベル。

    Returns:
        英語名をキーとする対象のラベル仕様。
    """
    labels = {}
    for label in annotation_specs["labels"]:
        if "field_values" not in label:
            raise AnnofabCliException("アノテーション仕様はV3形式で指定してください。")
        label_name = get_message_with_lang(label["label_name"], "en-US")
        if label_name is not None:
            labels[label_name] = label
    if label_names is None:
        return labels

    if not label_names:
        logger.error("検証対象のラベル名を1件以上指定してください。")
        raise SystemExit(COMMAND_LINE_ERROR_STATUS_CODE)
    unknown_labels = set(label_names) - labels.keys()
    if unknown_labels:
        logger.error("アノテーション仕様に存在しないラベル名です。 label_name=%s", ", ".join(repr(name) for name in sorted(unknown_labels)))
        raise SystemExit(COMMAND_LINE_ERROR_STATUS_CODE)
    return {name: labels[name] for name in label_names}


def main(args: argparse.Namespace) -> None:
    """入力元を準備して形状制約の検証を実行する。

    Args:
        args: コマンドライン引数。

    Returns:
        None。
    """
    command = ListShapeRestrictionViolation(args)
    label_names = get_list_from_args(args.label_name) if args.label_name is not None else None
    annotation_specs = None
    if args.annotation_specs_json_file is not None:
        with args.annotation_specs_json_file.open(encoding="utf-8") as stream:
            annotation_specs = json.load(stream)
    if args.annotation is not None:
        if annotation_specs is None:
            logger.error("--annotationを指定するときは、--annotation_specs_json_fileが必要です。")
            raise SystemExit(COMMAND_LINE_ERROR_STATUS_CODE)
        command.run(args.annotation, select_labels(annotation_specs, label_names))
        return

    service = build_annofabapi_resource_and_login(args)
    AnnofabApiFacade(service).require_project_access(
        args.project_id,
        project_member_roles=[ProjectMemberRole.OWNER, ProjectMemberRole.TRAINING_DATA_USER],
    )
    if annotation_specs is None:
        annotation_specs, _ = service.api.get_annotation_specs(args.project_id, query_params={"v": "3"})
    labels = select_labels(annotation_specs, label_names)
    with tempfile.TemporaryDirectory() as temporary_dir:
        download_dir = args.temp_dir if args.temp_dir is not None else Path(temporary_dir)
        download_dir.mkdir(parents=True, exist_ok=True)
        annotation_path = DownloadingFile(service).download_annotation_zip_to_dir(args.project_id, download_dir, is_latest=args.latest)
        command.run(annotation_path, labels)


def create_parser(subparsers: argparse._SubParsersAction | None = None) -> argparse.ArgumentParser:
    """形状制約の違反一覧を出力するコマンドの引数を定義する。

    Args:
        subparsers: 親パーサーのサブパーサー。

    Returns:
        コマンドの引数パーサー。
    """
    parser = annofabcli.common.cli.create_parser(
        subparsers,
        "list_shape_restriction_violation",
        "アノテーションZIPを読み込み、形状制約に違反するアノテーションを出力します。",
        description="アノテーションZIPを読み込み、最小幅・高さ、最小面積、頂点数の制約に違反するアノテーションを出力します。",
        epilog="ZIPをダウンロードする場合は、オーナロールまたはアノテーションユーザロールが必要です。ローカルファイルのみの場合は認証不要です。",
    )
    argument_parser = ArgumentParser(parser)
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("-p", "--project_id", help="アノテーションZIPと現在のアノテーション仕様を取得するプロジェクトID。")
    source_group.add_argument("--annotation", type=Path, help="アノテーションZIPまたは展開ディレクトリ。--annotation_specs_json_fileも指定してください。")
    parser.add_argument(
        "--annotation_specs_json_file",
        type=Path,
        help="検証に使用するV3形式のアノテーション仕様JSON。annotation_specs exportの出力を指定してください。--project_id指定時に省略すると、現在の仕様を取得します。",
    )
    argument_parser.add_task_id(required=False)
    parser.add_argument(
        "--label_name",
        nargs="+",
        help="検証するラベルの英語名を指定します。複数指定できます。改行区切りの一覧ファイルを指定する場合は、``file://`` を付けたパスを1つ渡してください。",
    )
    parser.add_argument("--skip_segmentation", action="store_true", help="塗りつぶしと塗りつぶしv2のマスクを読み込まず、サイズ検証を省略します。")
    parser.add_argument("--latest", action="store_true", help="--project_id指定時、アノテーションZIPを更新してから取得します。")
    parser.add_argument("--temp_dir", type=Path, help="--project_id指定時、アノテーションZIPのダウンロード先ディレクトリ。")
    parser.add_argument("--use_japanese_name", action="store_true", help="ラベルの日本語名を出力します。日本語名がない場合は英語名を出力します。")
    argument_parser.add_format(choices=[OutputFormat.CSV, OutputFormat.JSON, OutputFormat.PRETTY_JSON], default=OutputFormat.CSV)
    argument_parser.add_output()
    parser.set_defaults(subcommand_func=main)
    return parser
