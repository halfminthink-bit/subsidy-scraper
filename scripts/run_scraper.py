#!/usr/bin/env python3
"""
スクレイピング単独実行スクリプト

Usage:
    python scripts/run_scraper.py --scraper tokyo_kosha
    python scripts/run_scraper.py --scraper tokyo_kosha --save-raw --limit 10
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# プロジェクトルートをパスに追加
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.scrapers import TokyoKoshaScraper
from src.utils.database import DatabaseManager
from src.utils.config_loader import config
from src.utils.logger import setup_logger


def get_scraper(scraper_name: str):
    """スクレイパーを取得"""
    scrapers = {
        "tokyo_kosha": TokyoKoshaScraper,
    }

    if scraper_name not in scrapers:
        raise ValueError(f"Unknown scraper: {scraper_name}. Available: {list(scrapers.keys())}")

    return scrapers[scraper_name]()


def main():
    parser = argparse.ArgumentParser(description="補助金データのスクレイピング")
    parser.add_argument(
        "--scraper",
        type=str,
        default="tokyo_kosha",
        help="使用するスクレイパー名 (default: tokyo_kosha)",
    )
    parser.add_argument(
        "--save-raw",
        action="store_true",
        help="生JSONファイルを保存",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="取得件数の上限",
    )
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="詳細ページを取得しない",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="DBに保存しない",
    )

    args = parser.parse_args()

    # ロガーをセットアップ
    logger = setup_logger("scraper")
    logger.info(f"Starting scraper: {args.scraper}")

    try:
        # スクレイパーを取得
        scraper = get_scraper(args.scraper)

        # スクレイピング実行
        subsidies = scraper.scrape_all(include_details=not args.no_details)

        # 件数制限
        if args.limit:
            subsidies = subsidies[:args.limit]

        logger.info(f"Scraped {len(subsidies)} subsidies")

        # 生データを保存
        if args.save_raw:
            raw_dir = config.get_data_dir() / "raw"
            raw_dir.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            raw_file = raw_dir / f"{args.scraper}_{timestamp}.json"

            raw_data = [s.to_dict() for s in subsidies]
            with open(raw_file, "w", encoding="utf-8") as f:
                json.dump(raw_data, ensure_ascii=False, indent=2, fp=f)

            logger.info(f"Saved raw data to: {raw_file}")

        # DBに保存
        if not args.dry_run:
            db = DatabaseManager()
            for subsidy in subsidies:
                db.save_subsidy(subsidy)

            stats = db.get_count()
            logger.info(f"Database stats: {stats}")

        # 結果サマリー
        print(f"\n=== スクレイピング結果 ===")
        print(f"取得件数: {len(subsidies)}")
        print(f"スクレイパー: {args.scraper}")

        if subsidies:
            print(f"\n=== 取得した補助金 ===")
            for i, s in enumerate(subsidies[:10], 1):
                print(f"{i}. {s.name}")
                print(f"   URL: {s.url}")
                print(f"   ステータス: {s.status}")
                if s.amount_max:
                    print(f"   上限額: {s.get_amount_max_formatted()}円")
                print()

            if len(subsidies) > 10:
                print(f"... 他 {len(subsidies) - 10} 件")

    except Exception as e:
        logger.error(f"Scraper failed: {e}")
        raise


if __name__ == "__main__":
    main()
