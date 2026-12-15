"""
ui/config_view.py - Settings, Theme Customization & Online Backup View
Sistema de Controle de Compras Convênios Corporativos
"""

import os
from pathlib import Path
from typing import Optional, Union

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QFrame,
    QApplication,
)
from PySide6.QtCore import Qt

import plataforma_admin.legado.convenios.services as services
from plataforma_admin.legado.convenios.ui.theme import build_stylesheet, ACCENT_PALETTES


class ConfigView(QWidget):
    """
    Configuration screen for visual preferences (Theme, Accent Color)
    and 1-click safe live SQLite database backup.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.db_path = db_path

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        # Title
        title_label = QLabel("Configurações & Backup do Sistema")
        title_label.setProperty("heading", "true")
        layout.addWidget(title_label)

        # Card 1: Appearance & Theme
        theme_card = QFrame(self)
        theme_card.setProperty("card", "true")
        theme_layout = QVBoxLayout(theme_card)
        theme_layout.setSpacing(12)

        lbl_theme_section = QLabel("Aparência e Personalização Visual")
        lbl_theme_section.setStyleSheet("font-weight: 700; font-size: 14px;")
        theme_layout.addWidget(lbl_theme_section)

        # Theme mode
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Modo de Tema:"))
        self.theme_combo = QComboBox(self)
        self.theme_combo.addItem("Claro", "claro")
        self.theme_combo.addItem("Escuro", "escuro")
        self.theme_combo.currentIndexChanged.connect(self._aplicar_tema)
        mode_row.addWidget(self.theme_combo)
        mode_row.addStretch()
        theme_layout.addLayout(mode_row)

        # Accent color
        accent_row = QHBoxLayout()
        accent_row.addWidget(QLabel("Cor de Destaque:"))
        self.accent_combo = QComboBox(self)
        for key, p in ACCENT_PALETTES.items():
            self.accent_combo.addItem(p["name"], key)
        self.accent_combo.currentIndexChanged.connect(self._aplicar_tema)
        accent_row.addWidget(self.accent_combo)
        accent_row.addStretch()
        theme_layout.addLayout(accent_row)

        layout.addWidget(theme_card)

        # Card 2: 1-Click SQLite Online Backup
        backup_card = QFrame(self)
        backup_card.setProperty("card", "true")
        backup_layout = QVBoxLayout(backup_card)
        backup_layout.setSpacing(12)

        lbl_backup_section = QLabel("Cópia de Segurança do Banco de Dados (Backup)")
        lbl_backup_section.setStyleSheet("font-weight: 700; font-size: 14px;")
        backup_layout.addWidget(lbl_backup_section)

        lbl_desc = QLabel(
            "Gera uma cópia completa, consistente e íntegra do banco de dados SQLite "
            "com verificação automática de integridade (PRAGMA integrity_check)."
        )
        lbl_desc.setProperty("subtitle", "true")
        lbl_desc.setWordWrap(True)
        backup_layout.addWidget(lbl_desc)

        # Directory picker
        dir_row = QHBoxLayout()
        dir_row.addWidget(QLabel("Pasta de Destino:"))
        self.backup_dir_input = QLineEdit(self)
        default_backup_dir = os.path.join(os.path.expanduser("~"), "Controle_Convênios_Backups")
        self.backup_dir_input.setText(default_backup_dir)
        dir_row.addWidget(self.backup_dir_input, 1)

        self.btn_procurar = QPushButton("Selecionar Pasta...", self)
        self.btn_procurar.clicked.connect(self._selecionar_pasta)
        dir_row.addWidget(self.btn_procurar)
        backup_layout.addLayout(dir_row)

        # Execute backup button
        exec_row = QHBoxLayout()
        exec_row.addStretch()
        self.btn_exec_backup = QPushButton("Realizar Backup Agora", self)
        from plataforma_admin.legado.convenios.ui.theme import create_mono_icon
        from PySide6.QtCore import QSize
        self.btn_exec_backup.setIcon(create_mono_icon("backup", "#FFFFFF", 16))
        self.btn_exec_backup.setIconSize(QSize(16, 16))
        self.btn_exec_backup.setProperty("primary", "true")
        self.btn_exec_backup.clicked.connect(self._executar_backup)
        exec_row.addWidget(self.btn_exec_backup)
        backup_layout.addLayout(exec_row)

        layout.addWidget(backup_card)

        # Card 3: System Status & Information
        info_card = QFrame(self)
        info_card.setProperty("card", "true")
        info_layout = QVBoxLayout(info_card)
        info_layout.setSpacing(6)

        lbl_info_title = QLabel("Informações do Sistema")
        lbl_info_title.setStyleSheet("font-weight: 700; font-size: 14px;")
        info_layout.addWidget(lbl_info_title)

        db_display = str(self.db_path) if self.db_path else "controle_convenios.db (Padrão de Produção)"
        lbl_db = QLabel(f"Banco de Dados Ativo: {db_display}")
        lbl_db.setProperty("subtitle", "true")
        info_layout.addWidget(lbl_db)

        lbl_arch = QLabel("Arquitetura: Python 3 + PySide6 + SQLite WAL + Decimal (Zero-Float)")
        lbl_arch.setProperty("subtitle", "true")
        info_layout.addWidget(lbl_arch)

        layout.addWidget(info_card)

        layout.addStretch()

        # Load persisted preferences
        self._carregar_preferencias()

    def _carregar_preferencias(self) -> None:
        try:
            tema = services.obter_configuracao("tema", default="escuro", db_path=self.db_path).lower()
            accent = services.obter_configuracao("cor_destaque", default="azul", db_path=self.db_path).lower()

            self.theme_combo.blockSignals(True)
            for i in range(self.theme_combo.count()):
                if self.theme_combo.itemData(i) == tema:
                    self.theme_combo.setCurrentIndex(i)
                    break
            self.theme_combo.blockSignals(False)

            self.accent_combo.blockSignals(True)
            for i in range(self.accent_combo.count()):
                if self.accent_combo.itemData(i) == accent:
                    self.accent_combo.setCurrentIndex(i)
                    break
            self.accent_combo.blockSignals(False)
        except Exception:
            pass

    def _aplicar_tema(self) -> None:
        tema = self.theme_combo.currentData() or "escuro"
        accent = self.accent_combo.currentData() or "azul"

        try:
            services.salvar_configuracao("tema", tema, db_path=self.db_path)
            services.salvar_configuracao("cor_destaque", accent, db_path=self.db_path)
        except Exception:
            pass

        app = QApplication.instance()
        if app:
            qss = build_stylesheet(tema, accent)
            app.setStyleSheet(qss)
            for widget in app.topLevelWidgets():
                if hasattr(widget, "atualizar_tema_global"):
                    widget.atualizar_tema_global()

    def _selecionar_pasta(self) -> None:
        current = self.backup_dir_input.text().strip() or os.path.expanduser("~")
        chosen = QFileDialog.getExistingDirectory(self, "Selecionar Pasta de Backup", current)
        if chosen:
            self.backup_dir_input.setText(chosen)

    def _executar_backup(self) -> None:
        destino = self.backup_dir_input.text().strip()
        if not destino:
            QMessageBox.warning(self, "Aviso", "Selecione uma pasta de destino para o backup.")
            return

        try:
            backup_path = services.executar_backup(destino, db_path=self.db_path)
            msg = (
                f"Backup concluído com sucesso!\n\n"
                f"Arquivo gerado:\n{backup_path}\n\n"
                f"Integridade do banco de dados verificada com sucesso."
            )
            QMessageBox.information(self, "Backup Realizado", msg)
        except Exception as err:
            QMessageBox.critical(self, "Falha no Backup", f"Erro ao realizar backup:\n{err}")
