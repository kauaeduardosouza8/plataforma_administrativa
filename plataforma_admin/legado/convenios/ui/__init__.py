"""
ui package - Minimalist PySide6 User Interface for Convênios Corporativos Purchase Control System
"""

from plataforma_admin.legado.convenios.ui.theme import build_stylesheet, ACCENT_PALETTES
from plataforma_admin.legado.convenios.ui.main_window import MainWindow
from plataforma_admin.legado.convenios.ui.clientes_view import ClientesView, ClienteDialog
from plataforma_admin.legado.convenios.ui.nova_venda_dialog import NovaVendaDialog, CadastroRapidoDialog
from plataforma_admin.legado.convenios.ui.competencia_view import CompetenciaView
from plataforma_admin.legado.convenios.ui.fechamento_dialog import FechamentoDialog
from plataforma_admin.legado.convenios.ui.config_view import ConfigView

__all__ = [
    "build_stylesheet",
    "ACCENT_PALETTES",
    "MainWindow",
    "ClientesView",
    "ClienteDialog",
    "NovaVendaDialog",
    "CadastroRapidoDialog",
    "CompetenciaView",
    "FechamentoDialog",
    "ConfigView",
]
