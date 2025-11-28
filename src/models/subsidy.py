"""
補助金データモデル

SubsidyDataクラスの定義とバリデーション機能
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Optional
import hashlib
import json


@dataclass
class SubsidyData:
    """補助金の構造化データを表すデータクラス"""

    # 必須フィールド
    name: str
    url: str
    region: str
    source_org: str

    # 金額情報
    amount_max: Optional[int] = None
    amount_min: Optional[int] = None
    subsidy_rate: Optional[float] = None
    subsidy_rate_text: Optional[str] = None

    # カテゴリ・ステータス
    category: Optional[str] = None
    status: str = "不明"

    # 対象情報
    target_industries: list[str] = field(default_factory=list)
    target_entity_types: list[str] = field(default_factory=list)
    target_purposes: list[str] = field(default_factory=list)

    # 申請情報
    deadline: Optional[date] = None
    application_period: Optional[str] = None
    requirements: list[str] = field(default_factory=list)

    # 連絡先
    contact_dept: Optional[str] = None
    contact_tel: Optional[str] = None
    email: Optional[str] = None

    # メタ情報
    id: Optional[str] = None
    scraped_at: Optional[datetime] = None
    last_updated: Optional[datetime] = None
    data_version: str = "1.0"

    # 生成テキスト（LLMで生成）
    intro_text: Optional[str] = None
    points_text: Optional[str] = None
    recommendation_text: Optional[str] = None

    # WordPress投稿情報
    wp_post_id: Optional[int] = None
    published_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        """初期化後の処理（ID生成など）"""
        if self.id is None:
            self.id = self._generate_id()
        if self.scraped_at is None:
            self.scraped_at = datetime.now()
        if self.last_updated is None:
            self.last_updated = datetime.now()

    def _generate_id(self) -> str:
        """URLとnameからユニークなIDを生成"""
        unique_string = f"{self.url}:{self.name}"
        return hashlib.sha256(unique_string.encode()).hexdigest()[:16]

    def validate(self) -> tuple[bool, list[str]]:
        """
        データのバリデーションを実行

        Returns:
            tuple[bool, list[str]]: (有効かどうか, エラーメッセージのリスト)
        """
        errors: list[str] = []

        # 必須フィールドのチェック
        if not self.name:
            errors.append("name is required")
        if not self.url:
            errors.append("url is required")
        if not self.region:
            errors.append("region is required")
        if not self.source_org:
            errors.append("source_org is required")

        # 金額の妥当性チェック
        if self.amount_max is not None:
            if self.amount_max < 10000:  # 1万円未満
                errors.append(f"amount_max seems too low: {self.amount_max}")
            if self.amount_max > 10_000_000_000:  # 100億円超
                errors.append(f"amount_max seems too high: {self.amount_max}")

        if self.amount_min is not None:
            if self.amount_min < 0:
                errors.append("amount_min cannot be negative")
            if self.amount_max and self.amount_min > self.amount_max:
                errors.append("amount_min cannot be greater than amount_max")

        # 補助率のチェック
        if self.subsidy_rate is not None:
            if not 0 <= self.subsidy_rate <= 1:
                errors.append(f"subsidy_rate must be between 0 and 1: {self.subsidy_rate}")

        # ステータスのチェック
        valid_statuses = ["募集中", "受付終了", "募集前", "不明"]
        if self.status not in valid_statuses:
            errors.append(f"invalid status: {self.status}")

        return len(errors) == 0, errors

    def needs_manual_review(self) -> bool:
        """手動確認が必要かどうかを判定"""
        # 金額が異常値の場合
        if self.amount_max is not None:
            if self.amount_max < 10000 or self.amount_max > 10_000_000_000:
                return True

        # 必須情報が欠けている場合
        if not self.amount_max and not self.subsidy_rate:
            return True

        return False

    def to_dict(self) -> dict:
        """辞書形式に変換"""
        data = asdict(self)
        # datetime/dateをISO形式の文字列に変換
        for key, value in data.items():
            if isinstance(value, datetime):
                data[key] = value.isoformat()
            elif isinstance(value, date):
                data[key] = value.isoformat()
        return data

    def to_json(self) -> str:
        """JSON文字列に変換"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, data: dict) -> "SubsidyData":
        """辞書からインスタンスを生成"""
        # datetime/date文字列を変換
        if data.get("scraped_at") and isinstance(data["scraped_at"], str):
            data["scraped_at"] = datetime.fromisoformat(data["scraped_at"])
        if data.get("last_updated") and isinstance(data["last_updated"], str):
            data["last_updated"] = datetime.fromisoformat(data["last_updated"])
        if data.get("published_at") and isinstance(data["published_at"], str):
            data["published_at"] = datetime.fromisoformat(data["published_at"])
        if data.get("deadline") and isinstance(data["deadline"], str):
            data["deadline"] = date.fromisoformat(data["deadline"])

        # SubsidyDataのフィールドのみ抽出
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}

        return cls(**filtered_data)

    @classmethod
    def from_json(cls, json_str: str) -> "SubsidyData":
        """JSON文字列からインスタンスを生成"""
        data = json.loads(json_str)
        return cls.from_dict(data)

    def get_amount_max_formatted(self) -> str:
        """金額を日本語フォーマットで取得"""
        if self.amount_max is None:
            return "要確認"

        if self.amount_max >= 100_000_000:  # 1億以上
            oku = self.amount_max // 100_000_000
            man = (self.amount_max % 100_000_000) // 10_000
            if man > 0:
                return f"{oku}億{man:,}万"
            return f"{oku}億"
        elif self.amount_max >= 10_000:  # 1万以上
            man = self.amount_max // 10_000
            return f"{man:,}万"
        else:
            return f"{self.amount_max:,}"

    def get_subsidy_rate_display(self) -> str:
        """補助率の表示用テキストを取得"""
        if self.subsidy_rate_text:
            return self.subsidy_rate_text
        if self.subsidy_rate is not None:
            if self.subsidy_rate == 1.0:
                return "定額"
            percentage = int(self.subsidy_rate * 100)
            return f"{percentage}%"
        return "要確認"

    def get_industries_display(self) -> str:
        """対象業種の表示用テキストを取得"""
        if not self.target_industries:
            return "全業種"
        return "、".join(self.target_industries)

    def get_purposes_display(self) -> str:
        """目的の表示用テキストを取得"""
        if not self.target_purposes:
            return "-"
        return "、".join(self.target_purposes)

    def get_entity_types_display(self) -> str:
        """対象者の表示用テキストを取得"""
        if not self.target_entity_types:
            return "中小企業等"
        return "、".join(self.target_entity_types)

    def update_from_dict(self, data: dict) -> None:
        """辞書から値を更新"""
        for key, value in data.items():
            if hasattr(self, key) and value is not None:
                setattr(self, key, value)
        self.last_updated = datetime.now()

    def __str__(self) -> str:
        return f"SubsidyData(id={self.id}, name={self.name}, region={self.region})"

    def __repr__(self) -> str:
        return self.__str__()
