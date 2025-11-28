# 補助金検索サイト構築システム

都道府県の公式サイトから補助金情報を自動収集し、わかりやすく整理したデータベースサイトを構築するシステムです。

## 概要

```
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
```

## 機能

- **データ収集**: 東京都中小企業振興公社から補助金情報を自動スクレイピング
- **データ正規化**: LLM（GPT-4o-mini）を使用して非構造化データを構造化
- **テキスト生成**: 経営者向けの説明文を自動生成
- **HTML生成**: SEOに最適化されたHTMLページを生成
- **WordPress投稿**: REST APIを使用して自動投稿

## セットアップ

### 1. リポジトリのクローン

```bash
git clone <repository-url>
cd subsidy-scraper
```

### 2. 仮想環境の作成（推奨）

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# または
venv\Scripts\activate  # Windows
```

### 3. 依存関係のインストール

```bash
pip install -r requirements.txt
```

### 4. 環境変数の設定

```bash
cp .env.example .env
```

`.env`ファイルを編集して、以下の値を設定:

```bash
# OpenAI API
OPENAI_API_KEY=sk-proj-xxxxx

# WordPress認証
WP_URL=https://your-site.com
WP_USERNAME=admin
WP_APP_PASSWORD=xxxx xxxx xxxx xxxx
```

## 使い方

### 全工程実行（推奨）

```bash
# 全工程を実行（スクレイピング → 正規化 → テキスト生成 → HTML生成 → WordPress投稿）
python scripts/run_all.py

# dry-runモード（WordPress投稿なし、HTMLプレビュー生成）
python scripts/run_all.py --dry-run

# 件数制限
python scripts/run_all.py --limit 10

# プレビューモード（下書き保存）
python scripts/run_all.py --preview
```

### 個別実行

#### スクレイピングのみ

```bash
# 基本実行
python scripts/run_scraper.py --scraper tokyo_kosha

# 生データをJSONで保存
python scripts/run_scraper.py --scraper tokyo_kosha --save-raw

# 件数制限
python scripts/run_scraper.py --scraper tokyo_kosha --limit 10
```

#### 正規化のみ

```bash
# 全件正規化
python scripts/run_normalizer.py

# 特定のIDのみ
python scripts/run_normalizer.py --subsidy-id abc123

# 強制再正規化
python scripts/run_normalizer.py --force
```

#### WordPress投稿のみ

```bash
# 接続テスト
python scripts/run_publisher.py --test-connection

# 投稿実行
python scripts/run_publisher.py

# HTMLプレビュー生成のみ
python scripts/run_publisher.py --generate-preview

# 件数制限
python scripts/run_publisher.py --limit 5
```

## ディレクトリ構成

```
subsidy-scraper/
│
├── README.md                      # このファイル
├── requirements.txt               # Python依存関係
├── .env.example                   # 環境変数のサンプル
├── .gitignore
│
├── config/                        # 設定ファイル
│   ├── settings.yaml              # 基本設定
│   ├── prompts.yaml               # LLMプロンプト定義
│   ├── templates.yaml             # UIテンプレート定義
│   └── categories.json            # カテゴリ・タグのマッピング
│
├── src/                           # ソースコード
│   ├── models/                    # データモデル
│   │   └── subsidy.py             # SubsidyDataクラス
│   ├── scrapers/                  # データ収集
│   │   ├── base.py                # 抽象基底クラス
│   │   └── tokyo_kosha.py         # 東京都パーサー
│   ├── processors/                # データ処理
│   │   ├── normalizer.py          # LLM正規化
│   │   └── text_generator.py      # LLM文章生成
│   ├── generators/                # UI生成
│   │   └── html_generator.py      # HTMLページ生成
│   ├── publishers/                # 出力
│   │   └── wordpress.py           # WordPress投稿
│   └── utils/                     # ユーティリティ
│       ├── config_loader.py       # 設定読み込み
│       ├── logger.py              # ログ機能
│       └── database.py            # DB操作
│
├── data/                          # データ保存
│   ├── raw/                       # スクレイピング生データ
│   ├── normalized/                # 正規化後データ
│   ├── cache/                     # キャッシュ
│   └── subsidies.db               # SQLiteデータベース
│
├── logs/                          # ログファイル
│
├── tests/                         # テストコード
│   ├── test_models.py
│   ├── test_scrapers.py
│   ├── test_generators.py
│   └── test_normalizer.py
│
└── scripts/                       # 実行スクリプト
    ├── run_scraper.py             # スクレイピング実行
    ├── run_normalizer.py          # 正規化実行
    ├── run_publisher.py           # WordPress投稿実行
    └── run_all.py                 # 全工程実行
```

## 設定ファイル

### config/settings.yaml

基本設定（スクレイピング間隔、LLMモデル、WordPress接続情報など）

### config/prompts.yaml

LLMプロンプト定義：
- `normalization_prompt`: データ正規化用
- `intro_generation_prompt`: 導入文生成用
- `points_generation_prompt`: ポイント解説生成用
- `recommendation_generation_prompt`: おすすめ対象生成用

### config/templates.yaml

HTMLテンプレート定義（ステータスバッジ、金額カード、スペック表など）

### config/categories.json

カテゴリ・地域・業種のマッピング定義

## テスト

```bash
# 全テスト実行
pytest

# 特定のテストのみ
pytest tests/test_models.py

# カバレッジ付き
pytest --cov=src
```

## データベース

SQLiteを使用（`data/subsidies.db`）

主なテーブル：
- `subsidies`: 補助金データ
- `raw_data`: スクレイピング生データ

## API

### SubsidyData クラス

主要なフィールド：
- `name`: 補助金名
- `url`: 詳細ページURL
- `region`: 都道府県
- `source_org`: 実施機関
- `amount_max`: 上限額（円）
- `subsidy_rate`: 補助率（小数）
- `status`: 募集状況

主要なメソッド：
- `to_dict()`: 辞書に変換
- `to_json()`: JSONに変換
- `from_dict()`: 辞書から生成
- `validate()`: バリデーション
- `get_amount_max_formatted()`: 金額を日本語フォーマット

## 今後の拡張予定（Phase 2以降）

- [ ] 他の都道府県スクレイパーの追加（大阪府、神奈川県など）
- [ ] PostgreSQLへの移行
- [ ] 定期実行（cron/GitHub Actions）
- [ ] 更新検知と差分投稿
- [ ] アフィリエイトリンクの動的挿入
- [ ] SEO最適化（構造化データ、サイトマップ）

## ライセンス

MIT License

## 問い合わせ

問題や提案がある場合は、Issueを作成してください。
