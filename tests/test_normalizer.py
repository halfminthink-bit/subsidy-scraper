"""
正規化モジュールのテスト
"""

import pytest
from unittest.mock import Mock, patch, MagicMock

from src.models.subsidy import SubsidyData
from src.processors.normalizer import LLMNormalizer


class TestLLMNormalizer:
    """LLMNormalizerのテスト"""

    @pytest.fixture
    def normalizer(self):
        """正規化インスタンス（LLMなし）"""
        with patch.dict('os.environ', {'OPENAI_API_KEY': ''}):
            return LLMNormalizer()

    def test_normalize_rule_based(self, normalizer):
        """ルールベース正規化"""
        raw_data = {
            "name": "テスト補助金",
            "url": "https://example.com",
            "region": "東京都",
            "source_org": "テスト機関",
            "amount_max": 5_000_000,
            "subsidy_rate": 0.5,
            "status": "募集中",
            "target_industries": ["製造業", "IT"],
        }

        subsidy = normalizer.normalize(raw_data)

        assert subsidy.name == "テスト補助金"
        assert subsidy.amount_max == 5_000_000
        assert subsidy.subsidy_rate == 0.5
        assert subsidy.status == "募集中"
        assert "製造業" in subsidy.target_industries

    def test_extract_amount_from_text(self, normalizer):
        """テキストからの金額抽出"""
        # 億円
        amount = normalizer._extract_amount_from_text("上限1億円")
        assert amount == 100_000_000

        # 万円
        amount = normalizer._extract_amount_from_text("上限500万円")
        assert amount == 5_000_000

        # カンマ区切り
        amount = normalizer._extract_amount_from_text("上限1,000万円")
        assert amount == 10_000_000

        # 円
        amount = normalizer._extract_amount_from_text("上限50,000円")
        assert amount == 50_000

        # 該当なし
        amount = normalizer._extract_amount_from_text("該当なし")
        assert amount is None

    def test_normalize_status(self, normalizer):
        """ステータス正規化"""
        assert normalizer._normalize_status("現在募集中") == "募集中"
        assert normalizer._normalize_status("申請受付中です") == "募集中"
        assert normalizer._normalize_status("受付は終了しました") == "受付終了"
        assert normalizer._normalize_status("近日開始予定") == "募集前"
        assert normalizer._normalize_status("その他") == "不明"

    def test_normalize_with_existing_subsidy(self, normalizer):
        """既存SubsidyDataへの更新"""
        existing = SubsidyData(
            name="既存補助金",
            url="https://example.com",
            region="東京都",
            source_org="テスト機関",
            amount_max=1_000_000,
        )

        raw_data = {
            "amount_max": 5_000_000,
            "subsidy_rate": 0.75,
        }

        updated = normalizer.normalize(raw_data, existing)

        assert updated.name == "既存補助金"  # 変更なし
        assert updated.amount_max == 5_000_000  # 更新
        assert updated.subsidy_rate == 0.75  # 新規追加

    def test_extract_json(self, normalizer):
        """JSON抽出"""
        # マークダウン形式
        text = '```json\n{"name": "テスト"}\n```'
        result = normalizer._extract_json(text)
        assert result == {"name": "テスト"}

        # 直接JSON
        text = '{"name": "テスト", "amount": 100}'
        result = normalizer._extract_json(text)
        assert result == {"name": "テスト", "amount": 100}

        # 無効なJSON
        text = "これはJSONではありません"
        result = normalizer._extract_json(text)
        assert result is None

    @patch('openai.OpenAI')
    def test_call_llm_normalize_success(self, mock_openai_class):
        """LLM正規化成功"""
        # OpenAIモック
        mock_client = Mock()
        mock_response = Mock()
        mock_response.choices = [
            Mock(message=Mock(content='{"name": "正規化済み", "amount_max": 1000000}'))
        ]
        mock_client.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client

        with patch.dict('os.environ', {'OPENAI_API_KEY': 'test-key'}):
            normalizer = LLMNormalizer()
            normalizer.client = mock_client

            result = normalizer._call_llm_normalize({"name": "テスト"})

            assert result is not None
            assert result.get("name") == "正規化済み"

    def test_normalize_batch(self, normalizer):
        """バッチ正規化"""
        raw_data_list = [
            {"name": "補助金1", "url": "https://example.com/1", "region": "東京都", "source_org": "機関1"},
            {"name": "補助金2", "url": "https://example.com/2", "region": "東京都", "source_org": "機関2"},
        ]

        results = normalizer.normalize_batch(raw_data_list)

        assert len(results) == 2
        assert results[0].name == "補助金1"
        assert results[1].name == "補助金2"
