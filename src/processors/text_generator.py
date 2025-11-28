"""
LLM文章生成モジュール

補助金データから説明文を生成する
"""

import json
import os
from pathlib import Path
from typing import Optional

from openai import OpenAI

from ..models.subsidy import SubsidyData
from ..utils.config_loader import config
from ..utils.logger import get_logger


class TextGenerator:
    """LLMを使用して説明文を生成するクラス"""

    def __init__(self, cache_dir: Optional[str] = None) -> None:
        """
        初期化

        Args:
            cache_dir: キャッシュディレクトリ（省略時はdata/cache/texts）
        """
        self.logger = get_logger(self.__class__.__name__)

        # 設定を読み込み
        settings = config.load_settings()
        llm_config = settings.get("llm", {})

        self.model = llm_config.get("model", "gpt-4o-mini")
        self.temperature = llm_config.get("temperature", 0.7)
        self.max_tokens = llm_config.get("max_tokens", 2000)
        self.max_retries = 2

        # キャッシュディレクトリ
        if cache_dir:
            self.cache_dir = Path(cache_dir)
        else:
            self.cache_dir = config.get_data_dir() / "cache" / "texts"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        # OpenAI クライアントを初期化
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            self.logger.warning("OPENAI_API_KEY not set. Text generation will be disabled.")
            self.client = None
        else:
            self.client = OpenAI(api_key=api_key)

    def generate_all_texts(self, subsidy: SubsidyData, use_cache: bool = True) -> SubsidyData:
        """
        すべての説明文を生成

        Args:
            subsidy: 補助金データ
            use_cache: キャッシュを使用するか

        Returns:
            SubsidyData: 説明文が追加された補助金データ
        """
        self.logger.info(f"Generating texts for: {subsidy.name}")

        # キャッシュをチェック
        if use_cache:
            cached = self._load_cache(subsidy.id)
            if cached:
                self.logger.debug(f"Using cached texts for: {subsidy.id}")
                subsidy.intro_text = cached.get("intro_text")
                subsidy.points_text = cached.get("points_text")
                subsidy.recommendation_text = cached.get("recommendation_text")
                return subsidy

        # 各テキストを生成
        subsidy.intro_text = self.generate_intro(subsidy)
        subsidy.points_text = self.generate_points(subsidy)
        subsidy.recommendation_text = self.generate_recommendation(subsidy)

        # キャッシュに保存
        self._save_cache(subsidy.id, {
            "intro_text": subsidy.intro_text,
            "points_text": subsidy.points_text,
            "recommendation_text": subsidy.recommendation_text,
        })

        return subsidy

    def generate_intro(self, subsidy: SubsidyData) -> str:
        """
        導入文を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: 導入文
        """
        if self.client is None:
            return self._generate_intro_template(subsidy)

        prompt = config.get_prompt(
            "intro_generation_prompt",
            name=subsidy.name,
            amount_max=subsidy.amount_max or "要確認",
            subsidy_rate_text=subsidy.get_subsidy_rate_display(),
            target_industries=subsidy.get_industries_display(),
            target_purposes=subsidy.get_purposes_display(),
            source_org=subsidy.source_org,
        )

        text = self._call_llm(prompt, max_chars=350)

        # 文字数チェック
        if text and len(text) > 350:
            # 再生成を試みる
            text = self._call_llm(prompt + "\n\n※必ず300文字以内で出力してください。", max_chars=350)

        return text or self._generate_intro_template(subsidy)

    def generate_points(self, subsidy: SubsidyData) -> str:
        """
        ポイント解説を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: ポイント解説文
        """
        if self.client is None:
            return self._generate_points_template(subsidy)

        prompt = config.get_prompt(
            "points_generation_prompt",
            name=subsidy.name,
            amount_max=subsidy.amount_max or "要確認",
            subsidy_rate_text=subsidy.get_subsidy_rate_display(),
            requirements=json.dumps(subsidy.requirements, ensure_ascii=False) if subsidy.requirements else "特になし",
            target_entity_types=subsidy.get_entity_types_display(),
        )

        text = self._call_llm(prompt, max_chars=250)
        return text or self._generate_points_template(subsidy)

    def generate_recommendation(self, subsidy: SubsidyData) -> str:
        """
        おすすめ対象を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: おすすめ対象の説明文
        """
        if self.client is None:
            return self._generate_recommendation_template(subsidy)

        prompt = config.get_prompt(
            "recommendation_generation_prompt",
            name=subsidy.name,
            target_industries=subsidy.get_industries_display(),
            target_purposes=subsidy.get_purposes_display(),
            target_entity_types=subsidy.get_entity_types_display(),
            amount_max=subsidy.amount_max or "要確認",
        )

        text = self._call_llm(prompt, max_chars=180)
        return text or self._generate_recommendation_template(subsidy)

    def _call_llm(self, prompt: str, max_chars: int = 500) -> Optional[str]:
        """
        LLM APIを呼び出してテキストを生成

        Args:
            prompt: プロンプト
            max_chars: 最大文字数

        Returns:
            Optional[str]: 生成されたテキスト
        """
        for attempt in range(self.max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": "あなたは補助金の説明文を作成するライターです。経営者向けにわかりやすく簡潔に書いてください。"
                        },
                        {"role": "user", "content": prompt}
                    ],
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )

                content = response.choices[0].message.content
                if content:
                    # 余分な装飾を除去
                    content = content.strip()
                    content = content.strip('"\'')

                    # 文字数チェック
                    if len(content) <= max_chars * 1.1:  # 10%のマージン
                        return content
                    else:
                        self.logger.warning(f"Generated text too long ({len(content)} chars), retrying...")

            except Exception as e:
                self.logger.warning(f"LLM call failed (attempt {attempt + 1}): {e}")

        return None

    def _generate_intro_template(self, subsidy: SubsidyData) -> str:
        """
        テンプレートベースの導入文を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: 導入文
        """
        amount_text = subsidy.get_amount_max_formatted() + "円" if subsidy.amount_max else "要確認"
        rate_text = subsidy.get_subsidy_rate_display()
        industries = subsidy.get_industries_display()

        return (
            f"この補助金は、{subsidy.source_org}が実施する「{subsidy.name}」です。"
            f"補助上限額は{amount_text}、補助率は{rate_text}となっています。"
            f"主に{industries}の事業者を対象としており、"
            f"事業の成長・発展を支援する制度です。"
            f"詳細な要件や申請方法については、公式サイトをご確認ください。"
        )

    def _generate_points_template(self, subsidy: SubsidyData) -> str:
        """
        テンプレートベースのポイント解説を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: ポイント解説文
        """
        amount_text = subsidy.get_amount_max_formatted() + "円" if subsidy.amount_max else "要確認"
        rate_text = subsidy.get_subsidy_rate_display()

        return (
            f"この補助金を活用する際のポイントは、補助上限額{amount_text}、"
            f"補助率{rate_text}という条件をしっかり理解した上で、"
            f"自社の事業計画に合った申請を行うことです。"
            f"申請要件を満たしているか事前に確認し、"
            f"必要書類を漏れなく準備することが採択への近道です。"
        )

    def _generate_recommendation_template(self, subsidy: SubsidyData) -> str:
        """
        テンプレートベースのおすすめ対象を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: おすすめ対象の説明文
        """
        industries = subsidy.get_industries_display()
        purposes = subsidy.get_purposes_display()

        return (
            f"この補助金は、{industries}に該当する事業者で、"
            f"{purposes}を検討している企業に特におすすめです。"
            f"該当する方はぜひ申請をご検討ください。"
        )

    def _get_cache_path(self, subsidy_id: str) -> Path:
        """キャッシュファイルのパスを取得"""
        return self.cache_dir / f"{subsidy_id}.json"

    def _load_cache(self, subsidy_id: str) -> Optional[dict]:
        """
        キャッシュを読み込み

        Args:
            subsidy_id: 補助金ID

        Returns:
            Optional[dict]: キャッシュされたデータ
        """
        cache_path = self._get_cache_path(subsidy_id)
        if cache_path.exists():
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return None

    def _save_cache(self, subsidy_id: str, data: dict) -> None:
        """
        キャッシュに保存

        Args:
            subsidy_id: 補助金ID
            data: 保存するデータ
        """
        cache_path = self._get_cache_path(subsidy_id)
        try:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(data, ensure_ascii=False, indent=2, fp=f)
        except IOError as e:
            self.logger.warning(f"Failed to save cache: {e}")

    def clear_cache(self, subsidy_id: Optional[str] = None) -> None:
        """
        キャッシュをクリア

        Args:
            subsidy_id: 特定のIDのみクリア（省略時は全クリア）
        """
        if subsidy_id:
            cache_path = self._get_cache_path(subsidy_id)
            if cache_path.exists():
                cache_path.unlink()
        else:
            for cache_file in self.cache_dir.glob("*.json"):
                cache_file.unlink()

    def generate_batch(self, subsidies: list[SubsidyData], use_cache: bool = True) -> list[SubsidyData]:
        """
        複数の補助金に対してテキストを一括生成

        Args:
            subsidies: 補助金データのリスト
            use_cache: キャッシュを使用するか

        Returns:
            list[SubsidyData]: テキストが追加された補助金データのリスト
        """
        results: list[SubsidyData] = []

        for i, subsidy in enumerate(subsidies):
            self.logger.info(f"Generating texts {i + 1}/{len(subsidies)}: {subsidy.name}")
            try:
                updated_subsidy = self.generate_all_texts(subsidy, use_cache)
                results.append(updated_subsidy)
            except Exception as e:
                self.logger.error(f"Failed to generate texts: {subsidy.name} - {e}")
                results.append(subsidy)  # エラーでも元データは保持

        return results
