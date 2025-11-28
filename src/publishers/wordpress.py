"""
WordPress投稿モジュール

WordPress REST APIを使用して記事を投稿する
"""

import os
import base64
from typing import Optional

import requests

from ..models.subsidy import SubsidyData
from ..generators.html_generator import HTMLGenerator
from ..utils.config_loader import config
from ..utils.logger import get_logger


class WordPressPublisher:
    """WordPress REST APIで投稿を行うクラス"""

    def __init__(self) -> None:
        """初期化"""
        self.logger = get_logger(self.__class__.__name__)

        # 設定を読み込み
        settings = config.load_settings()
        wp_config = settings.get("wordpress", {})

        self.base_url = os.getenv("WP_URL", wp_config.get("url", ""))
        self.username = os.getenv("WP_USERNAME", wp_config.get("username", ""))
        self.app_password = os.getenv("WP_APP_PASSWORD", wp_config.get("app_password", ""))
        self.default_status = wp_config.get("default_status", "publish")

        # APIエンドポイント
        self.api_base = f"{self.base_url}/wp-json/wp/v2"

        # HTMLジェネレーター
        self.html_generator = HTMLGenerator()

        # 認証ヘッダー
        self._auth_header = self._create_auth_header()

        # 設定チェック
        if not self.base_url:
            self.logger.warning("WP_URL not configured. WordPress publishing will be disabled.")

    def _create_auth_header(self) -> dict:
        """
        Basic認証ヘッダーを作成

        Returns:
            dict: 認証ヘッダー
        """
        if not self.username or not self.app_password:
            return {}

        credentials = f"{self.username}:{self.app_password}"
        encoded = base64.b64encode(credentials.encode()).decode()

        return {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/json",
        }

    def is_configured(self) -> bool:
        """WordPress接続が設定されているかチェック"""
        return bool(self.base_url and self.username and self.app_password)

    def test_connection(self) -> bool:
        """
        WordPress接続をテスト

        Returns:
            bool: 接続成功の場合True
        """
        if not self.is_configured():
            self.logger.error("WordPress not configured")
            return False

        try:
            response = requests.get(
                f"{self.api_base}/users/me",
                headers=self._auth_header,
                timeout=10,
            )

            if response.status_code == 200:
                user_data = response.json()
                self.logger.info(f"Connected as: {user_data.get('name', 'unknown')}")
                return True
            else:
                self.logger.error(f"Connection failed: {response.status_code}")
                return False

        except requests.RequestException as e:
            self.logger.error(f"Connection error: {e}")
            return False

    def check_exists(self, subsidy_id: str) -> Optional[int]:
        """
        補助金IDで既存の投稿をチェック

        Args:
            subsidy_id: 補助金ID

        Returns:
            Optional[int]: 投稿ID（存在しない場合はNone）
        """
        if not self.is_configured():
            return None

        try:
            # カスタムフィールドでの検索（ACFまたはメタデータ）
            # 標準のWP REST APIではメタデータ検索が制限されているため、
            # タイトル検索やカスタムエンドポイントが必要な場合がある

            # ここでは簡易的に、タイトルに含まれる一意な識別子で検索
            response = requests.get(
                f"{self.api_base}/posts",
                params={
                    "search": subsidy_id[:8],  # IDの先頭8文字で検索
                    "per_page": 5,
                },
                headers=self._auth_header,
                timeout=10,
            )

            if response.status_code == 200:
                posts = response.json()
                for post in posts:
                    # メタデータを確認
                    meta = post.get("meta", {})
                    if meta.get("subsidy_id") == subsidy_id:
                        return post.get("id")
            return None

        except requests.RequestException as e:
            self.logger.warning(f"Failed to check existing post: {e}")
            return None

    def publish(
        self,
        subsidy: SubsidyData,
        html_content: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Optional[int]:
        """
        補助金を投稿

        Args:
            subsidy: 補助金データ
            html_content: HTMLコンテンツ（省略時は自動生成）
            status: 投稿ステータス（publish/draft/pending）

        Returns:
            Optional[int]: 投稿ID（失敗時はNone）
        """
        if not self.is_configured():
            self.logger.error("WordPress not configured")
            return None

        self.logger.info(f"Publishing: {subsidy.name}")

        # HTMLを生成
        if html_content is None:
            html_content = self.html_generator.generate(subsidy)

        # タイトルを生成
        title = self.html_generator.generate_post_title(subsidy)

        # カテゴリとタグを取得
        categories = self._get_category_ids(subsidy)
        tags = self._get_tag_ids(subsidy)

        # 投稿データを作成
        post_data = {
            "title": title,
            "content": html_content,
            "status": status or self.default_status,
            "categories": categories,
            "tags": tags,
            "meta": {
                "subsidy_id": subsidy.id,
            },
        }

        # 既存チェック
        existing_post_id = self.check_exists(subsidy.id)
        if existing_post_id:
            self.logger.info(f"Updating existing post: {existing_post_id}")
            return self.update(existing_post_id, subsidy, html_content)

        # 新規投稿
        try:
            response = requests.post(
                f"{self.api_base}/posts",
                json=post_data,
                headers=self._auth_header,
                timeout=30,
            )

            if response.status_code == 201:
                post = response.json()
                post_id = post.get("id")
                post_link = post.get("link", "")
                self.logger.info(f"Published: {post_id} - {post_link}")
                return post_id
            else:
                self.logger.error(f"Publish failed: {response.status_code} - {response.text}")
                return None

        except requests.RequestException as e:
            self.logger.error(f"Publish error: {e}")
            return None

    def update(
        self,
        post_id: int,
        subsidy: SubsidyData,
        html_content: Optional[str] = None,
    ) -> Optional[int]:
        """
        既存の投稿を更新

        Args:
            post_id: 投稿ID
            subsidy: 補助金データ
            html_content: HTMLコンテンツ

        Returns:
            Optional[int]: 投稿ID（失敗時はNone）
        """
        if not self.is_configured():
            return None

        self.logger.info(f"Updating post: {post_id}")

        # HTMLを生成
        if html_content is None:
            html_content = self.html_generator.generate(subsidy)

        # タイトルを生成
        title = self.html_generator.generate_post_title(subsidy)

        # 更新データ
        post_data = {
            "title": title,
            "content": html_content,
            "meta": {
                "subsidy_id": subsidy.id,
            },
        }

        try:
            response = requests.put(
                f"{self.api_base}/posts/{post_id}",
                json=post_data,
                headers=self._auth_header,
                timeout=30,
            )

            if response.status_code == 200:
                self.logger.info(f"Updated: {post_id}")
                return post_id
            else:
                self.logger.error(f"Update failed: {response.status_code} - {response.text}")
                return None

        except requests.RequestException as e:
            self.logger.error(f"Update error: {e}")
            return None

    def _get_category_ids(self, subsidy: SubsidyData) -> list[int]:
        """
        補助金データからカテゴリIDのリストを取得

        Args:
            subsidy: 補助金データ

        Returns:
            list[int]: カテゴリIDのリスト
        """
        category_ids = []

        # 地域カテゴリ
        region_id = config.get_region_id(subsidy.region)
        if region_id:
            category_ids.append(region_id)

        # カテゴリ
        if subsidy.category:
            category_id = config.get_category_id(subsidy.category)
            if category_id:
                category_ids.append(category_id)

        return category_ids

    def _get_tag_ids(self, subsidy: SubsidyData) -> list[int]:
        """
        補助金データからタグIDのリストを取得

        Args:
            subsidy: 補助金データ

        Returns:
            list[int]: タグIDのリスト

        Note:
            実際の実装では、タグの作成/取得が必要
        """
        # 現時点ではタグは空で返す
        # 実運用では、業種名や目的をタグとして追加する実装が必要
        return []

    def publish_batch(
        self,
        subsidies: list[SubsidyData],
        limit: Optional[int] = None,
        preview_mode: bool = False,
    ) -> dict:
        """
        複数の補助金を一括投稿

        Args:
            subsidies: 補助金データのリスト
            limit: 投稿件数上限
            preview_mode: プレビューモード（下書き保存）

        Returns:
            dict: 投稿結果の統計
        """
        results = {
            "success": 0,
            "failed": 0,
            "skipped": 0,
            "post_ids": [],
        }

        status = "draft" if preview_mode else self.default_status

        # 件数制限
        target_subsidies = subsidies[:limit] if limit else subsidies

        for i, subsidy in enumerate(target_subsidies):
            self.logger.info(f"Processing {i + 1}/{len(target_subsidies)}: {subsidy.name}")

            try:
                post_id = self.publish(subsidy, status=status)

                if post_id:
                    results["success"] += 1
                    results["post_ids"].append(post_id)
                else:
                    results["failed"] += 1

            except Exception as e:
                self.logger.error(f"Error publishing {subsidy.name}: {e}")
                results["failed"] += 1

        self.logger.info(
            f"Batch complete: {results['success']} success, "
            f"{results['failed']} failed, {results['skipped']} skipped"
        )

        return results

    def delete_post(self, post_id: int, force: bool = False) -> bool:
        """
        投稿を削除

        Args:
            post_id: 投稿ID
            force: 完全削除（ゴミ箱をスキップ）

        Returns:
            bool: 削除成功の場合True
        """
        if not self.is_configured():
            return False

        try:
            response = requests.delete(
                f"{self.api_base}/posts/{post_id}",
                params={"force": force},
                headers=self._auth_header,
                timeout=10,
            )

            if response.status_code == 200:
                self.logger.info(f"Deleted post: {post_id}")
                return True
            else:
                self.logger.error(f"Delete failed: {response.status_code}")
                return False

        except requests.RequestException as e:
            self.logger.error(f"Delete error: {e}")
            return False

    def get_post_url(self, post_id: int) -> Optional[str]:
        """
        投稿のURLを取得

        Args:
            post_id: 投稿ID

        Returns:
            Optional[str]: 投稿URL
        """
        if not self.is_configured():
            return None

        try:
            response = requests.get(
                f"{self.api_base}/posts/{post_id}",
                headers=self._auth_header,
                timeout=10,
            )

            if response.status_code == 200:
                post = response.json()
                return post.get("link")
            return None

        except requests.RequestException:
            return None
