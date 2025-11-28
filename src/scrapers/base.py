"""
スクレイパー基底クラス

すべてのスクレイパーが継承する抽象基底クラス
"""

import time
import re
from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from ..models.subsidy import SubsidyData
from ..utils.config_loader import config
from ..utils.logger import get_logger


class BaseScraper(ABC):
    """すべてのスクレイパーの抽象基底クラス"""

    def __init__(self, scraper_name: str) -> None:
        """
        初期化

        Args:
            scraper_name: スクレイパー名（設定ファイルのキー）
        """
        self.scraper_name = scraper_name
        self.logger = get_logger(self.__class__.__name__)

        # 設定を読み込み
        self.scraper_config = config.get_scraper_config(scraper_name)
        settings = config.load_settings()
        scraping_config = settings.get("scraping", {})

        # 共通設定
        self.user_agent = scraping_config.get("user_agent", "Mozilla/5.0")
        self.delay_seconds = scraping_config.get("delay_seconds", 1.5)
        self.timeout_seconds = scraping_config.get("timeout_seconds", 30)
        self.retry_count = scraping_config.get("retry_count", 3)

        # スクレイパー固有設定
        self.base_url = self.scraper_config.get("base_url", "")
        self.list_url = self.scraper_config.get("list_url", "")
        self.region = self.scraper_config.get("region", "")
        self.source_org = self.scraper_config.get("name", "")

        # セッション
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
        })

        # 最終リクエスト時刻
        self._last_request_time: Optional[float] = None

    def _wait_rate_limit(self) -> None:
        """レート制限のための待機"""
        if self._last_request_time is not None:
            elapsed = time.time() - self._last_request_time
            if elapsed < self.delay_seconds:
                wait_time = self.delay_seconds - elapsed
                self.logger.debug(f"Rate limiting: waiting {wait_time:.2f}s")
                time.sleep(wait_time)

    def _make_request(self, url: str) -> Optional[requests.Response]:
        """
        HTTPリクエストを実行（リトライ付き）

        Args:
            url: リクエスト先URL

        Returns:
            Optional[requests.Response]: レスポンス（失敗時はNone）
        """
        self._wait_rate_limit()

        for attempt in range(self.retry_count):
            try:
                self.logger.debug(f"Request: {url} (attempt {attempt + 1})")
                response = self.session.get(url, timeout=self.timeout_seconds)
                self._last_request_time = time.time()

                response.raise_for_status()
                response.encoding = response.apparent_encoding or "utf-8"

                return response

            except requests.RequestException as e:
                self.logger.warning(f"Request failed (attempt {attempt + 1}): {e}")
                if attempt < self.retry_count - 1:
                    wait_time = 2 ** attempt  # Exponential backoff
                    time.sleep(wait_time)

        self.logger.error(f"All retries failed for: {url}")
        return None

    def _get_soup(self, url: str) -> Optional[BeautifulSoup]:
        """
        URLからBeautifulSoupオブジェクトを取得

        Args:
            url: パース対象URL

        Returns:
            Optional[BeautifulSoup]: パース済みHTML（失敗時はNone）
        """
        response = self._make_request(url)
        if response is None:
            return None

        return BeautifulSoup(response.text, "lxml")

    def _normalize_url(self, url: str) -> str:
        """
        相対URLを絶対URLに変換

        Args:
            url: 変換対象URL

        Returns:
            str: 絶対URL
        """
        if url.startswith("http"):
            return url
        if url.startswith("/"):
            return f"{self.base_url}{url}"
        return f"{self.base_url}/{url}"

    def _extract_amount(self, text: str) -> Optional[int]:
        """
        テキストから金額を抽出（円単位）

        Args:
            text: 金額を含むテキスト

        Returns:
            Optional[int]: 金額（円単位）
        """
        patterns = self.scraper_config.get("amount_patterns", [])

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                amount_str = match.group("amount") if "amount" in match.groupdict() else match.group(1)
                amount_str = amount_str.replace(",", "")

                try:
                    amount = float(amount_str)

                    # 単位を判定
                    if "億" in pattern or "億" in text[match.start():match.end() + 5]:
                        return int(amount * 100_000_000)
                    elif "千万" in pattern or "千万" in text[match.start():match.end() + 5]:
                        return int(amount * 10_000_000)
                    elif "万" in pattern or "万" in text[match.start():match.end() + 5]:
                        return int(amount * 10_000)
                    else:
                        return int(amount)
                except ValueError:
                    continue

        return None

    def _extract_rate(self, text: str) -> tuple[Optional[float], Optional[str]]:
        """
        テキストから補助率を抽出

        Args:
            text: 補助率を含むテキスト

        Returns:
            tuple[Optional[float], Optional[str]]: (補助率, テキスト表現)
        """
        patterns = self.scraper_config.get("rate_patterns", [])

        # 定額補助のチェック
        if "定額" in text:
            return 1.0, "定額"

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                groups = match.groupdict() if hasattr(match, "groupdict") else {}

                if "rate" in groups and "denom" in groups:
                    # 分数形式 (1/2, 2/3など)
                    try:
                        numerator = int(match.group("rate"))
                        denominator = int(match.group("denom"))
                        rate = round(numerator / denominator, 2)
                        rate_text = f"{numerator}/{denominator}以内"
                        return rate, rate_text
                    except (ValueError, ZeroDivisionError):
                        continue

                elif "rate" in groups:
                    # パーセント形式
                    try:
                        rate = float(match.group("rate")) / 100
                        rate_text = f"{match.group('rate')}%"
                        return rate, rate_text
                    except ValueError:
                        continue

        return None, None

    def _extract_status(self, text: str) -> str:
        """
        テキストから募集状況を抽出

        Args:
            text: ステータスを含むテキスト

        Returns:
            str: ステータス
        """
        text_lower = text.lower()

        if any(kw in text_lower for kw in ["募集中", "受付中", "申請受付中", "応募受付中"]):
            return "募集中"
        elif any(kw in text_lower for kw in ["終了", "受付終了", "締切", "締め切り", "終了しました"]):
            return "受付終了"
        elif any(kw in text_lower for kw in ["予定", "準備中", "近日", "coming soon"]):
            return "募集前"

        return "不明"

    def _clean_text(self, text: str) -> str:
        """
        テキストをクリーンアップ

        Args:
            text: クリーンアップ対象テキスト

        Returns:
            str: クリーンアップ後のテキスト
        """
        if not text:
            return ""

        # 空白の正規化
        text = re.sub(r"\s+", " ", text)
        # 前後の空白を削除
        text = text.strip()

        return text

    @abstractmethod
    def scrape_list(self) -> list[dict]:
        """
        一覧ページから補助金リストを取得

        Returns:
            list[dict]: 補助金の生データリスト
        """
        pass

    @abstractmethod
    def scrape_detail(self, url: str) -> dict:
        """
        詳細ページから情報を取得

        Args:
            url: 詳細ページURL

        Returns:
            dict: 詳細情報
        """
        pass

    def scrape_all(self, include_details: bool = True) -> list[SubsidyData]:
        """
        全補助金をスクレイピング

        Args:
            include_details: 詳細ページも取得するか

        Returns:
            list[SubsidyData]: 補助金データのリスト
        """
        self.logger.info(f"Starting scrape: {self.scraper_name}")

        # 一覧を取得
        raw_list = self.scrape_list()
        self.logger.info(f"Found {len(raw_list)} subsidies in list")

        subsidies: list[SubsidyData] = []

        for raw_data in raw_list:
            try:
                # 詳細ページを取得
                if include_details and raw_data.get("url"):
                    detail_data = self.scrape_detail(raw_data["url"])
                    raw_data.update(detail_data)

                # SubsidyDataに変換
                subsidy = self._create_subsidy_data(raw_data)
                subsidies.append(subsidy)

                self.logger.debug(f"Scraped: {subsidy.name}")

            except Exception as e:
                self.logger.error(f"Failed to process: {raw_data.get('name', 'unknown')} - {e}")
                continue

        self.logger.info(f"Completed scrape: {len(subsidies)} subsidies")
        return subsidies

    def _create_subsidy_data(self, raw_data: dict) -> SubsidyData:
        """
        生データからSubsidyDataを作成

        Args:
            raw_data: 生データ

        Returns:
            SubsidyData: 補助金データ
        """
        return SubsidyData(
            name=raw_data.get("name", ""),
            url=raw_data.get("url", ""),
            region=self.region,
            source_org=self.source_org,
            amount_max=raw_data.get("amount_max"),
            amount_min=raw_data.get("amount_min"),
            subsidy_rate=raw_data.get("subsidy_rate"),
            subsidy_rate_text=raw_data.get("subsidy_rate_text"),
            category=raw_data.get("category"),
            status=raw_data.get("status", "不明"),
            target_industries=raw_data.get("target_industries", []),
            target_entity_types=raw_data.get("target_entity_types", []),
            target_purposes=raw_data.get("target_purposes", []),
            deadline=raw_data.get("deadline"),
            application_period=raw_data.get("application_period"),
            requirements=raw_data.get("requirements", []),
            contact_dept=raw_data.get("contact_dept"),
            contact_tel=raw_data.get("contact_tel"),
            email=raw_data.get("email"),
            scraped_at=datetime.now(),
        )
