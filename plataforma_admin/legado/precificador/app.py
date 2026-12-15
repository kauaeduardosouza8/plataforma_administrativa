from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
import re
import sys

from PySide6.QtCore import QDate, QLocale, QSettings, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plataforma_admin.legado.precificador.excel_exporter import ExportRow, export_pricing_workbook
from plataforma_admin.legado.precificador.history_exporter import HistoryExportError, export_history_report
from plataforma_admin.legado.precificador.history_repository import HistoryMovement, HistoryDocument, HistoryItem, PricingHistoryRepository, document_hash, document_key
from plataforma_admin.legado.precificador.history_service import HistoryPricingService
from plataforma_admin.legado.precificador.nfe_importer import is_medicine_ncm, parse_nfe_for_pricing
from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, JUDICIAL_MEDICINE_MARGINS, NcmGroup, NcmRule, PricingResult, ProductPricingInput, TaxProfile, calculate_judicial_medicine_suggestions, calculate_price, decimal_value, global_variable_burden_pct, matching_rules, normalize_rule_pattern, product_resolution_key, unit_cost
from plataforma_admin.legado.precificador.repository import PricingRepository
from plataforma_admin.legado.precificador.xlsxwriter.exceptions import FileCreateError


APP_DIR = Path(__file__).resolve().parent
APP_ICON = APP_DIR / "assets" / "app_icon.ico"
WINDOWS_APP_ID = "PlataformaAdmin.PrecificadorDeProdutos"
THEMES = {
    "light": {
        "background": "#F5F6FA",
        "card": "#FFFFFF",
        "field": "#FFFFFF",
        "text": "#2B2D33",
        "muted": "#7B7F88",
        "border": "#E0E2E8",
        "selection": "#EEF0F5",
    },
    "dark": {
        "background": "#202124",
        "card": "#292A2D",
        "field": "#242528",
        "text": "#E7E8EC",
        "muted": "#A7A9B0",
        "border": "#3B3D42",
        "selection": "#36383E",
    },
    "darker": {
        "background": "#121316",
        "card": "#1B1C20",
        "field": "#17181B",
        "text": "#ECEDEF",
        "muted": "#9A9DA5",
        "border": "#303238",
        "selection": "#292B30",
    },
}


def mix_color(first: str, second: str, weight: float) -> str:
    start = QColor(first)
    end = QColor(second)
    ratio = max(0.0, min(1.0, weight))
    return QColor(
        round(start.red() * (1 - ratio) + end.red() * ratio),
        round(start.green() * (1 - ratio) + end.green() * ratio),
        round(start.blue() * (1 - ratio) + end.blue() * ratio),
    ).name().upper()


def contrast_text_color(background: str | QColor) -> str:
    color = background if isinstance(background, QColor) else QColor(background)
    luminance = (
        color.red() * 299 + color.green() * 587 + color.blue() * 114
    ) / 1000
    return "#111827" if luminance >= 150 else "#FFFFFF"


def configure_windows_taskbar_identity() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        result = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_ID
        )
        return result == 0
    except (AttributeError, OSError):
        return False


def app_stylesheet(
    theme: str,
    accent_color: str = "#D8A27F",
    font_size: int = 10,
) -> str:
    palette = THEMES.get(theme, THEMES["dark"])
    accent = (
        mix_color(accent_color, "#FFFFFF", 0.28)
        if theme != "light"
        else QColor(accent_color).name().upper()
    )
    hover = mix_color(
        accent,
        "#FFFFFF" if theme != "light" else "#000000",
        0.12,
    )
    danger = "#C65D5D" if theme != "light" else "#B84545"
    accent_text = contrast_text_color(accent)
    return f"""
* {{ font-family: "Segoe UI"; font-size: {font_size}px; color: {palette["text"]}; }}
QMainWindow, QDialog, QWidget#shell, QTabWidget#mainTabs,
QTabWidget#mainTabs > QWidget {{
    background: {palette["background"]};
}}
QFrame#banner {{
    background: {palette["card"]};
    border: 1px solid {palette["border"]};
    border-radius: 12px;
}}
QLabel#bannerTitle {{
    color: {accent};
    font-size: {font_size + 8}px;
    font-weight: 700;
}}
QLabel#bannerText {{
    color: {palette["muted"]};
}}
QFrame#sidebar, QFrame#card, QFrame#primaryCard {{
    background: {palette["card"]};
    border: 1px solid {palette["border"]};
    border-radius: 16px;
}}
QFrame#softCard {{
    background: {palette["selection"]};
    border: 1px solid {palette["border"]};
    border-radius: 13px;
}}
QLabel#brandMark {{
    background: transparent;
    border: none;
}}
QLabel#brandTitle {{ font-size: {font_size + 3}px; font-weight: 650; }}
QLabel#eyebrow {{
    color: {accent};
    font-size: {max(8, font_size - 1)}px;
    font-weight: 700;
}}
QLabel#pageTitle {{ font-size: {font_size + 12}px; font-weight: 650; }}
QLabel#muted, QLabel[muted="true"] {{ color: {palette["muted"]}; }}
QLabel#sectionTitle {{ font-size: {font_size + 3}px; font-weight: 650; }}
QLabel#judicialMargin {{
    color: {palette["muted"]};
    font-size: {font_size + 1}px;
    font-weight: 650;
}}
QLabel#judicialPrice {{
    color: {accent};
    font-size: {font_size + 10}px;
    font-weight: 750;
}}
QLabel#judicialProfit {{ color: {palette["muted"]}; }}
QLabel#settingTitle {{ font-weight: 650; }}
QLabel#metric {{
    background: {palette["card"]};
    border: 1px solid {palette["border"]};
    border-radius: 14px;
    color: {palette["muted"]};
    padding: 8px;
}}
QLabel#statusBadge {{
    color: {palette["muted"]};
    background: {palette["selection"]};
    border-radius: 10px;
    padding: 6px 10px;
    font-size: {max(8, font_size - 1)}px;
    font-weight: 700;
}}
QLabel#statusBadge[ready="true"] {{ color: {accent}; }}
QLabel#colorPreview {{
    background: {accent};
    border: 4px solid {palette["selection"]};
    border-radius: 17px;
}}
QPushButton {{
    color: {accent_text};
    background: {accent};
    border: 1px solid {accent};
    border-radius: 7px;
    padding: 8px 13px;
    font-weight: 600;
}}
QPushButton:hover {{ background: {hover}; border-color: {hover}; }}
QPushButton:disabled {{ color: {palette["muted"]}; background: {palette["border"]}; }}
QPushButton#navButton {{
    text-align: left;
    color: {palette["muted"]};
    background: transparent;
    border-color: transparent;
    padding-left: 15px;
}}
QPushButton#navButton:hover {{ color: {palette["text"]}; background: {palette["selection"]}; }}
QPushButton#navButton:checked {{
    color: {accent};
    background: {palette["selection"]};
    font-weight: 650;
}}
QPushButton#primaryButton {{
    color: {accent_text};
    background: {accent};
    border-color: {accent};
    font-weight: 650;
    border-radius: 13px;
}}
QPushButton#primaryButton:hover {{ background: {hover}; border-color: {hover}; }}
QPushButton#secondaryButton, QPushButton[secondary="true"] {{
    background: {palette["selection"]};
    border: 1px solid {palette["border"]};
    color: {palette["text"]};
}}
QPushButton[danger="true"] {{ color: white; background: {danger}; border-color: {danger}; }}
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {{
    background: {palette["field"]};
    border: 1px solid {palette["border"]};
    border-radius: 6px;
    padding: 6px;
    min-height: 22px;
    selection-background-color: {accent};
}}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{
    border-color: {accent};
}}
QComboBox QAbstractItemView {{
    background: {palette["card"]};
    selection-background-color: {accent};
    border: 1px solid {palette["border"]};
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: 1px solid {palette["border"]};
    background: {palette["field"]};
    border-radius: 6px;
}}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QTableWidget {{
    background: {palette["card"]};
    alternate-background-color: {palette["field"]};
    border: 1px solid {palette["border"]};
    border-radius: 8px;
    gridline-color: {palette["border"]};
    outline: 0;
    selection-background-color: {palette["selection"]};
    selection-color: {palette["text"]};
}}
QTableWidget::item {{
    padding: 5px;
}}
QHeaderView::section {{
    background: {palette["selection"]};
    color: {palette["muted"]};
    border: 0;
    border-bottom: 1px solid {palette["border"]};
    padding: 8px;
    font-weight: 650;
}}
QTableWidget[manualSearchResult="true"] QHeaderView::section {{
    border-right: 2px solid {palette["muted"]};
}}
QTableCornerButton::section {{
    background: {palette["selection"]};
    border: 0;
    border-bottom: 1px solid {palette["border"]};
}}
QTabWidget::pane {{
    border: 0;
}}
QTabBar::tab {{
    background: {palette["selection"]};
    color: {palette["text"]};
    padding: 10px 18px;
    margin-right: 3px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
}}
QTabBar::tab:hover {{
    color: {accent};
}}
QTabBar::tab:selected {{
    background: {accent};
    color: {accent_text};
}}
QScrollArea, QScrollArea QWidget#qt_scrollarea_viewport, QWidget#scrollContent {{
    background: transparent;
    border: 0;
}}
QStatusBar {{
    background: {palette["background"]};
    color: {palette["muted"]};
    border-top: 1px solid {palette["border"]};
}}
QScrollBar:vertical {{ background: transparent; width: 9px; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: {palette["border"]};
    min-height: 30px;
    min-width: 30px;
    border-radius: 4px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QFrame#separator {{ background: {palette["border"]}; max-height: 1px; border: 0; }}
QToolTip {{
    background: {palette["card"]};
    color: {palette["text"]};
    border: 1px solid {palette["border"]};
    padding: 5px;
}}
"""


def br_money(value: Decimal, decimals: int = 2) -> str:
    return (
        f"R$ {value:,.{decimals}f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def br_percent(value: Decimal) -> str:
    return f"{value:.2f}%".replace(".", ",")


def manual_pricing_input(ncm: str, cost: object, margin_text: str, sale_price: str) -> ProductPricingInput:
    ncm = re.sub(r"\D", "", ncm)
    if len(ncm) != 8:
        raise ValueError("Informe exatamente os 8 dígitos do NCM.")
    if is_medicine_ncm(ncm):
        raise ValueError("Para medicamentos, use Orçamento judicial.")
    cost = decimal_value(cost)
    if not cost.is_finite() or unit_cost(cost) <= 0:
        raise ValueError("Informe um custo bruto maior que zero.")
    margin_text, sale_price = margin_text.strip(), sale_price.strip()
    if bool(margin_text) == bool(sale_price):
        raise ValueError("Preencha somente a margem desejada ou o preço de venda.")
    margin = None
    if margin_text:
        margin = decimal_value(margin_text)
        if not margin.is_finite() or not 0 <= margin < 100:
            raise ValueError("Informe uma margem de 0% a menos de 100%.")
    return ProductPricingInput(
        description=f"NCM {ncm}", ncm=ncm, gross_unit_cost=cost,
        target_margin_pct=margin, sale_price=sale_price or None,
    )


def manual_tax_summary(
    ncm: str, rules: list[NcmRule], profiles: list[TaxProfile],
    default_profile_id: str, selected_profile_id: str = "",
) -> str:
    ncm = re.sub(r"\D", "", ncm)
    if len(ncm) != 8:
        return ""
    if is_medicine_ncm(ncm):
        return "Para medicamentos, use Orçamento judicial."
    matches = matching_rules(ncm, rules)
    if matches:
        profile_ids = list(dict.fromkeys(rule.profile_id for rule in matches
                                        if len(rule.pattern) == len(matches[0].pattern)))
        if selected_profile_id in profile_ids:
            profile_ids = [selected_profile_id]
    else:
        profile_ids = [default_profile_id]
    profiles_by_id = {profile.id: profile for profile in profiles}
    descriptions = []
    for profile_id in profile_ids:
        profile = profiles_by_id.get(profile_id, profiles[0])
        descriptions.append(
            f"{profile.name} · ICMS {br_percent(profile.icms_pct)} · "
            f"PIS/Cofins {br_percent(profile.pis_cofins_pct)} · Adic. ICMS {br_percent(profile.ampara_pct)}"
        )
    summary = "\n".join(descriptions)
    if len(profile_ids) > 1:
        return "Perfis fiscais possíveis (confirme ao calcular)\n" + summary
    return ("Sem regra específica · Perfil padrão " if not matches else "") + summary


def secondary_button(label: str) -> QPushButton:
    button = QPushButton(label)
    button.setObjectName("secondaryButton")
    button.setProperty("secondary", True)
    return button


class NoWheelComboBox(QComboBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class NoWheelDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class NoWheelSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class ProductDialog(QDialog):
    def __init__(
        self,
        profiles: list[TaxProfile],
        settings: CompanySettings,
        item: ProductPricingInput | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Produto para precificação")
        self.setMinimumWidth(500)
        current = item or ProductPricingInput()
        layout = QFormLayout(self)
        self.description = QLineEdit(current.description)
        self.code = QLineEdit(current.code)
        self.ncm = QLineEdit(current.ncm)
        self.ncm.setMaxLength(10)
        self.cest = QLineEdit(current.cest)
        self.cfop = QLineEdit(current.cfop)
        self.quantity = QDoubleSpinBox()
        self.quantity.setRange(0.0001, 999999999)
        self.quantity.setDecimals(4)
        self.quantity.setValue(float(current.quantity))
        self.cost = QDoubleSpinBox()
        self.cost.setRange(0, 999999999)
        self.cost.setDecimals(4)
        self.cost.setPrefix("R$ ")
        self.cost.setValue(float(current.gross_unit_cost))
        self.credit = QDoubleSpinBox()
        self.credit.setRange(0, 999999999)
        self.credit.setDecimals(4)
        self.credit.setPrefix("R$ ")
        self.credit.setValue(float(current.icms_credit_unit))
        self.profile = QComboBox()
        self.profile.addItem("Automático pela regra NCM", "")
        for profile in profiles:
            self.profile.addItem(profile.name, profile.id)
        profile_index = self.profile.findData(current.profile_id)
        self.profile.setCurrentIndex(max(0, profile_index))
        self.custom_margin = QCheckBox("Usar margem específica neste produto")
        self.custom_margin.setChecked(current.target_margin_pct is not None)
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 99.99)
        self.margin.setDecimals(2)
        self.margin.setSuffix("%")
        self.margin.setValue(
            float(current.target_margin_pct or settings.default_margin_pct)
        )
        self.margin.setEnabled(self.custom_margin.isChecked())
        self.custom_margin.toggled.connect(self.margin.setEnabled)
        layout.addRow("Descrição*", self.description)
        layout.addRow("Código", self.code)
        layout.addRow("NCM*", self.ncm)
        layout.addRow("CEST", self.cest)
        layout.addRow("CFOP", self.cfop)
        layout.addRow("Quantidade", self.quantity)
        layout.addRow("Custo bruto unitário", self.cost)
        layout.addRow("Crédito de ICMS unitário", self.credit)
        layout.addRow("Perfil fiscal", self.profile)
        layout.addRow(self.custom_margin)
        layout.addRow("Margem", self.margin)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _accept(self) -> None:
        if not self.description.text().strip():
            QMessageBox.warning(self, "Campo obrigatório", "Informe a descrição.")
            return
        ncm_digits = re.sub(r"\D", "", self.ncm.text())
        if len(ncm_digits) != 8:
            QMessageBox.warning(
                self,
                "NCM inválido",
                "Informe exatamente os 8 dígitos do NCM do produto.",
            )
            return
        if is_medicine_ncm(self.ncm.text()):
            QMessageBox.warning(
                self,
                "Medicamento não permitido",
                "Medicamentos não recebem precificação por margem neste programa.",
            )
            return
        self.accept()

    def product(self, previous: ProductPricingInput | None = None) -> ProductPricingInput:
        old = previous or ProductPricingInput()
        return ProductPricingInput(
            code=self.code.text().strip(),
            description=self.description.text().strip(),
            ncm=self.ncm.text().strip(),
            cest=self.cest.text().strip(),
            cfop=self.cfop.text().strip(),
            quantity=str(self.quantity.value()),
            gross_unit_cost=str(self.cost.value()),
            icms_credit_unit=str(self.credit.value()),
            target_margin_pct=str(self.margin.value()) if self.custom_margin.isChecked() else None,
            profile_id=str(self.profile.currentData() or ""),
            source_file=old.source_file,
            invoice_number=old.invoice_number,
            notes=old.notes,
        )


class FiscalConflictDialog(QDialog):
    def __init__(
        self,
        item: ProductPricingInput,
        candidates: list[NcmRule],
        profiles: list[TaxProfile],
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Confirmar classe fiscal")
        self.setMinimumWidth(680)
        profile_by_id = {profile.id: profile for profile in profiles}
        unique_candidates: dict[str, NcmRule] = {}
        for rule in candidates:
            unique_candidates.setdefault(rule.profile_id, rule)

        layout = QVBoxLayout(self)
        title = QLabel("Este NCM aparece em mais de uma classe fiscal.")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        product = QLabel(
            f"<b>{item.description}</b><br>"
            f"NCM: {item.ncm or 'não informado'}"
        )
        product.setWordWrap(True)
        layout.addWidget(product)
        explanation = QLabel(
            "Confira a descrição do produto e selecione a classe correta. "
            "A escolha será lembrada para o mesmo NCM e descrição nas próximas importações."
        )
        explanation.setWordWrap(True)
        explanation.setProperty("muted", True)
        layout.addWidget(explanation)

        form = QFormLayout()
        self.profile = QComboBox()
        for profile_id, rule in unique_candidates.items():
            profile = profile_by_id.get(profile_id)
            profile_name = profile.name if profile else profile_id
            taxes = (
                f"ICMS {br_percent(profile.icms_pct)}, "
                f"PIS/Cofins {br_percent(profile.pis_cofins_pct)}, "
                f"Adic. ICMS {br_percent(profile.ampara_pct)}"
                if profile
                else "perfil sem cadastro"
            )
            self.profile.addItem(
                f"{profile_name} — {rule.description} — {taxes}",
                profile_id,
            )
        current_index = self.profile.findData(item.profile_id)
        self.profile.setCurrentIndex(max(0, current_index))
        form.addRow("Classe fiscal", self.profile)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save_button is not None:
            save_button.setText("Aplicar classe")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_profile_id(self) -> str:
        return str(self.profile.currentData() or "")


class HistoryProductDetailsDialog(QDialog):
    def __init__(
        self,
        item: HistoryItem,
        document: HistoryDocument | None,
        profile_name: str,
        group_name: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Dados do produto")
        self.setMinimumSize(650, 560)
        root = QVBoxLayout(self)
        title = QLabel(item.description or "Produto sem descrição", objectName="sectionTitle")
        title.setWordWrap(True)
        root.addWidget(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        form = QFormLayout(content)

        def add_value(label: str, value: object) -> None:
            text = QLabel(str(value) if value not in (None, "") else "Não informado")
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            text.setWordWrap(True)
            form.addRow(label, text)

        add_value("Código", item.code)
        add_value("GTIN", item.gtin)
        add_value("NCM", item.ncm)
        add_value("CEST", item.cest)
        add_value("CFOP", item.cfop)
        add_value("Quantidade", item.quantity)
        add_value("Identificação histórica", item.identity_basis)
        add_value("Grupo comercial", group_name)
        add_value("Perfil fiscal", profile_name)
        add_value(
            "Margem meta",
            br_percent(item.target_margin_pct)
            if item.target_margin_pct is not None
            else "Margem padrão",
        )
        add_value("Custo bruto unitário", br_money(item.gross_unit_cost, 4))
        add_value("Crédito ICMS unitário", br_money(item.icms_credit_unit, 4))
        add_value(
            "Preço sugerido",
            br_money(item.suggested_price) if item.suggested_price is not None else "",
        )
        add_value(
            "Preço aprovado",
            br_money(item.approved_price) if item.approved_price is not None else "",
        )
        add_value("Situação", item.decision)
        add_value("Alertas", item.warnings or "Nenhum")
        if document is not None:
            add_value("XML de origem", document.source_name)
            add_value("NF-e", document.invoice_number)
            add_value("Fornecedor", document.emitter)
            add_value("CNPJ do fornecedor", document.emitter_tax_id)
            add_value("Emissão da NF-e", document.issue_date)
            add_value("Importado em", document.imported_at.replace("T", " "))
        scroll.setWidget(content)
        root.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)


class GroupDialog(QDialog):
    def __init__(self, group: NcmGroup | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Grupo comercial de NCM")
        self.setMinimumWidth(520)
        current = group or NcmGroup("", "", Decimal("15"), Decimal("0"))
        layout = QFormLayout(self)
        self.identifier = QLineEdit(current.id)
        self.identifier.setEnabled(group is None)
        self.name = QLineEdit(current.name)
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 99.99)
        self.margin.setDecimals(2)
        self.margin.setSuffix("%")
        self.margin.setValue(float(current.target_margin_pct))
        self.markup = QDoubleSpinBox()
        self.markup.setRange(0, 999.99)
        self.markup.setDecimals(2)
        self.markup.setSuffix("%")
        self.markup.setValue(float(current.reference_markup_pct))
        self.description = QLineEdit(current.description)
        layout.addRow("Identificador*", self.identifier)
        layout.addRow("Nome*", self.name)
        layout.addRow("Lucro real desejado", self.margin)
        layout.addRow("Markup de referência", self.markup)
        layout.addRow("Descrição", self.description)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _accept(self) -> None:
        identifier = re.sub(
            r"[^a-z0-9_]+", "_", self.identifier.text().casefold()
        ).strip("_")
        if not identifier or not self.name.text().strip():
            QMessageBox.warning(
                self, "Campos obrigatórios", "Informe o identificador e o nome."
            )
            return
        self.identifier.setText(identifier)
        self.accept()

    def group_value(self) -> NcmGroup:
        return NcmGroup(
            self.identifier.text().strip(),
            self.name.text().strip(),
            decimal_value(self.margin.value()),
            decimal_value(self.markup.value()),
            self.description.text().strip(),
        )


class GroupNcmsDialog(QDialog):
    def __init__(
        self,
        group: NcmGroup,
        rules: list[NcmRule],
        profiles: list[TaxProfile],
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"NCMs do grupo — {group.name}")
        self.setMinimumSize(820, 520)
        layout = QVBoxLayout(self)
        title = QLabel(group.name, objectName="sectionTitle")
        layout.addWidget(title)
        linked_rules = [rule for rule in rules if rule.group_id == group.id]
        summary = QLabel(
            f"{len(linked_rules)} NCM(s) ou prefixo(s) vinculados | "
            f"Lucro real {br_percent(group.target_margin_pct)} | "
            f"Markup de referência {br_percent(group.reference_markup_pct)}"
        )
        summary.setWordWrap(True)
        summary.setProperty("muted", True)
        layout.addWidget(summary)
        table = QTableWidget(len(linked_rules), 5)
        table.setHorizontalHeaderLabels(
            ["NCM/prefixo", "Descrição", "Perfil fiscal", "Margem", "Vigência"]
        )
        profile_names = {profile.id: profile.name for profile in profiles}
        for row, rule in enumerate(linked_rules):
            values = [
                rule.pattern,
                rule.description,
                profile_names.get(rule.profile_id, rule.profile_id),
                br_percent(rule.target_margin_pct),
                " a ".join(filter(None, (rule.effective_from, rule.effective_to))),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                table.setItem(row, column, cell)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setColumnWidth(0, 120)
        table.setColumnWidth(1, 280)
        table.setColumnWidth(2, 230)
        table.setColumnWidth(3, 100)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class RuleDialog(QDialog):
    def __init__(
        self,
        profiles: list[TaxProfile],
        groups: list[NcmGroup],
        rule: NcmRule | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Regra de NCM")
        self.setMinimumWidth(560)
        current = rule or NcmRule("", "", profiles[0].id)
        layout = QFormLayout(self)
        self.pattern = QLineEdit(current.pattern)
        self.pattern.setMaxLength(8)
        self.description = QLineEdit(current.description)
        self.profile = QComboBox()
        for profile in profiles:
            self.profile.addItem(profile.name, profile.id)
        self.profile.setCurrentIndex(max(0, self.profile.findData(current.profile_id)))
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 99.99)
        self.margin.setDecimals(2)
        self.margin.setSuffix("%")
        self.margin.setValue(float(current.target_margin_pct))
        self.group = QComboBox()
        self.group.addItem("Sem grupo (margem individual)", "")
        for group in groups:
            self.group.addItem(group.name, group.id)
        self.group.setCurrentIndex(max(0, self.group.findData(current.group_id)))
        self.group.currentIndexChanged.connect(
            lambda: self.margin.setEnabled(not bool(self.group.currentData()))
        )
        self.margin.setEnabled(not bool(current.group_id))
        self.exclusions = QLineEdit(", ".join(current.exclusions))
        self.effective_from = QLineEdit(current.effective_from)
        self.effective_to = QLineEdit(current.effective_to)
        self.review = QCheckBox("Exibir alerta de revisão fiscal")
        self.review.setChecked(current.review_required)
        self.source = QLineEdit(current.source)
        layout.addRow("NCM ou prefixo*", self.pattern)
        layout.addRow("Descrição*", self.description)
        layout.addRow("Perfil fiscal", self.profile)
        layout.addRow("Grupo comercial", self.group)
        layout.addRow("Margem meta", self.margin)
        layout.addRow("NCMs excluídos", self.exclusions)
        layout.addRow("Vigência inicial", self.effective_from)
        layout.addRow("Vigência final", self.effective_to)
        layout.addRow(self.review)
        layout.addRow("Fonte/observação", self.source)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _accept(self) -> None:
        pattern = normalize_rule_pattern(self.pattern.text())
        if not pattern:
            QMessageBox.warning(self, "Campo obrigatório", "Informe o NCM ou prefixo.")
            return
        if is_medicine_ncm(pattern):
            QMessageBox.warning(
                self,
                "NCM não utilizado",
                "Medicamentos não participam da precificação por margem. "
                "Este NCM não pode ser incluído nas regras.",
            )
            return
        if not self.description.text().strip():
            QMessageBox.warning(self, "Campo obrigatório", "Informe a descrição da regra.")
            return
        parsed_dates: list[date | None] = []
        for label, value in (
            ("vigência inicial", self.effective_from.text().strip()),
            ("vigência final", self.effective_to.text().strip()),
        ):
            if not value:
                parsed_dates.append(None)
                continue
            try:
                parsed_dates.append(date.fromisoformat(value))
            except ValueError:
                QMessageBox.warning(
                    self,
                    "Data inválida",
                    f"Informe a {label} no formato AAAA-MM-DD.",
                )
                return
        if parsed_dates[0] and parsed_dates[1] and parsed_dates[1] < parsed_dates[0]:
            QMessageBox.warning(
                self,
                "Vigência inválida",
                "A vigência final não pode ser anterior à vigência inicial.",
            )
            return
        self.accept()

    def rule(self) -> NcmRule:
        exclusions = tuple(
            part.strip()
            for part in self.exclusions.text().replace(";", ",").split(",")
            if part.strip()
        )
        return NcmRule.from_dict(
            {
                "pattern": self.pattern.text(),
                "description": self.description.text().strip(),
                "profile_id": self.profile.currentData(),
                "target_margin_pct": self.margin.value(),
                "exclusions": exclusions,
                "source": self.source.text().strip() or "Regra editada no aplicativo",
                "effective_from": self.effective_from.text().strip(),
                "effective_to": self.effective_to.text().strip(),
                "review_required": self.review.isChecked(),
                "group_id": str(self.group.currentData() or ""),
            }
        )


class ProfileDialog(QDialog):
    def __init__(
        self,
        profile: TaxProfile | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Perfil fiscal")
        self.setMinimumWidth(520)
        current = profile or TaxProfile("", "", "#70AD47")
        layout = QFormLayout(self)
        self.identifier = QLineEdit(current.id)
        self.identifier.setEnabled(profile is None)
        self.name = QLineEdit(current.name)
        color_row = QWidget()
        color_layout = QHBoxLayout(color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        self.color = QLineEdit(current.color)
        choose_color = secondary_button("Escolher")
        choose_color.clicked.connect(self.choose_color)
        color_layout.addWidget(self.color, 1)
        color_layout.addWidget(choose_color)
        self.icms = QDoubleSpinBox()
        self.pis_cofins = QDoubleSpinBox()
        self.ampara = QDoubleSpinBox()
        for spin, value in (
            (self.icms, current.icms_pct),
            (self.pis_cofins, current.pis_cofins_pct),
            (self.ampara, current.ampara_pct),
        ):
            spin.setRange(0, 99.99)
            spin.setDecimals(2)
            spin.setSuffix("%")
            spin.setValue(float(value))
        self.description = QLineEdit(current.description)
        layout.addRow("Identificador*", self.identifier)
        layout.addRow("Nome*", self.name)
        layout.addRow("Cor", color_row)
        layout.addRow("ICMS", self.icms)
        layout.addRow("PIS/Cofins", self.pis_cofins)
        layout.addRow("Adic. ICMS", self.ampara)
        layout.addRow("Descrição", self.description)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def choose_color(self) -> None:
        selected = QColorDialog.getColor(QColor(self.color.text()), self)
        if selected.isValid():
            self.color.setText(selected.name().upper())

    def _accept(self) -> None:
        identifier = self.identifier.text().strip()
        if not re.fullmatch(r"[a-z0-9_]+", identifier):
            QMessageBox.warning(
                self,
                "Identificador inválido",
                "Use somente letras minúsculas, números e sublinhado.",
            )
            return
        if not self.name.text().strip():
            QMessageBox.warning(self, "Campo obrigatório", "Informe o nome do perfil.")
            return
        if not QColor(self.color.text().strip()).isValid():
            QMessageBox.warning(self, "Cor inválida", "Informe uma cor hexadecimal válida.")
            return
        self.accept()

    def profile(self) -> TaxProfile:
        return TaxProfile.from_dict(
            {
                "id": self.identifier.text().strip(),
                "name": self.name.text().strip(),
                "color": QColor(self.color.text().strip()).name().upper(),
                "icms_pct": self.icms.value(),
                "pis_cofins_pct": self.pis_cofins.value(),
                "ampara_pct": self.ampara.value(),
                "description": self.description.text().strip(),
            }
        )


class FiscalProfileDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        profile_option = QStyleOptionViewItem(option)
        # Preserve the profile color while the other cells indicate row selection.
        if index.data(Qt.ItemDataRole.BackgroundRole) is not None:
            profile_option.state &= ~QStyle.StateFlag.State_Selected
        super().paint(painter, profile_option, index)


class MainWindow(QMainWindow):
    def __init__(
        self,
        repository: PricingRepository | None = None,
        interface_settings: QSettings | None = None,
        history_repository: PricingHistoryRepository | None = None,
    ):
        super().__init__()
        self.repository = repository or PricingRepository(APP_DIR)
        self.settings_model = self.repository.load_settings()
        self.profiles = self.repository.load_profiles()
        self.groups = self.repository.load_groups()
        self.rules = self.repository.load_rules()
        self.fiscal_resolutions = self.repository.load_resolutions()
        self.history_repository = history_repository or PricingHistoryRepository(
            self.repository.base_dir.parent
        )
        self.history_movement: HistoryMovement | None = None
        self._history_marked_dates: list[QDate] = []
        self.items: list[ProductPricingInput] = []
        self.results: list[PricingResult] = []
        self.unresolved_conflicts: dict[int, list[NcmRule]] = {}
        self.invalid_calculations: set[int] = set()
        self.app_settings = interface_settings or QSettings(
            "Plataforma Administrativa", "Precificador de Produtos"
        )
        self.theme_name = str(self.app_settings.value("theme", "dark"))
        if self.theme_name not in THEMES:
            self.theme_name = "dark"
        self.accent_color = str(
            self.app_settings.value("accent_color", "#D8A27F")
        ).upper()
        if not QColor(self.accent_color).isValid():
            self.accent_color = "#D8A27F"
        self.pricing_view_name = str(
            self.app_settings.value("pricing_view", "commercial")
        )
        if self.pricing_view_name not in {"commercial", "fiscal"}:
            self.pricing_view_name = "commercial"
        self.density_name = str(self.app_settings.value("density", "compact"))
        if self.density_name not in {"compact", "comfortable"}:
            self.density_name = "compact"
        try:
            self.font_size = int(self.app_settings.value("font_size", 10))
        except (TypeError, ValueError):
            self.font_size = 10
        self.font_size = max(8, min(16, self.font_size))
        self.setWindowTitle("Precificador de Produtos")
        self.setObjectName("mainWindow")
        self.setMinimumSize(1080, 680)
        self.resize(1420, 820)
        if APP_ICON.exists():
            self.setWindowIcon(QIcon(str(APP_ICON)))
        self._build_ui()
        self._build_actions()
        self.apply_theme(self.theme_name, persist=False)
        self.apply_table_density(self.density_name, persist=False)
        self.apply_pricing_view(self.pricing_view_name, persist=False)
        geometry = self.app_settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        self.show_page(0)
        self._update_page_banner(self.tabs.currentIndex())
        self.refresh_groups_table()
        self.refresh_rules_table()
        self.refresh_profiles_table()
        self.load_settings_form()
        self.refresh_pricing_table()
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())

    def _build_ui(self) -> None:
        central = QWidget(objectName="shell")
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 18, 18, 12)
        root.setSpacing(12)
        banner = QFrame(objectName="banner")
        banner_layout = QVBoxLayout(banner)
        banner_layout.setContentsMargins(14, 8, 14, 8)
        self.banner_title = QLabel(
            "Controle diário de preços",
            objectName="bannerTitle",
        )
        self.banner_text = QLabel(
            "Escolha um dia no calendário e importe os XMLs. A listagem de preços "
            "fica armazenada para consulta e exportação futuras.",
            objectName="bannerText",
        )
        self.banner_text.setWordWrap(True)
        self.banner_text.hide()
        banner_layout.addWidget(self.banner_title)
        root.addWidget(banner)
        self.tabs = QTabWidget(objectName="mainTabs")
        self.history_page = self._build_history_tab()
        self.manual_search_page = self._build_manual_search_tab()
        self.judicial_page = self._build_judicial_medicine_tab()
        self.rules_page = self._build_rules_tab()
        self.profiles_page = self._build_profiles_tab()
        self.settings_page = self._build_settings_tab()
        tab_specs = [
            ("ncm_search", "Pesquisa por NCM", self.manual_search_page),
            ("judicial", "Orçamento judicial", self.judicial_page),
            ("daily", "Controle diário", self.history_page),
            ("ncm_rules", "Regras NCM", self.rules_page),
            ("fiscal_profiles", "Perfis fiscais", self.profiles_page),
            ("settings", "Parâmetros", self.settings_page),
        ]
        specs_by_key = {key: (title, page) for key, title, page in tab_specs}
        stored_order = str(self.app_settings.value("tabs/order", "")).split(",")
        ordered_keys: list[str] = []
        for key in stored_order:
            if key in specs_by_key and key not in ordered_keys:
                ordered_keys.append(key)
        ordered_keys.extend(
            key for key, _title, _page in tab_specs if key not in ordered_keys
        )
        for key in ordered_keys:
            title, page = specs_by_key[key]
            page.setProperty("pageKey", key)
            self.tabs.addTab(page, title)
        self.tabs.setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self._save_tab_order)
        self.tabs.currentChanged.connect(self._update_page_banner)
        root.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Pronto")

    def show_page(self, index: int) -> None:
        if not hasattr(self, "tabs"):
            return
        bounded = max(0, min(index, self.tabs.count() - 1))
        self.tabs.setCurrentIndex(bounded)

    def _update_page_banner(self, index: int) -> None:
        pages = {
            "daily": (
                "Controle diário de preços",
                "Escolha um dia no calendário e importe os XMLs. A listagem de "
                "preços fica armazenada para consulta e exportação futuras.",
            ),
            "ncm_search": (
                "Pesquisa individual por NCM",
                "Informe somente o NCM e o custo bruto unitário para consultar "
                "a tributação e o preço esperado.",
            ),
            "judicial": (
                "Medicamentos para orçamentos judiciais",
                "Informe somente o custo com ST, compare lucros de 10%, 15% e 20% "
                "e confira o teto PMVG antes de emitir o orçamento.",
            ),
            "ncm_rules": (
                "Regras e grupos por NCM",
                "Mantenha separadas a classificação comercial e as regras fiscais "
                "usadas na precificação comum.",
            ),
            "fiscal_profiles": (
                "Perfis fiscais",
                "Revise as composições tributárias aplicadas pelas regras NCM.",
            ),
            "settings": (
                "Parâmetros do precificador",
                "Ajuste preferências de cálculo, arredondamento e aparência do "
                "programa.",
            ),
        }
        page = self.tabs.widget(index) if 0 <= index < self.tabs.count() else None
        page_key = str(page.property("pageKey")) if page is not None else "daily"
        title, text = pages.get(page_key, pages["daily"])
        self.banner_title.setText(title)
        self.banner_text.setText(text)

    def _save_tab_order(self, *_args) -> None:
        order = [
            str(self.tabs.widget(index).property("pageKey"))
            for index in range(self.tabs.count())
        ]
        self.app_settings.setValue("tabs/order", ",".join(order))
        self.app_settings.sync()

    def _column_visibility_button(
        self,
        table: QTableWidget,
        settings_key: str,
    ) -> QPushButton:
        button = secondary_button("Colunas")
        button.setToolTip("Escolha quais colunas devem aparecer nesta tabela.")
        menu = QMenu(button)
        actions: list[QAction] = []
        stored = str(self.app_settings.value(f"columns/{settings_key}", ""))
        hidden = {
            int(value)
            for value in stored.split(",")
            if value.strip().isdigit()
        }

        def apply_visibility(column: int, visible: bool) -> None:
            visible_count = sum(
                not table.isColumnHidden(index)
                for index in range(table.columnCount())
            )
            if not visible and visible_count <= 1:
                actions[column].setChecked(True)
                self.statusBar().showMessage(
                    "Mantenha pelo menos uma coluna visível.", 4000
                )
                return
            table.setColumnHidden(column, not visible)
            hidden_columns = [
                str(index)
                for index in range(table.columnCount())
                if table.isColumnHidden(index)
            ]
            self.app_settings.setValue(
                f"columns/{settings_key}", ",".join(hidden_columns)
            )
            self.app_settings.sync()

        for column in range(table.columnCount()):
            header = table.horizontalHeaderItem(column)
            label = header.text() if header is not None else f"Coluna {column + 1}"
            action = QAction(label, menu)
            action.setCheckable(True)
            action.setChecked(column not in hidden)
            action.toggled.connect(
                lambda checked, index=column: apply_visibility(index, checked)
            )
            actions.append(action)
            menu.addAction(action)
            table.setColumnHidden(column, column in hidden)

        menu.addSeparator()
        show_all = QAction("Mostrar todas", menu)

        def restore_all() -> None:
            for action in actions:
                action.setChecked(True)

        show_all.triggered.connect(restore_all)
        menu.addAction(show_all)
        button.setMenu(menu)
        button.setProperty("columnActions", actions)
        return button

    def _build_manual_search_tab(self) -> QWidget:
        page = QWidget()
        page.setObjectName("manualSearchPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        self.manual_search_card = QFrame(objectName="card")
        search_layout = QVBoxLayout(self.manual_search_card)
        search_layout.setContentsMargins(14, 14, 14, 14)
        search_layout.setSpacing(10)
        search_layout.addWidget(
            QLabel("Pesquisa e resultado", objectName="sectionTitle")
        )

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.manual_ncm = QLineEdit()
        self.manual_ncm.setPlaceholderText("8 dígitos")
        self.manual_ncm.setMaxLength(10)
        self.manual_ncm.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.manual_cost = NoWheelDoubleSpinBox()
        self.manual_cost.setDecimals(2)
        self.manual_cost.setRange(0, 99999999.99)
        self.manual_cost.setLocale(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))
        self.manual_cost.setGroupSeparatorShown(True)
        self.manual_cost.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.manual_cost.setPrefix("R$ ")
        self.manual_clear_cost_button = secondary_button("Limpar custo")
        self.manual_clear_cost_button.setToolTip("Limpa apenas o custo bruto unitário informado.")
        self.manual_clear_cost_button.clicked.connect(self.clear_manual_cost)
        self.manual_tax = QLabel()
        self.manual_tax.setTextFormat(Qt.TextFormat.PlainText)
        self.manual_tax.setWordWrap(True)
        self.manual_tax.hide()
        self.manual_ncm.textChanged.connect(lambda: self.refresh_manual_tax())
        self.manual_margin = QLineEdit()
        self.manual_margin.setPlaceholderText("Ex.: 15,00")
        self.manual_margin.setClearButtonEnabled(True)
        self.manual_margin.returnPressed.connect(self.run_manual_search)
        self.manual_sale_price = QLineEdit()
        self.manual_sale_price.setPlaceholderText("R$ 0,00")
        self.manual_sale_price.setClearButtonEnabled(True)
        self.manual_sale_price.returnPressed.connect(self.run_manual_search)
        search = QPushButton("Pesquisar e calcular")
        search.clicked.connect(self.run_manual_search)
        clear = secondary_button("Nova pesquisa")
        clear.clicked.connect(self.clear_manual_search)
        form.addWidget(QLabel("NCM*"), 0, 0)
        form.addWidget(QLabel("Custo bruto unitário*"), 0, 1)
        form.addWidget(QLabel("Margem desejada (%)"), 0, 2)
        form.addWidget(QLabel("Preço de venda unitário"), 0, 3)
        form.addWidget(self.manual_ncm, 1, 0)
        cost_controls = QHBoxLayout()
        cost_controls.setContentsMargins(0, 0, 0, 0)
        cost_controls.addWidget(self.manual_cost, 1)
        cost_controls.addWidget(self.manual_clear_cost_button)
        form.addLayout(cost_controls, 1, 1)
        form.addWidget(self.manual_margin, 1, 2)
        form.addWidget(self.manual_sale_price, 1, 3)
        form.addWidget(self.manual_tax, 2, 0, 1, 4)
        form.addWidget(QLabel("Preencha somente a margem ou o preço de venda."), 3, 0, 1, 2)
        form.addWidget(clear, 3, 2)
        form.addWidget(search, 3, 3)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(2, 1)
        form.setColumnStretch(3, 1)
        search_layout.addLayout(form)

        search_layout.addWidget(QLabel("Resultado", objectName="sectionTitle"))
        self.pricing_table = QTableWidget(0, 8)
        self.pricing_table.setProperty("manualSearchResult", True)
        self.pricing_table.setItemDelegateForColumn(
            6, FiscalProfileDelegate(self.pricing_table)
        )
        self.pricing_table.setHorizontalHeaderLabels(
            [
                "NCM", "Custo bruto", "Margem real", "Preço sugerido", "Markup",
                "Categoria", "Perfil fiscal", "Carga",
            ]
        )
        self.pricing_table.setAlternatingRowColors(True)
        self.pricing_table.setShowGrid(True)
        self.pricing_table.setGridStyle(Qt.PenStyle.SolidLine)
        self.pricing_table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pricing_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.pricing_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.pricing_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.pricing_table.verticalHeader().setVisible(False)
        self.pricing_table.setWordWrap(False)
        self.pricing_table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.pricing_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.pricing_table.horizontalHeader().setMinimumSectionSize(72)
        self.pricing_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        saved_widths = self.app_settings.value("columns/ncm_search_widths", [])
        if not isinstance(saved_widths, (list, tuple)):
            saved_widths = []
        for column, default_width in enumerate((90, 115, 105, 125, 90, 180, 190, 90)):
            width = default_width
            if column < len(saved_widths):
                try:
                    candidate = int(saved_widths[column])
                    if 72 <= candidate <= self.pricing_table.horizontalHeader().maximumSectionSize():
                        width = candidate
                except (TypeError, ValueError, OverflowError):
                    pass
            self.pricing_table.setColumnWidth(column, width)
        self.pricing_table.verticalHeader().setDefaultSectionSize(44)
        self.pricing_table.setMinimumHeight(360)
        search_layout.addWidget(self.pricing_table, 1)

        layout.addWidget(self.manual_search_card, 1)
        for label in page.findChildren(QLabel):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return page

    def _build_judicial_medicine_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(12)

        input_card = QFrame(objectName="card")
        input_layout = QHBoxLayout(input_card)
        input_layout.setContentsMargins(14, 14, 14, 14)
        input_layout.setSpacing(12)
        input_label = QLabel("Custo do medicamento com ST*")
        input_label.setObjectName("settingTitle")
        self.judicial_medicine_cost = NoWheelDoubleSpinBox()
        self.judicial_medicine_cost.setRange(0, 99999999.9999)
        self.judicial_medicine_cost.setDecimals(4)
        self.judicial_medicine_cost.setPrefix("R$ ")
        self.judicial_medicine_cost.setSingleStep(0.01)
        self.judicial_medicine_cost.setMinimumWidth(220)
        self.judicial_medicine_cost.setToolTip(
            "Informe o custo unitário total, já incluindo a substituição "
            "tributária (ST)."
        )
        self.judicial_burden_label = QLabel(objectName="statusBadge")
        self.judicial_burden_label.setText(
            "Encargos sobre a venda: "
            f"{br_percent(global_variable_burden_pct(self.settings_model))}"
        )
        self.judicial_burden_label.setToolTip(
            "Soma de IRPJ, adicional de IRPJ, CSLL, cartão, entrega e outras "
            "despesas variáveis configuradas nos Parâmetros."
        )
        calculate_button = QPushButton("Calcular valores")
        calculate_button.clicked.connect(self.calculate_judicial_medicine)
        clear_button = secondary_button("Limpar")
        clear_button.clicked.connect(self.clear_judicial_medicine)
        self.judicial_medicine_cost.lineEdit().returnPressed.connect(
            self.calculate_judicial_medicine
        )
        input_layout.addWidget(input_label)
        input_layout.addWidget(self.judicial_medicine_cost)
        input_layout.addWidget(calculate_button)
        input_layout.addWidget(clear_button)
        input_layout.addWidget(self.judicial_burden_label)
        input_layout.addStretch()
        layout.addWidget(input_card)

        layout.addWidget(QLabel("Sugestões resumidas", objectName="sectionTitle"))
        results_layout = QHBoxLayout()
        results_layout.setSpacing(12)
        self.judicial_price_labels: dict[Decimal, QLabel] = {}
        self.judicial_profit_labels: dict[Decimal, QLabel] = {}
        self.judicial_markup_labels: dict[Decimal, QLabel] = {}
        for margin in (Decimal("10.00"), Decimal("15.00"), Decimal("20.00")):
            result_card = QFrame(objectName="softCard")
            result_layout = QVBoxLayout(result_card)
            result_layout.setContentsMargins(16, 16, 16, 16)
            result_layout.setSpacing(7)
            margin_label = QLabel(
                f"{br_percent(margin)} de lucro real",
                objectName="judicialMargin",
            )
            price_label = QLabel("R$ —", objectName="judicialPrice")
            profit_label = QLabel(
                "Lucro unitário: —",
                objectName="judicialProfit",
            )
            markup_label = QLabel(
                "Markup: —",
                objectName="judicialProfit",
            )
            for label in (margin_label, price_label, profit_label, markup_label):
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            result_layout.addWidget(margin_label)
            result_layout.addWidget(price_label)
            result_layout.addWidget(profit_label)
            result_layout.addWidget(markup_label)
            self.judicial_price_labels[margin] = price_label
            self.judicial_profit_labels[margin] = profit_label
            self.judicial_markup_labels[margin] = markup_label
            results_layout.addWidget(result_card, 1)
        layout.addLayout(results_layout)

        self.judicial_compliance_note = QLabel(
            "Conformidade do orçamento judicial: a oferta de medicamento destinada "
            "à Administração Pública por ordem judicial deve respeitar o teto "
            "PMVG/CAP vigente da CMED. Confira o PMVG da apresentação antes de "
            "emitir o orçamento; o custo com ST, sozinho, não permite validar esse teto."
        )
        self.judicial_compliance_note.setWordWrap(True)
        self.judicial_compliance_note.setObjectName("metric")
        layout.addWidget(self.judicial_compliance_note)
        layout.addStretch()
        return page

    def _build_pricing_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        actions = QHBoxLayout()
        self.import_button = QPushButton("Importar NF-e")
        self.import_button.clicked.connect(self.import_xmls)
        self.add_button = secondary_button("Adicionar manual")
        self.add_button.clicked.connect(self.add_manual_product)
        self.edit_button = secondary_button("Editar produto")
        self.edit_button.clicked.connect(self.edit_selected_product)
        self.resolve_conflict_button = secondary_button("Confirmar classe fiscal")
        self.resolve_conflict_button.clicked.connect(self.resolve_selected_conflict)
        self.remove_button = QPushButton("Remover")
        self.remove_button.setProperty("danger", True)
        self.remove_button.clicked.connect(self.remove_selected_products)
        self.export_button = QPushButton("Exportar Excel")
        self.export_button.clicked.connect(self.export_excel)
        self.view_mode_combo = QComboBox()
        self.view_mode_combo.addItem("Comercial", "commercial")
        self.view_mode_combo.addItem("Fiscal completa", "fiscal")
        self.view_mode_combo.setToolTip(
            "A visão comercial oculta a composição fiscal e mantém somente "
            "os valores usados na decisão de preço."
        )
        self.view_mode_combo.setCurrentIndex(
            max(0, self.view_mode_combo.findData(self.pricing_view_name))
        )
        self.view_mode_combo.currentIndexChanged.connect(
            lambda: self.apply_pricing_view(
                str(self.view_mode_combo.currentData() or "commercial")
            )
        )
        actions.addWidget(self.import_button)
        actions.addWidget(self.add_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.resolve_conflict_button)
        actions.addWidget(self.remove_button)
        actions.addStretch()
        actions.addWidget(self.export_button)
        view_label = QLabel("Visualização:")
        view_label.setProperty("muted", True)
        actions.addWidget(view_label)
        actions.addWidget(self.view_mode_combo)
        layout.addLayout(actions)
        self.pricing_table = QTableWidget(0, 13)
        self.pricing_table.setHorizontalHeaderLabels(
            [
                "Produto",
                "Código",
                "NCM",
                "Custo bruto",
                "Crédito ICMS",
                "Custo líquido",
                "Perfil fiscal",
                "Carga",
                "Margem meta",
                "Preço final",
                "Margem real",
                "Markup",
                "Alertas",
            ]
        )
        self.pricing_table.setAlternatingRowColors(True)
        self.pricing_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.pricing_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pricing_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.pricing_table.verticalHeader().setVisible(False)
        self.pricing_table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.pricing_table.setWordWrap(False)
        self.pricing_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.pricing_table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.pricing_table.horizontalHeader().setMinimumSectionSize(72)
        self.pricing_table.doubleClicked.connect(self.edit_selected_product)
        layout.addWidget(self.pricing_table, 1)
        return page

    def _build_rules_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        self.ncm_management_tabs = QTabWidget()
        groups_page = QWidget()
        groups_layout = QVBoxLayout(groups_page)
        groups_layout.setContentsMargins(0, 8, 0, 0)
        group_actions = QHBoxLayout()
        new_group = QPushButton("Novo grupo")
        new_group.clicked.connect(self.add_group)
        edit_group = secondary_button("Editar grupo")
        edit_group.clicked.connect(self.edit_group)
        remove_group = QPushButton("Excluir grupo")
        remove_group.setProperty("danger", True)
        remove_group.clicked.connect(self.remove_group)
        group_actions.addWidget(new_group)
        group_actions.addWidget(edit_group)
        group_actions.addWidget(remove_group)
        group_actions.addStretch()
        self.groups_search = QLineEdit()
        self.groups_search.setPlaceholderText("Buscar grupo...")
        self.groups_search.setClearButtonEnabled(True)
        self.groups_search.setMaximumWidth(280)
        self.groups_search.textChanged.connect(
            lambda text: self.filter_table(self.groups_table, text)
        )
        group_actions.addWidget(self.groups_search)
        groups_layout.addLayout(group_actions)
        self.groups_table = QTableWidget(0, 5)
        self.groups_table.setHorizontalHeaderLabels(
            ["Grupo", "Lucro real", "Markup referência", "NCMs", "Descrição"]
        )
        self.groups_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.groups_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.groups_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.groups_table.verticalHeader().setVisible(False)
        self.groups_table.setAlternatingRowColors(True)
        self.groups_table.setWordWrap(False)
        self.groups_table.setColumnWidth(0, 260)
        self.groups_table.setColumnWidth(1, 110)
        self.groups_table.setColumnWidth(2, 140)
        self.groups_table.setColumnWidth(3, 80)
        self.groups_table.horizontalHeader().setStretchLastSection(True)
        self.groups_table.doubleClicked.connect(self.show_group_ncms)
        self.groups_columns_button = self._column_visibility_button(
            self.groups_table, "ncm_groups"
        )
        group_actions.addWidget(self.groups_columns_button)
        groups_layout.addWidget(self.groups_table, 1)

        rules_page = QWidget()
        rules_layout = QVBoxLayout(rules_page)
        rules_layout.setContentsMargins(0, 8, 0, 0)
        actions = QHBoxLayout()
        add = QPushButton("Nova regra")
        add.clicked.connect(self.add_rule)
        edit = secondary_button("Editar regra")
        edit.clicked.connect(self.edit_rule)
        remove = QPushButton("Excluir regra")
        remove.setProperty("danger", True)
        remove.clicked.connect(self.remove_rule)
        restore = secondary_button("Restaurar base padrão")
        restore.clicked.connect(self.restore_rules)
        actions.addWidget(add)
        actions.addWidget(edit)
        actions.addWidget(remove)
        actions.addStretch()
        self.rules_search = QLineEdit()
        self.rules_search.setPlaceholderText("Buscar por NCM, descrição ou grupo...")
        self.rules_search.setClearButtonEnabled(True)
        self.rules_search.setMaximumWidth(340)
        self.rules_search.textChanged.connect(
            lambda text: self.filter_table(self.rules_table, text)
        )
        actions.addWidget(self.rules_search)
        actions.addWidget(restore)
        rules_layout.addLayout(actions)
        self.rules_table = QTableWidget(0, 9)
        self.rules_table.setHorizontalHeaderLabels(
            [
                "NCM/prefixo",
                "Descrição",
                "Grupo comercial",
                "Perfil",
                "Margem",
                "Exceções",
                "Vigência",
                "Revisar",
                "Fonte",
            ]
        )
        self.rules_table.setAlternatingRowColors(True)
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rules_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.rules_table.setWordWrap(False)
        self.rules_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        for column, width in {
            0: 120,
            1: 270,
            2: 230,
            3: 220,
            4: 105,
            5: 180,
            6: 190,
            7: 90,
            8: 420,
        }.items():
            self.rules_table.setColumnWidth(column, width)
        self.rules_table.doubleClicked.connect(self.edit_rule)
        self.rules_columns_button = self._column_visibility_button(
            self.rules_table, "ncm_rules"
        )
        actions.addWidget(self.rules_columns_button)
        rules_layout.addWidget(self.rules_table, 1)

        self.ncm_management_tabs.addTab(groups_page, "Grupos comerciais")
        self.ncm_management_tabs.addTab(rules_page, "Regras e NCMs")
        try:
            saved_management_tab = int(
                self.app_settings.value("ncm/management_tab", 0)
            )
        except (TypeError, ValueError):
            saved_management_tab = 0
        self.ncm_management_tabs.setCurrentIndex(
            max(0, min(saved_management_tab, self.ncm_management_tabs.count() - 1))
        )
        self.ncm_management_tabs.currentChanged.connect(
            lambda index: self.app_settings.setValue("ncm/management_tab", index)
        )
        layout.addWidget(self.ncm_management_tabs, 1)
        return page

    @staticmethod
    def _percent_spin() -> QDoubleSpinBox:
        spin = NoWheelDoubleSpinBox()
        spin.setRange(0, 99.99)
        spin.setDecimals(2)
        spin.setSuffix("%")
        return spin

    def _build_profiles_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        actions = QHBoxLayout()
        add = QPushButton("Novo perfil")
        add.clicked.connect(self.add_profile)
        edit = secondary_button("Editar perfil")
        edit.clicked.connect(self.edit_profile)
        remove = QPushButton("Excluir perfil")
        remove.setProperty("danger", True)
        remove.clicked.connect(self.remove_profile)
        actions.addWidget(add)
        actions.addWidget(edit)
        actions.addWidget(remove)
        actions.addStretch()
        layout.addLayout(actions)
        self.profiles_table = QTableWidget(0, 7)
        self.profiles_table.setHorizontalHeaderLabels(
            ["Cor", "Perfil", "ID", "ICMS", "PIS/Cofins", "Adic. ICMS", "Descrição"]
        )
        self.profiles_table.setAlternatingRowColors(True)
        self.profiles_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.profiles_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.profiles_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.profiles_table.verticalHeader().setVisible(False)
        self.profiles_table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.profiles_table.setWordWrap(False)
        self.profiles_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        for column, width in {
            0: 90,
            1: 245,
            2: 245,
            3: 105,
            4: 115,
            5: 105,
            6: 390,
        }.items():
            self.profiles_table.setColumnWidth(column, width)
        self.profiles_table.doubleClicked.connect(self.edit_profile)
        self.profiles_columns_button = self._column_visibility_button(
            self.profiles_table, "tax_profiles"
        )
        actions.addWidget(self.profiles_columns_button)
        layout.addWidget(self.profiles_table, 1)
        return page

    def _build_settings_tab(self) -> QWidget:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 12, 0, 0)

        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        content = QWidget(objectName="scrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 0, 12, 12)
        layout.setSpacing(14)

        personalization_title = QLabel("Personalização", objectName="sectionTitle")
        layout.addWidget(personalization_title)
        personalization = QGridLayout()
        personalization.setHorizontalSpacing(24)
        personalization.setVerticalSpacing(12)
        personalization.setColumnStretch(0, 1)
        personalization.setColumnStretch(1, 1)

        self.theme_combo = NoWheelComboBox()
        self.theme_combo.addItem("Escuro", "dark")
        self.theme_combo.addItem("Mais escuro", "darker")
        self.theme_combo.addItem("Claro", "light")
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(self.theme_name))
        )
        self.theme_combo.currentIndexChanged.connect(
            lambda: self.apply_theme(str(self.theme_combo.currentData() or "dark"))
        )
        self.density_combo = NoWheelComboBox()
        self.density_combo.addItem("Compacta", "compact")
        self.density_combo.addItem("Confortável", "comfortable")
        self.density_combo.setCurrentIndex(
            max(0, self.density_combo.findData(self.density_name))
        )
        self.density_combo.currentIndexChanged.connect(
            lambda: self.apply_table_density(
                str(self.density_combo.currentData() or "compact")
            )
        )
        self.font_size_spin = NoWheelSpinBox()
        self.font_size_spin.setRange(8, 16)
        self.font_size_spin.setSuffix(" px")
        self.font_size_spin.setValue(self.font_size)
        self.font_size_spin.valueChanged.connect(self.apply_font_size)
        accent_widget = QWidget()
        accent_controls = QHBoxLayout()
        accent_controls.setContentsMargins(0, 0, 0, 0)
        self.color_preview = QLabel(objectName="colorPreview")
        self.color_preview.setFixedSize(34, 34)
        choose_color = secondary_button("Escolher cor")
        choose_color.clicked.connect(self.pick_accent_color)
        accent_controls.addWidget(self.color_preview)
        accent_controls.addWidget(choose_color)
        accent_controls.addStretch()
        accent_widget.setLayout(accent_controls)

        personalization.addWidget(
            self._settings_field("Tema da interface", self.theme_combo),
            0,
            0,
        )
        personalization.addWidget(
            self._settings_field(
                "Densidade das tabelas",
                self.density_combo,
            ),
            0,
            1,
        )
        personalization.addWidget(
            self._settings_field("Tamanho da fonte", self.font_size_spin),
            1,
            0,
        )
        personalization.addWidget(
            self._settings_field("Cor de destaque", accent_widget),
            1,
            1,
        )
        layout.addLayout(personalization)

        fiscal_title = QLabel("Parâmetros de cálculo", objectName="sectionTitle")
        layout.addWidget(fiscal_title)
        self.irpj = self._percent_spin()
        self.irpj_additional = self._percent_spin()
        self.irpj_additional.setToolTip(
            "Parâmetro demonstrativo. Configure o adicional de IRPJ quando "
            "de IRPJ for aplicável à apuração da empresa."
        )
        self.csll = self._percent_spin()
        self.card = self._percent_spin()
        self.delivery = self._percent_spin()
        self.delivery.setDecimals(6)
        self.other_variable = self._percent_spin()
        self.default_margin = self._percent_spin()
        self.default_profile = NoWheelComboBox()
        for profile in self.profiles:
            self.default_profile.addItem(profile.name, profile.id)
        self.price_endings = QLineEdit()
        self.allow_credit = QCheckBox("Descontar o crédito de ICMS informado na NF-e")

        calculation_grid = QGridLayout()
        calculation_grid.setHorizontalSpacing(24)
        calculation_grid.setVerticalSpacing(12)
        calculation_grid.setColumnStretch(0, 1)
        calculation_grid.setColumnStretch(1, 1)
        calculation_fields = [
            ("IRPJ", self.irpj, 0, 0),
            ("Margem padrão", self.default_margin, 0, 1),
            (
                "Adicional de IRPJ (quando aplicável)",
                self.irpj_additional,
                1,
                0,
            ),
            ("Perfil padrão sem regra", self.default_profile, 1, 1),
            ("CSLL", self.csll, 2, 0),
            ("Finais comerciais", self.price_endings, 2, 1),
            ("Taxa de cartão", self.card, 3, 0),
            ("Outras despesas variáveis", self.other_variable, 3, 1),
            ("Entrega", self.delivery, 4, 0),
        ]
        for label, control, row, column in calculation_fields:
            calculation_grid.addWidget(
                self._settings_field(label, control),
                row,
                column,
            )
        calculation_grid.addWidget(
            self.allow_credit,
            4,
            1,
            Qt.AlignmentFlag.AlignTop,
        )
        layout.addLayout(calculation_grid)

        buttons = QHBoxLayout()
        save = QPushButton("Salvar parâmetros")
        save.clicked.connect(self.save_settings)
        reset = secondary_button("Restaurar parâmetros iniciais")
        reset.clicked.connect(self.reset_settings)
        buttons.addWidget(save)
        buttons.addWidget(reset)
        buttons.addStretch()
        layout.addLayout(buttons)
        layout.addStretch()
        scroll.setWidget(content)
        page_layout.addWidget(scroll, 1)
        return page

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)

        body = QHBoxLayout()
        body.setSpacing(10)
        self.history_sidebar = QFrame(objectName="card")
        self.history_sidebar.setMinimumWidth(270)
        self.history_sidebar.setMaximumWidth(310)
        calendar_layout = QVBoxLayout(self.history_sidebar)
        calendar_layout.setContentsMargins(8, 8, 8, 8)
        calendar_layout.setSpacing(6)
        calendar_header = QHBoxLayout()
        calendar_title = QLabel("Data da listagem", objectName="sectionTitle")
        self.history_calendar_toggle = secondary_button("Recolher painel lateral")
        self.history_calendar_toggle.setCheckable(True)
        self.history_calendar_toggle.setToolTip(
            "Oculta ou mostra o painel lateral com calendário e XMLs importados."
        )
        self.history_calendar_toggle.clicked.connect(self.toggle_history_calendar)
        calendar_header.addWidget(calendar_title)
        calendar_header.addStretch()
        calendar_header.addWidget(self.history_calendar_toggle)
        calendar_layout.addLayout(calendar_header)
        self.history_calendar_section = QWidget()
        calendar_section_layout = QVBoxLayout(self.history_calendar_section)
        calendar_section_layout.setContentsMargins(0, 0, 0, 0)
        calendar_section_layout.setSpacing(6)
        self.history_calendar = QCalendarWidget()
        self.history_calendar.setGridVisible(True)
        self.history_calendar.setMaximumHeight(285)
        self.history_calendar.setToolTip(
            "Dias destacados possuem listagem. Vermelho indica cálculo ou conflito pendente."
        )
        self.history_calendar.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader
        )
        self.history_calendar.selectionChanged.connect(
            lambda: self.load_history_date(self.history_calendar.selectedDate())
        )
        calendar_section_layout.addWidget(self.history_calendar)
        calendar_layout.addWidget(self.history_calendar_section)
        body.addWidget(self.history_sidebar)

        details = QVBoxLayout()
        header = QHBoxLayout()
        self.history_date_label = QLabel(objectName="sectionTitle")
        self.history_status_label = QLabel()
        self.history_status_label.setProperty("muted", True)
        header.addWidget(self.history_date_label)
        header.addStretch()
        header.addWidget(self.history_calendar_toggle)
        header.addWidget(self.history_status_label)
        details.addLayout(header)

        actions = QHBoxLayout()
        self.history_link_button = QPushButton("Importar XMLs")
        self.history_link_button.clicked.connect(self.link_history_xmls)
        self.history_remove_document_button = secondary_button("Remover XML")
        self.history_remove_document_button.clicked.connect(
            self.remove_history_document
        )
        self.history_recalculate_button = secondary_button("Atualizar cálculos")
        self.history_recalculate_button.clicked.connect(
            self.recalculate_history_movement
        )
        self.history_resolve_button = secondary_button("Resolver conflito")
        self.history_resolve_button.clicked.connect(self.resolve_history_conflict)
        self.history_export_button = QPushButton("Exportar listagem")
        self.history_export_button.clicked.connect(self.export_history_movement)
        self.history_details_button = secondary_button("Detalhes do produto")
        self.history_details_button.setEnabled(False)
        self.history_details_button.clicked.connect(self.show_history_product_details)
        for button in (
            self.history_link_button,
            self.history_remove_document_button,
            self.history_recalculate_button,
            self.history_resolve_button,
            self.history_details_button,
            self.history_export_button,
        ):
            actions.addWidget(button)
        actions.addStretch()
        details.addLayout(actions)

        self.history_documents_title = QLabel("XMLs importados", objectName="sectionTitle")
        calendar_layout.addWidget(self.history_documents_title)
        self.history_documents_table = QTableWidget(0, 2)
        self.history_documents_table.setHorizontalHeaderLabels(
            [
                "Arquivo",
                "Importado em",
            ]
        )
        self.history_documents_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.history_documents_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.history_documents_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.history_documents_table.verticalHeader().setVisible(False)
        self.history_documents_table.setMinimumHeight(145)
        self.history_documents_table.horizontalHeader().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )
        self.history_documents_table.horizontalHeader().setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Fixed,
        )
        self.history_documents_table.setColumnWidth(1, 116)
        calendar_layout.addWidget(self.history_documents_table, 1)
        self.set_history_calendar_collapsed(
            str(self.app_settings.value("history/calendar_collapsed", "false")).lower()
            in ("1", "true", "yes")
        )

        self.history_items_table = QTableWidget(0, 8)
        self.history_items_table.setHorizontalHeaderLabels(
            [
                "Produto",
                "Código/GTIN",
                "NCM",
                "Custo atual",
                "Preço sugerido",
                "XML de origem",
                "Situação",
                "Alertas",
            ]
        )
        self.history_items_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.history_items_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.history_items_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.history_items_table.verticalHeader().setVisible(False)
        self.history_items_table.verticalHeader().setDefaultSectionSize(28)
        self.history_items_table.setAlternatingRowColors(True)
        self.history_items_table.setWordWrap(False)
        self.history_items_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.history_items_table.doubleClicked.connect(
            self.show_history_product_details
        )
        self.history_items_table.selectionModel().selectionChanged.connect(
            lambda: self.history_details_button.setEnabled(bool(self._selected_history_item_ids()))
        )
        self.history_items_table.setMinimumHeight(480)
        self.history_items_table.setVerticalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.history_items_table.horizontalHeader().setMinimumSectionSize(80)
        self.history_items_table.horizontalHeader().setStretchLastSection(True)
        for column, width in enumerate((280, 135, 100, 125, 130, 180, 145, 420)):
            self.history_items_table.setColumnWidth(column, width)
        self.history_columns_button = self._column_visibility_button(
            self.history_items_table, "daily_control_items"
        )
        actions.addWidget(self.history_columns_button)
        self.history_actions_layout = actions
        details.addWidget(self.history_items_table, 1)

        body.addLayout(details, 1)
        layout.addLayout(body, 1)
        return page

    def _build_legacy_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        note = QLabel(
            "A data de controle é escolhida por você. As datas de emissão dos XMLs "
            "ficam visíveis somente para auditoria e nunca movem documentos no calendário."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        body = QHBoxLayout()
        body.setSpacing(14)
        calendar_panel = QFrame()
        calendar_panel.setObjectName("card")
        calendar_panel.setMinimumWidth(330)
        calendar_panel.setMaximumWidth(390)
        calendar_layout = QVBoxLayout(calendar_panel)
        self.history_calendar = QCalendarWidget()
        self.history_calendar.setGridVisible(True)
        self.history_calendar.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader
        )
        self.history_calendar.selectionChanged.connect(
            lambda: self.load_history_date(self.history_calendar.selectedDate())
        )
        calendar_layout.addWidget(self.history_calendar)
        legend = QLabel(
            "Azul: XMLs vinculados  •  Amarelo: revisão pendente\n"
            "Verde: finalizado  •  Vermelho: erro ou conflito"
        )
        legend.setWordWrap(True)
        legend.setProperty("muted", True)
        calendar_layout.addWidget(legend)
        body.addWidget(calendar_panel)

        details = QVBoxLayout()
        header = QHBoxLayout()
        self.history_date_label = QLabel(objectName="sectionTitle")
        self.history_status_label = QLabel()
        self.history_status_label.setProperty("muted", True)
        header.addWidget(self.history_date_label)
        header.addStretch()
        header.addWidget(self.history_status_label)
        details.addLayout(header)

        metadata = QGridLayout()
        self.history_title = QLineEdit()
        self.history_title.setPlaceholderText("Ex.: Reajuste semanal")
        self.history_notes = QLineEdit()
        self.history_notes.setPlaceholderText(
            "Observação ou justificativa definida pelo usuário"
        )
        metadata.addWidget(QLabel("Título"), 0, 0)
        metadata.addWidget(self.history_title, 0, 1)
        metadata.addWidget(QLabel("Observação"), 1, 0)
        metadata.addWidget(self.history_notes, 1, 1)
        metadata.setColumnStretch(1, 1)
        details.addLayout(metadata)

        movement_actions = QHBoxLayout()
        self.history_save_button = QPushButton("Criar / salvar data")
        self.history_save_button.clicked.connect(self.save_history_movement)
        self.history_link_button = QPushButton("Vincular XMLs")
        self.history_link_button.clicked.connect(self.link_history_xmls)
        self.history_remove_document_button = secondary_button("Remover XML")
        self.history_remove_document_button.clicked.connect(
            self.remove_history_document
        )
        self.history_recalculate_button = secondary_button("Calcular sugestões")
        self.history_recalculate_button.clicked.connect(
            self.recalculate_history_movement
        )
        self.history_finalize_button = QPushButton("Finalizar data")
        self.history_finalize_button.clicked.connect(self.finalize_history_movement)
        self.history_export_button = secondary_button("Exportar relatório")
        self.history_export_button.clicked.connect(self.export_history_movement)
        self.history_reopen_button = secondary_button("Reabrir revisão")
        self.history_reopen_button.clicked.connect(self.reopen_history_movement)
        for button in (
            self.history_save_button,
            self.history_link_button,
            self.history_remove_document_button,
            self.history_recalculate_button,
            self.history_finalize_button,
            self.history_export_button,
            self.history_reopen_button,
        ):
            movement_actions.addWidget(button)
        movement_actions.addStretch()
        details.addLayout(movement_actions)

        xml_title = QLabel("XMLs vinculados", objectName="sectionTitle")
        details.addWidget(xml_title)
        self.history_documents_table = QTableWidget(0, 7)
        self.history_documents_table.setHorizontalHeaderLabels(
            [
                "Arquivo",
                "NF-e",
                "Fornecedor",
                "Emissão (informativa)",
                "Produtos",
                "Medicamentos",
                "Importado em",
            ]
        )
        self.history_documents_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.history_documents_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.history_documents_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.history_documents_table.verticalHeader().setVisible(False)
        self.history_documents_table.setMaximumHeight(190)
        self.history_documents_table.horizontalHeader().setStretchLastSection(True)
        details.addWidget(self.history_documents_table)

        price_actions = QHBoxLayout()
        self.history_resolve_button = secondary_button("Resolver conflito")
        self.history_resolve_button.clicked.connect(self.resolve_history_conflict)
        self.history_approve_selected_button = secondary_button(
            "Aprovar sugerido selecionado"
        )
        self.history_approve_selected_button.clicked.connect(
            self.approve_selected_history_suggestions
        )
        self.history_approve_all_button = QPushButton("Aprovar sugestões válidas")
        self.history_approve_all_button.clicked.connect(
            self.approve_all_history_suggestions
        )
        self.history_keep_button = secondary_button("Manter preço anterior")
        self.history_keep_button.clicked.connect(self.keep_history_previous_price)
        self.history_custom_button = secondary_button("Definir preço manual")
        self.history_custom_button.clicked.connect(self.set_history_custom_price)
        for button in (
            self.history_resolve_button,
            self.history_approve_selected_button,
            self.history_approve_all_button,
            self.history_keep_button,
            self.history_custom_button,
        ):
            price_actions.addWidget(button)
        price_actions.addStretch()
        details.addLayout(price_actions)

        self.history_items_table = QTableWidget(0, 14)
        self.history_items_table.setHorizontalHeaderLabels(
            [
                "Produto",
                "Código/GTIN",
                "NCM",
                "Identificação",
                "Custo anterior",
                "Novo custo",
                "Variação",
                "Preço anterior",
                "Sugerido",
                "Preço definido",
                "Decisão",
                "Perfil",
                "Situação",
                "Alertas",
            ]
        )
        self.history_items_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.history_items_table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.history_items_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.history_items_table.verticalHeader().setVisible(False)
        self.history_items_table.setAlternatingRowColors(True)
        self.history_items_table.horizontalHeader().setMinimumSectionSize(80)
        self.history_items_table.horizontalHeader().setStretchLastSection(True)
        self.history_items_table.doubleClicked.connect(
            self.set_history_custom_price
        )
        details.addWidget(self.history_items_table, 1)

        body.addLayout(details, 1)
        layout.addLayout(body, 1)
        return page

    @staticmethod
    def _settings_field(label: str, control: QWidget) -> QWidget:
        field = QWidget()
        field_layout = QVBoxLayout(field)
        field_layout.setContentsMargins(0, 0, 0, 0)
        field_layout.setSpacing(5)
        caption = QLabel(label)
        caption.setWordWrap(True)
        control.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        field_layout.addWidget(caption)
        field_layout.addWidget(control)
        return field

    def _build_actions(self) -> None:
        open_action = QAction("Importar NF-e", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.link_history_xmls)
        self.addAction(open_action)
        export_action = QAction("Exportar Excel", self)
        export_action.setShortcut(QKeySequence("Ctrl+E"))
        export_action.triggered.connect(self.export_current_view)
        self.addAction(export_action)
        delete_action = QAction("Remover", self)
        delete_action.setShortcut(QKeySequence.StandardKey.Delete)
        delete_action.triggered.connect(self.remove_current_selection)
        self.addAction(delete_action)
        view_action = QAction("Alternar visualização", self)
        view_action.setShortcut(QKeySequence("Ctrl+Shift+V"))
        view_action.triggered.connect(self.toggle_pricing_view)
        self.addAction(view_action)
        theme_action = QAction("Alternar tema", self)
        theme_action.setShortcut(QKeySequence("Ctrl+Shift+D"))
        theme_action.triggered.connect(self.toggle_theme)
        self.addAction(theme_action)
        calendar_action = QAction("Recolher ou mostrar calendário", self)
        calendar_action.setShortcut(QKeySequence("Ctrl+Shift+C"))
        calendar_action.triggered.connect(
            lambda: self.set_history_calendar_collapsed(
                not self.history_calendar_toggle.isChecked(), persist=True
            )
        )
        self.addAction(calendar_action)
        fullscreen_action = QAction("Alternar tela cheia", self)
        fullscreen_action.setShortcut(QKeySequence("F11"))
        fullscreen_action.triggered.connect(self.toggle_fullscreen)
        self.addAction(fullscreen_action)
        leave_fullscreen_action = QAction("Sair da tela cheia", self)
        leave_fullscreen_action.setShortcut(QKeySequence("Escape"))
        leave_fullscreen_action.triggered.connect(self.leave_fullscreen)
        self.addAction(leave_fullscreen_action)

    def export_current_view(self) -> None:
        current_page = self.tabs.currentWidget()
        if current_page is self.history_page:
            self.export_history_movement()
        elif current_page is self.manual_search_page and self.items:
            self.export_excel()

    def remove_current_selection(self) -> None:
        current_page = self.tabs.currentWidget()
        if current_page is self.history_page:
            self.remove_history_document()
        elif current_page is self.manual_search_page:
            self.remove_selected_products()

    @staticmethod
    def _contrast_text(background: QColor) -> QColor:
        return QColor(contrast_text_color(background))

    def pick_accent_color(self) -> None:
        selected = QColorDialog.getColor(
            QColor(self.accent_color),
            self,
            "Escolha a cor de destaque",
        )
        if selected.isValid():
            self.accent_color = selected.name().upper()
            self.apply_theme(self.theme_name)

    def apply_theme(self, theme: str, persist: bool = True) -> None:
        self.theme_name = theme if theme in THEMES else "dark"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(
                app_stylesheet(
                    self.theme_name,
                    self.accent_color,
                    self.font_size,
                )
            )
        if hasattr(self, "theme_combo"):
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(
                max(0, self.theme_combo.findData(self.theme_name))
            )
            self.theme_combo.blockSignals(False)
        if hasattr(self, "color_preview"):
            visible_accent = (
                mix_color(self.accent_color, "#FFFFFF", 0.28)
                if self.theme_name != "light"
                else self.accent_color
            )
            self.color_preview.setStyleSheet(
                f"background:{visible_accent};"
                f"border:4px solid {THEMES[self.theme_name]['selection']};"
                "border-radius:17px;"
            )
        if persist:
            self.app_settings.setValue("theme", self.theme_name)
            self.app_settings.setValue("accent_color", self.accent_color)
            self.app_settings.sync()
        if hasattr(self, "pricing_table"):
            self.refresh_pricing_table()
        if hasattr(self, "rules_table"):
            self.refresh_rules_table()
        if hasattr(self, "profiles_table"):
            self.refresh_profiles_table()

    def apply_font_size(self, font_size: int, persist: bool = True) -> None:
        self.font_size = max(8, min(16, int(font_size)))
        if hasattr(self, "font_size_spin"):
            self.font_size_spin.blockSignals(True)
            self.font_size_spin.setValue(self.font_size)
            self.font_size_spin.blockSignals(False)
        self.apply_theme(self.theme_name, persist=False)
        if persist:
            self.app_settings.setValue("font_size", self.font_size)
            self.app_settings.sync()

    def toggle_theme(self) -> None:
        cycle = {"dark": "darker", "darker": "light", "light": "dark"}
        self.apply_theme(cycle.get(self.theme_name, "dark"))

    def set_history_calendar_collapsed(
        self, collapsed: bool, persist: bool = False
    ) -> None:
        if not hasattr(self, "history_sidebar"):
            return
        self.history_sidebar.setVisible(not collapsed)
        self.history_calendar_toggle.setChecked(collapsed)
        self.history_calendar_toggle.setText(
            "Mostrar painel lateral" if collapsed else "Recolher painel lateral"
        )
        if persist:
            self.app_settings.setValue("history/calendar_collapsed", collapsed)
            self.app_settings.sync()

    def toggle_history_calendar(self) -> None:
        self.set_history_calendar_collapsed(
            self.history_calendar_toggle.isChecked(), persist=True
        )

    def toggle_fullscreen(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def leave_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()

    def apply_table_density(self, density: str, persist: bool = True) -> None:
        self.density_name = density if density in {"compact", "comfortable"} else "compact"
        row_height = 38 if self.density_name == "compact" else 48
        header_height = 54 if self.density_name == "compact" else 62
        for table_name in (
            "pricing_table",
            "groups_table",
            "rules_table",
            "profiles_table",
        ):
            table = getattr(self, table_name, None)
            if table is not None:
                table.verticalHeader().setDefaultSectionSize(row_height)
                table.horizontalHeader().setFixedHeight(header_height)
        if hasattr(self, "density_combo"):
            self.density_combo.blockSignals(True)
            self.density_combo.setCurrentIndex(
                max(0, self.density_combo.findData(self.density_name))
            )
            self.density_combo.blockSignals(False)
        if persist:
            self.app_settings.setValue("density", self.density_name)
            self.app_settings.sync()

    def apply_pricing_view(self, view: str, persist: bool = True) -> None:
        self.pricing_view_name = view if view in {"commercial", "fiscal"} else "commercial"
        if self.pricing_table.property("manualSearchResult"):
            header = self.pricing_table.horizontalHeader()
            for column in range(self.pricing_table.columnCount()):
                self.pricing_table.setColumnHidden(column, False)
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            if persist:
                self.app_settings.setValue("pricing_view", self.pricing_view_name)
                self.app_settings.sync()
            return
        commercial_columns = {0, 1, 2, 5, 6, 7, 8, 9, 10, 11}
        for column in range(self.pricing_table.columnCount()):
            self.pricing_table.setColumnHidden(
                column,
                self.pricing_view_name == "commercial"
                and column not in commercial_columns,
            )
        header = self.pricing_table.horizontalHeader()
        for column in range(self.pricing_table.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        if self.pricing_view_name == "commercial":
            self.pricing_table.horizontalHeaderItem(5).setText("Custo")
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            for column, width in {
                5: 145,
                9: 145,
                10: 125,
                11: 105,
            }.items():
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
                self.pricing_table.setColumnWidth(column, width)
        else:
            self.pricing_table.horizontalHeaderItem(5).setText("Custo líquido")
            widths = {
                0: 290,
                1: 105,
                2: 105,
                3: 130,
                4: 130,
                5: 130,
                6: 220,
                7: 100,
                8: 110,
                9: 125,
                10: 125,
                11: 110,
                12: 360,
            }
            for column, width in widths.items():
                self.pricing_table.setColumnWidth(column, width)
        if hasattr(self, "view_mode_combo"):
            self.view_mode_combo.blockSignals(True)
            self.view_mode_combo.setCurrentIndex(
                max(0, self.view_mode_combo.findData(self.pricing_view_name))
            )
            self.view_mode_combo.blockSignals(False)
        if persist:
            self.app_settings.setValue("pricing_view", self.pricing_view_name)
            self.app_settings.sync()

    def toggle_pricing_view(self) -> None:
        self.apply_pricing_view(
            "fiscal" if self.pricing_view_name == "commercial" else "commercial"
        )

    def _history_service(self) -> HistoryPricingService:
        return HistoryPricingService(
            self.history_repository,
            self.settings_model,
            self.profiles,
            self.rules,
        )

    @staticmethod
    def _history_status_text(status: str) -> str:
        return {
            "draft": "RASCUNHO",
            "review": "EM REVISÃO",
            "finalized": "FINALIZADO",
        }.get(status, status.upper())

    def refresh_history_calendar(self) -> None:
        for marked_date in self._history_marked_dates:
            self.history_calendar.setDateTextFormat(
                marked_date,
                QTextCharFormat(),
            )
        self._history_marked_dates = []
        stored_color = QColor("#5B9BD5")
        error_color = QColor("#C94C4C")
        for entry in self.history_repository.calendar_entries():
            marked_date = QDate.fromString(
                str(entry["control_date"]),
                "yyyy-MM-dd",
            )
            if not marked_date.isValid():
                continue
            if int(entry.get("invalid_count") or 0) or int(
                entry.get("conflict_count") or 0
            ):
                color = error_color
            else:
                color = stored_color
            cell_format = QTextCharFormat()
            cell_format.setBackground(color)
            cell_format.setForeground(
                QColor("#FFFFFF") if color.lightness() < 150 else QColor("#202124")
            )
            cell_format.setFontWeight(700)
            cell_format.setToolTip(
                f"{int(entry.get('document_count') or 0)} XML(s) | "
                f"{int(entry.get('item_count') or 0)} produto(s)"
            )
            self.history_calendar.setDateTextFormat(marked_date, cell_format)
            self._history_marked_dates.append(marked_date)

    def load_history_date(self, selected_date: QDate) -> None:
        if not hasattr(self, "history_date_label"):
            return
        control_date = selected_date.toString("yyyy-MM-dd")
        self.history_date_label.setText(
            f"Data de controle: {selected_date.toString('dd/MM/yyyy')}"
        )
        self.history_movement = self.history_repository.get_movement_by_date(
            control_date
        )
        if self.history_movement is None:
            self.history_status_label.setText("Nenhuma listagem armazenada")
        else:
            movement = self.history_movement
            documents = self.history_repository.list_documents(movement.id)
            items = self.history_repository.list_items(movement.id)
            self.history_status_label.setText(
                f"{len(documents)} XML(s) • {len(items)} produto(s)"
            )
        self.refresh_history_tables()
        self._update_history_controls()
        if self.history_items_table.rowCount():
            self.history_items_table.setCurrentCell(0, 0)
            self.history_items_table.selectRow(0)
            self.history_items_table.setFocus(Qt.FocusReason.OtherFocusReason)

    def _update_history_controls(self) -> None:
        movement = self.history_movement
        exists = movement is not None
        finalized = exists and movement.status == "finalized"
        editable = exists and not finalized
        has_items = bool(
            exists and self.history_repository.list_items(movement.id)
        )
        self.history_link_button.setEnabled(not finalized)
        self.history_remove_document_button.setEnabled(editable)
        self.history_recalculate_button.setEnabled(editable and has_items)
        self.history_resolve_button.setEnabled(editable and has_items)
        self.history_export_button.setEnabled(exists and has_items)

    def refresh_history_tables(self) -> None:
        movement = self.history_movement
        documents = (
            self.history_repository.list_documents(movement.id)
            if movement is not None
            else []
        )
        self.history_documents_table.setRowCount(len(documents))
        for row, document in enumerate(documents):
            imported_at = document.imported_at.replace("T", " ")
            values = [
                document.source_name,
                imported_at,
            ]
            details = (
                f"Arquivo: {document.source_name}\n"
                f"NF-e: {document.invoice_number or 'Não informada'}\n"
                f"Fornecedor: {document.emitter or 'Não informado'}\n"
                f"Emissão do XML: {document.issue_date or 'Não informada'}\n"
                f"Importado em: {imported_at}"
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(details)
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, document.id)
                self.history_documents_table.setItem(row, column, cell)

        items = (
            self.history_repository.list_items(movement.id)
            if movement is not None
            else []
        )
        document_by_id = {document.id: document for document in documents}
        self.history_items_table.setRowCount(len(items))
        for row, item in enumerate(items):
            suggested_price = (
                br_money(item.suggested_price)
                if item.suggested_price is not None
                else ""
            )
            if not item.calculation_valid:
                situation = "Cálculo inválido"
            elif item.conflict_pending:
                situation = "Resolver conflito"
            else:
                situation = "Calculado"
            document = document_by_id.get(item.document_id)
            values = [
                item.description,
                item.gtin or item.code,
                item.ncm,
                br_money(item.gross_unit_cost, 4),
                suggested_price,
                document.source_name if document is not None else "",
                situation,
                item.warnings,
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item.id)
                if column in {3, 4}:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                if column == 6:
                    color = (
                        QColor("#C94C4C")
                        if not item.calculation_valid or item.conflict_pending
                        else QColor("#70AD47")
                    )
                    cell.setBackground(color)
                    cell.setForeground(self._contrast_text(color))
                self.history_items_table.setItem(row, column, cell)
    def _refresh_legacy_history_tables(self) -> None:
        movement = self.history_movement
        documents = (
            self.history_repository.list_documents(movement.id)
            if movement is not None
            else []
        )
        self.history_documents_table.setRowCount(len(documents))
        for row, document in enumerate(documents):
            values = [
                document.source_name,
                document.invoice_number,
                document.emitter,
                document.issue_date or "Não informada",
                str(document.product_count),
                str(document.skipped_medicine_count),
                document.imported_at.replace("T", " "),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(
                    (
                        f"Data de emissão informativa: {document.issue_date or 'não informada'}\n"
                        f"Data de controle: {movement.control_date}"
                    )
                    if column == 3
                    else value
                )
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, document.id)
                self.history_documents_table.setItem(row, column, cell)

        items = (
            self.history_repository.list_items(movement.id)
            if movement is not None
            else []
        )
        profile_names = {profile.id: profile.name for profile in self.profiles}
        decisions = {
            "pending": "Pendente",
            "suggested": "Sugerido aprovado",
            "kept": "Preço anterior mantido",
            "custom": "Definido manualmente",
        }
        self.history_items_table.setRowCount(len(items))
        for row, item in enumerate(items):
            previous_cost = (
                br_money(item.previous_cost, 4)
                if item.previous_cost is not None
                else ""
            )
            previous_price = (
                br_money(item.previous_price)
                if item.previous_price is not None
                else ""
            )
            suggested_price = (
                br_money(item.suggested_price)
                if item.suggested_price is not None
                else ""
            )
            approved_price = (
                br_money(item.approved_price)
                if item.approved_price is not None
                else ""
            )
            if item.previous_cost not in (None, Decimal("0")):
                cost_variation = (
                    (item.gross_unit_cost - item.previous_cost)
                    / item.previous_cost
                    * Decimal("100")
                )
                variation = br_percent(cost_variation)
            else:
                variation = "Novo"
            if not item.calculation_valid:
                situation = "Cálculo inválido"
            elif item.conflict_pending:
                situation = "Conflito fiscal"
            elif item.decision == "pending":
                situation = "Aguardando decisão"
            else:
                situation = "Revisado"
            identifier = item.gtin or item.code
            values = [
                item.description,
                identifier,
                item.ncm,
                item.identity_basis,
                previous_cost,
                br_money(item.gross_unit_cost, 4),
                variation,
                previous_price,
                suggested_price,
                approved_price,
                decisions.get(item.decision, item.decision),
                profile_names.get(item.profile_id, item.profile_id),
                situation,
                item.warnings,
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item.id)
                if column in {4, 5, 6, 7, 8, 9}:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                if column == 12:
                    if not item.calculation_valid or item.conflict_pending:
                        color = QColor("#C94C4C")
                    elif item.decision == "pending":
                        color = QColor("#F4B183")
                    else:
                        color = QColor("#70AD47")
                    cell.setBackground(color)
                    cell.setForeground(self._contrast_text(color))
                if column == 13 and value:
                    color = QColor(
                        "#6B5318" if self.theme_name != "light" else "#FFF2CC"
                    )
                    cell.setBackground(color)
                    cell.setForeground(self._contrast_text(color))
                self.history_items_table.setItem(row, column, cell)

        for column, width in {
            0: 250,
            1: 130,
            2: 100,
            3: 190,
            4: 125,
            5: 125,
            6: 100,
            7: 125,
            8: 125,
            9: 125,
            10: 165,
            11: 190,
            12: 145,
            13: 360,
        }.items():
            self.history_items_table.setColumnWidth(column, width)

    def save_history_movement(self) -> None:
        control_date = self.history_calendar.selectedDate().toString("yyyy-MM-dd")
        existing = self.history_repository.get_movement_by_date(control_date)
        if existing is None:
            later_dates = self.history_repository.later_finalized_dates(control_date)
            if later_dates:
                answer = QMessageBox.question(
                    self,
                    "Data retroativa",
                    "Existem movimentações finalizadas depois desta data.\n\n"
                    "A nova movimentação não modificará automaticamente esses históricos. "
                    "Deseja criar a data de controle mesmo assim?",
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        try:
            movement = self.history_repository.save_movement(
                control_date,
                self.history_title.text(),
                self.history_notes.text(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Histórico", str(exc))
            return
        self.history_movement = movement
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        self.statusBar().showMessage("Data de controle salva pelo usuário.", 5000)

    def link_history_xmls(self) -> None:
        movement = self.history_movement
        control_date = self.history_calendar.selectedDate().toString("yyyy-MM-dd")
        if movement is not None and movement.status == "finalized":
            QMessageBox.warning(
                self,
                "Listagem protegida",
                "Esta data pertence a uma versão anterior finalizada e não pode "
                "receber novos XMLs.",
            )
            return
        filenames, _ = QFileDialog.getOpenFileNames(
            self,
            "Vincular XMLs à data de controle",
            str(Path.home()),
            "Arquivos XML (*.xml)",
        )
        if not filenames:
            return

        prepared = []
        errors: list[str] = []
        duplicates: list[str] = []
        for filename in filenames:
            path = Path(filename)
            try:
                content = path.read_bytes()
                file_hash = document_hash(content)
                invoice = parse_nfe_for_pricing(path)
                key = document_key(invoice.access_key, file_hash)
            except (OSError, ValueError) as exc:
                errors.append(f"{path.name}: {exc}")
                continue
            duplicate = self.history_repository.find_document(key)
            if duplicate is not None:
                duplicates.append(
                    f"{path.name}: já vinculado a "
                    f"{str(duplicate['control_date'])[8:10]}/"
                    f"{str(duplicate['control_date'])[5:7]}/"
                    f"{str(duplicate['control_date'])[:4]}"
                )
                continue
            prepared.append((path, invoice, file_hash, key))

        if not prepared:
            details = "\n".join((*duplicates, *errors))
            if hasattr(self, "daily_notice") and not self.daily_notice.isHidden():
                self.daily_notice.set_message(
                    "Nenhum XML importado",
                    "Confira o resultado da importação e selecione outro arquivo.",
                )
            QMessageBox.warning(
                self,
                "Nenhum XML disponível",
                details or "Nenhum XML válido foi selecionado.",
            )
            return

        preview = [
            f"Data da listagem: {control_date[8:10]}/"
            f"{control_date[5:7]}/{control_date[:4]}",
            "",
            f"{len(prepared)} XML(s) serão vinculados:",
        ]
        for path, invoice, _, _ in prepared[:12]:
            preview.append(
                f"• {path.name} | emissão {invoice.issue_date or 'não informada'} | "
                f"{len(invoice.products)} produto(s)"
            )
        if len(prepared) > 12:
            preview.append(f"• ... e mais {len(prepared) - 12} arquivo(s)")
        if duplicates:
            preview.extend(("", "Duplicados ignorados:", *duplicates[:8]))
        if errors:
            preview.extend(("", "Arquivos com erro:", *errors[:8]))
        preview.extend(
            (
                "",
                "As datas de emissão acima são apenas informativas.",
                "Confirma o vínculo com a data escolhida no calendário?",
            )
        )
        answer = QMessageBox.question(
            self,
            "Confirmar vínculo dos XMLs",
            "\n".join(preview),
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        if movement is None:
            try:
                movement = self.history_repository.save_movement(control_date)
            except ValueError as exc:
                QMessageBox.warning(self, "Controle diário", str(exc))
                return
            self.history_movement = movement

        linked = 0
        save_errors: list[str] = []
        for path, invoice, file_hash, key in prepared:
            try:
                self.history_repository.add_document(
                    movement.id,
                    document_key_value=key,
                    access_key=invoice.access_key,
                    file_hash=file_hash,
                    source_name=path.name,
                    source_path=str(path),
                    invoice_number=invoice.number,
                    emitter=invoice.emitter,
                    emitter_tax_id=invoice.emitter_tax_id,
                    issue_date=invoice.issue_date,
                    skipped_medicine_count=len(invoice.skipped_medicines),
                    items=invoice.products,
                )
                linked += 1
            except ValueError as exc:
                save_errors.append(f"{path.name}: {exc}")
        summary = None
        if linked:
            try:
                summary = self._history_service().recalculate_movement(movement.id)
            except ValueError as exc:
                save_errors.append(f"Cálculo da listagem: {exc}")
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        message = f"{linked} XML(s) importado(s) e armazenado(s) nesta data."
        if summary is not None:
            message += (
                f"\n{summary.valid_count} preço(s) calculado(s)"
                f" e {summary.conflict_count} conflito(s) pendente(s)."
            )
        if save_errors:
            message += "\n\nFalhas:\n" + "\n".join(save_errors)
            QMessageBox.warning(self, "Vínculo concluído com alertas", message)
        else:
            QMessageBox.information(self, "XMLs vinculados", message)

    def _selected_history_document_id(self) -> int | None:
        rows = self.history_documents_table.selectionModel().selectedRows()
        if not rows:
            return None
        cell = self.history_documents_table.item(rows[0].row(), 0)
        return int(cell.data(Qt.ItemDataRole.UserRole)) if cell is not None else None

    def _selected_history_item_ids(self) -> list[int]:
        rows = self.history_items_table.selectionModel().selectedRows()
        result: list[int] = []
        for index in rows:
            cell = self.history_items_table.item(index.row(), 0)
            if cell is not None:
                result.append(int(cell.data(Qt.ItemDataRole.UserRole)))
        return result

    def show_history_product_details(self, *_args) -> None:
        item_ids = self._selected_history_item_ids()
        if not item_ids:
            return
        item = self.history_repository.get_item(item_ids[0])
        if item is None:
            QMessageBox.warning(
                self, "Produto não encontrado", "O produto não está mais nesta listagem."
            )
            self.refresh_history_tables()
            return
        documents = (
            self.history_repository.list_documents(item.movement_id)
            if self.history_movement is not None
            else []
        )
        document = next(
            (entry for entry in documents if entry.id == item.document_id), None
        )
        profile_names = {profile.id: profile.name for profile in self.profiles}
        group_names = {group.id: group.name for group in self.groups}
        matches = matching_rules(item.ncm, self.rules)
        rule = self._rule_for_item(
            ProductPricingInput(ncm=item.ncm, profile_id=item.profile_id),
            matches,
        )
        dialog = HistoryProductDetailsDialog(
            item,
            document,
            profile_names.get(item.profile_id, item.profile_id or "Perfil padrão"),
            group_names.get(rule.group_id, "Sem grupo") if rule is not None else "Sem grupo",
            self,
        )
        dialog.exec()

    def remove_history_document(self) -> None:
        document_id = self._selected_history_document_id()
        if document_id is None:
            QMessageBox.information(
                self,
                "Selecione um XML",
                "Selecione o XML que deseja desvincular.",
            )
            return
        row = self.history_documents_table.currentRow()
        filename = self.history_documents_table.item(row, 0).text()
        answer = QMessageBox.question(
            self,
            "Remover XML",
            f"Remover “{filename}” e seus produtos da listagem deste dia?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.history_repository.delete_document(document_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Histórico", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        movement = self.history_movement
        if movement is not None and self.history_repository.list_items(movement.id):
            QMessageBox.information(
                self,
                "Listagem alterada",
                "Use “Atualizar cálculos” para recalcular os produtos restantes.",
            )

    def recalculate_history_movement(self) -> None:
        movement = self.history_movement
        if movement is None:
            return
        answer = QMessageBox.question(
            self,
            "Atualizar cálculos",
            "Atualizar a listagem desta data usando os parâmetros e regras atuais?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            summary = self._history_service().recalculate_movement(movement.id)
        except ValueError as exc:
            QMessageBox.warning(self, "Falha no cálculo", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        QMessageBox.information(
            self,
            "Listagem atualizada",
            f"{summary.valid_count} preço(s) calculado(s).\n"
            f"{summary.conflict_count} conflito(s) fiscal(is).\n"
            f"{summary.invalid_count} cálculo(s) inválido(s).",
        )

    def resolve_history_conflict(self) -> None:
        selected = self._selected_history_item_ids()
        if not selected:
            return
        item = self.history_repository.get_item(selected[0])
        if item is None:
            return
        candidates = self._top_matching_rules(matching_rules(item.ncm, self.rules))
        if len({rule.profile_id for rule in candidates}) <= 1:
            QMessageBox.information(
                self,
                "Sem conflito",
                "O item selecionado não possui classes fiscais conflitantes.",
            )
            return
        pricing_input = ProductPricingInput(
            code=item.code,
            gtin=item.gtin,
            description=item.description,
            ncm=item.ncm,
            gross_unit_cost=item.gross_unit_cost,
            profile_id=item.profile_id,
        )
        dialog = FiscalConflictDialog(
            pricing_input,
            candidates,
            self.profiles,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._history_service().resolve_conflict(
                item.id,
                dialog.selected_profile_id(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Conflito fiscal", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())

    def approve_selected_history_suggestions(self) -> None:
        item_ids = self._selected_history_item_ids()
        if not item_ids:
            return
        answer = QMessageBox.question(
            self,
            "Aprovar preços sugeridos",
            f"Aprovar o preço sugerido de {len(item_ids)} item(ns) selecionado(s)?\n\n"
            "Itens inválidos ou com conflito permanecerão pendentes.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        approved = self._history_service().approve_suggested(item_ids)
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        self.statusBar().showMessage(f"{approved} preço(s) aprovado(s).", 5000)

    def approve_all_history_suggestions(self) -> None:
        movement = self.history_movement
        if movement is None:
            return
        eligible = [
            item.id
            for item in self.history_repository.list_items(movement.id)
            if item.calculation_valid
            and not item.conflict_pending
            and item.suggested_price is not None
            and item.decision == "pending"
        ]
        if not eligible:
            QMessageBox.information(
                self,
                "Nenhum preço elegível",
                "Não há sugestões válidas aguardando aprovação.",
            )
            return
        answer = QMessageBox.question(
            self,
            "Aprovação em lote",
            f"Aprovar explicitamente {len(eligible)} preço(s) sugerido(s)?\n\n"
            "Esta ação não inclui conflitos ou cálculos inválidos.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        approved = self._history_service().approve_suggested(eligible)
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        self.statusBar().showMessage(f"{approved} preço(s) aprovado(s).", 5000)

    def keep_history_previous_price(self) -> None:
        selected = self._selected_history_item_ids()
        if not selected:
            return
        item = self.history_repository.get_item(selected[0])
        if item is None or item.previous_price is None:
            QMessageBox.information(
                self,
                "Sem preço anterior",
                "Este produto ainda não possui preço finalizado anterior.",
            )
            return
        answer = QMessageBox.question(
            self,
            "Manter preço anterior",
            f"Manter {br_money(item.previous_price)} para “{item.description}”?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._history_service().keep_previous(item.id)
        except ValueError as exc:
            QMessageBox.warning(self, "Histórico", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())

    def set_history_custom_price(self, *_args) -> None:
        selected = self._selected_history_item_ids()
        if not selected:
            return
        item = self.history_repository.get_item(selected[0])
        if item is None:
            return
        if not item.calculation_valid or item.conflict_pending:
            QMessageBox.warning(
                self,
                "Item pendente",
                "Resolva o cálculo e o conflito fiscal antes de definir o preço.",
            )
            return
        initial = item.approved_price or item.suggested_price or item.previous_price or Decimal("0")
        price, accepted = QInputDialog.getDouble(
            self,
            "Definir preço manualmente",
            f"Preço aplicado para “{item.description}”:",
            float(initial),
            0,
            999999999,
            2,
        )
        if not accepted:
            return
        try:
            self._history_service().set_custom_price(
                item.id,
                Decimal(str(price)),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Histórico", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())

    def finalize_history_movement(self) -> None:
        movement = self.history_movement
        if movement is None:
            return
        readiness = self.history_repository.readiness(movement.id)
        if (
            readiness["invalid_count"]
            or readiness["conflict_count"]
            or readiness["pending_count"]
            or readiness["inconsistent_count"]
        ):
            QMessageBox.warning(
                self,
                "Revisão incompleta",
                f"Cálculos inválidos: {readiness['invalid_count']}\n"
                f"Conflitos fiscais: {readiness['conflict_count']}\n"
                f"Preços sem decisão: {readiness['pending_count']}\n\n"
                f"Produtos com preços divergentes: "
                f"{readiness['inconsistent_count']}\n\n"
                "A finalização só é liberada após decisões explícitas.",
            )
            return
        later_dates = self.history_repository.later_finalized_dates(
            movement.control_date
        )
        warning = (
            "\n\nExistem datas posteriores já finalizadas. Elas não serão "
            "recalculadas automaticamente."
            if later_dates
            else ""
        )
        answer = QMessageBox.question(
            self,
            "Finalizar data de controle",
            f"Finalizar {movement.control_date[8:10]}/"
            f"{movement.control_date[5:7]}/{movement.control_date[:4]}?\n\n"
            "Os preços definidos passarão a ser referência para datas futuras."
            f"{warning}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.history_repository.finalize(movement.id)
        except ValueError as exc:
            QMessageBox.warning(self, "Não foi possível finalizar", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())
        QMessageBox.information(
            self,
            "Data finalizada",
            "O histórico foi finalizado e preservado como referência.",
        )

    def reopen_history_movement(self) -> None:
        movement = self.history_movement
        if movement is None or movement.status != "finalized":
            return
        later_dates = self.history_repository.later_finalized_dates(
            movement.control_date
        )
        later_warning = (
            f"\n\nHá {len(later_dates)} data(s) posterior(es) finalizada(s). "
            "Elas não serão modificadas automaticamente."
            if later_dates
            else ""
        )
        answer = QMessageBox.question(
            self,
            "Reabrir movimentação",
            "Reabrir esta data criará uma nova revisão e manterá o evento anterior "
            f"na auditoria.{later_warning}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.history_repository.reopen(movement.id)
        except ValueError as exc:
            QMessageBox.warning(self, "Histórico", str(exc))
            return
        self.refresh_history_calendar()
        self.load_history_date(self.history_calendar.selectedDate())

    def export_history_movement(self) -> None:
        movement = self.history_movement
        if movement is None:
            return
        suggested = (
            APP_DIR
            / "Saidas"
            / f"listagem_precos_{movement.control_date}.xlsx"
        )
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar relatório da data de controle",
            str(suggested),
            "Planilha Excel (*.xlsx)",
        )
        if not filename:
            return
        if not filename.lower().endswith(".xlsx"):
            filename += ".xlsx"
        try:
            export_history_report(
                filename,
                movement,
                self.history_repository.list_documents(movement.id),
                self.history_repository.list_items(movement.id),
                {profile.id: profile.name for profile in self.profiles},
                self.history_repository.events(movement.id),
            )
        except HistoryExportError as exc:
            QMessageBox.critical(self, "Falha ao exportar", str(exc))
            return
        QMessageBox.information(
            self,
            "Relatório gerado",
            f"O relatório da data de controle foi salvo em:\n{filename}",
        )

    def _profile_for_item(self, item: ProductPricingInput, rule: NcmRule | None) -> TaxProfile:
        profile_id = (
            item.profile_id
            or (rule.profile_id if rule else "")
            or self.settings_model.default_profile_id
        )
        profile = next((item for item in self.profiles if item.id == profile_id), None)
        return profile or self.profiles[0]

    @staticmethod
    def _top_matching_rules(matches: list[NcmRule]) -> list[NcmRule]:
        if not matches:
            return []
        top_length = len(matches[0].pattern)
        return [rule for rule in matches if len(rule.pattern) == top_length]

    def _rule_for_item(
        self,
        item: ProductPricingInput,
        matches: list[NcmRule],
    ) -> NcmRule | None:
        top_matches = self._top_matching_rules(matches)
        if item.profile_id:
            selected = next(
                (
                    rule
                    for rule in top_matches
                    if rule.profile_id == item.profile_id
                ),
                None,
            )
            if selected is not None:
                return selected
        return top_matches[0] if top_matches else None

    def recalculate(self) -> None:
        calculated: list[PricingResult] = []
        self.unresolved_conflicts = {}
        self.invalid_calculations = set()
        for row, item in enumerate(self.items):
            matches = matching_rules(item.ncm, self.rules)
            top_matches = self._top_matching_rules(matches)
            top_profiles = {match.profile_id for match in top_matches}
            has_conflict = len(top_profiles) > 1
            if has_conflict and not item.profile_id:
                saved_profile = self.fiscal_resolutions.get(
                    product_resolution_key(item.ncm, item.description),
                    "",
                )
                if saved_profile in top_profiles:
                    item.profile_id = saved_profile
            rule = self._rule_for_item(item, matches)
            profile = self._profile_for_item(item, rule)
            try:
                result = calculate_price(
                    item,
                    profile,
                    self.settings_model,
                    rule,
                )
                if has_conflict:
                    if item.profile_id:
                        result = replace(
                            result,
                            warnings=result.warnings
                            + ("Classe fiscal conflitante confirmada manualmente.",),
                        )
                    else:
                        self.unresolved_conflicts[row] = top_matches
                        result = replace(
                            result,
                            warnings=result.warnings
                            + (
                                "PENDÊNCIA: NCM com classes fiscais conflitantes. "
                                "Confirme a classe antes de exportar.",
                            ),
                        )
                calculated.append(result)
            except ValueError as exc:
                self.invalid_calculations.add(row)
                calculated.append(
                    PricingResult(
                        rule=rule,
                        profile=profile,
                        gross_unit_cost=item.gross_unit_cost,
                        icms_credit_unit=Decimal("0"),
                        net_unit_cost=unit_cost(item.gross_unit_cost),
                        target_margin_pct=(
                            item.target_margin_pct
                            if item.target_margin_pct is not None
                            else rule.target_margin_pct
                            if rule is not None
                            else self.settings_model.default_margin_pct
                        ),
                        variable_burden_pct=Decimal("0"),
                        pricing_divisor=Decimal("1"),
                        calculated_price=Decimal("0"),
                        suggested_price=Decimal("0"),
                        actual_margin_pct=Decimal("0"),
                        unit_profit=Decimal("0"),
                        warnings=(f"Cálculo inválido: {exc}",),
                    )
                )
        self.results = calculated
        self.refresh_pricing_table()

    def refresh_pricing_table(self) -> None:
        self.pricing_table.setRowCount(len(self.items))
        if self.pricing_table.property("manualSearchResult"):
            by_price = bool(self.items and self.items[0].sale_price is not None)
            self.pricing_table.horizontalHeaderItem(3).setText(
                "Preço de venda" if by_price else "Preço sugerido"
            )
        group_names = {group.id: group.name for group in self.groups}
        for row, (item, result) in enumerate(zip(self.items, self.results)):
            group_name = group_names.get(
                result.rule.group_id if result.rule is not None else "",
                "Sem categoria",
            )
            alerts = " | ".join(
                part for part in (item.notes, *result.warnings) if part
            )
            if self.pricing_table.property("manualSearchResult"):
                values = [
                    item.ncm,
                    br_money(result.gross_unit_cost),
                    br_percent(result.actual_margin_pct),
                    br_money(result.suggested_price),
                    br_percent(result.markup_pct),
                    group_name,
                    result.profile.name,
                    br_percent(result.variable_burden_pct),
                ]
            else:
                values = [
                    item.description,
                    group_name,
                    item.ncm,
                    br_money(result.gross_unit_cost, 4),
                    br_money(result.icms_credit_unit, 4),
                    br_money(result.net_unit_cost, 4),
                    result.profile.name,
                    br_percent(result.variable_burden_pct),
                    br_percent(result.target_margin_pct) if result.target_margin_pct is not None else "",
                    br_money(result.suggested_price),
                    br_percent(result.actual_margin_pct),
                    br_percent(result.markup_pct),
                    alerts,
                ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                if self.pricing_table.property("manualSearchResult"):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                elif col in {3, 4, 5, 7, 8, 9, 10, 11}:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                profile_column = 6
                if col == profile_column:
                    profile_color = QColor(result.profile.color)
                    cell.setBackground(profile_color)
                    cell.setForeground(self._contrast_text(profile_color))
                markup_column = (
                    4 if self.pricing_table.property("manualSearchResult") else 11
                )
                if col == markup_column:
                    cell.setToolTip(
                        "Markup percentual = "
                        "(multiplicador da formação do preço − 1) × 100: "
                        f"{value}"
                    )
                if not self.pricing_table.property("manualSearchResult") and col == 12 and value:
                    alert_color = QColor(
                        "#6B5318" if self.theme_name == "dark" else "#FFF2CC"
                    )
                    cell.setBackground(alert_color)
                    cell.setForeground(self._contrast_text(alert_color))
                self.pricing_table.setItem(row, col, cell)
        can_export = (
            bool(self.items)
            and not self.unresolved_conflicts
            and not self.invalid_calculations
        )
        if hasattr(self, "export_button"):
            self.export_button.setEnabled(can_export)
            self.export_button.setToolTip(
                ""
                if can_export
                else (
                    "Corrija todos os cálculos inválidos antes de exportar."
                    if self.invalid_calculations
                    else "Confirme todas as classes fiscais conflitantes antes de exportar."
                    if self.items
                    else ""
                )
            )
        if hasattr(self, "edit_button"):
            self.edit_button.setEnabled(bool(self.items))
        if hasattr(self, "remove_button"):
            self.remove_button.setEnabled(bool(self.items))
        if hasattr(self, "resolve_conflict_button"):
            self.resolve_conflict_button.setEnabled(
                any(self._conflict_candidates(row) for row in range(len(self.items)))
            )
        if hasattr(self, "product_count"):
            self.product_count.setText(f"{len(self.items)}\nprodutos")
        if hasattr(self, "pricing_status_badge"):
            if self.unresolved_conflicts:
                badge_text = f"{len(self.unresolved_conflicts)} CONFLITO(S)"
                ready = False
            elif self.items:
                badge_text = "PRONTO PARA EXPORTAR"
                ready = True
            else:
                badge_text = "SEM PRODUTOS"
                ready = False
            self.pricing_status_badge.setText(badge_text)
            self.pricing_status_badge.setProperty("ready", ready)
            self.pricing_status_badge.style().unpolish(self.pricing_status_badge)
            self.pricing_status_badge.style().polish(self.pricing_status_badge)
        self.statusBar().showMessage(
            (
                f"{len(self.items)} produto(s) carregado(s) | "
                f"{len(self.unresolved_conflicts)} conflito(s) fiscal(is) pendente(s)"
                if self.unresolved_conflicts
                else f"{len(self.items)} produto(s) carregado(s)"
            ),
            5000,
        )

    def clear_manual_cost(self) -> None:
        self.manual_cost.setValue(0)
        self.manual_cost.setFocus()
        self.manual_cost.selectAll()

    def refresh_manual_tax(self, profile_id: str = "") -> None:
        summary = manual_tax_summary(
            self.manual_ncm.text(), self.rules, self.profiles,
            self.settings_model.default_profile_id, profile_id,
        )
        self.manual_tax.setText(summary)
        self.manual_tax.setVisible(bool(summary))

    def clear_manual_search(self) -> None:
        self.manual_ncm.clear()
        self.manual_cost.setValue(0)
        self.manual_margin.clear()
        self.manual_sale_price.clear()
        self.items = []
        self.results = []
        self.unresolved_conflicts = {}
        self.invalid_calculations = set()
        self.refresh_pricing_table()
        self.manual_ncm.setFocus()

    def clear_judicial_medicine(self) -> None:
        self.judicial_medicine_cost.setValue(0)
        for margin in self.judicial_price_labels:
            self.judicial_price_labels[margin].setText("R$ —")
            self.judicial_profit_labels[margin].setText("Lucro unitário: —")
            self.judicial_markup_labels[margin].setText("Markup: —")
        self.judicial_medicine_cost.setFocus()

    def calculate_judicial_medicine(self) -> None:
        if self.judicial_medicine_cost.value() <= 0:
            QMessageBox.warning(
                self,
                "Custo obrigatório",
                "Informe um custo do medicamento com ST maior que zero.",
            )
            self.judicial_medicine_cost.setFocus()
            return

        try:
            suggestions = calculate_judicial_medicine_suggestions(
                str(self.judicial_medicine_cost.value()),
                self.settings_model,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Parâmetros incompatíveis", str(exc))
            return
        self.judicial_burden_label.setText(
            "Encargos sobre a venda: "
            f"{br_percent(global_variable_burden_pct(self.settings_model))}"
        )
        for suggestion in suggestions:
            self.judicial_price_labels[suggestion.margin_pct].setText(
                br_money(suggestion.suggested_price)
            )
            self.judicial_profit_labels[suggestion.margin_pct].setText(
                f"Lucro unitário: {br_money(suggestion.profit_amount)}"
            )
            self.judicial_markup_labels[suggestion.margin_pct].setText(
                f"Markup: {br_percent(suggestion.markup_pct)}"
            )
        self.statusBar().showMessage(
            "Três sugestões calculadas; confira o teto PMVG vigente.",
            5000,
        )

    def run_manual_search(self) -> None:
        try:
            item = manual_pricing_input(
                self.manual_ncm.text(), str(self.manual_cost.value()),
                self.manual_margin.text(), self.manual_sale_price.text(),
            )
        except (ValueError, ArithmeticError) as exc:
            QMessageBox.warning(self, "Pesquisa por NCM", str(exc))
            return
        matches = matching_rules(item.ncm, self.rules)
        top_matches = self._top_matching_rules(matches)
        top_profiles = {rule.profile_id for rule in top_matches}
        if len(top_profiles) > 1:
            dialog = FiscalConflictDialog(item, top_matches, self.profiles, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            item.profile_id = dialog.selected_profile_id()
        rule = self._rule_for_item(item, matches)
        profile = self._profile_for_item(item, rule)
        try:
            result = calculate_price(item, profile, self.settings_model, rule)
        except (ValueError, ArithmeticError) as exc:
            QMessageBox.warning(self, "Cálculo inválido", str(exc))
            return
        self.items = [item]
        self.results = [result]
        self.unresolved_conflicts = {}
        self.invalid_calculations = set()
        self.refresh_pricing_table()
        self.refresh_manual_tax(item.profile_id)
        group_names = {group.id: group.name for group in self.groups}
        group_name = (
            group_names.get(rule.group_id, "Sem categoria")
            if rule is not None
            else "Sem categoria"
        )
        self.history_repository.save_manual_search(
            description=item.description,
            ncm=item.ncm,
            gross_unit_cost=result.gross_unit_cost,
            icms_credit_unit=result.icms_credit_unit,
            group_name=group_name,
            profile_name=result.profile.name,
            target_margin_pct=result.target_margin_pct,
            custom_margin=item.target_margin_pct is not None,
            variable_burden_pct=result.variable_burden_pct,
            suggested_price=result.suggested_price,
            actual_margin_pct=result.actual_margin_pct,
            markup_pct=result.markup_pct,
            warnings=" | ".join(result.warnings),
        )
        self.statusBar().showMessage(
            f"{group_name} | Margem real: {br_percent(result.actual_margin_pct)}"
            if item.sale_price is not None
            else f"{group_name} | Preço sugerido: {br_money(result.suggested_price)}",
            8000,
        )

    def import_xmls(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Selecionar NF-e",
            str(Path.home()),
            "Arquivos XML (*.xml)",
        )
        if not files:
            return
        imported = 0
        skipped_medicines = []
        errors: list[str] = []
        for filename in files:
            try:
                invoice = parse_nfe_for_pricing(filename)
                self.items.extend(invoice.products)
                imported += len(invoice.products)
                skipped_medicines.extend(invoice.skipped_medicines)
            except ValueError as exc:
                errors.append(str(exc))
        self.recalculate()
        self.prompt_unresolved_conflicts()
        message = f"{imported} produto(s) não medicamento(s) importado(s)."
        if skipped_medicines:
            message += (
                f"\n\n{len(skipped_medicines)} medicamento(s) ignorado(s). "
                "Nenhuma margem foi aplicada a esses itens."
            )
            details: list[str] = []
            for medicine in skipped_medicines[:8]:
                pmc = (
                    f" | PMC {br_money(medicine.pmc)}"
                    if medicine.pmc is not None
                    else " | PMC não informado"
                )
                details.append(
                    f"• {medicine.description or medicine.code} "
                    f"| NCM {medicine.ncm or 'não informado'}{pmc}"
                )
            message += "\n" + "\n".join(details)
            if len(skipped_medicines) > len(details):
                message += (
                    f"\n• ... e mais {len(skipped_medicines) - len(details)} medicamento(s)."
                )
        if errors:
            message += "\n\nFalhas:\n" + "\n".join(errors)
            QMessageBox.warning(self, "Importação concluída com alertas", message)
        else:
            QMessageBox.information(self, "Importação concluída", message)

    def add_manual_product(self) -> None:
        dialog = ProductDialog(self.profiles, self.settings_model, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.items.append(dialog.product())
            self.recalculate()
            self.pricing_table.selectRow(len(self.items) - 1)
            self.prompt_unresolved_conflicts()

    def selected_product_row(self) -> int:
        rows = sorted({index.row() for index in self.pricing_table.selectedIndexes()})
        return rows[0] if rows else -1

    def _conflict_candidates(self, row: int) -> list[NcmRule]:
        if row < 0 or row >= len(self.items):
            return []
        top_matches = self._top_matching_rules(
            matching_rules(self.items[row].ncm, self.rules)
        )
        return (
            top_matches
            if len({rule.profile_id for rule in top_matches}) > 1
            else []
        )

    def _save_item_fiscal_resolution(
        self,
        row: int,
        profile_id: str,
    ) -> None:
        item = self.items[row]
        item.profile_id = profile_id
        key = product_resolution_key(item.ncm, item.description)
        self.repository.save_resolution(key, profile_id)
        self.fiscal_resolutions[key] = profile_id

    def resolve_selected_conflict(self) -> None:
        row = self.selected_product_row()
        candidates = self._conflict_candidates(row)
        if not candidates:
            row = next(iter(self.unresolved_conflicts), -1)
            candidates = self._conflict_candidates(row)
        if not candidates:
            row = next(
                (
                    index
                    for index in range(len(self.items))
                    if self._conflict_candidates(index)
                ),
                -1,
            )
            candidates = self._conflict_candidates(row)
        if row < 0 or not candidates:
            QMessageBox.information(
                self,
                "Classes fiscais",
                "Não há produto com classes fiscais conflitantes.",
            )
            return
        dialog = FiscalConflictDialog(
            self.items[row],
            candidates,
            self.profiles,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._save_item_fiscal_resolution(row, dialog.selected_profile_id())
        self.recalculate()
        self.pricing_table.selectRow(row)

    def prompt_unresolved_conflicts(self) -> None:
        while self.unresolved_conflicts:
            row = next(iter(self.unresolved_conflicts))
            self.pricing_table.selectRow(row)
            dialog = FiscalConflictDialog(
                self.items[row],
                self.unresolved_conflicts[row],
                self.profiles,
                self,
            )
            if dialog.exec() != QDialog.DialogCode.Accepted:
                QMessageBox.warning(
                    self,
                    "Classe fiscal pendente",
                    "O produto permanecerá na primeira classe encontrada apenas para "
                    "visualização. Confirme a classe fiscal antes de exportar.",
                )
                return
            self._save_item_fiscal_resolution(row, dialog.selected_profile_id())
            self.recalculate()

    def edit_selected_product(self) -> None:
        row = self.selected_product_row()
        if row < 0:
            return
        current = self.items[row]
        dialog = ProductDialog(
            self.profiles, self.settings_model, item=current, parent=self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.items[row] = dialog.product(current)
            candidates = self._conflict_candidates(row)
            if candidates and self.items[row].profile_id:
                self._save_item_fiscal_resolution(row, self.items[row].profile_id)
            self.recalculate()
            self.pricing_table.selectRow(row)

    def remove_selected_products(self) -> None:
        rows = sorted(
            {index.row() for index in self.pricing_table.selectedIndexes()},
            reverse=True,
        )
        if not rows:
            return
        for row in rows:
            del self.items[row]
        self.recalculate()

    def export_excel(self) -> None:
        if not self.items:
            return
        if self.invalid_calculations:
            QMessageBox.warning(
                self,
                "Cálculo inválido",
                "Corrija os produtos com cálculo inválido antes de exportar.",
            )
            return
        if self.unresolved_conflicts:
            QMessageBox.warning(
                self,
                "Classe fiscal pendente",
                "Confirme as classes fiscais conflitantes antes de exportar a planilha.",
            )
            self.resolve_selected_conflict()
            return
        suggested = APP_DIR / "Saidas" / "precos_sugeridos.xlsx"
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Salvar análise de preços",
            str(suggested),
            "Planilha Excel (*.xlsx)",
        )
        if not filename:
            return
        if not filename.lower().endswith(".xlsx"):
            filename += ".xlsx"
        try:
            export_pricing_workbook(
                filename,
                [
                    ExportRow(item, result)
                    for item, result in zip(self.items, self.results)
                ],
                self.settings_model,
                self.profiles,
                self.rules,
            )
        except (OSError, PermissionError, FileCreateError) as exc:
            QMessageBox.critical(self, "Falha ao exportar", str(exc))
            return
        QMessageBox.information(
            self,
            "Planilha gerada",
            f"A análise foi salva em:\n{filename}",
        )

    @staticmethod
    def filter_table(table: QTableWidget, text: str) -> None:
        query = text.casefold().strip()
        for row in range(table.rowCount()):
            content = " ".join(
                table.item(row, column).text()
                for column in range(table.columnCount())
                if table.item(row, column) is not None
            ).casefold()
            table.setRowHidden(row, bool(query) and query not in content)

    def refresh_groups_table(self) -> None:
        counts: dict[str, int] = {}
        for rule in self.rules:
            counts[rule.group_id] = counts.get(rule.group_id, 0) + 1
        self.groups_table.setRowCount(len(self.groups))
        for row, group in enumerate(self.groups):
            values = [
                group.name,
                br_percent(group.target_margin_pct),
                br_percent(group.reference_markup_pct),
                str(counts.get(group.id, 0)),
                group.description,
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                self.groups_table.setItem(row, column, cell)
        if hasattr(self, "groups_search"):
            self.filter_table(self.groups_table, self.groups_search.text())

    def selected_group_row(self) -> int:
        rows = self.groups_table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def add_group(self) -> None:
        dialog = GroupDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        group = dialog.group_value()
        if any(existing.id == group.id for existing in self.groups):
            QMessageBox.warning(self, "Grupo duplicado", "Esse identificador já existe.")
            return
        self.groups.append(group)
        self.repository.save_groups(self.groups)
        self.refresh_groups_table()

    def show_group_ncms(self, *_args) -> None:
        row = self.selected_group_row()
        if row < 0:
            return
        GroupNcmsDialog(
            self.groups[row], self.rules, self.profiles, self
        ).exec()

    def edit_group(self) -> None:
        row = self.selected_group_row()
        if row < 0:
            return
        dialog = GroupDialog(self.groups[row], self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.groups[row] = dialog.group_value()
        self.repository.save_groups(self.groups)
        self.rules = self.repository.load_rules()
        self.refresh_groups_table()
        self.refresh_rules_table()
        self.recalculate()

    def remove_group(self) -> None:
        row = self.selected_group_row()
        if row < 0:
            return
        group = self.groups[row]
        if any(rule.group_id == group.id for rule in self.rules):
            QMessageBox.warning(
                self,
                "Grupo em uso",
                "Reclassifique os NCMs deste grupo antes de excluí-lo.",
            )
            return
        if QMessageBox.question(
            self, "Excluir grupo", f"Excluir o grupo {group.name}?"
        ) != QMessageBox.StandardButton.Yes:
            return
        del self.groups[row]
        self.repository.save_groups(self.groups)
        self.refresh_groups_table()

    def refresh_rules_table(self) -> None:
        profile_names = {profile.id: profile.name for profile in self.profiles}
        group_names = {group.id: group.name for group in self.groups}
        self.rules_table.setRowCount(len(self.rules))
        if hasattr(self, "rules_count"):
            self.rules_count.setText(f"{len(self.rules)}\nregras")
        for row, rule in enumerate(self.rules):
            values = [
                rule.pattern,
                rule.description,
                group_names.get(rule.group_id, "Sem grupo"),
                profile_names.get(rule.profile_id, rule.profile_id),
                br_percent(rule.target_margin_pct),
                ", ".join(rule.exclusions),
                " a ".join(filter(None, (rule.effective_from, rule.effective_to))),
                "SIM" if rule.review_required else "NÃO",
                rule.source,
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                if col == 7 and rule.review_required:
                    review_color = QColor(
                        "#6B5318" if self.theme_name == "dark" else "#FFF2CC"
                    )
                    cell.setBackground(review_color)
                    cell.setForeground(self._contrast_text(review_color))
                self.rules_table.setItem(row, col, cell)
        if hasattr(self, "rules_search"):
            self.filter_table(self.rules_table, self.rules_search.text())

    def selected_rule_row(self) -> int:
        rows = self.rules_table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def add_rule(self) -> None:
        dialog = RuleDialog(self.profiles, self.groups, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.rules.append(dialog.rule())
            self.repository.save_rules(self.rules)
            self.rules = self.repository.load_rules()
            self.refresh_groups_table()
            self.refresh_rules_table()
            self.recalculate()

    def edit_rule(self) -> None:
        row = self.selected_rule_row()
        if row < 0:
            return
        dialog = RuleDialog(self.profiles, self.groups, self.rules[row], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.rules[row] = dialog.rule()
            self.repository.save_rules(self.rules)
            self.rules = self.repository.load_rules()
            self.refresh_groups_table()
            self.refresh_rules_table()
            self.recalculate()

    def remove_rule(self) -> None:
        row = self.selected_rule_row()
        if row < 0:
            return
        answer = QMessageBox.question(
            self,
            "Excluir regra",
            f"Excluir a regra {self.rules[row].pattern}?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        del self.rules[row]
        self.repository.save_rules(self.rules)
        self.refresh_groups_table()
        self.refresh_rules_table()
        self.recalculate()

    def restore_rules(self) -> None:
        answer = QMessageBox.question(
            self,
            "Restaurar regras",
            "Substituir as regras atuais pelo catálogo demonstrativo padrão?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.repository.reset_rules_from_spreadsheet_base()
        self.rules = self.repository.load_rules()
        self.refresh_groups_table()
        self.refresh_rules_table()
        self.recalculate()

    def refresh_profiles_table(self) -> None:
        self.profiles_table.setRowCount(len(self.profiles))
        if hasattr(self, "profiles_count"):
            self.profiles_count.setText(f"{len(self.profiles)}\nperfis")
        for row, profile in enumerate(self.profiles):
            values = [
                profile.color,
                profile.name,
                profile.id,
                br_percent(profile.icms_pct),
                br_percent(profile.pis_cofins_pct),
                br_percent(profile.ampara_pct),
                profile.description,
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                if col == 0:
                    profile_color = QColor(profile.color)
                    cell.setBackground(profile_color)
                    cell.setForeground(self._contrast_text(profile_color))
                self.profiles_table.setItem(row, col, cell)

    def selected_profile_row(self) -> int:
        rows = self.profiles_table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def _reload_default_profile_combo(self) -> None:
        current_id = self.settings_model.default_profile_id
        self.default_profile.clear()
        for profile in self.profiles:
            self.default_profile.addItem(profile.name, profile.id)
        self.default_profile.setCurrentIndex(
            max(0, self.default_profile.findData(current_id))
        )

    def add_profile(self) -> None:
        dialog = ProfileDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_profile = dialog.profile()
        if any(profile.id == new_profile.id for profile in self.profiles):
            QMessageBox.warning(self, "Perfil duplicado", "Esse identificador já existe.")
            return
        self.profiles.append(new_profile)
        self.repository.save_profiles(self.profiles)
        self.refresh_profiles_table()
        self._reload_default_profile_combo()
        self.refresh_rules_table()
        self.recalculate()

    def edit_profile(self) -> None:
        row = self.selected_profile_row()
        if row < 0:
            return
        dialog = ProfileDialog(self.profiles[row], self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.profiles[row] = dialog.profile()
        self.repository.save_profiles(self.profiles)
        self.refresh_profiles_table()
        self._reload_default_profile_combo()
        self.refresh_rules_table()
        self.recalculate()

    def remove_profile(self) -> None:
        row = self.selected_profile_row()
        if row < 0:
            return
        profile = self.profiles[row]
        linked = (
            any(rule.profile_id == profile.id for rule in self.rules)
            or self.settings_model.default_profile_id == profile.id
            or any(item.profile_id == profile.id for item in self.items)
        )
        if linked:
            QMessageBox.warning(
                self,
                "Perfil em uso",
                "Troque primeiro as regras, o perfil padrão e os produtos que usam este perfil.",
            )
            return
        if (
            QMessageBox.question(
                self, "Excluir perfil", f"Excluir o perfil '{profile.name}'?"
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        del self.profiles[row]
        self.repository.save_profiles(self.profiles)
        self.refresh_profiles_table()
        self._reload_default_profile_combo()

    def load_settings_form(self) -> None:
        settings = self.settings_model
        self._reload_default_profile_combo()
        self.irpj.setValue(float(settings.irpj_pct))
        self.irpj_additional.setValue(float(settings.irpj_additional_pct))
        self.csll.setValue(float(settings.csll_pct))
        self.card.setValue(float(settings.card_pct))
        self.delivery.setValue(float(settings.delivery_pct))
        self.other_variable.setValue(float(settings.other_variable_pct))
        self.default_margin.setValue(float(settings.default_margin_pct))
        self.default_profile.setCurrentIndex(
            max(0, self.default_profile.findData(settings.default_profile_id))
        )
        self.price_endings.setText(
            "; ".join(str(value).replace(".", ",") for value in settings.price_endings)
        )
        self.allow_credit.setChecked(settings.allow_icms_credit)

    def save_settings(self) -> None:
        try:
            endings = tuple(
                decimal_value(part.strip())
                for part in self.price_endings.text().replace("/", ";").split(";")
                if part.strip()
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Finais inválidos", str(exc))
            return
        if not endings or any(value < 0 or value >= 1 for value in endings):
            QMessageBox.warning(
                self,
                "Finais inválidos",
                "Informe finais entre 0,00 e 0,99, separados por ponto e vírgula.",
            )
            return
        candidate_settings = CompanySettings.from_dict(
            {
                "irpj_pct": self.irpj.value(),
                "irpj_additional_pct": self.irpj_additional.value(),
                "csll_pct": self.csll.value(),
                "card_pct": self.card.value(),
                "delivery_pct": self.delivery.value(),
                "other_variable_pct": self.other_variable.value(),
                "default_margin_pct": self.default_margin.value(),
                "default_profile_id": self.default_profile.currentData(),
                "price_endings": endings,
                "allow_icms_credit": self.allow_credit.isChecked(),
            }
        )
        global_burden = global_variable_burden_pct(candidate_settings)
        profile_by_id = {profile.id: profile for profile in self.profiles}
        impossible: list[str] = []
        judicial_total = global_burden + max(JUDICIAL_MEDICINE_MARGINS)
        if judicial_total >= 100:
            impossible.append(
                "Orçamento judicial de 20%: soma de "
                f"{br_percent(judicial_total)}"
            )
        default_profile = profile_by_id.get(candidate_settings.default_profile_id)
        if default_profile is not None:
            total = (
                global_burden
                + default_profile.icms_pct
                + default_profile.pis_cofins_pct
                + default_profile.ampara_pct
                + candidate_settings.default_margin_pct
            )
            if total >= 100:
                impossible.append(
                    f"Perfil padrão sem regra: soma de {br_percent(total)}"
                )
        for rule in self.rules:
            profile = profile_by_id.get(rule.profile_id)
            if profile is None:
                continue
            total = (
                global_burden
                + profile.icms_pct
                + profile.pis_cofins_pct
                + profile.ampara_pct
                + rule.target_margin_pct
            )
            if total >= 100:
                impossible.append(
                    f"Regra {rule.pattern}: soma de {br_percent(total)}"
                )
        if impossible:
            QMessageBox.warning(
                self,
                "Parâmetros incompatíveis",
                "Os parâmetros não foram salvos porque produziriam cálculos "
                "impossíveis:\n\n"
                + "\n".join(impossible[:8]),
            )
            return
        self.settings_model = candidate_settings
        self.repository.save_settings(self.settings_model)
        self.recalculate()
        QMessageBox.information(self, "Parâmetros", "Parâmetros salvos.")

    def reset_settings(self) -> None:
        self.settings_model = CompanySettings()
        self.repository.save_settings(self.settings_model)
        self.load_settings_form()
        self.recalculate()

    def closeEvent(self, event) -> None:
        self._save_tab_order()
        if self.pricing_table.property("manualSearchResult"):
            self.app_settings.setValue(
                "columns/ncm_search_widths",
                [self.pricing_table.columnWidth(column)
                 for column in range(self.pricing_table.columnCount())],
            )
        self.app_settings.setValue("geometry", self.saveGeometry())
        self.app_settings.setValue("theme", self.theme_name)
        self.app_settings.setValue("accent_color", self.accent_color)
        self.app_settings.setValue("pricing_view", self.pricing_view_name)
        self.app_settings.setValue("density", self.density_name)
        self.app_settings.setValue("font_size", self.font_size)
        self.app_settings.setValue("current_page", self.tabs.currentIndex())
        self.app_settings.sync()
        super().closeEvent(event)


def main() -> int:
    configure_windows_taskbar_identity()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Precificador de Produtos")
    app.setApplicationDisplayName("Precificador de Produtos")
    app.setOrganizationName("Plataforma Administrativa")
    if APP_ICON.exists():
        app.setWindowIcon(QIcon(str(APP_ICON)))
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
