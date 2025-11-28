補助金サイト構築システム
│
├─ データ収集層（Scrapers）
│   └─ 都道府県別のパーサー
│
├─ データ処理層（Processors）
│   ├─ LLM正規化モジュール
│   └─ LLM文章生成モジュール
│
├─ UI生成層（Generators）
│   └─ HTMLテンプレートエンジン
│
├─ 出力層（Publishers）
│   └─ WordPress投稿モジュール
│
└─ 設定・データ（Config & Data）
    ├─ プロンプト定義（YAML）
    ├─ テンプレート定義（Jinja2）
    └─ データスキーマ定義