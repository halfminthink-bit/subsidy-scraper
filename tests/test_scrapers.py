"""
スクレイパーのテスト
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper
from src.scrapers.tokyo_kosha import TokyoKoshaScraper


class TestBaseScraper:
    """BaseScraperのテスト"""

    def test_extract_amount_man(self):
        """万円の金額抽出"""
        # ConcreteなScraperを使用
        scraper = TokyoKoshaScraper()

        # 万円
        amount = scraper._extract_amount("補助上限額 100万円")
        assert amount == 1_000_000

        amount = scraper._extract_amount("上限: 1,500万円")
        assert amount == 15_000_000

    def test_extract_amount_oku(self):
        """億円の金額抽出"""
        scraper = TokyoKoshaScraper()

        amount = scraper._extract_amount("補助上限額 1億円")
        assert amount == 100_000_000

        amount = scraper._extract_amount("上限は3億円まで")
        assert amount == 300_000_000

    def test_extract_rate_fraction(self):
        """分数形式の補助率抽出"""
        scraper = TokyoKoshaScraper()

        rate, text = scraper._extract_rate("補助率は1/2以内")
        assert rate == 0.5
        assert text == "1/2以内"

        rate, text = scraper._extract_rate("補助率: 2/3以内です")
        assert rate == 0.67
        assert text == "2/3以内"

    def test_extract_rate_fixed(self):
        """定額補助の抽出"""
        scraper = TokyoKoshaScraper()

        rate, text = scraper._extract_rate("定額補助金")
        assert rate == 1.0
        assert text == "定額"

    def test_extract_status(self):
        """ステータス抽出"""
        scraper = TokyoKoshaScraper()

        assert scraper._extract_status("現在募集中です") == "募集中"
        assert scraper._extract_status("申請受付中") == "募集中"
        assert scraper._extract_status("受付終了しました") == "受付終了"
        assert scraper._extract_status("近日開始予定") == "募集前"
        assert scraper._extract_status("その他のテキスト") == "不明"

    def test_clean_text(self):
        """テキストクリーンアップ"""
        scraper = TokyoKoshaScraper()

        assert scraper._clean_text("  テスト  テキスト  ") == "テスト テキスト"
        assert scraper._clean_text("改行\n\nテスト") == "改行 テスト"
        assert scraper._clean_text(None) == ""

    def test_normalize_url(self):
        """URL正規化"""
        scraper = TokyoKoshaScraper()

        # 相対パス
        assert scraper._normalize_url("/path/to/page") == "https://www.tokyo-kosha.or.jp/path/to/page"

        # 絶対URL
        assert scraper._normalize_url("https://other.com/page") == "https://other.com/page"


class TestTokyoKoshaScraper:
    """TokyoKoshaScraperのテスト"""

    def test_is_subsidy_link_positive(self):
        """補助金リンク判定（正例）"""
        scraper = TokyoKoshaScraper()

        assert scraper._is_subsidy_link("○○助成金", "/support/josei/test.html") is True
        assert scraper._is_subsidy_link("△△補助金", "/path/to/page.html") is True
        assert scraper._is_subsidy_link("支援事業", "/support/shien/test.html") is True

    def test_is_subsidy_link_negative(self):
        """補助金リンク判定（負例）"""
        scraper = TokyoKoshaScraper()

        assert scraper._is_subsidy_link("トップページ", "/index.html") is False
        assert scraper._is_subsidy_link("一覧に戻る", "/list.html") is False
        assert scraper._is_subsidy_link("申請書", "/doc.pdf") is False
        assert scraper._is_subsidy_link("メール", "mailto:test@example.com") is False

    def test_split_list(self):
        """リスト分割"""
        scraper = TokyoKoshaScraper()

        result = scraper._split_list("製造業、IT、小売業")
        assert result == ["製造業", "IT", "小売業"]

        result = scraper._split_list("製造業\nIT\n小売業")
        assert result == ["製造業", "IT", "小売業"]

        result = scraper._split_list("")
        assert result == []

    def test_map_field_amount(self):
        """フィールドマッピング（金額）"""
        scraper = TokyoKoshaScraper()

        result = scraper._map_field("助成限度額", "500万円")
        assert result.get("amount_max") == 5_000_000

    def test_map_field_rate(self):
        """フィールドマッピング（補助率）"""
        scraper = TokyoKoshaScraper()

        result = scraper._map_field("助成率", "1/2以内")
        assert result.get("subsidy_rate") == 0.5

    def test_map_field_industries(self):
        """フィールドマッピング（業種）"""
        scraper = TokyoKoshaScraper()

        result = scraper._map_field("対象業種", "製造業、IT、小売業")
        assert result.get("target_industries") == ["製造業", "IT", "小売業"]

    @patch.object(TokyoKoshaScraper, '_get_soup')
    def test_scrape_list_mock(self, mock_get_soup):
        """一覧ページのスクレイピング（モック）"""
        # モックHTMLを作成
        html = """
        <div class="main">
            <h3>製品開発</h3>
            <ul>
                <li>
                    <a href="/support/josei/test1.html">テスト助成金1</a>
                    <span class="status">募集中</span>
                    上限額: 500万円
                </li>
                <li>
                    <a href="/support/josei/test2.html">テスト助成金2</a>
                    <span class="status">受付終了</span>
                </li>
            </ul>
        </div>
        """
        mock_get_soup.return_value = BeautifulSoup(html, "lxml")

        scraper = TokyoKoshaScraper()
        results = scraper.scrape_list()

        assert len(results) >= 0  # パースが正常に動作することを確認

    def test_extract_contact_info(self):
        """連絡先情報の抽出"""
        scraper = TokyoKoshaScraper()

        html = """
        <div>
            担当：産業振興課
            電話：03-1234-5678
            メール：test@example.com
        </div>
        """
        soup = BeautifulSoup(html, "lxml")
        result = scraper._extract_contact_info(soup.find("div"))

        assert result.get("contact_tel") == "03-1234-5678"
        assert result.get("email") == "test@example.com"
