"""
ログ機能

アプリケーション全体で使用するロガーの設定と取得
"""

import logging
import sys
from pathlib import Path
from typing import Optional
from logging.handlers import RotatingFileHandler

from .config_loader import config


def setup_logger(
    name: str = "subsidy_scraper",
    level: Optional[str] = None,
    log_file: Optional[str] = None,
    format_str: Optional[str] = None,
) -> logging.Logger:
    """
    ロガーをセットアップする

    Args:
        name: ロガー名
        level: ログレベル（DEBUG, INFO, WARNING, ERROR, CRITICAL）
        log_file: ログファイルパス
        format_str: ログフォーマット文字列

    Returns:
        logging.Logger: 設定済みのロガー
    """
    # 設定ファイルから読み込み
    settings = config.load_settings()
    logging_config = settings.get("logging", {})

    level = level or logging_config.get("level", "INFO")
    log_file = log_file or logging_config.get("file", "logs/app.log")
    format_str = format_str or logging_config.get(
        "format", "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # ログレベルを変換
    log_level = getattr(logging, level.upper(), logging.INFO)

    # ロガーを取得
    logger = logging.getLogger(name)
    logger.setLevel(log_level)

    # 既存のハンドラをクリア
    logger.handlers.clear()

    # フォーマッターを作成
    formatter = logging.Formatter(format_str)

    # コンソールハンドラを追加
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # ファイルハンドラを追加
    if log_file:
        log_path = config.get_project_root() / log_file
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(log_level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str = "subsidy_scraper") -> logging.Logger:
    """
    ロガーを取得する

    Args:
        name: ロガー名

    Returns:
        logging.Logger: ロガー
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        # ハンドラがなければセットアップ
        return setup_logger(name)
    return logger


class LoggerMixin:
    """ロガーを提供するMixinクラス"""

    @property
    def logger(self) -> logging.Logger:
        """クラス名をロガー名として使用"""
        if not hasattr(self, "_logger"):
            self._logger = get_logger(self.__class__.__name__)
        return self._logger


# モジュールレベルのロガー
_default_logger: Optional[logging.Logger] = None


def log_info(message: str) -> None:
    """INFOレベルでログ出力"""
    global _default_logger
    if _default_logger is None:
        _default_logger = get_logger()
    _default_logger.info(message)


def log_warning(message: str) -> None:
    """WARNINGレベルでログ出力"""
    global _default_logger
    if _default_logger is None:
        _default_logger = get_logger()
    _default_logger.warning(message)


def log_error(message: str) -> None:
    """ERRORレベルでログ出力"""
    global _default_logger
    if _default_logger is None:
        _default_logger = get_logger()
    _default_logger.error(message)


def log_debug(message: str) -> None:
    """DEBUGレベルでログ出力"""
    global _default_logger
    if _default_logger is None:
        _default_logger = get_logger()
    _default_logger.debug(message)
