#!/usr/bin/env python3
"""
全工程実行スクリプト

Usage:
    python scripts/run_all.py
    python scripts/run_all.py --region tokyo --limit 10
    python scripts/run_all.py --dry-run
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# プロジェクトルートをパスに追加
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.scrapers import TokyoKoshaScraper
from src.processors.normalizer import LLMNormalizer
from src.processors.text_generator import TextGenerator
from src.generators.html_generator import HTMLGenerator
from src.publishers.wordpress import WordPressPublisher
from src.utils.database import DatabaseManager
from src.utils.config_loader import config
from src.utils.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(description="補助金サイト構築 - 全工程実行")
    parser.add_argument(
        "--region",
        type=str,
        default="tokyo",
        choices=["tokyo"],
        help="対象地域 (default: tokyo)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="WordPress投稿をスキップ（HTML確認のみ）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="処理件数の上限",
    )
    parser.add_argument(
        "--skip-scrape",
        action="store_true",
        help="スクレイピングをスキップ（既存データを使用）",
    )
    parser.add_argument(
        "--skip-normalize",
        action="store_true",
        help="正規化をスキップ",
    )
    parser.add_argument(
        "--skip-text-gen",
        action="store_true",
        help="テキスト生成をスキップ",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="プレビューモード（下書き保存）",
    )

    args = parser.parse_args()

    # ロガーをセットアップ
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    logger = setup_logger(
        "pipeline",
        log_file=f"logs/run_{timestamp}.log",
    )

    logger.info("=" * 50)
    logger.info("補助金サイト構築パイプライン 開始")
    logger.info(f"設定: region={args.region}, limit={args.limit}, dry_run={args.dry_run}")
    logger.info("=" * 50)

    # 結果レポート
    report = {
        "start_time": datetime.now().isoformat(),
        "region": args.region,
        "stages": {},
    }

    try:
        db = DatabaseManager()

        # ========================================
        # Stage 1: スクレイピング
        # ========================================
        if not args.skip_scrape:
            logger.info("\n[Stage 1] スクレイピング開始")

            scrapers = {
                "tokyo": TokyoKoshaScraper,
            }

            scraper_class = scrapers.get(args.region)
            if not scraper_class:
                raise ValueError(f"Unknown region: {args.region}")

            scraper = scraper_class()
            subsidies = scraper.scrape_all(include_details=True)

            # 件数制限
            if args.limit:
                subsidies = subsidies[:args.limit]

            # DBに保存
            for subsidy in subsidies:
                db.save_subsidy(subsidy)

            report["stages"]["scrape"] = {
                "count": len(subsidies),
                "status": "success",
            }

            logger.info(f"[Stage 1] 完了: {len(subsidies)} 件取得")
        else:
            # 既存データを使用
            logger.info("\n[Stage 1] スクレイピング: スキップ（既存データ使用）")
            subsidies = db.get_all_subsidies()

            if args.limit:
                subsidies = subsidies[:args.limit]

            report["stages"]["scrape"] = {
                "count": len(subsidies),
                "status": "skipped",
            }

        # ========================================
        # Stage 2: 正規化
        # ========================================
        if not args.skip_normalize:
            logger.info("\n[Stage 2] 正規化開始")

            normalizer = LLMNormalizer()
            normalized_count = 0

            for subsidy in subsidies:
                try:
                    raw_data = subsidy.to_dict()
                    normalized = normalizer.normalize(raw_data, subsidy)
                    db.save_subsidy(normalized)
                    normalized_count += 1
                except Exception as e:
                    logger.warning(f"正規化失敗: {subsidy.name} - {e}")

            report["stages"]["normalize"] = {
                "count": normalized_count,
                "status": "success",
            }

            logger.info(f"[Stage 2] 完了: {normalized_count} 件正規化")
        else:
            logger.info("\n[Stage 2] 正規化: スキップ")
            report["stages"]["normalize"] = {"status": "skipped"}

        # ========================================
        # Stage 3: テキスト生成
        # ========================================
        if not args.skip_text_gen:
            logger.info("\n[Stage 3] テキスト生成開始")

            text_generator = TextGenerator()
            generated_count = 0

            # 最新のsubsidiesをDBから取得
            subsidies = db.get_all_subsidies()
            if args.limit:
                subsidies = subsidies[:args.limit]

            for subsidy in subsidies:
                try:
                    updated = text_generator.generate_all_texts(subsidy)
                    db.save_subsidy(updated)
                    generated_count += 1
                except Exception as e:
                    logger.warning(f"テキスト生成失敗: {subsidy.name} - {e}")

            report["stages"]["text_gen"] = {
                "count": generated_count,
                "status": "success",
            }

            logger.info(f"[Stage 3] 完了: {generated_count} 件生成")
        else:
            logger.info("\n[Stage 3] テキスト生成: スキップ")
            report["stages"]["text_gen"] = {"status": "skipped"}

        # ========================================
        # Stage 4: HTML生成
        # ========================================
        logger.info("\n[Stage 4] HTML生成開始")

        html_generator = HTMLGenerator()
        html_count = 0

        # 最新データを取得
        subsidies = db.get_all_subsidies()
        if args.limit:
            subsidies = subsidies[:args.limit]

        html_results = []
        for subsidy in subsidies:
            try:
                html_content = html_generator.generate(subsidy)
                html_results.append((subsidy, html_content))
                html_count += 1
            except Exception as e:
                logger.warning(f"HTML生成失敗: {subsidy.name} - {e}")

        report["stages"]["html_gen"] = {
            "count": html_count,
            "status": "success",
        }

        logger.info(f"[Stage 4] 完了: {html_count} 件生成")

        # ========================================
        # Stage 5: WordPress投稿
        # ========================================
        if not args.dry_run:
            logger.info("\n[Stage 5] WordPress投稿開始")

            publisher = WordPressPublisher()

            if not publisher.is_configured():
                logger.warning("WordPress未設定 - 投稿スキップ")
                report["stages"]["publish"] = {"status": "not_configured"}
            else:
                published_count = 0
                failed_count = 0

                for subsidy, html_content in html_results:
                    try:
                        post_id = publisher.publish(
                            subsidy,
                            html_content=html_content,
                            status="draft" if args.preview else "publish",
                        )

                        if post_id:
                            db.mark_as_published(subsidy.id, post_id)
                            published_count += 1
                        else:
                            failed_count += 1
                    except Exception as e:
                        logger.warning(f"投稿失敗: {subsidy.name} - {e}")
                        failed_count += 1

                report["stages"]["publish"] = {
                    "success": published_count,
                    "failed": failed_count,
                    "status": "success",
                }

                logger.info(f"[Stage 5] 完了: {published_count} 件投稿, {failed_count} 件失敗")
        else:
            logger.info("\n[Stage 5] WordPress投稿: スキップ (dry-run)")
            report["stages"]["publish"] = {"status": "dry_run"}

            # HTMLプレビューを保存
            preview_dir = config.get_data_dir() / "preview"
            preview_dir.mkdir(parents=True, exist_ok=True)

            for subsidy, html_content in html_results:
                preview_file = preview_dir / f"{subsidy.id}.html"
                preview_html = html_generator.generate_preview_html(subsidy)

                with open(preview_file, "w", encoding="utf-8") as f:
                    f.write(preview_html)

            logger.info(f"HTMLプレビュー保存先: {preview_dir}")

        # ========================================
        # 完了
        # ========================================
        report["end_time"] = datetime.now().isoformat()
        report["status"] = "success"

        # レポートを保存
        report_dir = config.get_logs_dir()
        report_file = report_dir / f"report_{timestamp}.json"

        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report, ensure_ascii=False, indent=2, fp=f)

        # 統計を表示
        stats = db.get_count()

        print("\n" + "=" * 50)
        print("パイプライン完了")
        print("=" * 50)
        print(f"\n【データベース統計】")
        print(f"  合計: {stats['total']} 件")
        print(f"  投稿済み: {stats['published']} 件")
        print(f"  未投稿: {stats['unpublished']} 件")
        print(f"  要確認: {stats['needs_review']} 件")
        print(f"\nレポート: {report_file}")

        if args.dry_run:
            print(f"\nHTMLプレビュー: {preview_dir}")

    except Exception as e:
        logger.error(f"パイプライン失敗: {e}")
        report["status"] = "failed"
        report["error"] = str(e)
        raise


if __name__ == "__main__":
    main()
