---
name: annofab-cli-user-operations
description: ユーザーからAnnofab上の情報取得やリソース操作を依頼されたときに使用します。操作にはannofabcliを使用してください。annofab-cli自体の開発には使用しません。
---

# annofab-cli-user-operations
ユーザーから依頼されたAnnofabの操作には、`annofabcli`を使用してください。

## インストール方法
`pip`,`pipx`,`uv`などのPythonパッケージ管理ツールを使って、以下のようなコマンドでインストールしてください。

```
$ pip install annofabcli
```

## コマンドの調べ方
- 使用するコマンドが明確でない場合は、[コマンド索引](references/command-index.md)を参照してください。
- コマンドを実行する前に`annofabcli <command> <subcommand> --help`を実行して、ヘルプを確認してください。コマンド名やオプションを推測しないでください。
- `--help`オプションのヘルプだけでは情報が不足している場合は、[ドキュメントのコマンドリファレンス](https://annofab-cli.readthedocs.io/ja/latest/command_reference/index.html)を参照してください。
- バージョンによって動作が異なる可能性がある場合は、`annofabcli --version`でインストール済みのバージョンを確認してください。

## コマンドの実行方法
- コマンドを提示・実行するときは、省略形ではなく長いオプション名を使用してください。たとえば`-p`ではなく`--project_id`を使用してください。
- `--latest`を指定して実行する場合は、数分待つ可能性があることをユーザーに伝えて、ユーザーに使用するか確認してください。ユーザーによる明示的な承認があるまでは、`--latest`を指定して実行しないでください。


### 参考サイト
* [GitHubリポジトリ](https://github.com/kurusugawa-computer/annofab-cli)
* [Annofabのマニュアル](https://annofab.readme.io/docs/)

## 禁止事項
以下の操作は、ユーザーから依頼または承認された場合でも実行しないでください。CLI、API、SDK、ブラウザなど、操作手段を問わず、以下の操作を禁止します。
* プロジェクトの削除
* 組織の削除
* 入力データや補助情報の実体（画像や動画）へのアクセス

## リソースを変更するコマンド
* タスクやアノテーションなど、Annofab上のリソースを作成・更新・削除するコマンドは、ユーザーが操作を依頼した場合でも、実行前に確認を取ってください。
* 確認時は、対象のプロジェクトやリソース、実行する操作、設定内容を具体的に提示してください。内容を特定できない場合は、先に必要な情報を質問してください。
* ユーザーが提示した実行内容を確認して明示的に承認するまで、変更コマンドを実行しないでください。「作成してほしい」などの依頼だけでは、実行前確認への承認とみなしません。
* 承認された内容から対象や設定を変更する必要が生じた場合は、変更点を提示して改めて確認を取ってください。
* リソースを変更するコマンドを実行する際は`--disable_log`を指定しないでください。ログから想定外の現象に気づけるからです。
* `--yes`オプションは、ユーザーがその使用を明示的に承認した場合に限り使用してください。
* リソースを変更した後は、可能であれば適切な読み取り専用コマンドで結果を確認してください。


## アノテーション仕様に関するコマンド
* `annotation import`などアノテーション関連のコマンドを実行する上で、アノテーション仕様のラベルと属性を参照する場合は、 `annotation_specs list_annotation_import_info`を使ってください。
* アノテーション仕様の変更/検査などを実施する際は、[アノテーション仕様のガイドライン](references/annotation-spec-guidelines.md)を参照してください。


## アノテーションの変更
`annotation create`などアノテーションを変更するコマンドを実行する場合は、以下のサイトを読み込んで、事前にアノテーションフォーマットを理解してください。

* [アノテーションJSONの詳細](https://annofab.readme.io/docs/annotation-format#detailsattributes)
* [画像プロジェクトのアノテーションJSON](https://annofab.readme.io/docs/image-annotation-format)
* [動画プロジェクトのアノテーションJSON](https://annofab.readme.io/docs/video-annotation-format)
* [3次元プロジェクトのアノテーションJSON](https://annofab.readme.io/docs/3dpc-annotation-format)
