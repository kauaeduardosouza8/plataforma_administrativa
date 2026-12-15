"""
PBMS Tracker — Settings Page (Ajustes de Interface)
Visual personalization screen with instant real-time theme switching (light/dark),
accent color customization, font scaling (8-20pt), and SQLite persistence.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.models import AppSettings
from plataforma_admin.legado.pbms.app.repositories import SettingsRepository
from plataforma_admin.legado.pbms.ui.theme import ThemeManager, normalize_hex_color, derive_accent_shades


ACCENT_PRESETS = [
    ("#D1DFEA", "Azul Neutro (Minimalista)"),
    ("#2563EB", "Azul Royal"),
    ("#10B981", "Verde Esmeralda"),
    ("#7C3AED", "Roxo Violeta"),
    ("#D97706", "Âmbar / Laranja"),
    ("#E11D48", "Vermelho Rubi"),
    ("#0F766E", "Azul Petróleo"),
]


class SettingsPage(QWidget):
    """
    Settings view (R4).
    Enables live dynamic customization of:
    - Light / Dark theme mode
    - Accent highlight color
    - Global font size scaling (8-20pt)
    Persists configuration across application restarts via SettingsRepository.
    """

    settings_applied = Signal(str, str, int)  # (theme, accent, font_size)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        settings_repo: Optional[SettingsRepository] = None,
    ):
        super().__init__(parent)
        self.conn = conn or (settings_repo.conn if settings_repo else get_connection())
        self.settings_repo = settings_repo or SettingsRepository(self.conn)

        # Load persisted settings
        self._current_settings = self.settings_repo.get_app_settings()

        self._setup_ui()
        self._sync_ui_with_settings()

    def _setup_ui(self) -> None:
        from PySide6.QtWidgets import QScrollArea
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        content = QWidget()
        content.setObjectName("settingsContent")
        scroll.setWidget(content)
        outer_layout.addWidget(scroll)
        main_layout = QVBoxLayout(content)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(20)

        # Header Title
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title_label = QLabel("Configurações de Interface", self)
        title_label.setStyleSheet("font-size: 16pt; font-weight: bold;")
        subtitle_label = QLabel(
            "Personalize o tema visual, cor de destaque e tamanho de fonte em tempo real.", self
        )
        subtitle_label.setStyleSheet("font-size: 9.5pt; color: #8B949E;")
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        main_layout.addLayout(title_box)

        # 1. Theme Mode Group
        theme_group = QGroupBox("Tema Visual (Modo Claro / Escuro)", self)
        theme_layout = QVBoxLayout(theme_group)
        theme_layout.setSpacing(10)

        theme_desc = QLabel("Selecione a paleta de cores principal do aplicativo:", self)
        theme_layout.addWidget(theme_desc)

        self.theme_btn_group = QButtonGroup(self)

        radio_row = QHBoxLayout()
        radio_row.setSpacing(24)

        self.dark_radio = QRadioButton("Tema Escuro (Padrão Minimalista)", theme_group)
        self.light_radio = QRadioButton("Tema Claro", theme_group)

        self.theme_btn_group.addButton(self.dark_radio, 2)
        self.theme_btn_group.addButton(self.light_radio, 1)

        self.dark_radio.toggled.connect(self._on_theme_toggled)

        radio_row.addWidget(self.dark_radio)
        radio_row.addWidget(self.light_radio)
        radio_row.addStretch()
        theme_layout.addLayout(radio_row)

        main_layout.addWidget(theme_group)

        # 2. Accent Color Group
        accent_group = QGroupBox("Cor de Destaque", self)
        accent_layout = QVBoxLayout(accent_group)
        accent_layout.setSpacing(12)

        accent_desc = QLabel("Escolha a cor aplicada aos botões primários e elementos destacados:", self)
        accent_layout.addWidget(accent_desc)

        from PySide6.QtWidgets import QGridLayout
        preset_layout = QGridLayout()
        preset_layout.setSpacing(10)

        self.preset_buttons = []
        for index, (hex_code, name) in enumerate(ACCENT_PRESETS):
            btn = QPushButton(name, accent_group)
            btn.setToolTip(f"{name} ({hex_code})")
            btn.setStyleSheet(
                f"background-color: {hex_code}; color: {derive_accent_shades(hex_code)['ACCENT_TEXT']}; font-weight: 600; min-height: 32px; border-radius: 4px;"
            )
            # Bind specific hex_code
            btn.clicked.connect(self._create_accent_handler(hex_code))
            preset_layout.addWidget(btn, index // 3, index % 3)
            self.preset_buttons.append(btn)

        accent_layout.addLayout(preset_layout)

        # Custom color row
        custom_row = QHBoxLayout()
        custom_row.setSpacing(12)

        self.custom_color_btn = QPushButton("Selecionar Cor Personalizada...", accent_group)
        self.custom_color_btn.clicked.connect(self._open_color_picker)
        custom_row.addWidget(self.custom_color_btn)

        self.swatch_preview = QFrame(accent_group)
        self.swatch_preview.setFixedSize(36, 26)
        self.swatch_preview.setFrameShape(QFrame.Shape.Box)
        self._update_swatch_color(self._current_settings.accent_color)
        custom_row.addWidget(self.swatch_preview)

        self.swatch_label = QLabel(self._current_settings.accent_color, accent_group)
        self.swatch_label.setStyleSheet("font-family: monospace; font-weight: bold;")
        custom_row.addWidget(self.swatch_label)

        custom_row.addStretch()
        accent_layout.addLayout(custom_row)

        main_layout.addWidget(accent_group)

        # 3. Font Size Scaling Group
        font_group = QGroupBox("Escala de Tamanho de Fonte (8 a 20 pt)", self)
        font_layout = QVBoxLayout(font_group)
        font_layout.setSpacing(12)

        font_desc = QLabel("Ajuste a escala tipográfica de textos e tabelas da aplicação:", self)
        font_layout.addWidget(font_desc)

        scale_row = QHBoxLayout()
        scale_row.setSpacing(16)

        min_lbl = QLabel("8 pt", font_group)
        min_lbl.setProperty("class", "text-muted")
        scale_row.addWidget(min_lbl)

        self.font_slider = QSlider(Qt.Orientation.Horizontal, font_group)
        self.font_slider.setRange(8, 20)
        self.font_slider.setValue(self._current_settings.font_size)
        self.font_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.font_slider.setTickInterval(1)
        scale_row.addWidget(self.font_slider, 1)

        max_lbl = QLabel("20 pt", font_group)
        max_lbl.setProperty("class", "text-muted")
        scale_row.addWidget(max_lbl)

        self.font_spin = QSpinBox(font_group)
        self.font_spin.setRange(8, 20)
        self.font_spin.setSuffix(" pt")
        self.font_spin.setValue(self._current_settings.font_size)
        scale_row.addWidget(self.font_spin)

        # Synchronize slider and spinbox
        self.font_slider.valueChanged.connect(self.font_spin.setValue)
        self.font_spin.valueChanged.connect(self.font_slider.setValue)
        self.font_spin.valueChanged.connect(self._on_font_size_changed)

        font_layout.addLayout(scale_row)

        # Sample preview text
        self.preview_sample = QLabel(
            "Exemplo: Medicamento XYZ 50mg — R$ 24,90 (Texto de demonstração)", font_group
        )
        self.preview_sample.setStyleSheet("padding: 8px; border: 1px dashed #CBD5E1; border-radius: 4px;")
        font_layout.addWidget(self.preview_sample)

        main_layout.addWidget(font_group)

        # 4. Action Buttons & Defaults
        bottom_row = QHBoxLayout()

        self.reset_btn = QPushButton("Restaurar Padrões", self)
        self.reset_btn.setToolTip("Restaurar tema claro, azul padrão e fonte 10pt")
        self.reset_btn.clicked.connect(self.reset_defaults)
        bottom_row.addWidget(self.reset_btn)

        bottom_row.addStretch()

        self.feedback_label = QLabel("", self)
        self.feedback_label.setProperty("class", "text-muted")
        bottom_row.addWidget(self.feedback_label)

        main_layout.addLayout(bottom_row)
        main_layout.addStretch()

    def _sync_ui_with_settings(self) -> None:
        """Updates UI control states to reflect current persisted settings."""
        self.dark_radio.blockSignals(True)
        self.light_radio.blockSignals(True)
        if self._current_settings.theme == "dark":
            self.dark_radio.setChecked(True)
        else:
            self.light_radio.setChecked(True)
        self.dark_radio.blockSignals(False)
        self.light_radio.blockSignals(False)

        self._update_swatch_color(self._current_settings.accent_color)
        self.font_spin.setValue(self._current_settings.font_size)

    def _update_swatch_color(self, hex_code: str) -> None:
        norm = normalize_hex_color(hex_code, ThemeManager.DEFAULT_ACCENT)
        self.swatch_preview.setStyleSheet(f"background-color: {norm}; border-radius: 4px; border: 1px solid #94A3B8;")
        if hasattr(self, "swatch_label"):
            self.swatch_label.setText(norm)

    def _create_accent_handler(self, hex_code: str):
        return lambda: self.set_accent_color(hex_code)

    def _on_theme_toggled(self, checked: bool = False) -> None:
        new_theme = "dark" if self.dark_radio.isChecked() else "light"
        self.set_theme(new_theme)

    def _on_font_size_changed(self, val: int) -> None:
        self.set_font_size(val)

    def _open_color_picker(self) -> None:
        initial = QColor(self._current_settings.accent_color)
        chosen = QColorDialog.getColor(initial, self, "Selecionar Cor de Destaque")
        if chosen.isValid():
            self.set_accent_color(chosen.name().upper())

    def set_theme(self, theme_name: str) -> None:
        """Applies theme dynamically and persists to database."""
        theme_key = "dark" if theme_name.lower() == "dark" else "light"
        self._current_settings.theme = theme_key
        self._sync_ui_with_settings()
        self._apply_and_persist()

    def set_accent_color(self, hex_code: str) -> None:
        """Applies accent color dynamically and persists to database."""
        norm = normalize_hex_color(hex_code, ThemeManager.DEFAULT_ACCENT)
        self._current_settings.accent_color = norm
        self._update_swatch_color(norm)
        self._apply_and_persist()

    def set_font_size(self, size_pt: int) -> None:
        """Applies font size dynamically and persists to database."""
        clamped = ThemeManager.clamp_font_size(size_pt)
        self._current_settings.font_size = clamped
        self.font_spin.blockSignals(True)
        self.font_slider.blockSignals(True)
        self.font_spin.setValue(clamped)
        self.font_slider.setValue(clamped)
        self.font_spin.blockSignals(False)
        self.font_slider.blockSignals(False)
        self._apply_and_persist()

    def _apply_and_persist(self) -> None:
        """Compiles QSS, applies to QApplication, and writes to SQLite."""
        # 1. Apply in real-time via ThemeManager
        ThemeManager.apply_theme(
            theme_name=self._current_settings.theme,
            accent_hex=self._current_settings.accent_color,
            font_size_pt=self._current_settings.font_size,
        )

        # 2. Persist to SQLite
        self.settings_repo.save_all({
            "theme": self._current_settings.theme,
            "accent_color": self._current_settings.accent_color,
            "font_size": self._current_settings.font_size,
        }, commit=True)

        # 3. Emit signal
        self.settings_applied.emit(
            self._current_settings.theme,
            self._current_settings.accent_color,
            self._current_settings.font_size,
        )

        self.feedback_label.setText("Configurações salvas e aplicadas.")

    def reset_defaults(self) -> None:
        """Restores default visual settings: light theme, #1976D2 accent, 10pt font."""
        self._current_settings.theme = ThemeManager.DEFAULT_THEME
        self._current_settings.accent_color = ThemeManager.DEFAULT_ACCENT
        self._current_settings.font_size = ThemeManager.DEFAULT_FONT_SIZE

        self._sync_ui_with_settings()
        self._apply_and_persist()

        QMessageBox.information(
            self,
            "Padrões Restaurados",
            "As configurações visuais foram restauradas para os padrões originais.",
        )

    def get_current_settings(self) -> AppSettings:
        return self._current_settings
