"""
東京都中小企業振興公社スクレイパー

https://www.tokyo-kosha.or.jp/support/josei/index.html からデータを取得
"""

import re
from typing import Optional
from datetime import datetime

from bs4 import BeautifulSoup, Tag

from .base import BaseScraper
from ..utils.config_loader import config


class TokyoKoshaScraper(BaseScraper):
    """東京都中小企業振興公社からデータを取得するスクレイパー"""

    def __init__(self) -> None:
        """初期化"""
        super().__init__("tokyo_kosha")

        # カテゴリマッピング
        self.category_mapping = {
            "製品・技術開発": "製品開発",
            "創業": "創業",
            "経営基盤": "設備投資",
            "販路開拓": "販路拡大",
            "事業承継": "事業承継",
            "海外展開": "販路拡大",
            "人材育成": "人材育成",
            "知的財産": "知的財産",
            "IT・DX": "DX推進",
            "環境・エネルギー": "省エネ・環境",
        }

    def scrape_list(self) -> list[dict]:
        """
        一覧ページから補助金リストを取得

        Returns:
            list[dict]: 補助金の生データリスト
        """
        self.logger.info(f"Fetching list from: {self.list_url}")

        soup = self._get_soup(self.list_url)
        if soup is None:
            self.logger.error("Failed to fetch list page")
            return []

        subsidies: list[dict] = []
        current_category = None

        # メインコンテンツエリアを探す
        main_content = soup.find("div", class_="main") or soup.find("main") or soup.find("div", id="contents")

        if main_content is None:
            main_content = soup

        # カテゴリ見出し(h3)と補助金リストを順番に処理
        for element in main_content.find_all(["h2", "h3", "h4", "dl", "ul", "div", "a"]):
            # カテゴリ見出しを検出
            if element.name in ["h2", "h3", "h4"]:
                category_text = self._clean_text(element.get_text())
                for key, value in self.category_mapping.items():
                    if key in category_text:
                        current_category = value
                        self.logger.debug(f"Category: {current_category}")
                        break

            # リンクリストを検出
            elif element.name == "dl":
                # 定義リスト形式の場合
                for dt in element.find_all("dt"):
                    dd = dt.find_next_sibling("dd")
                    subsidy_data = self._parse_list_item(dt, dd, current_category)
                    if subsidy_data:
                        subsidies.append(subsidy_data)

            elif element.name == "ul":
                # 箇条書き形式の場合
                for li in element.find_all("li"):
                    subsidy_data = self._parse_list_item_li(li, current_category)
                    if subsidy_data:
                        subsidies.append(subsidy_data)

            elif element.name == "a" and element.get("href"):
                # 直接リンクの場合
                subsidy_data = self._parse_link_element(element, current_category)
                if subsidy_data:
                    subsidies.append(subsidy_data)

        # 重複を除去（URLベース）
        seen_urls = set()
        unique_subsidies = []
        for s in subsidies:
            if s.get("url") and s["url"] not in seen_urls:
                seen_urls.add(s["url"])
                unique_subsidies.append(s)

        self.logger.info(f"Found {len(unique_subsidies)} unique subsidies")
        return unique_subsidies

    def _parse_list_item(self, dt: Tag, dd: Optional[Tag], category: Optional[str]) -> Optional[dict]:
        """
        定義リスト形式のアイテムをパース

        Args:
            dt: dtタグ
            dd: ddタグ
            category: 現在のカテゴリ

        Returns:
            Optional[dict]: パース結果
        """
        link = dt.find("a")
        if not link:
            return None

        name = self._clean_text(link.get_text())
        url = self._normalize_url(link.get("href", ""))

        # 助成金・補助金らしい名前かチェック
        if not self._is_subsidy_link(name, url):
            return None

        result = {
            "name": name,
            "url": url,
            "category": category,
            "raw_text": "",
        }

        # ステータスを取得
        status_span = dt.find("span", class_=re.compile(r"status|label|badge"))
        if status_span:
            result["status"] = self._extract_status(status_span.get_text())
        else:
            result["status"] = self._extract_status(dt.get_text())

        # 説明文から追加情報を取得
        if dd:
            dd_text = self._clean_text(dd.get_text())
            result["raw_text"] = dd_text

            # 金額を抽出
            amount = self._extract_amount(dd_text)
            if amount:
                result["amount_max"] = amount

            # 補助率を抽出
            rate, rate_text = self._extract_rate(dd_text)
            if rate:
                result["subsidy_rate"] = rate
                result["subsidy_rate_text"] = rate_text

        return result

    def _parse_list_item_li(self, li: Tag, category: Optional[str]) -> Optional[dict]:
        """
        リストアイテム形式をパース

        Args:
            li: liタグ
            category: 現在のカテゴリ

        Returns:
            Optional[dict]: パース結果
        """
        link = li.find("a")
        if not link:
            return None

        name = self._clean_text(link.get_text())
        url = self._normalize_url(link.get("href", ""))

        if not self._is_subsidy_link(name, url):
            return None

        li_text = self._clean_text(li.get_text())

        result = {
            "name": name,
            "url": url,
            "category": category,
            "status": self._extract_status(li_text),
            "raw_text": li_text,
        }

        # 金額と補助率を抽出
        amount = self._extract_amount(li_text)
        if amount:
            result["amount_max"] = amount

        rate, rate_text = self._extract_rate(li_text)
        if rate:
            result["subsidy_rate"] = rate
            result["subsidy_rate_text"] = rate_text

        return result

    def _parse_link_element(self, link: Tag, category: Optional[str]) -> Optional[dict]:
        """
        リンク要素をパース

        Args:
            link: aタグ
            category: 現在のカテゴリ

        Returns:
            Optional[dict]: パース結果
        """
        name = self._clean_text(link.get_text())
        url = self._normalize_url(link.get("href", ""))

        if not self._is_subsidy_link(name, url):
            return None

        # 親要素からテキストを取得
        parent = link.parent
        parent_text = self._clean_text(parent.get_text()) if parent else ""

        result = {
            "name": name,
            "url": url,
            "category": category,
            "status": self._extract_status(parent_text),
            "raw_text": parent_text,
        }

        # 金額と補助率を抽出
        amount = self._extract_amount(parent_text)
        if amount:
            result["amount_max"] = amount

        rate, rate_text = self._extract_rate(parent_text)
        if rate:
            result["subsidy_rate"] = rate
            result["subsidy_rate_text"] = rate_text

        return result

    def _is_subsidy_link(self, name: str, url: str) -> bool:
        """
        補助金・助成金のリンクかどうか判定

        Args:
            name: リンクテキスト
            url: URL

        Returns:
            bool: 補助金リンクの場合True
        """
        # 除外パターン
        exclude_patterns = [
            r"トップ",
            r"ホーム",
            r"戻る",
            r"一覧",
            r"詳細はこちら",
            r"\.pdf$",
            r"\.xlsx?$",
            r"#",
            r"javascript:",
            r"mailto:",
        ]

        for pattern in exclude_patterns:
            if re.search(pattern, name, re.IGNORECASE) or re.search(pattern, url, re.IGNORECASE):
                return False

        # 助成金・補助金を示すキーワード
        subsidy_keywords = [
            "助成",
            "補助",
            "支援",
            "給付",
            "融資",
            "奨励",
        ]

        # 名前またはURLに補助金キーワードが含まれているか
        for keyword in subsidy_keywords:
            if keyword in name:
                return True

        # URLパターンでも判定
        if re.search(r"/josei/", url) or re.search(r"/shien/", url):
            return True

        return False

    def scrape_detail(self, url: str) -> dict:
        """
        詳細ページから情報を取得

        Args:
            url: 詳細ページURL

        Returns:
            dict: 詳細情報
        """
        self.logger.debug(f"Fetching detail: {url}")

        soup = self._get_soup(url)
        if soup is None:
            self.logger.warning(f"Failed to fetch detail page: {url}")
            return {}

        result: dict = {}

        # メインコンテンツを取得
        main_content = soup.find("div", class_="main") or soup.find("main") or soup.find("article")
        if main_content is None:
            main_content = soup

        # テーブル形式の情報を取得
        for table in main_content.find_all("table"):
            result.update(self._parse_detail_table(table))

        # 定義リスト形式の情報を取得
        for dl in main_content.find_all("dl"):
            result.update(self._parse_detail_dl(dl))

        # セクション見出しと本文から情報を取得
        for heading in main_content.find_all(["h2", "h3", "h4"]):
            heading_text = self._clean_text(heading.get_text())
            next_element = heading.find_next_sibling()

            if next_element:
                content_text = self._clean_text(next_element.get_text())
                result.update(self._parse_section_content(heading_text, content_text))

        # 担当部署情報を探す
        contact_info = self._extract_contact_info(main_content)
        result.update(contact_info)

        return result

    def _parse_detail_table(self, table: Tag) -> dict:
        """
        テーブルから詳細情報を抽出

        Args:
            table: tableタグ

        Returns:
            dict: 抽出された情報
        """
        result: dict = {}

        for row in table.find_all("tr"):
            th = row.find("th")
            td = row.find("td")

            if th and td:
                label = self._clean_text(th.get_text())
                value = self._clean_text(td.get_text())

                result.update(self._map_field(label, value))

        return result

    def _parse_detail_dl(self, dl: Tag) -> dict:
        """
        定義リストから詳細情報を抽出

        Args:
            dl: dlタグ

        Returns:
            dict: 抽出された情報
        """
        result: dict = {}

        for dt in dl.find_all("dt"):
            dd = dt.find_next_sibling("dd")
            if dd:
                label = self._clean_text(dt.get_text())
                value = self._clean_text(dd.get_text())

                result.update(self._map_field(label, value))

        return result

    def _parse_section_content(self, heading: str, content: str) -> dict:
        """
        セクション見出しと本文から情報を抽出

        Args:
            heading: 見出しテキスト
            content: 本文テキスト

        Returns:
            dict: 抽出された情報
        """
        result: dict = {}

        heading_lower = heading.lower()

        if any(kw in heading_lower for kw in ["対象", "要件", "条件"]):
            # 対象者・要件
            if "業種" in heading_lower:
                result["target_industries"] = self._split_list(content)
            elif "事業者" in heading_lower or "対象者" in heading_lower:
                result["target_entity_types"] = self._split_list(content)
            else:
                requirements = self._split_list(content)
                if requirements:
                    result["requirements"] = requirements

        elif any(kw in heading_lower for kw in ["助成", "補助", "金額", "上限"]):
            # 金額情報
            amount = self._extract_amount(content)
            if amount:
                result["amount_max"] = amount

            rate, rate_text = self._extract_rate(content)
            if rate:
                result["subsidy_rate"] = rate
                result["subsidy_rate_text"] = rate_text

        elif any(kw in heading_lower for kw in ["申請", "受付", "期間", "締切"]):
            result["application_period"] = content[:200]  # 長すぎる場合は切り詰め

        return result

    def _map_field(self, label: str, value: str) -> dict:
        """
        ラベルに基づいてフィールドにマッピング

        Args:
            label: フィールドラベル
            value: フィールド値

        Returns:
            dict: マッピング結果
        """
        result: dict = {}
        label_lower = label.lower()

        if any(kw in label_lower for kw in ["助成限度額", "補助上限", "上限額", "助成額"]):
            amount = self._extract_amount(value)
            if amount:
                result["amount_max"] = amount

        elif any(kw in label_lower for kw in ["助成率", "補助率"]):
            rate, rate_text = self._extract_rate(value)
            if rate:
                result["subsidy_rate"] = rate
                result["subsidy_rate_text"] = rate_text
            else:
                result["subsidy_rate_text"] = value

        elif any(kw in label_lower for kw in ["対象業種", "業種"]):
            result["target_industries"] = self._split_list(value)

        elif any(kw in label_lower for kw in ["対象者", "対象事業者", "申請者"]):
            result["target_entity_types"] = self._split_list(value)

        elif any(kw in label_lower for kw in ["対象経費", "対象事業", "目的"]):
            result["target_purposes"] = self._split_list(value)

        elif any(kw in label_lower for kw in ["申請期間", "受付期間", "募集期間"]):
            result["application_period"] = value

        elif any(kw in label_lower for kw in ["締切", "期限"]):
            result["application_period"] = value

        elif any(kw in label_lower for kw in ["担当", "問い合わせ", "連絡先"]):
            result["contact_dept"] = value

        elif any(kw in label_lower for kw in ["電話", "tel"]):
            result["contact_tel"] = value

        elif any(kw in label_lower for kw in ["メール", "mail"]):
            result["email"] = value

        return result

    def _extract_contact_info(self, content: Tag) -> dict:
        """
        連絡先情報を抽出

        Args:
            content: コンテンツ要素

        Returns:
            dict: 連絡先情報
        """
        result: dict = {}
        text = content.get_text()

        # 電話番号
        tel_pattern = r"(?:電話|TEL|Tel|tel)[：:\s]*(\d{2,4}[-－]\d{2,4}[-－]\d{4})"
        tel_match = re.search(tel_pattern, text)
        if tel_match:
            result["contact_tel"] = tel_match.group(1)

        # メールアドレス
        email_pattern = r"[\w\.-]+@[\w\.-]+\.\w+"
        email_match = re.search(email_pattern, text)
        if email_match:
            result["email"] = email_match.group(0)

        # 担当部署
        dept_pattern = r"(?:担当|問[い合]?わせ)[：:\s]*([^\n\r]{2,30}(?:課|部|室|センター|グループ))"
        dept_match = re.search(dept_pattern, text)
        if dept_match:
            result["contact_dept"] = dept_match.group(1)

        return result

    def _split_list(self, text: str) -> list[str]:
        """
        テキストをリストに分割

        Args:
            text: 分割対象テキスト

        Returns:
            list[str]: 分割されたリスト
        """
        if not text:
            return []

        # 改行、読点、カンマで分割
        items = re.split(r"[、,\n\r・]", text)

        # 空白を除去し、空でないもののみ返す
        return [item.strip() for item in items if item.strip()]
