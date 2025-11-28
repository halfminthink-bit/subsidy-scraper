"""
LLM正規化モジュール

生データを構造化データに変換する
"""

import json
import re
import os
from typing import Optional

from openai import OpenAI

from ..models.subsidy import SubsidyData
from ..utils.config_loader import config
from ..utils.logger import get_logger


class LLMNormalizer:
    """LLMを使用してデータを正規化するクラス"""

    def __init__(self) -> None:
        """初期化"""
        self.logger = get_logger(self.__class__.__name__)

        # 設定を読み込み
        settings = config.load_settings()
        llm_config = settings.get("llm", {})

        self.model = llm_config.get("model", "gpt-4o-mini")
        self.temperature = llm_config.get("temperature", 0.7)
        self.max_tokens = llm_config.get("max_tokens", 2000)
        self.max_retries = 3

        # OpenAI クライアントを初期化
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            self.logger.warning("OPENAI_API_KEY not set. LLM features will be disabled.")
            self.client = None
        else:
            self.client = OpenAI(api_key=api_key)

    def normalize(self, raw_data: dict, subsidy: Optional[SubsidyData] = None) -> SubsidyData:
        """
        生データを正規化して構造化データに変換

        Args:
            raw_data: 生データ
            subsidy: 既存のSubsidyData（更新の場合）

        Returns:
            SubsidyData: 正規化された補助金データ
        """
        self.logger.debug(f"Normalizing: {raw_data.get('name', 'unknown')}")

        # 既存のsubsidyがない場合は生データから作成
        if subsidy is None:
            subsidy = SubsidyData(
                name=raw_data.get("name", ""),
                url=raw_data.get("url", ""),
                region=raw_data.get("region", ""),
                source_org=raw_data.get("source_org", ""),
            )

        # LLMが使用できない場合はルールベースで正規化
        if self.client is None:
            return self._normalize_rule_based(raw_data, subsidy)

        # LLMで正規化を試みる
        normalized_data = self._call_llm_normalize(raw_data)

        if normalized_data:
            # LLMの結果で更新
            subsidy.update_from_dict(normalized_data)

            # 業種名を標準化
            if subsidy.target_industries:
                subsidy.target_industries = [
                    config.normalize_industry(ind) for ind in subsidy.target_industries
                ]
        else:
            # LLM失敗時はルールベースで
            subsidy = self._normalize_rule_based(raw_data, subsidy)

        # バリデーション
        is_valid, errors = subsidy.validate()
        if not is_valid:
            self.logger.warning(f"Validation warnings for {subsidy.name}: {errors}")

        return subsidy

    def _call_llm_normalize(self, raw_data: dict) -> Optional[dict]:
        """
        LLM APIを呼び出してデータを正規化

        Args:
            raw_data: 生データ

        Returns:
            Optional[dict]: 正規化されたデータ（失敗時はNone）
        """
        prompt = config.get_prompt("normalization_prompt", raw_data=json.dumps(raw_data, ensure_ascii=False))

        for attempt in range(self.max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": "あなたは補助金データの正規化を行うアシスタントです。指定されたJSON形式で出力してください。"
                        },
                        {"role": "user", "content": prompt}
                    ],
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )

                content = response.choices[0].message.content
                if not content:
                    continue

                # JSONを抽出してパース
                json_data = self._extract_json(content)
                if json_data:
                    self.logger.debug(f"LLM normalization successful")
                    return json_data

            except Exception as e:
                self.logger.warning(f"LLM call failed (attempt {attempt + 1}): {e}")

        self.logger.error("All LLM normalization attempts failed")
        return None

    def _extract_json(self, text: str) -> Optional[dict]:
        """
        テキストからJSONを抽出

        Args:
            text: JSON を含むテキスト

        Returns:
            Optional[dict]: パースされたJSON
        """
        # JSONブロックを探す
        json_patterns = [
            r"```json\s*([\s\S]*?)\s*```",  # マークダウン形式
            r"```\s*([\s\S]*?)\s*```",       # コードブロック
            r"\{[\s\S]*\}",                   # 直接JSON
        ]

        for pattern in json_patterns:
            match = re.search(pattern, text)
            if match:
                json_str = match.group(1) if match.lastindex else match.group(0)
                try:
                    return json.loads(json_str)
                except json.JSONDecodeError:
                    continue

        return None

    def _normalize_rule_based(self, raw_data: dict, subsidy: SubsidyData) -> SubsidyData:
        """
        ルールベースでデータを正規化

        Args:
            raw_data: 生データ
            subsidy: 更新対象のSubsidyData

        Returns:
            SubsidyData: 正規化されたSubsidyData
        """
        self.logger.debug("Using rule-based normalization")

        # 金額の正規化
        if raw_data.get("amount_max"):
            subsidy.amount_max = raw_data["amount_max"]
        elif raw_data.get("raw_text"):
            amount = self._extract_amount_from_text(raw_data["raw_text"])
            if amount:
                subsidy.amount_max = amount

        # 補助率の正規化
        if raw_data.get("subsidy_rate"):
            subsidy.subsidy_rate = raw_data["subsidy_rate"]
            subsidy.subsidy_rate_text = raw_data.get("subsidy_rate_text", "")

        # カテゴリ
        if raw_data.get("category"):
            subsidy.category = raw_data["category"]

        # ステータス
        if raw_data.get("status"):
            subsidy.status = self._normalize_status(raw_data["status"])

        # 業種名の標準化
        if raw_data.get("target_industries"):
            subsidy.target_industries = [
                config.normalize_industry(ind) for ind in raw_data["target_industries"]
            ]

        # その他のフィールドをコピー
        fields_to_copy = [
            "target_entity_types",
            "target_purposes",
            "requirements",
            "deadline",
            "application_period",
            "contact_dept",
            "contact_tel",
            "email",
        ]

        for field in fields_to_copy:
            if raw_data.get(field):
                setattr(subsidy, field, raw_data[field])

        return subsidy

    def _extract_amount_from_text(self, text: str) -> Optional[int]:
        """
        テキストから金額を抽出

        Args:
            text: 金額を含むテキスト

        Returns:
            Optional[int]: 金額（円単位）
        """
        # 億円
        match = re.search(r"(\d+(?:\.\d+)?)\s*億円", text)
        if match:
            return int(float(match.group(1)) * 100_000_000)

        # 千万円
        match = re.search(r"(\d+(?:,\d{3})*)\s*千万円", text)
        if match:
            return int(match.group(1).replace(",", "")) * 10_000_000

        # 万円
        match = re.search(r"(\d+(?:,\d{3})*)\s*万円", text)
        if match:
            return int(match.group(1).replace(",", "")) * 10_000

        # 円
        match = re.search(r"(\d+(?:,\d{3})*)\s*円", text)
        if match:
            return int(match.group(1).replace(",", ""))

        return None

    def _normalize_status(self, status: str) -> str:
        """
        ステータスを正規化

        Args:
            status: 正規化前のステータス

        Returns:
            str: 正規化後のステータス
        """
        status_lower = status.lower()

        if any(kw in status_lower for kw in ["募集中", "受付中", "申請受付"]):
            return "募集中"
        elif any(kw in status_lower for kw in ["終了", "受付終了", "締切"]):
            return "受付終了"
        elif any(kw in status_lower for kw in ["予定", "準備中", "近日"]):
            return "募集前"

        return "不明"

    def normalize_batch(self, raw_data_list: list[dict]) -> list[SubsidyData]:
        """
        複数の生データを一括正規化

        Args:
            raw_data_list: 生データのリスト

        Returns:
            list[SubsidyData]: 正規化された補助金データのリスト
        """
        results: list[SubsidyData] = []

        for i, raw_data in enumerate(raw_data_list):
            self.logger.info(f"Processing {i + 1}/{len(raw_data_list)}: {raw_data.get('name', 'unknown')}")
            try:
                subsidy = self.normalize(raw_data)
                results.append(subsidy)
            except Exception as e:
                self.logger.error(f"Failed to normalize: {raw_data.get('name', 'unknown')} - {e}")

        return results
