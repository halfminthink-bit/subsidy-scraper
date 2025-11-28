"""
HTMLジェネレーター

補助金データからHTMLページを生成する
"""

import html
from datetime import datetime
from typing import Optional

from jinja2 import Template

from ..models.subsidy import SubsidyData
from ..utils.config_loader import config
from ..utils.logger import get_logger


class HTMLGenerator:
    """HTMLページを生成するクラス"""

    def __init__(self) -> None:
        """初期化"""
        self.logger = get_logger(self.__class__.__name__)

        # テンプレート設定を読み込み
        self.templates = config.load_templates()

        # ステータスのクラスマッピング
        self.status_class_mapping = self.templates.get("status_class_mapping", {
            "募集中": "success",
            "受付終了": "secondary",
            "募集前": "info",
            "不明": "warning",
        })

        # スペック表のラベル定義
        self.spec_labels = self.templates.get("spec_labels", {})

        # デフォルトCTA設定
        self.default_cta = self.templates.get("default_cta", {})

    def generate(self, subsidy: SubsidyData) -> str:
        """
        補助金データからHTMLを生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: 生成されたHTML
        """
        self.logger.debug(f"Generating HTML for: {subsidy.name}")

        # 各パーツを生成
        status_badge = self._generate_status_badge(subsidy.status)
        amount_card = self._generate_amount_card(subsidy)
        spec_table = self._generate_spec_table(subsidy)
        requirements_list = self._generate_requirements_list(subsidy.requirements)
        cta_box = self._generate_cta_box()

        # ページテンプレートに埋め込み
        page_template = self.templates.get("page_template", "")

        # 説明文（生成されていない場合はデフォルト）
        intro_text = subsidy.intro_text or f"「{subsidy.name}」は{subsidy.source_org}が実施する補助金制度です。"
        points_text = subsidy.points_text or "詳細は公式サイトをご確認ください。"
        recommendation_text = subsidy.recommendation_text or "対象要件を満たす事業者の方におすすめです。"

        # 最終更新日
        if subsidy.last_updated:
            last_updated = subsidy.last_updated.strftime("%Y年%m月%d日")
        else:
            last_updated = datetime.now().strftime("%Y年%m月%d日")

        # テンプレートに値を埋め込み
        html_content = page_template.format(
            status_badge=status_badge,
            amount_card=amount_card,
            intro_text=self._escape_html(intro_text),
            spec_table=spec_table,
            points_text=self._escape_html(points_text),
            recommendation_text=self._escape_html(recommendation_text),
            requirements_list=requirements_list,
            cta_box=cta_box,
            source_org=self._escape_html(subsidy.source_org),
            last_updated=last_updated,
            original_url=subsidy.url,
        )

        return html_content

    def _generate_status_badge(self, status: str) -> str:
        """
        ステータスバッジを生成

        Args:
            status: ステータス文字列

        Returns:
            str: ステータスバッジHTML
        """
        template = self.templates.get("status_badge_template", "")
        status_class = self.status_class_mapping.get(status, "warning")

        return template.format(
            status_class=status_class,
            status_text=self._escape_html(status),
        )

    def _generate_amount_card(self, subsidy: SubsidyData) -> str:
        """
        金額カードを生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: 金額カードHTML
        """
        template = self.templates.get("amount_card_template", "")

        amount_formatted = subsidy.get_amount_max_formatted()
        rate_text = subsidy.get_subsidy_rate_display()

        return template.format(
            amount_max_formatted=amount_formatted,
            subsidy_rate_text=rate_text,
        )

    def _generate_spec_table(self, subsidy: SubsidyData) -> str:
        """
        スペック表を生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: スペック表HTML
        """
        table_template = self.templates.get("spec_table_template", "")
        row_template = self.templates.get("spec_table_row_template", "")

        rows = []

        # 表示する項目を定義（順序付き）
        spec_items = [
            ("region", subsidy.region),
            ("source_org", subsidy.source_org),
            ("category", subsidy.category),
            ("target_industries", subsidy.get_industries_display()),
            ("target_entity_types", subsidy.get_entity_types_display()),
            ("target_purposes", subsidy.get_purposes_display()),
            ("deadline", self._format_date(subsidy.deadline) if subsidy.deadline else None),
            ("application_period", subsidy.application_period),
            ("contact_dept", subsidy.contact_dept),
            ("contact_tel", subsidy.contact_tel),
        ]

        for key, value in spec_items:
            if value:
                label = self.spec_labels.get(key, key)
                row_html = row_template.format(
                    label=self._escape_html(label),
                    value=self._escape_html(str(value)),
                )
                rows.append(row_html)

        return table_template.format(table_rows="\n".join(rows))

    def _generate_requirements_list(self, requirements: list[str]) -> str:
        """
        申請要件リストを生成

        Args:
            requirements: 申請要件のリスト

        Returns:
            str: 申請要件リストHTML
        """
        if not requirements:
            return ""

        list_template = self.templates.get("requirements_list_template", "")
        item_template = self.templates.get("requirement_item_template", "")

        items = []
        for req in requirements:
            item_html = item_template.format(
                requirement_text=self._escape_html(req)
            )
            items.append(item_html)

        return list_template.format(requirement_items="\n".join(items))

    def _generate_cta_box(self, custom_cta: Optional[dict] = None) -> str:
        """
        CTAボックスを生成

        Args:
            custom_cta: カスタムCTA設定（省略時はデフォルト）

        Returns:
            str: CTAボックスHTML
        """
        template = self.templates.get("cta_box_template", "")
        cta = custom_cta or self.default_cta

        return template.format(
            cta_title=self._escape_html(cta.get("title", "")),
            cta_description=self._escape_html(cta.get("description", "")),
            cta_button_text=self._escape_html(cta.get("button_text", "")),
            affiliate_link=cta.get("affiliate_link", "#"),
        )

    def _escape_html(self, text: str) -> str:
        """
        HTMLエスケープ

        Args:
            text: エスケープ対象テキスト

        Returns:
            str: エスケープ後のテキスト
        """
        if not text:
            return ""
        return html.escape(str(text))

    def _format_date(self, date_obj) -> str:
        """
        日付をフォーマット

        Args:
            date_obj: 日付オブジェクト

        Returns:
            str: フォーマット済み日付文字列
        """
        if hasattr(date_obj, "strftime"):
            return date_obj.strftime("%Y年%m月%d日")
        return str(date_obj)

    def generate_post_title(self, subsidy: SubsidyData) -> str:
        """
        WordPress投稿タイトルを生成

        Args:
            subsidy: 補助金データ

        Returns:
            str: 投稿タイトル
        """
        template = self.templates.get("post_title_template", "{name}【{region}】")

        return template.format(
            name=subsidy.name,
            region=subsidy.region,
        )

    def get_styles(self) -> str:
        """
        CSSスタイルを取得

        Returns:
            str: CSSスタイル文字列
        """
        return self.templates.get("styles", "")

    def generate_preview_html(self, subsidy: SubsidyData) -> str:
        """
        プレビュー用の完全なHTMLを生成（ヘッダー・スタイル込み）

        Args:
            subsidy: 補助金データ

        Returns:
            str: プレビュー用HTML
        """
        content = self.generate(subsidy)
        styles = self.get_styles()
        title = self.generate_post_title(subsidy)

        return f"""<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape_html(title)}</title>
    <style>
    {styles}
    </style>
</head>
<body>
    <h1>{self._escape_html(title)}</h1>
    {content}
</body>
</html>
"""

    def generate_batch(self, subsidies: list[SubsidyData]) -> list[tuple[SubsidyData, str]]:
        """
        複数の補助金に対してHTMLを一括生成

        Args:
            subsidies: 補助金データのリスト

        Returns:
            list[tuple[SubsidyData, str]]: (補助金データ, HTML)のタプルのリスト
        """
        results: list[tuple[SubsidyData, str]] = []

        for i, subsidy in enumerate(subsidies):
            self.logger.info(f"Generating HTML {i + 1}/{len(subsidies)}: {subsidy.name}")
            try:
                html_content = self.generate(subsidy)
                results.append((subsidy, html_content))
            except Exception as e:
                self.logger.error(f"Failed to generate HTML: {subsidy.name} - {e}")

        return results
