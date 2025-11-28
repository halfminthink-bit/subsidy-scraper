#!/usr/bin/env python3
"""
正規化単独実行スクリプト

Usage:
    python scripts/run_normalizer.py
    python scripts/run_normalizer.py --subsidy-id abc123
    python scripts/run_normalizer.py --force
"""

import argparse
import sys
from pathlib import Path

# プロジェクトルートをパスに追加
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.processors.normalizer import LLMNormalizer
from src.processors.text_generator import TextGenerator
from src.utils.database import DatabaseManager
from src.utils.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(description="補助金データの正規化とテキスト生成")
    parser.add_argument(
        "--subsidy-id",
        type=str,
        default=None,
        help="特定の補助金IDのみ処理",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="既存データも再正規化",
    )
    parser.add_argument(
        "--no-text-gen",
        action="store_true",
        help="テキスト生成をスキップ",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="処理件数の上限",
    )
    parser.add_argument(
        "--region",
        type=str,
        default=None,
        help="特定の地域のみ処理",
    )

    args = parser.parse_args()

    # ロガーをセットアップ
    logger = setup_logger("normalizer")
    logger.info("Starting normalization")

    try:
        db = DatabaseManager()
        normalizer = LLMNormalizer()
        text_generator = TextGenerator() if not args.no_text_gen else None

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
        else:
            subsidies = db.get_all_subsidies()

        # 件数制限
        if args.limit:
            subsidies = subsidies[:args.limit]

        logger.info(f"Processing {len(subsidies)} subsidies")

        success_count = 0
        error_count = 0

        for i, subsidy in enumerate(subsidies):
            logger.info(f"Processing {i + 1}/{len(subsidies)}: {subsidy.name}")

            try:
                # 正規化（LLMを使用）
                raw_data = subsidy.to_dict()
                normalized_subsidy = normalizer.normalize(raw_data, subsidy)

                # テキスト生成
                if text_generator:
                    normalized_subsidy = text_generator.generate_all_texts(
                        normalized_subsidy,
                        use_cache=not args.force,
                    )

                # DBに保存
                db.save_subsidy(normalized_subsidy)
                success_count += 1

            except Exception as e:
                logger.error(f"Failed to process {subsidy.name}: {e}")
                error_count += 1

        # 結果サマリー
        print(f"\n=== 正規化結果 ===")
        print(f"成功: {success_count}")
        print(f"失敗: {error_count}")
        print(f"合計: {len(subsidies)}")

    except Exception as e:
        logger.error(f"Normalizer failed: {e}")
        raise


if __name__ == "__main__":
    main()
