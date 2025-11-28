#!/usr/bin/env python3
"""
WordPress投稿単独実行スクリプト

Usage:
    python scripts/run_publisher.py
    python scripts/run_publisher.py --limit 5
    python scripts/run_publisher.py --preview
"""

import argparse
import sys
from pathlib import Path

# プロジェクトルートをパスに追加
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.publishers.wordpress import WordPressPublisher
from src.generators.html_generator import HTMLGenerator
from src.utils.database import DatabaseManager
from src.utils.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(description="WordPress投稿")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="投稿件数の上限",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="プレビューモード（下書き保存）",
    )
    parser.add_argument(
        "--subsidy-id",
        type=str,
        default=None,
        help="特定の補助金IDのみ投稿",
    )
    parser.add_argument(
        "--test-connection",
        action="store_true",
        help="WordPress接続テストのみ実行",
    )
    parser.add_argument(
        "--generate-preview",
        action="store_true",
        help="HTMLプレビューファイルを生成（投稿なし）",
    )
    parser.add_argument(
        "--region",
        type=str,
        default=None,
        help="特定の地域のみ投稿",
    )

    args = parser.parse_args()

    # ロガーをセットアップ
    logger = setup_logger("publisher")

    try:
        publisher = WordPressPublisher()

        # 接続テスト
        if args.test_connection:
            logger.info("Testing WordPress connection...")
            if publisher.test_connection():
                print("WordPress接続: 成功")
            else:
                print("WordPress接続: 失敗")
            return

        db = DatabaseManager()

        # 対象データを取得
        if args.subsidy_id:
            subsidy = db.get_subsidy(args.subsidy_id)
            if subsidy:
                subsidies = [subsidy]
            else:
                logger.error(f"Subsidy not found: {args.subsidy_id}")
                return
        elif args.region:
            subsidies = db.get_all_by_region(args.region)
            # 未投稿のみフィルタ
            subsidies = [s for s in subsidies if s.wp_post_id is None]
        else:
            subsidies = db.get_unpublished()

        # 件数制限
        if args.limit:
            subsidies = subsidies[:args.limit]

        logger.info(f"Publishing {len(subsidies)} subsidies")

        # HTMLプレビュー生成モード
        if args.generate_preview:
            html_generator = HTMLGenerator()
            preview_dir = Path(__file__).parent.parent / "data" / "preview"
            preview_dir.mkdir(parents=True, exist_ok=True)

            for subsidy in subsidies:
                preview_html = html_generator.generate_preview_html(subsidy)
                preview_file = preview_dir / f"{subsidy.id}.html"

                with open(preview_file, "w", encoding="utf-8") as f:
                    f.write(preview_html)

                logger.info(f"Generated preview: {preview_file}")

            print(f"\n=== プレビュー生成完了 ===")
            print(f"出力先: {preview_dir}")
            print(f"生成数: {len(subsidies)}")
            return

        # WordPress接続チェック
        if not publisher.is_configured():
            logger.error("WordPress not configured. Set WP_URL, WP_USERNAME, WP_APP_PASSWORD.")
            return

        # 投稿実行
        results = publisher.publish_batch(
            subsidies,
            limit=args.limit,
            preview_mode=args.preview,
        )

        # 投稿成功したものをDBに記録
        for i, post_id in enumerate(results["post_ids"]):
            if i < len(subsidies):
                db.mark_as_published(subsidies[i].id, post_id)

        # 結果サマリー
        print(f"\n=== 投稿結果 ===")
        print(f"成功: {results['success']}")
        print(f"失敗: {results['failed']}")
        print(f"スキップ: {results['skipped']}")

        if results["post_ids"]:
            print(f"\n=== 投稿ID ===")
            for post_id in results["post_ids"]:
                url = publisher.get_post_url(post_id)
                print(f"- {post_id}: {url or 'URL取得失敗'}")

    except Exception as e:
        logger.error(f"Publisher failed: {e}")
        raise


if __name__ == "__main__":
    main()
