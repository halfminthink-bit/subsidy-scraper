"""スクレイパーモジュール"""

from .base import BaseScraper
from .tokyo_kosha import TokyoKoshaScraper

__all__ = ["BaseScraper", "TokyoKoshaScraper"]
