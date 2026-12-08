import csv
import json
import zipfile
from pathlib import Path
from typing import Any

import numpy
import pytest
from annofabapi.segmentation import write_binary_image

from annofabcli.__main__ import main


def label(name: str, annotation_type: str, field_values: dict[str, Any]) -> dict[str, Any]:
    return {
        "label_name": {"messages": [{"lang": "en-US", "message": name}, {"lang": "ja-JP", "message": f"{name}の日本語名"}]},
        "annotation_type": annotation_type,
        "field_values": field_values,
    }


def detail(annotation_id: str, label_name: str, data: dict[str, Any]) -> dict[str, Any]:
    return {"annotation_id": annotation_id, "label": label_name, "data": data}


def write_annotation(directory: Path, task: str, details: list[dict[str, Any]]) -> Path:
    path = directory / task / "input1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"project_id": "prj1", "task_id": task, "input_data_id": "input1", "details": details}), encoding="utf-8")
    return path.with_suffix("")


def arguments(tmp_path: Path, source: Path, labels: list[dict[str, Any]], *options: str) -> list[str]:
    specs_path = tmp_path / "specs.json"
    specs_path.write_text(json.dumps({"format_version": "3.0.0", "labels": labels}), encoding="utf-8")
    return ["annotation_zip", "list_shape_restriction_violation", "--annotation", str(source), "--annotation_specs_json_file", str(specs_path), *options]


def minimum_size(rule: str = "Or", **overrides: Any) -> dict[str, Any]:
    return {"_type": "MinimumSize2d", "min_warn_rule": {"_type": rule}, "min_width": 5, "min_height": 5, **overrides}


def test_vector_shapes_and_boundary_values(tmp_path, capsys):
    source = tmp_path / "annotations"
    or_size = minimum_size(_type="MinimumSize2dWithDefaultInsertPosition", position_for_minimum_bounding_box_insertion=[0, 0])
    and_size = minimum_size("And", _type="MinimumSize2dWithDefaultInsertPosition")
    label_specs = [
        label("box_or", "bounding_box", {"minimum_size_2d_with_default_insert_position": or_size}),
        label("box_and", "bounding_box", {"minimum_size_2d_with_default_insert_position": and_size}),
        label("polygon", "polygon", {"minimum_area_2d": {"_type": "MinimumArea2d", "min_area": 10}, "vertex_count_min_max": {"_type": "VertexCountMinMax", "min": 4, "max": None}}),
        label("line", "polyline", {"vertex_count_min_max": {"_type": "VertexCountMinMax", "max": 2}}),
    ]
    box = {"_type": "BoundingBox", "left_top": {"x": 0, "y": 0}, "right_bottom": {"x": 4, "y": 5}}
    small_box = {**box, "right_bottom": {"x": 4, "y": 4}}
    triangle = {"_type": "Points", "points": [{"x": 0, "y": 0}, {"x": 4, "y": 0}, {"x": 0, "y": 4}]}
    write_annotation(
        source,
        "task1",
        [
            detail("box1", "box_or", box),
            detail("box2", "box_and", box),
            detail("box3", "box_and", small_box),
            detail("triangle", "polygon", triangle),
            detail("line", "line", triangle),
        ],
    )
    write_annotation(source, "other_task", [detail("other", "box_or", box)])
    main(arguments(tmp_path, source, label_specs, "--task_id", "task1", "--format", "json", "--use_japanese_name"))
    rows = json.loads(capsys.readouterr().out)
    assert [(row["annotation_id"], row["field_id"], row["actual_value"]) for row in rows] == [
        ("box1", "minimum_size_2d_with_default_insert_position", {"width": 4, "height": 5}),
        ("box3", "minimum_size_2d_with_default_insert_position", {"width": 4, "height": 4}),
        ("triangle", "minimum_area_2d", 8),
        ("triangle", "vertex_count_min_max", 3),
        ("line", "vertex_count_min_max", 3),
    ]
    assert rows[0]["restriction"] == or_size
    assert rows[0]["restriction_type"] == "MinimumSize2dWithDefaultInsertPosition"
    assert rows[0]["label_name"] == "box_orの日本語名"
    assert "box1" in rows[0]["annotation_editor_url"]


@pytest.mark.parametrize(("minimum", "maximum", "violating_count"), [(4, None, 3), (None, 5, 6)])
def test_vertex_count_with_one_null_bound(tmp_path, minimum, maximum, violating_count):
    source = tmp_path / "annotations"
    output = tmp_path / "violations.json"
    restriction = {"min": minimum, "max": maximum, "_type": "VertexCountMinMax"}
    label_specs = [label("line", "polyline", {"vertex_count_min_max": restriction})]
    write_annotation(
        source,
        "task1",
        [detail(f"points_{count}", "line", {"_type": "Points", "points": [{"x": index, "y": index % 2} for index in range(count)]}) for count in range(3, 7)],
    )

    main(arguments(tmp_path, source, label_specs, "--format", "json", "--output", str(output)))

    rows = json.loads(output.read_text(encoding="utf-8"))
    assert [(row["annotation_id"], row["actual_value"], row["restriction"]) for row in rows] == [(f"points_{violating_count}", violating_count, restriction)]


@pytest.mark.parametrize("source_type", ["directory", "zip"])
def test_segmentation_masks_and_filtering(tmp_path, source_type):
    source = tmp_path / "annotations"
    mask_directory = write_annotation(
        source,
        "task1",
        [
            detail("mask", "road", {"_type": "Segmentation", "data_uri": "mask.png"}),
            detail("empty", "sky", {"_type": "SegmentationV2", "data_uri": "empty.png"}),
            detail("missing", "other", {"_type": "Segmentation", "data_uri": "missing.png"}),
            detail("unconstrained", "free", {"_type": "Segmentation", "data_uri": "not_needed.png"}),
        ],
    )
    mask_directory.mkdir()
    mask = numpy.zeros((8, 8), dtype=bool)
    mask[1, 1] = mask[3, 4] = True
    write_binary_image(mask, mask_directory / "mask.png")
    write_binary_image(numpy.zeros_like(mask), mask_directory / "empty.png")

    if source_type == "zip":
        archive_path = tmp_path / "annotations.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            for path in source.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(source))
        source = archive_path

    label_specs = [
        label("road", "segmentation", {"minimum_size_2d": minimum_size()}),
        label("sky", "segmentation_v2", {"minimum_size_2d": minimum_size()}),
        label("other", "segmentation", {"minimum_size_2d": minimum_size()}),
        label("free", "segmentation", {}),
    ]
    selected = tmp_path / "labels.txt"
    selected.write_text("road\nsky\nfree\n", encoding="utf-8")
    output = tmp_path / "violations.csv"
    command_args = arguments(tmp_path, source, label_specs, "--output", str(output))
    main([*command_args, "--label_name", selected.as_uri(), "--use_japanese_name"])
    with output.open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [(row["annotation_id"], json.loads(row["actual_value"])) for row in rows] == [
        ("mask", {"width": 4, "height": 3}),
        ("empty", {"width": 0, "height": 0}),
    ]
    assert rows[0]["label_name"] == "roadの日本語名"
    assert json.loads(rows[0]["restriction"]) == minimum_size()

    with pytest.raises(SystemExit) as failure:
        main([*command_args, "--yes"])
    assert failure.value.code == 1
    with output.open(encoding="utf-8-sig") as stream:
        assert [row["annotation_id"] for row in csv.DictReader(stream)] == ["mask", "empty"]

    main([*command_args, "--yes", "--skip_segmentation"])
    with output.open(encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames is not None
        assert "actual_value" in reader.fieldnames
        assert list(reader) == []


def test_unknown_label_is_an_argument_error(tmp_path):
    label_specs = [label("road", "segmentation", {"minimum_size_2d": minimum_size()})]
    with pytest.raises(SystemExit) as failure:
        main(arguments(tmp_path, Path("unused.zip"), label_specs, "--label_name", "unknown"))
    assert failure.value.code == 2
