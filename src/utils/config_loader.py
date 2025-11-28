"""
設定ファイルの読み込みと管理

YAMLとJSON設定ファイルを統合的に管理する
"""

import os
import re
import json
from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv


class ConfigLoader:
    """設定ファイルを読み込み、管理するクラス"""

    _instance: Optional["ConfigLoader"] = None
    _initialized: bool = False

    def __new__(cls) -> "ConfigLoader":
        """シングルトンパターンでインスタンスを管理"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config_dir: Optional[str] = None) -> None:
        """
        初期化

        Args:
            config_dir: 設定ファイルのディレクトリパス
        """
        if self._initialized:
            return

        # .envファイルを読み込み
        load_dotenv()

        # プロジェクトルートを特定
        self.project_root = Path(__file__).parent.parent.parent.parent
        self.config_dir = Path(config_dir) if config_dir else self.project_root / "config"

        # キャッシュ
        self._settings: Optional[dict] = None
        self._prompts: Optional[dict] = None
        self._templates: Optional[dict] = None
        self._categories: Optional[dict] = None

        self._initialized = True

    def _expand_env_vars(self, value: Any) -> Any:
        """
        文字列内の環境変数プレースホルダーを展開する

        ${VAR_NAME} 形式を環境変数の値に置換

        Args:
            value: 展開対象の値

        Returns:
            環境変数が展開された値
        """
        if isinstance(value, str):
            pattern = r"\$\{([^}]+)\}"
            matches = re.findall(pattern, value)
            for var_name in matches:
                env_value = os.getenv(var_name, "")
                value = value.replace(f"${{{var_name}}}", env_value)
            return value
        elif isinstance(value, dict):
            return {k: self._expand_env_vars(v) for k, v in value.items()}
        elif isinstance(value, list):
            return [self._expand_env_vars(item) for item in value]
        return value

    def _load_yaml(self, filename: str) -> dict:
        """YAMLファイルを読み込む"""
        filepath = self.config_dir / filename
        if not filepath.exists():
            raise FileNotFoundError(f"Config file not found: {filepath}")

        with open(filepath, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        # 環境変数を展開
        return self._expand_env_vars(data) or {}

    def _load_json(self, filename: str) -> dict:
        """JSONファイルを読み込む"""
        filepath = self.config_dir / filename
        if not filepath.exists():
            raise FileNotFoundError(f"Config file not found: {filepath}")

        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        return self._expand_env_vars(data) or {}

    def load_settings(self) -> dict:
        """
        基本設定を読み込む

        Returns:
            dict: 設定データ
        """
        if self._settings is None:
            self._settings = self._load_yaml("settings.yaml")
        return self._settings

    def load_prompts(self) -> dict:
        """
        LLMプロンプトを読み込む

        Returns:
            dict: プロンプト定義
        """
        if self._prompts is None:
            self._prompts = self._load_yaml("prompts.yaml")
        return self._prompts

    def load_templates(self) -> dict:
        """
        HTMLテンプレートを読み込む

        Returns:
            dict: テンプレート定義
        """
        if self._templates is None:
            self._templates = self._load_yaml("templates.yaml")
        return self._templates

    def load_categories(self) -> dict:
        """
        カテゴリ・タグマッピングを読み込む

        Returns:
            dict: カテゴリ定義
        """
        if self._categories is None:
            self._categories = self._load_json("categories.json")
        return self._categories

    def get_setting(self, *keys: str, default: Any = None) -> Any:
        """
        設定値を取得（ネストされたキーに対応）

        Args:
            *keys: キーのパス（例: "scraping", "delay_seconds"）
            default: デフォルト値

        Returns:
            設定値
        """
        settings = self.load_settings()
        value = settings
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value

    def get_prompt(self, key: str, **kwargs: Any) -> str:
        """
        プロンプトを取得（変数を埋め込み済み）

        Args:
            key: プロンプトのキー
            **kwargs: プロンプトに埋め込む変数

        Returns:
            str: 変数が埋め込まれたプロンプト
        """
        prompts = self.load_prompts()
        if key not in prompts:
            raise KeyError(f"Prompt not found: {key}")

        prompt = prompts[key]
        if kwargs:
            # 辞書型の値は文字列に変換
            formatted_kwargs = {}
            for k, v in kwargs.items():
                if isinstance(v, (list, dict)):
                    formatted_kwargs[k] = json.dumps(v, ensure_ascii=False)
                else:
                    formatted_kwargs[k] = v
            prompt = prompt.format(**formatted_kwargs)
        return prompt

    def get_template(self, key: str) -> str:
        """
        テンプレートを取得

        Args:
            key: テンプレートのキー

        Returns:
            str: テンプレート文字列
        """
        templates = self.load_templates()
        if key not in templates:
            raise KeyError(f"Template not found: {key}")
        return templates[key]

    def get_scraper_config(self, scraper_name: str) -> dict:
        """
        スクレイパー固有の設定を取得

        Args:
            scraper_name: スクレイパー名

        Returns:
            dict: スクレイパー設定
        """
        settings = self.load_settings()
        scrapers = settings.get("scrapers", {})
        if scraper_name not in scrapers:
            raise KeyError(f"Scraper config not found: {scraper_name}")
        return scrapers[scraper_name]

    def get_category_id(self, category_name: str) -> Optional[int]:
        """
        カテゴリ名からWordPressのカテゴリIDを取得

        Args:
            category_name: カテゴリ名

        Returns:
            Optional[int]: カテゴリID（存在しない場合はNone）
        """
        categories = self.load_categories()
        category_data = categories.get("categories", {}).get(category_name)
        return category_data.get("id") if category_data else None

    def get_region_id(self, region_name: str) -> Optional[int]:
        """
        地域名からWordPressのタクソノミーIDを取得

        Args:
            region_name: 地域名

        Returns:
            Optional[int]: タクソノミーID（存在しない場合はNone）
        """
        categories = self.load_categories()
        region_data = categories.get("regions", {}).get(region_name)
        return region_data.get("id") if region_data else None

    def get_standard_industries(self) -> list[str]:
        """標準化された業種リストを取得"""
        categories = self.load_categories()
        return categories.get("standard_industries", [])

    def get_standard_purposes(self) -> list[str]:
        """標準化された目的リストを取得"""
        categories = self.load_categories()
        return categories.get("standard_purposes", [])

    def get_industry_normalization_map(self) -> dict[str, str]:
        """業種名の正規化マッピングを取得"""
        categories = self.load_categories()
        return categories.get("industry_normalization", {})

    def normalize_industry(self, industry: str) -> str:
        """
        業種名を標準化

        Args:
            industry: 正規化する業種名

        Returns:
            str: 標準化された業種名
        """
        norm_map = self.get_industry_normalization_map()
        return norm_map.get(industry, industry)

    def get_project_root(self) -> Path:
        """プロジェクトルートパスを取得"""
        return self.project_root

    def get_data_dir(self) -> Path:
        """データディレクトリパスを取得"""
        return self.project_root / "data"

    def get_logs_dir(self) -> Path:
        """ログディレクトリパスを取得"""
        return self.project_root / "logs"

    def reload(self) -> None:
        """設定を再読み込み"""
        self._settings = None
        self._prompts = None
        self._templates = None
        self._categories = None


# グローバルインスタンス
config = ConfigLoader()
