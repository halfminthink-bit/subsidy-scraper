"""
HTMLジェネレーターのテスト
"""

import pytest
from datetime import datetime, date

from src.models.subsidy import SubsidyData
from src.generators.html_generator import HTMLGenerator


class TestHTMLGenerator:
    """HTMLGeneratorのテスト"""

    @pytest.fixture
    def generator(self):
        """ジェネレーターインスタンス"""
        return HTMLGenerator()

    @pytest.fixture
    def sample_subsidy(self):
        """テスト用の補助金データ"""
        return SubsidyData(
            name="テスト補助金",
            url="https://example.com/subsidy",
            region="東京都",
            source_org="テスト機関",
            amount_max=10_000_000,
            subsidy_rate=0.5,
            subsidy_rate_text="1/2以内",
            status="募集中",
            category="設備投資",
            target_industries=["製造業", "IT"],
            target_entity_types=["中小企業"],
            target_purposes=["設備投資", "DX推進"],
            requirements=["東京都内に本社があること", "従業員100名以下"],
            intro_text="この補助金は、中小企業の設備投資を支援する制度です。",
            points_text="この補助金を活用する際のポイントは、事業計画の明確化です。",
            recommendation_text="製造業やIT企業で設備投資を検討中の方におすすめです。",
            last_updated=datetime(2024, 1, 15, 10, 0, 0),
        )

    def test_generate_status_badge_success(self, generator):
        """ステータスバッジ生成（募集中）"""
        html = generator._generate_status_badge("募集中")

        assert "status-success" in html
        assert "募集中" in html

    def test_generate_status_badge_secondary(self, generator):
        """ステータスバッジ生成（受付終了）"""
        html = generator._generate_status_badge("受付終了")

        assert "status-secondary" in html
        assert "受付終了" in html

    def test_generate_amount_card(self, generator, sample_subsidy):
        """金額カード生成"""
        html = generator._generate_amount_card(sample_subsidy)

        assert "1,000万" in html
        assert "1/2以内" in html

    def test_generate_spec_table(self, generator, sample_subsidy):
        """スペック表生成"""
        html = generator._generate_spec_table(sample_subsidy)

        assert "東京都" in html
        assert "テスト機関" in html
        assert "製造業" in html
        assert "設備投資" in html

    def test_generate_requirements_list(self, generator):
        """申請要件リスト生成"""
        requirements = ["要件1", "要件2", "要件3"]
        html = generator._generate_requirements_list(requirements)

        assert "要件1" in html
        assert "要件2" in html
        assert "要件3" in html
        assert "<li>" in html

    def test_generate_requirements_list_empty(self, generator):
        """空の申請要件リスト"""
        html = generator._generate_requirements_list([])
        assert html == ""

    def test_generate_cta_box(self, generator):
        """CTAボックス生成"""
        html = generator._generate_cta_box()

        assert "補助金申請" in html or "サポート" in html
        assert "<a href=" in html

    def test_generate_full_page(self, generator, sample_subsidy):
        """ページ全体の生成"""
        html = generator.generate(sample_subsidy)

        # 各セクションが含まれていることを確認
        assert "subsidy-page" in html
        assert "status-badge" in html
        assert "amount-card" in html
        assert "intro-section" in html
        assert "points-section" in html
        assert "recommendation-section" in html
        assert "cta-box" in html
        assert "meta-info" in html

        # データが含まれていることを確認
        assert "この補助金は、中小企業の設備投資を支援する" in html
        assert "https://example.com/subsidy" in html

    def test_generate_post_title(self, generator, sample_subsidy):
        """投稿タイトル生成"""
        title = generator.generate_post_title(sample_subsidy)

        assert "テスト補助金" in title
        assert "東京都" in title

    def test_escape_html(self, generator):
        """HTMLエスケープ"""
        text = "<script>alert('xss')</script>"
        escaped = generator._escape_html(text)

        assert "<script>" not in escaped
        assert "&lt;script&gt;" in escaped

    def test_generate_preview_html(self, generator, sample_subsidy):
        """プレビューHTML生成"""
        html = generator.generate_preview_html(sample_subsidy)

        assert "<!DOCTYPE html>" in html
        assert "<html" in html
        assert "<head>" in html
        assert "<body>" in html
        assert "<style>" in html
        assert "テスト補助金" in html

    def test_generate_with_missing_texts(self, generator):
        """説明文なしでの生成"""
        subsidy = SubsidyData(
            name="テスト補助金",
            url="https://example.com",
            region="東京都",
            source_org="テスト機関",
            amount_max=1_000_000,
            # intro_text, points_text, recommendation_text はNone
        )

        html = generator.generate(subsidy)

        # デフォルトのテキストが生成されること
        assert "subsidy-page" in html
        assert "テスト補助金" in html

    def test_format_date(self, generator):
        """日付フォーマット"""
        d = date(2024, 12, 31)
        formatted = generator._format_date(d)

        assert formatted == "2024年12月31日"

    def test_get_styles(self, generator):
        """CSSスタイル取得"""
        styles = generator.get_styles()

        assert ".subsidy-page" in styles
        assert ".status-badge" in styles
        assert ".amount-card" in styles
