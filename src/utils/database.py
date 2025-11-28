"""
データベース操作

SQLiteデータベースの管理とCRUD操作
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

from ..models.subsidy import SubsidyData
from .config_loader import config
from .logger import get_logger


class DatabaseManager:
    """SQLiteデータベースを管理するクラス"""

    def __init__(self, db_path: Optional[str] = None) -> None:
        """
        初期化

        Args:
            db_path: データベースファイルのパス（省略時は設定から取得）
        """
        self.logger = get_logger(self.__class__.__name__)

        if db_path:
            self.db_path = Path(db_path)
        else:
            settings = config.load_settings()
            db_config = settings.get("database", {})
            relative_path = db_config.get("path", "data/subsidies.db")
            self.db_path = config.get_project_root() / relative_path

        # ディレクトリを作成
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # テーブルを初期化
        self._init_tables()

    @contextmanager
    def _get_connection(self):
        """データベース接続のコンテキストマネージャ"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_tables(self) -> None:
        """テーブルを初期化"""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # subsidiesテーブル
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS subsidies (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    url TEXT NOT NULL,
                    region TEXT NOT NULL,
                    source_org TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    scraped_at DATETIME NOT NULL,
                    last_updated DATETIME NOT NULL,
                    wp_post_id INTEGER,
                    published_at DATETIME,
                    status TEXT DEFAULT 'draft',
                    needs_review INTEGER DEFAULT 0
                )
                """
            )

            # インデックス
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_subsidies_region ON subsidies(region)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_subsidies_status ON subsidies(status)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_subsidies_wp_post_id ON subsidies(wp_post_id)"
            )

            # raw_dataテーブル（スクレイピング生データ）
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS raw_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    subsidy_id TEXT,
                    url TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    scraped_at DATETIME NOT NULL,
                    FOREIGN KEY (subsidy_id) REFERENCES subsidies(id)
                )
                """
            )

            self.logger.info(f"Database initialized: {self.db_path}")

    def save_subsidy(self, subsidy: SubsidyData) -> None:
        """
        補助金データを保存

        Args:
            subsidy: 保存するSubsidyData
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            data_json = subsidy.to_json()
            needs_review = 1 if subsidy.needs_manual_review() else 0

            cursor.execute(
                """
                INSERT OR REPLACE INTO subsidies
                (id, name, url, region, source_org, data_json, scraped_at, last_updated, wp_post_id, published_at, status, needs_review)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    subsidy.id,
                    subsidy.name,
                    subsidy.url,
                    subsidy.region,
                    subsidy.source_org,
                    data_json,
                    subsidy.scraped_at.isoformat() if subsidy.scraped_at else datetime.now().isoformat(),
                    subsidy.last_updated.isoformat() if subsidy.last_updated else datetime.now().isoformat(),
                    subsidy.wp_post_id,
                    subsidy.published_at.isoformat() if subsidy.published_at else None,
                    "published" if subsidy.wp_post_id else "draft",
                    needs_review,
                ),
            )

            self.logger.debug(f"Saved subsidy: {subsidy.id} - {subsidy.name}")

    def save_raw_data(self, url: str, raw_data: dict, subsidy_id: Optional[str] = None) -> int:
        """
        生データを保存

        Args:
            url: スクレイピング元URL
            raw_data: 生データ
            subsidy_id: 関連する補助金ID

        Returns:
            int: 挿入されたレコードのID
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                """
                INSERT INTO raw_data (subsidy_id, url, raw_json, scraped_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    subsidy_id,
                    url,
                    json.dumps(raw_data, ensure_ascii=False),
                    datetime.now().isoformat(),
                ),
            )

            return cursor.lastrowid

    def get_subsidy(self, subsidy_id: str) -> Optional[SubsidyData]:
        """
        IDで補助金データを取得

        Args:
            subsidy_id: 補助金ID

        Returns:
            Optional[SubsidyData]: 補助金データ（存在しない場合はNone）
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT data_json FROM subsidies WHERE id = ?",
                (subsidy_id,),
            )

            row = cursor.fetchone()
            if row:
                return SubsidyData.from_json(row["data_json"])
            return None

    def get_all_subsidies(self) -> list[SubsidyData]:
        """全ての補助金データを取得"""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT data_json FROM subsidies ORDER BY scraped_at DESC")

            return [SubsidyData.from_json(row["data_json"]) for row in cursor.fetchall()]

    def get_all_by_region(self, region: str) -> list[SubsidyData]:
        """
        地域で補助金データを取得

        Args:
            region: 地域名

        Returns:
            list[SubsidyData]: 補助金データのリスト
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT data_json FROM subsidies WHERE region = ? ORDER BY scraped_at DESC",
                (region,),
            )

            return [SubsidyData.from_json(row["data_json"]) for row in cursor.fetchall()]

    def get_unpublished(self) -> list[SubsidyData]:
        """
        未投稿の補助金データを取得

        Returns:
            list[SubsidyData]: 未投稿の補助金データのリスト
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT data_json FROM subsidies WHERE wp_post_id IS NULL ORDER BY scraped_at DESC"
            )

            return [SubsidyData.from_json(row["data_json"]) for row in cursor.fetchall()]

    def get_needs_review(self) -> list[SubsidyData]:
        """
        手動確認が必要な補助金データを取得

        Returns:
            list[SubsidyData]: 確認が必要な補助金データのリスト
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT data_json FROM subsidies WHERE needs_review = 1 ORDER BY scraped_at DESC"
            )

            return [SubsidyData.from_json(row["data_json"]) for row in cursor.fetchall()]

    def mark_as_published(self, subsidy_id: str, post_id: int) -> None:
        """
        投稿済みとしてマーク

        Args:
            subsidy_id: 補助金ID
            post_id: WordPressの投稿ID
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            now = datetime.now().isoformat()

            # subsidiesテーブルを更新
            cursor.execute(
                """
                UPDATE subsidies
                SET wp_post_id = ?, published_at = ?, status = 'published'
                WHERE id = ?
                """,
                (post_id, now, subsidy_id),
            )

            # data_jsonも更新
            cursor.execute(
                "SELECT data_json FROM subsidies WHERE id = ?",
                (subsidy_id,),
            )
            row = cursor.fetchone()
            if row:
                subsidy = SubsidyData.from_json(row["data_json"])
                subsidy.wp_post_id = post_id
                subsidy.published_at = datetime.now()

                cursor.execute(
                    "UPDATE subsidies SET data_json = ? WHERE id = ?",
                    (subsidy.to_json(), subsidy_id),
                )

            self.logger.info(f"Marked as published: {subsidy_id} -> post_id={post_id}")

    def exists(self, subsidy_id: str) -> bool:
        """
        補助金が存在するかチェック

        Args:
            subsidy_id: 補助金ID

        Returns:
            bool: 存在する場合True
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT 1 FROM subsidies WHERE id = ?",
                (subsidy_id,),
            )

            return cursor.fetchone() is not None

    def get_count(self) -> dict[str, int]:
        """
        統計情報を取得

        Returns:
            dict: 統計情報
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) FROM subsidies")
            total = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM subsidies WHERE wp_post_id IS NOT NULL")
            published = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM subsidies WHERE wp_post_id IS NULL")
            unpublished = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM subsidies WHERE needs_review = 1")
            needs_review = cursor.fetchone()[0]

            return {
                "total": total,
                "published": published,
                "unpublished": unpublished,
                "needs_review": needs_review,
            }

    def delete_subsidy(self, subsidy_id: str) -> bool:
        """
        補助金データを削除

        Args:
            subsidy_id: 補助金ID

        Returns:
            bool: 削除に成功した場合True
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("DELETE FROM subsidies WHERE id = ?", (subsidy_id,))
            cursor.execute("DELETE FROM raw_data WHERE subsidy_id = ?", (subsidy_id,))

            deleted = cursor.rowcount > 0
            if deleted:
                self.logger.info(f"Deleted subsidy: {subsidy_id}")
            return deleted
