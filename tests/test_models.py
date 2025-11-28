"""
SubsidyDataモデルのテスト
"""

import pytest
from datetime import datetime, date

from src.models.subsidy import SubsidyData


class TestSubsidyData:
    """SubsidyDataクラスのテスト"""

    def test_create_basic(self):
        """基本的なインスタンス生成"""
        subsidy = SubsidyData(
            name="テスト補助金",
            url="https://example.com/subsidy",
            region="東京都",
            source_org="テスト機関",
        )

        assert subsidy.name == "テスト補助金"
        assert subsidy.url == "https://example.com/subsidy"
        assert subsidy.region == "東京都"
        assert subsidy.source_org == "テスト機関"
        assert subsidy.id is not None
        assert len(subsidy.id) == 16

    def test_auto_generate_id(self):
        """IDの自動生成"""
        subsidy1 = SubsidyData(
            name="補助金A",
            url="https://example.com/a",
            region="東京都",
            source_org="機関A",
        )
        subsidy2 = SubsidyData(
            name="補助金A",
            url="https://example.com/a",
            region="東京都",
            source_org="機関A",
        )
        subsidy3 = SubsidyData(
            name="補助金B",
            url="https://example.com/b",
            region="東京都",
            source_org="機関A",
        )

        # 同じURL+名前なら同じID
        assert subsidy1.id == subsidy2.id
        # 異なるURL+名前なら異なるID
        assert subsidy1.id != subsidy3.id

    def test_validate_required_fields(self):
        """必須フィールドのバリデーション"""
        subsidy = SubsidyData(
            name="",
            url="https://example.com",
            region="東京都",
            source_org="テスト機関",
        )

        is_valid, errors = subsidy.validate()
        assert not is_valid
        assert "name is required" in errors

    def test_validate_amount(self):
        """金額のバリデーション"""
        # 正常な金額
        subsidy = SubsidyData(
            name="テスト",
            url="https://example.com",
            region="東京都",
            source_org="テスト",
            amount_max=10_000_000,  # 1000万円
        )
        is_valid, errors = subsidy.validate()
        assert is_valid

        # 異常に小さい金額
        subsidy.amount_max = 100
        is_valid, errors = subsidy.validate()
        assert not is_valid
        assert any("too low" in e for e in errors)

        # 異常に大きい金額
        subsidy.amount_max = 100_000_000_000  # 1000億円
        is_valid, errors = subsidy.validate()
        assert not is_valid
        assert any("too high" in e for e in errors)

    def test_validate_subsidy_rate(self):
        """補助率のバリデーション"""
        subsidy = SubsidyData(
            name="テスト",
            url="https://example.com",
            region="東京都",
            source_org="テスト",
            subsidy_rate=0.5,
        )
        is_valid, errors = subsidy.validate()
        assert is_valid

        # 範囲外
        subsidy.subsidy_rate = 1.5
        is_valid, errors = subsidy.validate()
        assert not is_valid

    def test_amount_formatted(self):
        """金額フォーマット"""
        subsidy = SubsidyData(
            name="テスト",
            url="https://example.com",
            region="東京都",
            source_org="テスト",
        )

        # 1億円
        subsidy.amount_max = 100_000_000
        assert subsidy.get_amount_max_formatted() == "1億"

        # 1億5000万円
        subsidy.amount_max = 150_000_000
        assert subsidy.get_amount_max_formatted() == "1億5,000万"

        # 1000万円
        subsidy.amount_max = 10_000_000
        assert subsidy.get_amount_max_formatted() == "1,000万"

        # 100万円
        subsidy.amount_max = 1_000_000
        assert subsidy.get_amount_max_formatted() == "100万"

        # None
        subsidy.amount_max = None
        assert subsidy.get_amount_max_formatted() == "要確認"

    def test_subsidy_rate_display(self):
        """補助率表示"""
        subsidy = SubsidyData(
            name="テスト",
            url="https://example.com",
            region="東京都",
            source_org="テスト",
        )

        # テキスト指定あり
        subsidy.subsidy_rate_text = "2/3以内"
        assert subsidy.get_subsidy_rate_display() == "2/3以内"

        # 数値のみ
        subsidy.subsidy_rate_text = None
        subsidy.subsidy_rate = 0.5
        assert subsidy.get_subsidy_rate_display() == "50%"

        # 定額
        subsidy.subsidy_rate = 1.0
        assert subsidy.get_subsidy_rate_display() == "定額"

        # なし
        subsidy.subsidy_rate = None
        assert subsidy.get_subsidy_rate_display() == "要確認"

    def test_to_dict_and_from_dict(self):
        """辞書変換の往復"""
        original = SubsidyData(
            name="テスト補助金",
            url="https://example.com/subsidy",
            region="東京都",
            source_org="テスト機関",
            amount_max=10_000_000,
            subsidy_rate=0.5,
            target_industries=["製造業", "IT"],
        )

        # 辞書に変換して戻す
        data = original.to_dict()
        restored = SubsidyData.from_dict(data)

        assert restored.name == original.name
        assert restored.url == original.url
        assert restored.amount_max == original.amount_max
        assert restored.subsidy_rate == original.subsidy_rate
        assert restored.target_industries == original.target_industries

    def test_to_json_and_from_json(self):
        """JSON変換の往復"""
        original = SubsidyData(
            name="テスト補助金",
            url="https://example.com/subsidy",
            region="東京都",
            source_org="テスト機関",
            amount_max=10_000_000,
            deadline=date(2024, 12, 31),
        )

        # JSONに変換して戻す
        json_str = original.to_json()
        restored = SubsidyData.from_json(json_str)

        assert restored.name == original.name
        assert restored.amount_max == original.amount_max
        assert restored.deadline == original.deadline

    def test_needs_manual_review(self):
        """手動確認フラグ"""
        subsidy = SubsidyData(
            name="テスト",
            url="https://example.com",
            region="東京都",
            source_org="テスト",
        )

        # 金額も補助率もなし
        assert subsidy.needs_manual_review() is True

        # 金額あり
        subsidy.amount_max = 1_000_000
        assert subsidy.needs_manual_review() is False

        # 異常な金額
        subsidy.amount_max = 100
        assert subsidy.needs_manual_review() is True

    def test_update_from_dict(self):
        """辞書から更新"""
        subsidy = SubsidyData(
            name="テスト",
            url="https://example.com",
            region="東京都",
            source_org="テスト",
            amount_max=1_000_000,
        )

        subsidy.update_from_dict({
            "amount_max": 5_000_000,
            "subsidy_rate": 0.75,
        })

        assert subsidy.amount_max == 5_000_000
        assert subsidy.subsidy_rate == 0.75
