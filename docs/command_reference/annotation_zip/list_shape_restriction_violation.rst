=====================================================
annotation_zip list_shape_restriction_violation
=====================================================

アノテーション仕様のラベルに設定された形状制約に違反するアノテーションを、アノテーションZIPから抽出します。

Examples
=================================

.. code-block:: bash

    $ annofabcli annotation_zip list_shape_restriction_violation --project_id prj1 \
        --latest --label_name car road --output violations.csv

.. csv-table:: violations.csv
    :file: list_shape_restriction_violation/violations.csv
    :header-rows: 1

取得済みのアノテーションZIPまたは展開ディレクトリも検証できます。
この場合は :doc:`../annotation_specs/export` で取得したV3形式の仕様を指定します。
ローカル検証には認証が不要です。

.. code-block:: bash

    $ annofabcli annotation_zip list_shape_restriction_violation \
        --annotation annotation.zip --annotation_specs_json_file specs.json \
        --format pretty_json --output violations.json

.. literalinclude:: list_shape_restriction_violation/violations.json
    :language: json

``--project_id`` によるZIPの取得、``--latest``、``--task_id``、仕様JSONの指定方法は
:doc:`list_attribute_restriction_violation` と同じです。

対象ラベルは ``--label_name`` に英語名で指定します。複数指定するといずれかに一致するラベルを検証します。
``--label_name file://labels.txt`` で改行区切りの一覧ファイルも指定できます。
省略時は全ラベルを対象とします。指定したラベルが仕様に存在しない場合は終了コード2を返します。
``--use_japanese_name`` を指定すると出力のラベル名を日本語で表示します。

判定と出力
=================================

V3仕様の各ラベルの ``field_values`` から、以下の制約を検証します。

* ``MinimumSize2d`` と ``MinimumSize2dWithDefaultInsertPosition`` の最小幅・高さ。
  ``min_warn_rule._type`` が ``And`` の場合は幅と高さが両方とも最小値未満なら違反、
  ``Or`` の場合はいずれかが最小値未満なら違反です。
* ``MinimumArea2d`` の最小面積。
* ``VertexCountMinMax`` の最小・最大頂点数。省略またはnullの側の境界は適用しません。

塗りつぶし・塗りつぶしv2の幅と高さは、アノテーション単位で全ての塗りつぶしピクセルを囲む外接矩形から求めます。
空のマスクは幅・高さともに0です。既定では、対象ラベルに最小幅・高さの制約がある場合にマスクを読み込みます。
``--skip_segmentation`` を指定すると、両種別のマスクを開かずに検証を省略します。
``--project_id`` で取得するZIPにはマスクも含まれます。

「アノテーション × 違反した制約」で1件を出力します。
``field_id`` は ``field_values`` のキー、``restriction_type`` は制約の ``_type`` です。
``actual_value`` に計測値、``restriction`` に仕様の設定値を出力します。CSVではオブジェクトをJSON文字列で出力します。
違反0件の場合、CSVはヘッダのみ、JSONは空配列を出力します。

対象範囲の検証が完了した場合、違反の有無にかかわらず終了コード0を返します。
JSONやマスクの読み込み・検証に失敗した場合は警告を出し、判定できた違反を出力して終了コード1を返します。

Usage Details
=================================

.. argparse::
    :ref: annofabcli.annotation_zip.list_shape_restriction_violation.create_parser
    :prog: annofabcli annotation_zip list_shape_restriction_violation
    :nosubcommands:
    :nodefaultconst:
