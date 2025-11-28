"""
pytest設定とフィクスチャ
"""

import os
import sys
from pathlib import Path

import pytest

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """テスト環境のセットアップ"""
    # テスト用の環境変数を設定
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    os.environ.setdefault("DEBUG_MODE", "true")

    yield


@pytest.fixture
def temp_db(tmp_path):
    """一時的なデータベース"""
    from src.utils.database import DatabaseManager

    db_path = tmp_path / "test_subsidies.db"
    return DatabaseManager(str(db_path))


@pytest.fixture
def sample_raw_data():
    """テスト用の生データ"""
    return {
        "name": "テスト助成金",
        "url": "https://example.com/test",
        "region": "東京都",
        "source_org": "テスト機関",
        "category": "設備投資",
        "status": "募集中",
        "amount_max": 10_000_000,
        "subsidy_rate": 0.5,
        "subsidy_rate_text": "1/2以内",
        "target_industries": ["製造業", "IT"],
        "target_entity_types": ["中小企業"],
        "target_purposes": ["設備投資"],
        "requirements": ["東京都内に本社があること"],
        "raw_text": "テスト用の補助金です。上限1000万円、補助率1/2以内。",
    }
